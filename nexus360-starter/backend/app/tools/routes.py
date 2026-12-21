from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints, field_serializer
from sqlalchemy import and_, select
from sqlalchemy.orm import Session
from ..auth import csrf_guard, current_user
from ..db import get_db
from ..models import User
from .models import Artifact, ToolAction
from .registry import TOOLS
from .service import decide, owned_action, prepare
from ..super_agent.service import now

router = APIRouter(prefix='/api/v1/tools', tags=['Application tools'])


class Prepare(BaseModel):
    model_config = ConfigDict(extra='forbid')
    tool_key: Literal['mission.report']
    mission_id: UUID


class Decision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    fingerprint: Annotated[str, StringConstraints(pattern=r'^[a-f0-9]{64}$')]


class ActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    mission_id: str
    tool_key: str
    status: str
    fingerprint: str
    preview: str
    filename: str
    artifact_id: str | None
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None

    @field_serializer('created_at', 'expires_at', 'decided_at')
    def utc_time(self, value):
        return None if value is None else (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class ActionSummary(BaseModel):
    id: str
    mission_id: str
    filename: str
    status: Literal['pending', 'executed', 'rejected']
    effective_status: Literal['pending', 'expired', 'executed', 'rejected']
    created_at: datetime
    expires_at: datetime

    @field_serializer('created_at', 'expires_at')
    def utc_time(self, value):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class ActionPage(BaseModel):
    items: list[ActionSummary]
    measured_at: datetime


@router.get('/catalog')
def catalog(user: User = Depends(current_user)):
    return {'items': [{'key': spec.key, 'name': spec.name, 'description': spec.description,
        'requires_approval': True, 'principal': 'human', 'agent_grants': [], 'proposal_grants': sorted(spec.proposers), 'command': spec.command} for spec in TOOLS.values()]}


@router.post('/actions', response_model=ActionRead, dependencies=[Depends(csrf_guard)])
def create_action(body: Prepare, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return prepare(db, request, user.id, str(body.mission_id))


@router.get('/actions', response_model=ActionPage)
def actions(state: Literal['pending', 'expired', 'executed', 'rejected'] = 'pending',
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    db: Session = Depends(get_db), user: User = Depends(current_user)):
    measured = now()
    predicate = (and_(ToolAction.status == 'pending', ToolAction.expires_at > measured) if state == 'pending'
        else and_(ToolAction.status == 'pending', ToolAction.expires_at <= measured) if state == 'expired'
        else ToolAction.status == state)
    # No preview, fingerprint or model content in list responses or SQL selection.
    rows = db.execute(select(ToolAction.id, ToolAction.mission_id, ToolAction.filename,
        ToolAction.status, ToolAction.created_at, ToolAction.expires_at).where(
        ToolAction.owner_id == user.id, predicate).order_by(ToolAction.created_at.desc(), ToolAction.id.desc()).limit(limit)).mappings()
    return {'items': [{**row, 'effective_status': state} for row in rows], 'measured_at': measured}


@router.get('/actions/{action_id}', response_model=ActionRead)
def action(action_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return owned_action(db, action_id, user.id)


@router.post('/actions/{action_id}/approve', response_model=ActionRead, dependencies=[Depends(csrf_guard)])
def approve(action_id: str, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return decide(db, request, user.id, action_id, body.fingerprint, True)


@router.post('/actions/{action_id}/reject', response_model=ActionRead, dependencies=[Depends(csrf_guard)])
def reject(action_id: str, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return decide(db, request, user.id, action_id, body.fingerprint, False)


@router.post('/actions/{action_id}/cancel', response_model=ActionRead, dependencies=[Depends(csrf_guard)])
def cancel(action_id: str, body: Decision, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return decide(db, request, user.id, action_id, body.fingerprint, False, cancel=True)


@router.get('/artifacts')
def artifacts(limit: Annotated[int, Query(ge=1, le=20)] = 10,
    db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Artifact).where(Artifact.owner_id == user.id).order_by(Artifact.created_at.desc()).limit(limit)).all()
    return {'items': [{'id': row.id, 'filename': row.filename, 'byte_size': row.byte_size,
        'content_hash': row.content_hash} for row in rows]}


@router.get('/artifacts/{artifact_id}/download')
def download(artifact_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(Artifact).where(Artifact.id == artifact_id, Artifact.owner_id == user.id))
    if row is None:
        raise HTTPException(404, 'Artifact not found')
    # Attachment only; untrusted Markdown/HTML is never rendered by the app.
    return Response(row.content.encode('utf-8'), media_type='text/plain; charset=utf-8', headers={
        'Content-Disposition': f'attachment; filename="{row.filename}"',
        'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "sandbox; default-src 'none'"})
