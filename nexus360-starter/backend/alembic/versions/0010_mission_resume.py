"""Preserve interrupted missions and copy verified checkpoints to one continuation."""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    # Provenance IDs deliberately have no FK, like technical audit IDs. Source
    # deletion must not erase the recovery history or grant access to a source.
    op.add_column('super_agent_missions', sa.Column('resume_of_id', sa.String(36), nullable=True))
    # Historical rows stay NULL: no unverified attribution to today's workflow.
    op.add_column('super_agent_missions', sa.Column('workflow_signature', sa.String(64), nullable=True))
    if op.get_bind().dialect.name == 'sqlite':
        # Do not recreate the mission table: dropping it would cascade into the
        # existing steps with foreign_keys=ON. Add the check inline instead.
        op.execute('ALTER TABLE super_agent_missions ADD COLUMN resume_depth INTEGER NOT NULL DEFAULT 0 CONSTRAINT ck_ai_mission_resume_depth CHECK (resume_depth BETWEEN 0 AND 2)')
    else:
        op.add_column('super_agent_missions', sa.Column('resume_depth', sa.Integer(), nullable=False, server_default='0'))
        op.create_check_constraint('ck_ai_mission_resume_depth', 'super_agent_missions', 'resume_depth BETWEEN 0 AND 2')
    op.create_index('uq_ai_mission_resume_source', 'super_agent_missions', ['resume_of_id'], unique=True)
    op.add_column('super_agent_steps', sa.Column('reused_from_step_id', sa.String(36), nullable=True))


def downgrade():
    raise RuntimeError('Downgrade would remove recovery provenance. Restore a verified backup instead.')
