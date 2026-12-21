"""Add append-only security and tenant audit events."""
from alembic import op
import sqlalchemy as sa

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

# Frozen migration definitions: do not import mutable application action lists.
ACTION_CONSTRAINT = """action IN ('auth.register','auth.login','auth.logout','auth.refresh','auth.refresh_replay',
    'organization.create','organization.workspace.create','organization.invitation.create',
    'organization.invitation.accept','organization.member.role_change','organization.member.remove','workspace.create')"""
OUTCOME_CONSTRAINT = "outcome IN ('success','failure','denied')"
GUARDS = {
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


def upgrade():
    op.create_table(
        'audit_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actor_id', sa.String(36), nullable=True),
        sa.Column('organization_id', sa.String(36), nullable=True),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('outcome', sa.String(10), nullable=False),
        sa.Column('correlation_id', sa.String(36), nullable=False),
        sa.Column('target_id', sa.String(36), nullable=True),
        sa.Column('details', sa.JSON(), nullable=False),
        sa.CheckConstraint(ACTION_CONSTRAINT, name='ck_audit_event_action'),
        sa.CheckConstraint(OUTCOME_CONSTRAINT, name='ck_audit_event_outcome'),
    )
    op.create_index('ix_audit_events_org_time_id', 'audit_events', ['organization_id', 'occurred_at', 'id'])
    op.create_index('ix_audit_events_actor_time_id', 'audit_events', ['actor_id', 'occurred_at', 'id'])
    for statement in GUARDS[op.get_bind().dialect.name]:
        op.execute(statement)


def downgrade():
    raise RuntimeError('Downgrade would remove audit history. Restore a verified backup instead.')
