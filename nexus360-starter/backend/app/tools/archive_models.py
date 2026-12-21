"""Independent archive intents; historical report actions keep their original contract."""
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base


class ArchiveIntent(Base):
    __tablename__ = 'archive_intents'
    action_id: Mapped[str] = mapped_column(ForeignKey('tool_actions.id'), primary_key=True)
    state: Mapped[str] = mapped_column(String(12), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
