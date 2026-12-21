"""Keep consumed refresh fingerprints for family replay detection."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'consumed_refresh_tokens',
        sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('session_id', sa.String(36), sa.ForeignKey('login_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_consumed_refresh_tokens_session_id', 'consumed_refresh_tokens', ['session_id'])
    op.create_index('ix_login_sessions_expires_at', 'login_sessions', ['expires_at'])


def downgrade():
    raise RuntimeError('Downgrade would remove replay protection. Restore a verified backup instead.')
