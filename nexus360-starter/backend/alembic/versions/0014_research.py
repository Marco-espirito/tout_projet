"""Preserve original sources and retrieval dates for new imports."""
import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('knowledge_notes', sa.Column('provenance', sa.JSON(), nullable=True))


def downgrade():
    raise RuntimeError('Restore a verified backup to preserve provenance.')
