from datetime import datetime
from uuid import uuid4
from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, func, false
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


class KnowledgeNote(Base):
    __tablename__ = 'knowledge_notes'
    __table_args__ = (
        CheckConstraint('length(title) BETWEEN 1 AND 120', name='ck_note_title'),
        CheckConstraint('length(content) BETWEEN 1 AND 12000', name='ck_note_content'),
        CheckConstraint("origin IN ('user','mission','document')", name='ck_note_origin'),
        CheckConstraint("(origin = 'document' AND source_filename IS NOT NULL AND length(source_filename) BETWEEN 1 AND 120 AND source_text_hash IS NOT NULL AND length(source_text_hash) = 64) OR (origin <> 'document' AND source_filename IS NULL AND source_text_hash IS NULL)", name='ck_note_document_source'),
        Index('ix_notes_owner_updated', 'owner_id', 'updated_at', 'id'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(String(16), nullable=False, default='user')
    source_mission_id: Mapped[str | None] = mapped_column(String(36))
    provenance: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_filename: Mapped[str | None] = mapped_column(String(120))
    source_text_hash: Mapped[str | None] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    confirmed_hash: Mapped[str | None] = mapped_column(String(64))
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
