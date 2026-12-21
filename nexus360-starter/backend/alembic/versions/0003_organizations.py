"""Add tenant tables without changing personal workspaces."""
from alembic import op
import sqlalchemy as sa
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('organizations', sa.Column('id', sa.String(36), primary_key=True), sa.Column('name', sa.String(100), nullable=False))
    op.create_table('memberships', sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), primary_key=True), sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True), sa.Column('role', sa.String(10), nullable=False), sa.CheckConstraint("role IN ('owner','admin','member','viewer')", name='ck_membership_role'))
    op.create_index('ix_memberships_user_id', 'memberships', ['user_id'])
    op.create_table('organization_workspaces', sa.Column('id', sa.String(36), primary_key=True), sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False), sa.Column('name', sa.String(100), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_organization_workspaces_organization_id','organization_workspaces',['organization_id'])
    op.create_table('organization_invitations', sa.Column('id', sa.String(36), primary_key=True), sa.Column('organization_id', sa.String(36), sa.ForeignKey('organizations.id', ondelete='CASCADE'), nullable=False), sa.Column('invited_by',sa.String(36),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('email',sa.String(254),nullable=False),sa.Column('role',sa.String(10),nullable=False),sa.Column('token_hash',sa.String(64),unique=True,nullable=False),sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),sa.Column('used_at',sa.DateTime(timezone=True)),sa.CheckConstraint("role IN ('admin','member','viewer')",name='ck_invitation_role'))
    op.create_index('ix_organization_invitations_organization_id','organization_invitations',['organization_id'])

def downgrade():
    raise RuntimeError('Downgrade would delete organization data. Restore a backup instead.')
