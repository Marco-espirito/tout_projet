from contextlib import contextmanager
from datetime import datetime, timezone
from threading import Lock

from fastapi import HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from ..audit import record_event
from .config import Settings
from .models import Mission, MissionStep
from .checkpoint import MAX_RESUMES, SavedStep, saved_prefix, workflow_signature

ADMISSION_LOCK = 782360043
PENDING = ('queued', 'running', 'cancel_requested')
TERMINAL = ('cancelled', 'succeeded', 'failed')
_sqlite_admission_lock = Lock()


def now() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def admission_lock(db: Session):
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': ADMISSION_LOCK})
        yield
    else:
        # SQLite is a test/local fallback, not a multi-process queue backend.
        with _sqlite_admission_lock:
            yield


def enqueue(db: Session, request: Request, owner_id: str, prompt: str,
            agent_key: str, settings: Settings, execution_mode: str = 'single', context_sources: list | None = None) -> Mission:
    with admission_lock(db):
        ensure_capacity(db, owner_id, settings)
        mission = Mission(owner_id=owner_id, prompt=prompt, agent_key=agent_key,
            execution_mode=execution_mode,
            workflow_signature=workflow_signature(settings) if execution_mode == 'orchestrated' else None,
            context_sources=context_sources or [],
            model=settings.model, status='queued', correlation_id=request.state.correlation_id)
        db.add(mission)
        db.flush()
        record_event(db, request, 'ai.mission.create', actor_id=owner_id, target_id=mission.id)
        db.commit()
        db.refresh(mission)
        return mission


def ensure_capacity(db: Session, owner_id: str, settings: Settings):
    pending = Mission.status.in_(PENDING)
    total = db.scalar(select(func.count()).select_from(Mission).where(pending))
    own = db.scalar(select(func.count()).select_from(Mission).where(pending, Mission.owner_id == owner_id))
    if total >= settings.global_queue_limit or own >= settings.per_user_queue_limit:
        db.rollback()
        raise HTTPException(429, 'AI mission queue is full', headers={'Retry-After': '5'})


def existing_continuation(db: Session, mission_id: str, owner_id: str) -> Mission | None:
    child = db.scalar(select(Mission).where(Mission.resume_of_id == mission_id))
    if child is not None and child.owner_id != owner_id:
        raise HTTPException(404, 'Mission not found')
    return child


def checkpoint_for(db: Session, mission: Mission, settings: Settings) -> list[SavedStep]:
    if (mission.status != 'failed' or mission.error_code != 'interrupted'
            or mission.execution_mode != 'orchestrated' or mission.agent_key != 'super_agent'
            or mission.model != settings.model or mission.resume_depth >= MAX_RESUMES
            or mission.workflow_signature != workflow_signature(settings)):
        raise HTTPException(409, 'Mission cannot be resumed')
    rows = list(db.scalars(select(MissionStep).where(MissionStep.mission_id == mission.id)
        .order_by(MissionStep.position).limit(8)))
    return saved_prefix(rows)


def enqueue_continuation(db: Session, request: Request, owner_id: str, source_id: str,
                         expected: list[SavedStep], settings: Settings, expected_prompt: str,
                         expected_depth: int) -> tuple[Mission, bool]:
    with admission_lock(db):
        source = owned_mission(db, source_id, owner_id, lock=True)
        existing = existing_continuation(db, source_id, owner_id)
        if existing is not None:
            return existing, False
        steps = checkpoint_for(db, source, settings)
        if steps != expected or source.prompt != expected_prompt or source.resume_depth != expected_depth:
            raise HTTPException(409, 'Checkpoint changed')
        ensure_capacity(db, owner_id, settings)
        child = Mission(owner_id=owner_id, agent_key=source.agent_key, prompt=source.prompt,
            model=source.model, execution_mode='orchestrated', status='queued',
            resume_of_id=source.id, resume_depth=source.resume_depth + 1,
            workflow_signature=source.workflow_signature,
            context_sources=source.context_sources,
            correlation_id=request.state.correlation_id)
        db.add(child)
        db.flush()
        for step in steps:
            db.add(MissionStep(mission_id=child.id, position=step.position, phase=step.phase,
                agent_key=step.agent_key, task_key=step.task_key, instruction=step.instruction,
                output=step.output, status='succeeded', started_at=step.started_at,
                finished_at=step.finished_at, reused_from_step_id=step.reused_from_step_id or step.id))
        # A continuation is a new mission. The existing allowlisted creation
        # event and private lineage record its admission in the same transaction.
        record_event(db, request, 'ai.mission.create', actor_id=owner_id, target_id=child.id)
        db.commit()
        db.refresh(child)
        return child, True


def owned_mission(db: Session, mission_id: str, owner_id: str, *, lock: bool = False) -> Mission:
    statement = select(Mission).where(Mission.id == mission_id, Mission.owner_id == owner_id)
    if lock:
        statement = statement.with_for_update()
    mission = db.scalar(statement.execution_options(populate_existing=True))
    if mission is None:
        raise HTTPException(404, 'Mission not found')
    return mission


def cancel(db: Session, request: Request, mission_id: str, owner_id: str) -> Mission:
    mission = owned_mission(db, mission_id, owner_id, lock=True)
    if mission.status == 'queued':
        mission.status = 'cancelled'
        mission.finished_at = now()
    elif mission.status == 'running':
        mission.status = 'cancel_requested'
    else:
        return mission  # Idempotent cancellation never rewrites completed output.
    mission.updated_at = now()
    record_event(db, request, 'ai.mission.cancel', actor_id=owner_id, target_id=mission.id)
    db.commit()
    db.refresh(mission)
    return mission
