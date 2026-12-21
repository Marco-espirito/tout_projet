"""Store local model explanations with transactions."""
from alembic import op
import sqlalchemy as sa

revision = "20260825_0004"
down_revision = "20260825_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("model_explanation", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))


def downgrade() -> None:
    op.drop_column("transactions", "model_explanation")
