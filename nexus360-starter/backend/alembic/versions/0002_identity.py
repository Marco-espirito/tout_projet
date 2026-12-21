"""Add accounts and sessions; quarantine legacy workspaces without owners."""
from alembic import op
import sqlalchemy as sa
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('users', sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('email', sa.String(254), nullable=False, unique=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table('login_sessions', sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('refresh_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True)))
    op.create_index('ix_login_sessions_user_id', 'login_sessions', ['user_id'])
    with op.batch_alter_table('workspaces') as batch:
        batch.add_column(sa.Column('owner_id', sa.String(36), nullable=True))
        batch.create_foreign_key('fk_workspace_owner', 'users', ['owner_id'], ['id'], ondelete='CASCADE')
        batch.create_index('ix_workspaces_owner_id', ['owner_id'])

def downgrade():
    raise RuntimeError('Downgrade would remove account isolation. Restore a backup instead.')
