"""Keep archive approvals distinct from report creation."""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('archive_intents',
        sa.Column('action_id', sa.String(36), sa.ForeignKey('tool_actions.id'), primary_key=True),
        sa.Column('state', sa.String(12), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))


def downgrade():
    raise RuntimeError('Restore a verified backup to preserve archive decisions.')
