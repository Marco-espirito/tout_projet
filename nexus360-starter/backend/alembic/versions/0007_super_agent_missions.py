"""Add bounded personal AI missions and extend audit actions without changing history."""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

AUDIT_ACTIONS = """action IN ('auth.register','auth.login','auth.logout','auth.refresh','auth.refresh_replay',
    'organization.create','organization.workspace.create','organization.invitation.create',
    'organization.invitation.accept','organization.member.role_change','organization.member.remove','workspace.create',
    'ai.mission.create','ai.mission.cancel','ai.mission.complete')"""
SQLITE_GUARDS = (
    """CREATE TRIGGER nexus_audit_events_no_replace BEFORE INSERT ON audit_events
    WHEN EXISTS (SELECT 1 FROM audit_events WHERE id = NEW.id)
    BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
    """CREATE TRIGGER nexus_audit_events_no_update BEFORE UPDATE ON audit_events
    BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
    """CREATE TRIGGER nexus_audit_events_no_delete BEFORE DELETE ON audit_events
    BEGIN SELECT RAISE(ABORT, 'Audit events are append-only'); END""",
)


def upgrade():
    if op.get_bind().dialect.name == 'sqlite':
        # SQLite table recreation drops its triggers. Copy all rows, then restore
        # the frozen protections before this migration finishes.
        with op.batch_alter_table('audit_events', recreate='always') as batch:
            batch.drop_constraint('ck_audit_event_action', type_='check')
            batch.create_check_constraint('ck_audit_event_action', AUDIT_ACTIONS)
        for statement in SQLITE_GUARDS:
            op.execute(statement)
    else:
        op.drop_constraint('ck_audit_event_action', 'audit_events', type_='check')
        op.create_check_constraint('ck_audit_event_action', 'audit_events', AUDIT_ACTIONS)

    op.create_table(
        'super_agent_missions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('agent_key', sa.String(32), nullable=False),
        sa.Column('model', sa.String(120), nullable=False),
        sa.Column('prompt', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('output', sa.Text(), nullable=True),
        sa.Column('error_code', sa.String(32), nullable=True),
        sa.Column('correlation_id', sa.String(36), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('input_tokens', sa.Integer(), nullable=True),
        sa.Column('output_tokens', sa.Integer(), nullable=True),
        sa.CheckConstraint("status IN ('queued','running','cancel_requested','cancelled','succeeded','failed')", name='ck_ai_mission_status'),
        sa.CheckConstraint("agent_key IN ('super_agent','developer','quality_control')", name='ck_ai_mission_agent'),
        sa.CheckConstraint("error_code IS NULL OR error_code IN ('provider_unavailable','model_unavailable','invalid_response','timeout','response_too_large','interrupted','inference_failed','configuration_error')", name='ck_ai_mission_error'),
        sa.CheckConstraint('length(prompt) BETWEEN 1 AND 6000', name='ck_ai_mission_prompt'),
        sa.CheckConstraint('output IS NULL OR length(output) <= 32000', name='ck_ai_mission_output'),
        sa.CheckConstraint('input_tokens IS NULL OR input_tokens >= 0', name='ck_ai_mission_input_tokens'),
        sa.CheckConstraint('output_tokens IS NULL OR output_tokens >= 0', name='ck_ai_mission_output_tokens'),
    )
    op.create_index('ix_ai_missions_owner_created_id', 'super_agent_missions', ['owner_id', 'created_at', 'id'])
    op.create_index('ix_ai_missions_status_created_id', 'super_agent_missions', ['status', 'created_at', 'id'])


def downgrade():
    raise RuntimeError('Downgrade would delete mission history. Restore a verified backup instead.')
