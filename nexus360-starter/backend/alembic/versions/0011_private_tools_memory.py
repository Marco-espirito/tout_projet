"""Private reviewed reports and confirmed knowledge, preserving mission history."""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

ACTION_CONSTRAINT = """action IN ('auth.register','auth.login','auth.logout','auth.refresh','auth.refresh_replay',
    'auth.password.reset','organization.create','organization.workspace.create','organization.invitation.create',
    'organization.invitation.accept','organization.member.role_change','organization.member.remove','workspace.create',
    'ai.mission.create','ai.mission.cancel','ai.mission.complete','tool.action.request','tool.action.execute',
    'tool.action.reject','memory.create','memory.confirm','memory.update','memory.archive','memory.restore')"""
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
        with op.batch_alter_table('audit_events', recreate='always') as batch:
            batch.drop_constraint('ck_audit_event_action', type_='check')
            batch.create_check_constraint('ck_audit_event_action', ACTION_CONSTRAINT)
        for statement in SQLITE_GUARDS:
            op.execute(statement)
    else:
        op.drop_constraint('ck_audit_event_action', 'audit_events', type_='check')
        op.create_check_constraint('ck_audit_event_action', 'audit_events', ACTION_CONSTRAINT)
    op.add_column('super_agent_missions', sa.Column('context_sources', sa.JSON(), nullable=False, server_default='[]'))
    op.create_table('tool_actions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('mission_id', sa.String(36), nullable=False),
        sa.Column('tool_key', sa.String(40), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('preview', sa.Text(), nullable=False),
        sa.Column('filename', sa.String(100), nullable=False),
        sa.Column('artifact_id', sa.String(36)),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint("tool_key = 'mission.report'", name='ck_tool_action_key'),
        sa.CheckConstraint("status IN ('pending','executed','rejected')", name='ck_tool_action_status'),
        sa.CheckConstraint('length(preview) <= 40000', name='ck_tool_action_preview'))
    op.create_index('ix_tool_actions_owner_created', 'tool_actions', ['owner_id', 'created_at'])
    op.create_table('report_artifacts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('action_id', sa.String(36), sa.ForeignKey('tool_actions.id', ondelete='CASCADE'), unique=True, nullable=False),
        sa.Column('filename', sa.String(100), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('byte_size', sa.Integer(), nullable=False),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('byte_size BETWEEN 1 AND 160000', name='ck_report_artifact_size'),
        sa.CheckConstraint('length(content) <= 40000', name='ck_report_artifact_content'))
    op.create_index('ix_artifacts_owner_created', 'report_artifacts', ['owner_id', 'created_at'])
    op.create_table('knowledge_notes',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(120), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('origin', sa.String(16), nullable=False),
        sa.Column('source_mission_id', sa.String(36)),
        sa.Column('content_hash', sa.String(64), nullable=False),
        sa.Column('confirmed_hash', sa.String(64)),
        sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('confirmed_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('length(title) BETWEEN 1 AND 120', name='ck_note_title'),
        sa.CheckConstraint('length(content) BETWEEN 1 AND 12000', name='ck_note_content'),
        sa.CheckConstraint("origin IN ('user','mission')", name='ck_note_origin'))
    op.create_index('ix_notes_owner_updated', 'knowledge_notes', ['owner_id', 'updated_at', 'id'])


def downgrade():
    raise RuntimeError('Downgrade would remove private knowledge and approval history. Restore a verified backup instead.')
