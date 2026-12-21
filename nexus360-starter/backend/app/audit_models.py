"""Append-only audit storage, without foreign keys that could rewrite history."""
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import CheckConstraint, DDL, DateTime, Index, JSON, String, event
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

AUDIT_ACTIONS = (
    'auth.register', 'auth.login', 'auth.logout', 'auth.refresh', 'auth.refresh_replay',
    'auth.password.reset',
    'organization.create', 'organization.workspace.create',
    'organization.invitation.create', 'organization.invitation.accept',
    'organization.member.role_change', 'organization.member.remove', 'workspace.create',
    'ai.mission.create', 'ai.mission.cancel', 'ai.mission.complete',
    'tool.action.request', 'tool.action.execute', 'tool.action.reject',
    'memory.create', 'memory.confirm', 'memory.update', 'memory.archive', 'memory.restore',
)
AUDIT_OUTCOMES = ('success', 'failure', 'denied')
ACTION_CONSTRAINT = "action IN (" + ','.join(repr(action) for action in AUDIT_ACTIONS) + ")"
OUTCOME_CONSTRAINT = "outcome IN ('success','failure','denied')"

# Migration 0006 freezes its own copy of these protections, so later application
# changes cannot rewrite migration history. Owners can disable/drop triggers.
AUDIT_GUARD_SQL = {
    'postgresql': (
        """CREATE FUNCTION nexus_audit_events_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
        RAISE EXCEPTION 'Audit events are append-only'; END; $$""",
        """CREATE TRIGGER nexus_audit_events_no_change
        BEFORE UPDATE OR DELETE ON audit_events FOR EACH ROW
        EXECUTE FUNCTION nexus_audit_events_immutable()""",
        """CREATE TRIGGER nexus_audit_events_no_truncate
        BEFORE TRUNCATE ON audit_events FOR EACH STATEMENT
        EXECUTE FUNCTION nexus_audit_events_immutable()""",
    ),
    'sqlite': (
        """CREATE TRIGGER nexus_audit_events_no_replace BEFORE INSERT ON audit_events
        WHEN EXISTS (SELECT 1 FROM audit_events WHERE id = NEW.id)
        BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
        """CREATE TRIGGER nexus_audit_events_no_update BEFORE UPDATE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
        """CREATE TRIGGER nexus_audit_events_no_delete BEFORE DELETE ON audit_events
        BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
    ),
}


class AuditEvent(Base):
    __tablename__ = 'audit_events'
    __table_args__ = (
        CheckConstraint(ACTION_CONSTRAINT, name='ck_audit_event_action'),
        CheckConstraint(OUTCOME_CONSTRAINT, name='ck_audit_event_outcome'),
        Index('ix_audit_events_org_time_id', 'organization_id', 'occurred_at', 'id'),
        Index('ix_audit_events_actor_time_id', 'actor_id', 'occurred_at', 'id'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc))
    actor_id: Mapped[str | None] = mapped_column(String(36))
    organization_id: Mapped[str | None] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    outcome: Mapped[str] = mapped_column(String(10), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(36))
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


for _dialect, _statements in AUDIT_GUARD_SQL.items():
    for _statement in _statements:
        event.listen(AuditEvent.__table__, 'after_create', DDL(_statement).execute_if(dialect=_dialect))
