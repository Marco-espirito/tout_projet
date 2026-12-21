"""Persist daily model monitoring snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "20260825_0005"
down_revision = "20260825_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_monitoring_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_version", sa.String(80), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("score_psi", sa.Float(), nullable=True),
        sa.Column("alert_rate", sa.Float(), nullable=True),
        sa.Column("observed_precision", sa.Float(), nullable=True),
        sa.Column("observed_recall", sa.Float(), nullable=True),
        sa.Column("alerts", sa.JSON(), nullable=False),
        sa.Column("report", sa.JSON(), nullable=False),
        sa.UniqueConstraint("snapshot_date", name="uq_monitoring_snapshot_date"),
    )
    for name, columns in (("ix_model_monitoring_snapshots_snapshot_date", ["snapshot_date"]), ("ix_model_monitoring_snapshots_captured_at", ["captured_at"]), ("ix_model_monitoring_snapshots_model_version", ["model_version"]), ("ix_model_monitoring_snapshots_status", ["status"])):
        op.create_index(name, "model_monitoring_snapshots", columns)


def downgrade() -> None:
    op.drop_table("model_monitoring_snapshots")
