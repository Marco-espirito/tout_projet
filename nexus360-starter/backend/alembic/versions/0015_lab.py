"""Private execution receipts. No source code stored in the receipt."""
import sqlalchemy as sa
from alembic import op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('lab_runs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('state', sa.String(16), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('expires', sa.DateTime(timezone=True), nullable=False),
        sa.Column('result', sa.JSON(), nullable=True))
    op.create_index('ix_lab_runs_owner_id', 'lab_runs', ['owner_id'])


def downgrade():
    raise RuntimeError('Restore a verified backup to preserve execution receipts.')

