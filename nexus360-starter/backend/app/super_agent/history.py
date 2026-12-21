"""Owned, bounded keyset history without loading full model contents."""
from datetime import datetime
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, field_serializer
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session
from ..auth import current_user
from ..db import get_db
from ..models import User
from ..page_cursor import InvalidCursor, decode_cursor, encode_cursor, utc
from .models import Mission
from .service import now

router = APIRouter(prefix='/api/v1/super-agent', tags=['Private mission history'])
DOMAIN = 'nexus-mission-history-cursor-v1'
State = Literal['queued', 'running', 'cancel_requested', 'cancelled', 'succeeded', 'failed']
Profile = Literal['super_agent', 'developer', 'quality_control']
Mode = Literal['single', 'orchestrated']


class HistoryItem(BaseModel):
    id: str
    agent_key: Profile
    execution_mode: Mode
    status: State
    prompt_excerpt: str
    error_code: str | None
    resume_of_id: str | None
    resume_depth: int
    created_at: datetime
    updated_at: datetime

    @field_serializer('created_at', 'updated_at')
    def utc_time(self, value):
        return utc(value).isoformat()


class HistoryPage(BaseModel):
    items: list[HistoryItem]
    next_cursor: str | None
    measured_at: datetime


@router.get('/history', response_model=HistoryPage)
def history(db: Session = Depends(get_db), user: User = Depends(current_user),
    state: State | None = None, agent_key: Profile | None = None, execution_mode: Mode | None = None,
    since: AwareDatetime | None = None, until: AwareDatetime | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
    cursor: Annotated[str | None, Query(max_length=2048)] = None):
    try:
        since, until = utc(since) if since else None, utc(until) if until else None
    except OverflowError:
        raise HTTPException(422, 'Invalid mission date range') from None
    if since and until and since > until:
        raise HTTPException(422, 'Invalid mission date range')
    filters = {'state': state, 'agent_key': agent_key, 'execution_mode': execution_mode,
        'since': since.isoformat() if since else None, 'until': until.isoformat() if until else None}
    statement = select(Mission.id, Mission.agent_key, Mission.execution_mode, Mission.status,
        func.substr(Mission.prompt, 1, 120).label('prompt_excerpt'), Mission.error_code,
        Mission.resume_of_id, Mission.resume_depth, Mission.created_at, Mission.updated_at).where(Mission.owner_id == user.id)
    for column, value in [(Mission.status, state), (Mission.agent_key, agent_key), (Mission.execution_mode, execution_mode)]:
        if value is not None:
            statement = statement.where(column == value)
    if since:
        statement = statement.where(Mission.created_at >= since)
    if until:
        statement = statement.where(Mission.created_at <= until)
    scope = 'user:' + user.id
    if cursor:
        try:
            at, mid = decode_cursor(DOMAIN, cursor, scope, filters)
        except InvalidCursor:
            raise HTTPException(422, 'Invalid mission history cursor') from None
        statement = statement.where(or_(Mission.created_at < at,
            and_(Mission.created_at == at, Mission.id < mid)))
    rows = db.execute(statement.order_by(Mission.created_at.desc(), Mission.id.desc()).limit(limit + 1)).mappings().all()
    items = rows[:limit]
    return {'items': items, 'next_cursor': encode_cursor(DOMAIN, scope, filters, items[-1]['created_at'], items[-1]['id'])
        if len(rows) > limit else None, 'measured_at': now()}
