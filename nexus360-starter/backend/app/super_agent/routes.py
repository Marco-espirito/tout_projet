import asyncio
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints, field_serializer
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..auth import csrf_guard, current_user
from ..db import get_db
from ..models import User
from .config import Settings, get_settings
from .facts import claim_from
from .models import Mission, MissionStep
from .provider import OllamaProvider, ProviderError, ProviderStatus
from .registry import PROFILES
from .service import (PENDING, cancel, enqueue, owned_mission, checkpoint_for,
    existing_continuation, enqueue_continuation)
from .checkpoint import verify_checkpoint
from ..memory.service import context_for
from .events import EventPolicy, MissionEventResponse, event_policy, event_sessions, mission_events, stream_limits

router = APIRouter(prefix='/api/v1/super-agent', tags=['Super Agent'])


def settings_dependency() -> Settings:
    try:
        return get_settings()
    except ValueError:
        raise HTTPException(503, 'AI configuration unavailable') from None


def provider_dependency(settings: Settings = Depends(settings_dependency)) -> OllamaProvider:
    return OllamaProvider(settings)


async def diagnose(provider) -> ProviderStatus:
    try:
        async with asyncio.timeout(10):
            return await provider.diagnostics()
    except Exception:
        return ProviderStatus('unavailable', [])


class MissionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]
    agent_key: Annotated[str, StringConstraints(max_length=32)] = 'super_agent'
    execution_mode: Literal['single', 'orchestrated'] = 'single'
    context_query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)] | None = None


class ContextSource(BaseModel):
    excerpt_start: int | None = None
    excerpt_end: int | None = None
    excerpt_total_chars: int | None = None
    excerpt_version: Literal['lexical-window-v1'] | None = None
    provenance: dict | None = None
    source_filename: str | None = None
    source_text_hash: str | None = None
    label: str
    note_id: str
    title: str
    excerpt: str
    content_hash: str


class MissionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_key: str
    execution_mode: str
    resume_of_id: str | None
    resume_depth: int
    workflow_signature: str | None
    context_sources: list[ContextSource]
    model: str
    prompt: str
    status: str
    output: str | None
    error_code: str | None
    correlation_id: str
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    input_tokens: int | None
    output_tokens: int | None

    @field_serializer('created_at', 'updated_at', 'started_at', 'finished_at')
    def serialize_time(self, value):
        if value is None:
            return None
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat()


class MissionList(BaseModel):
    items: list[MissionRead]


class StepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    position: int
    phase: str
    agent_key: str
    task_key: str | None
    reused_from_step_id: str | None
    instruction: str
    output: str | None
    status: str
    started_at: datetime
    finished_at: datetime | None

    @field_serializer('started_at', 'finished_at')
    def serialize_time(self, value):
        if value is None:
            return None
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class StepList(BaseModel):
    items: list[StepRead]


@router.get('/status')
async def status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.rollback()  # Release the authentication read transaction during network I/O.
    try:
        settings = get_settings()
    except ValueError:
        return {'available': False, 'provider': 'ollama', 'provider_status': 'misconfigured',
            'worker_enabled': False, 'model': '', 'queue': {'pending': 0, 'running': 0, 'global_limit': 20, 'per_user_limit': 5},
            'limits': {'parallelism': 1, 'num_ctx': 2048, 'num_predict': 384, 'timeout_seconds': 180}, 'loaded_models': []}
    diagnostic = await diagnose(OllamaProvider(settings))
    queued = db.scalar(select(func.count()).select_from(Mission).where(Mission.status == 'queued'))
    active = db.scalar(select(func.count()).select_from(Mission).where(Mission.status.in_(('running', 'cancel_requested'))))
    return {'available': settings.worker_enabled and diagnostic.status == 'ready', 'provider': 'ollama',
        'provider_status': diagnostic.status, 'worker_enabled': settings.worker_enabled, 'model': settings.model,
        'queue': {'pending': queued, 'running': active, 'global_limit': settings.global_queue_limit,
            'per_user_limit': settings.per_user_queue_limit},
        'limits': {'parallelism': 1, 'num_ctx': settings.num_ctx, 'num_predict': settings.num_predict,
            'timeout_seconds': settings.timeout_seconds}, 'loaded_models': diagnostic.loaded_models}


@router.get('/agents')
async def agents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.rollback()
    try:
        settings = get_settings()
        diagnostic = await diagnose(OllamaProvider(settings))
        available = settings.worker_enabled and diagnostic.status == 'ready'
    except ValueError:
        available = False
    return {'items': [{'key': profile.key, 'name': profile.name, 'description': profile.description,
        'status': 'available' if available else 'unavailable', 'capabilities': ['text_generation'], 'tools': []}
        for profile in PROFILES.values()]}


@router.get('/missions', response_model=MissionList)
def missions(limit: Annotated[int, Query(ge=1, le=50)] = 20,
    db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Mission).where(Mission.owner_id == user.id)
        .order_by(Mission.created_at.desc(), Mission.id.desc()).limit(limit)).all()
    return {'items': rows}


@router.get('/missions/{mission_id}', response_model=MissionRead)
def mission(mission_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return owned_mission(db, mission_id, user.id)


@router.post('/missions', response_model=MissionRead, status_code=201, dependencies=[Depends(csrf_guard)])
async def create_mission(body: MissionCreate, request: Request, db: Session = Depends(get_db),
    user: User = Depends(current_user), settings: Settings = Depends(settings_dependency),
    provider=Depends(provider_dependency)):
    if body.agent_key not in PROFILES:
        raise HTTPException(422, 'Unsupported agent profile')
    if body.execution_mode == 'orchestrated' and (body.agent_key != 'super_agent' or len(body.prompt) > 1200):
        raise HTTPException(422, 'Orchestration requires Super Agent and at most 1200 characters')
    if not settings.worker_enabled:
        raise HTTPException(503, 'AI worker disabled')
    owner_id = user.id
    claim = claim_from(body.prompt)
    if claim is not None and (body.agent_key != 'super_agent' or body.execution_mode != 'single'
            or not body.context_query or not 3 <= len(claim) <= 500):
        raise HTTPException(422, 'Verification requires a short claim and confirmed sources in single mode')
    effective_prompt, sources = context_for(db, owner_id, body.prompt, body.context_query,
        2400 if body.execution_mode == 'orchestrated' else 6000, diversify=claim is not None)
    db.rollback()
    diagnostic = await diagnose(provider)
    if diagnostic.status != 'ready':
        raise HTTPException(503, 'Configured model is unavailable' if diagnostic.status == 'model_missing' else 'AI provider unavailable')
    return enqueue(db, request, owner_id, body.prompt if claim is not None else effective_prompt, body.agent_key, settings, body.execution_mode, sources)


@router.get('/missions/{mission_id}/steps', response_model=StepList)
def mission_steps(mission_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    owned_mission(db, mission_id, user.id)
    return {'items': db.scalars(select(MissionStep).where(MissionStep.mission_id == mission_id)
        .order_by(MissionStep.position).limit(7)).all()}


@router.post('/missions/{mission_id}/cancel', response_model=MissionRead, dependencies=[Depends(csrf_guard)])
def cancel_mission(mission_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cancel(db, request, mission_id, user.id)


class ResumeCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')


@router.post('/missions/{mission_id}/resume', response_model=MissionRead, status_code=201,
    dependencies=[Depends(csrf_guard)])
async def resume_mission(mission_id: str, request: Request, response: Response,
    body: ResumeCreate | None = None, db: Session = Depends(get_db), user: User = Depends(current_user),
    settings: Settings = Depends(settings_dependency), provider=Depends(provider_dependency)):
    owner_id = user.id
    source = owned_mission(db, mission_id, owner_id)
    existing = existing_continuation(db, mission_id, owner_id)
    if existing is not None:
        response.status_code = 200
        return existing
    if not settings.worker_enabled:
        raise HTTPException(503, 'AI worker disabled')
    try:
        saved = checkpoint_for(db, source, settings)
        prompt, depth = source.prompt, source.resume_depth
        db.rollback()
        pending = await verify_checkpoint(prompt, saved)
        if pending and (await diagnose(provider)).status != 'ready':
            raise HTTPException(503, 'AI provider unavailable')
        child, created = enqueue_continuation(db, request, owner_id, mission_id, saved, settings, prompt, depth)
    except ProviderError:
        raise HTTPException(409, 'Checkpoint is incompatible with the current workflow') from None
    if not created:
        response.status_code = 200
    return child


@router.get('/missions/{mission_id}/events', response_class=MissionEventResponse, status_code=200,
    responses={200: {'content': {'text/event-stream': {'schema': {'type': 'string'}}}}})
def events(mission_id: str, request: Request,
    nexus_access: Annotated[str | None, Cookie()] = None,
    last_event_id: Annotated[str | None, Header(max_length=64, pattern=r'^[a-f0-9]{64}$')] = None,
    db: Session = Depends(get_db), user: User = Depends(current_user),
    session_factory=Depends(event_sessions), policy: EventPolicy = Depends(event_policy)):
    owner_id = user.id
    owned_mission(db, mission_id, owner_id)
    db.rollback()  # No pooled connection is held for the stream's lifetime.
    release = stream_limits.acquire(owner_id)
    try:
        return MissionEventResponse(mission_events(request, session_factory, nexus_access,
            owner_id, mission_id, last_event_id, policy), release)
    except BaseException:
        release()
        raise
