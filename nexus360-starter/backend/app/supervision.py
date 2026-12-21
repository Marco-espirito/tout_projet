"""Private supervision snapshots; no persistent notifications or extra permissions."""
from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_serializer
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session
from .auth import current_user
from .db import get_db
from .models import User
from .memory.models import KnowledgeNote
from .super_agent.models import Mission, STATUSES
from .super_agent.service import now
from .tools.models import Artifact, ToolAction

router = APIRouter(prefix='/api/v1/supervision', tags=['Private supervision'])


class FollowedMission(BaseModel):
    id: str
    agent_key: str
    status: Literal['queued', 'running', 'cancel_requested', 'failed']
    error_code: str | None
    created_at: datetime

    @field_serializer('created_at')
    def utc_time(self, value):
        from datetime import timezone
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class MissionCounts(BaseModel):
    queued: int
    running: int
    cancel_requested: int
    cancelled: int
    succeeded: int
    failed: int


class ReportCounts(BaseModel):
    pending: int
    expired: int
    executed: int
    rejected: int


class Overview(BaseModel):
    measured_at: datetime
    missions: MissionCounts
    reports: ReportCounts
    draft_notes: int
    artifacts: int
    followed_missions: list[FollowedMission]


@router.get('/overview', response_model=Overview)
def overview(db: Session = Depends(get_db), user: User = Depends(current_user)):
    measured = now()
    counts = dict(db.execute(select(Mission.status, func.count()).where(
        Mission.owner_id == user.id).group_by(Mission.status)).all())
    expired = and_(ToolAction.status == 'pending', ToolAction.expires_at <= measured)
    effective = case((expired, 'expired'), else_=ToolAction.status)
    reports = dict(db.execute(select(effective, func.count()).where(
        ToolAction.owner_id == user.id).group_by(effective)).all())
    drafts = db.scalar(select(func.count()).select_from(KnowledgeNote).where(
        KnowledgeNote.owner_id == user.id, KnowledgeNote.archived.is_(False),
        or_(KnowledgeNote.confirmed_hash.is_(None), KnowledgeNote.confirmed_hash != KnowledgeNote.content_hash)))
    artifacts = db.scalar(select(func.count()).select_from(Artifact).where(Artifact.owner_id == user.id))
    active = Mission.status.in_(('queued', 'running', 'cancel_requested'))
    followed = db.execute(select(Mission.id, Mission.agent_key, Mission.status, Mission.error_code,
        Mission.created_at).where(Mission.owner_id == user.id, or_(active, Mission.status == 'failed'))
        .order_by(case((active, 0), else_=1), Mission.created_at.desc(), Mission.id.desc()).limit(10)).mappings().all()
    return {'measured_at': measured, 'missions': {state: counts.get(state, 0) for state in STATUSES},
        'reports': {state: reports.get(state, 0) for state in ('pending', 'expired', 'executed', 'rejected')},
        'draft_notes': drafts, 'artifacts': artifacts, 'followed_missions': followed}
