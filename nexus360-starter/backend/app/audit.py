"""Strict event writing and tenant-scoped keyset audit reads."""
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .audit_models import AUDIT_ACTIONS, AUDIT_OUTCOMES, AuditEvent
from .db import get_db
from .page_cursor import encode_cursor, decode_cursor, InvalidCursor

Outcome = Literal['success', 'failure', 'denied']
ROLES = {'owner', 'admin', 'member', 'viewer'}
router = APIRouter(tags=['Audit'])


def canonical_id(value: str | None) -> str | None:
    return None if value is None else str(UUID(value))


def record_event(
    db: Session, request: Request | None, action: str, outcome: Outcome = 'success',
    actor_id: str | None = None, organization_id: str | None = None,
    target_id: str | None = None, details: dict[str, str] | None = None,
) -> AuditEvent:
    """Add an event to the caller's transaction; never commit business work."""
    if action not in AUDIT_ACTIONS or outcome not in AUDIT_OUTCOMES:
        raise ValueError('Unsupported audit event')
    safe_details = dict(details or {})
    allowed = {'role': ROLES, 'previous_role': ROLES}
    if action == 'tool.action.reject':
        allowed['report_state'] = {'cancelled'}
    if action.startswith('tool.action.'):
        allowed['lab_state'] = {'pending','running','done','failed','cancelled'}
        allowed['archive_state'] = {'pending', 'approved', 'stored', 'rejected', 'cancelled'}
    if any(not isinstance(value, str) or value not in allowed.get(key, ()) for key, value in safe_details.items()):
        raise ValueError('Unsupported audit metadata')
    correlation = getattr(request.state, 'correlation_id', None) if request is not None else None
    if correlation is None:
        correlation = str(uuid4())
    event = AuditEvent(
        id=str(uuid4()), occurred_at=datetime.now(timezone.utc),
        actor_id=canonical_id(actor_id), organization_id=canonical_id(organization_id),
        target_id=canonical_id(target_id), action=action, outcome=outcome,
        correlation_id=canonical_id(correlation), details=safe_details,
    )
    db.add(event)
    return event


def record_failure(db: Session, request: Request | None, action: str,
    outcome: Outcome = 'failure', **values) -> AuditEvent:
    """Rollback failed work, then persist its event independently, or fail closed."""
    db.rollback()
    event = record_event(db, request, action, outcome, **values)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, 'Security event storage unavailable') from None
    return event


def audit_user(
    nexus_access: Annotated[str | None, Cookie()] = None,
    db: Session = Depends(get_db),
):
    # Routes can import this module before auth has finished initializing.
    from .auth import current_user
    return current_user(nexus_access, db)


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    occurred_at: datetime
    actor_id: str | None
    organization_id: str | None
    action: str
    outcome: Outcome
    correlation_id: str
    target_id: str | None
    details: dict[str, str]


class AuditPage(BaseModel):
    items: list[AuditEventRead]
    next_cursor: str | None


def _utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _encode_cursor(scope: str, filters: dict, event: AuditEvent) -> str:
    return encode_cursor('nexus-audit-cursor-v1', scope, filters, event.occurred_at, event.id)


def _decode_cursor(cursor: str, scope: str, filters: dict) -> tuple[datetime, str]:
    try:
        return decode_cursor('nexus-audit-cursor-v1', cursor, scope, filters)
    except InvalidCursor:
        raise HTTPException(422, 'Invalid audit cursor') from None


def _read_page(db: Session, scope: str, clause, *, action: str | None,
    outcome: Outcome | None, actor_id: UUID | None, since: datetime | None,
    until: datetime | None, page_size: int, cursor: str | None) -> AuditPage:
    if action is not None and action not in AUDIT_ACTIONS:
        raise HTTPException(422, 'Unsupported audit action')
    if since is not None and until is not None and since > until:
        raise HTTPException(422, 'Invalid audit date range')
    since = _utc(since) if since is not None else None
    until = _utc(until) if until is not None else None
    filters = {'action': action, 'outcome': outcome, 'actor_id': str(actor_id) if actor_id else None,
        'since': _utc(since).isoformat() if since else None, 'until': _utc(until).isoformat() if until else None}
    statement = select(AuditEvent).where(clause)
    if action is not None:
        statement = statement.where(AuditEvent.action == action)
    if outcome is not None:
        statement = statement.where(AuditEvent.outcome == outcome)
    if actor_id is not None:
        statement = statement.where(AuditEvent.actor_id == str(actor_id))
    if since is not None:
        statement = statement.where(AuditEvent.occurred_at >= since)
    if until is not None:
        statement = statement.where(AuditEvent.occurred_at <= until)
    if cursor is not None:
        at, event_id = _decode_cursor(cursor, scope, filters)
        statement = statement.where(or_(AuditEvent.occurred_at < at,
            and_(AuditEvent.occurred_at == at, AuditEvent.id < event_id)))
    events = list(db.scalars(statement.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(page_size + 1)))
    more = len(events) > page_size
    visible = events[:page_size]
    items = [AuditEventRead(
        id=event.id, occurred_at=_utc(event.occurred_at), actor_id=event.actor_id,
        organization_id=event.organization_id, action=event.action, outcome=event.outcome,
        correlation_id=event.correlation_id, target_id=event.target_id, details=event.details,
    ) for event in visible]
    return AuditPage(items=items, next_cursor=_encode_cursor(scope, filters, visible[-1]) if more else None)


@router.get('/api/v1/organizations/{org_id}/audit-events', response_model=AuditPage)
def organization_audit(
    org_id: str, db: Session = Depends(get_db), user=Depends(audit_user),
    action: Annotated[str | None, Query(max_length=50)] = None,
    outcome: Outcome | None = None, actor_id: UUID | None = None,
    since: AwareDatetime | None = None, until: AwareDatetime | None = None,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: Annotated[str | None, Query(max_length=2048)] = None,
):
    from .organizations import access
    access(db, org_id, user.id, ['owner', 'admin'])
    return _read_page(db, 'organization:' + org_id, AuditEvent.organization_id == org_id,
        action=action, outcome=outcome, actor_id=actor_id, since=since, until=until,
        page_size=page_size, cursor=cursor)


@router.get('/api/v1/auth/audit-events', response_model=AuditPage)
def personal_audit(
    db: Session = Depends(get_db), user=Depends(audit_user),
    action: Annotated[str | None, Query(max_length=50)] = None,
    outcome: Outcome | None = None, actor_id: UUID | None = None,
    since: AwareDatetime | None = None, until: AwareDatetime | None = None,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: Annotated[str | None, Query(max_length=2048)] = None,
):
    if actor_id is not None:
        raise HTTPException(422, 'Actor filter is unavailable for personal audit')
    return _read_page(db, 'user:' + user.id,
        and_(AuditEvent.actor_id == user.id, AuditEvent.organization_id.is_(None)),
        action=action, outcome=outcome, actor_id=None, since=since, until=until,
        page_size=page_size, cursor=cursor)
