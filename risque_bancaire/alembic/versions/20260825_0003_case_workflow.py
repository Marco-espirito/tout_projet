"""Add operational case workflow.

Revision ID: 20260825_0003
Revises: 20260825_0002
"""
from alembic import op
import sqlalchemy as sa

revision = "20260825_0003"
down_revision = "20260825_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("case_status", sa.String(20), nullable=False, server_default="new"))
    op.add_column("transactions", sa.Column("assigned_to", sa.String(80), nullable=True))
    op.add_column("transactions", sa.Column("priority", sa.String(16), nullable=False, server_default="medium"))
    op.add_column("transactions", sa.Column("due_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("transactions", sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.add_column("transactions", sa.Column("first_assigned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("transactions", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE transactions SET priority = CASE WHEN score >= 80 THEN 'critical' WHEN score >= 60 THEN 'high' ELSE 'medium' END")
    op.execute("UPDATE transactions SET case_status = 'closed', resolved_at = reviewed_at WHERE decision <> 'review'")
    for name, columns in (("ix_transactions_case_status", ["case_status"]), ("ix_transactions_assigned_to", ["assigned_to"]), ("ix_transactions_priority", ["priority"]), ("ix_transactions_due_at", ["due_at"]), ("ix_transactions_work_queue", ["case_status", "priority", "due_at"]), ("ix_transactions_assignee_status", ["assigned_to", "case_status"])):
        op.create_index(name, "transactions", columns)
    op.create_table("case_comments", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("transaction_id", sa.String(32), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False), sa.Column("username", sa.String(80), nullable=False), sa.Column("body", sa.Text(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("case_events", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("transaction_id", sa.String(32), sa.ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False), sa.Column("username", sa.String(80), nullable=False), sa.Column("event_type", sa.String(50), nullable=False), sa.Column("details", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for table in ("case_comments", "case_events"):
        op.create_index(f"ix_{table}_transaction_id", table, ["transaction_id"])
        op.create_index(f"ix_{table}_username", table, ["username"])
        op.create_index(f"ix_{table}_created_at", table, ["created_at"])
    op.create_index("ix_case_events_event_type", "case_events", ["event_type"])


def downgrade() -> None:
    op.drop_table("case_events")
    op.drop_table("case_comments")
    for name in ("ix_transactions_assignee_status", "ix_transactions_work_queue", "ix_transactions_due_at", "ix_transactions_priority", "ix_transactions_assigned_to", "ix_transactions_case_status"):
        op.drop_index(name, table_name="transactions")
    for column in ("resolved_at", "first_assigned_at", "opened_at", "due_at", "priority", "assigned_to", "case_status"):
        op.drop_column("transactions", column)
