"""Add shared admission counters without storing raw account identifiers."""

from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'auth_rate_limits',
        sa.Column('bucket_key', sa.String(64), primary_key=True),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('attempts >= 1', name='ck_auth_rate_limit_attempts'),
    )
    op.create_index('ix_auth_rate_limits_expires_at', 'auth_rate_limits', ['expires_at'])


def downgrade():
    raise RuntimeError('Downgrade would remove authentication rate limits. Restore a backup instead.')
