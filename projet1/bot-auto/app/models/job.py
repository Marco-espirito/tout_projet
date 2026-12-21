from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from app.database import Base


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False)
    location = Column(String(255), nullable=True)
    contract_type = Column(String(100), nullable=True)
    source = Column(String(100), nullable=False)
    url = Column(String(500), unique=True, nullable=False)
    description = Column(Text, nullable=False)
    score = Column(Integer, default=0)
    status = Column(String(50), default="new")
    created_at = Column(DateTime(timezone=True), server_default=func.now())