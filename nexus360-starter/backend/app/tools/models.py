from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


class ToolAction(Base):
    __tablename__ = 'tool_actions'
    __table_args__ = (
        CheckConstraint("tool_key = 'mission.report'", name='ck_tool_action_key'),
        CheckConstraint("status IN ('pending','executed','rejected')", name='ck_tool_action_status'),
        CheckConstraint('length(preview) <= 40000', name='ck_tool_action_preview'),
        Index('ix_tool_actions_owner_created', 'owner_id', 'created_at'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    mission_id: Mapped[str] = mapped_column(String(36), nullable=False)
    tool_key: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='pending')
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    preview: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(String(100), nullable=False)
    artifact_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Artifact(Base):
    __tablename__ = 'report_artifacts'
    __table_args__ = (
        CheckConstraint('byte_size BETWEEN 1 AND 160000', name='ck_report_artifact_size'),
        CheckConstraint('length(content) <= 40000', name='ck_report_artifact_content'),
        Index('ix_artifacts_owner_created', 'owner_id', 'created_at'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    action_id: Mapped[str] = mapped_column(ForeignKey('tool_actions.id', ondelete='CASCADE'), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(100), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
