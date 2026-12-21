"""Persist bounded orchestration without changing existing mission behavior."""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('super_agent_missions') as batch:
        batch.add_column(sa.Column('execution_mode', sa.String(16), nullable=False, server_default='single'))
        batch.create_check_constraint('ck_ai_mission_mode', "execution_mode IN ('single','orchestrated')")
        batch.drop_constraint('ck_ai_mission_error', type_='check')
        batch.create_check_constraint('ck_ai_mission_error', "error_code IS NULL OR error_code IN ('provider_unavailable','model_unavailable','invalid_response','timeout','response_too_large','interrupted','inference_failed','configuration_error','invalid_plan','quality_rejected','budget_exceeded')")
    op.create_table('super_agent_steps',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('mission_id', sa.String(36), sa.ForeignKey('super_agent_missions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('phase', sa.String(16), nullable=False),
        sa.Column('agent_key', sa.String(32), nullable=False),
        sa.Column('task_key', sa.String(16)),
        sa.Column('instruction', sa.Text(), nullable=False),
        sa.Column('output', sa.Text()),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('mission_id', 'position', name='uq_ai_step_position'),
        sa.CheckConstraint('position BETWEEN 1 AND 7', name='ck_ai_step_position'),
        sa.CheckConstraint("phase IN ('plan','execute','review','correct','synthesize')", name='ck_ai_step_phase'),
        sa.CheckConstraint("agent_key IN ('super_agent','developer','quality_control')", name='ck_ai_step_agent'),
        sa.CheckConstraint("status IN ('running','succeeded','failed','cancelled')", name='ck_ai_step_status'),
        sa.CheckConstraint('length(instruction) <= 6000', name='ck_ai_step_instruction'),
        sa.CheckConstraint('output IS NULL OR length(output) <= 32000', name='ck_ai_step_output'))
    op.create_index('ix_ai_steps_mission_position', 'super_agent_steps', ['mission_id', 'position'])


def downgrade():
    raise RuntimeError('Downgrade would delete execution history. Restore a verified backup instead.')
