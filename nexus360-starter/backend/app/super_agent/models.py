from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from ..db import Base

STATUSES = ('queued', 'running', 'cancel_requested', 'cancelled', 'succeeded', 'failed')
ERROR_CODES = ('provider_unavailable', 'model_unavailable', 'invalid_response', 'timeout',
               'response_too_large', 'interrupted', 'inference_failed', 'configuration_error',
               'invalid_plan', 'quality_rejected', 'budget_exceeded')


class Mission(Base):
    __tablename__ = 'super_agent_missions'
    __table_args__ = (
        CheckConstraint("execution_mode IN ('single','orchestrated')", name='ck_ai_mission_mode'),
        CheckConstraint('resume_depth BETWEEN 0 AND 2', name='ck_ai_mission_resume_depth'),
        CheckConstraint("status IN ('queued','running','cancel_requested','cancelled','succeeded','failed')", name='ck_ai_mission_status'),
        CheckConstraint("agent_key IN ('super_agent','developer','quality_control')", name='ck_ai_mission_agent'),
        CheckConstraint("error_code IS NULL OR error_code IN ('provider_unavailable','model_unavailable','invalid_response','timeout','response_too_large','interrupted','inference_failed','configuration_error','invalid_plan','quality_rejected','budget_exceeded')", name='ck_ai_mission_error'),
        CheckConstraint('length(prompt) BETWEEN 1 AND 6000', name='ck_ai_mission_prompt'),
        CheckConstraint('output IS NULL OR length(output) <= 32000', name='ck_ai_mission_output'),
        CheckConstraint('input_tokens IS NULL OR input_tokens >= 0', name='ck_ai_mission_input_tokens'),
        CheckConstraint('output_tokens IS NULL OR output_tokens >= 0', name='ck_ai_mission_output_tokens'),
        Index('ix_ai_missions_owner_created_id', 'owner_id', 'created_at', 'id'),
        Index('ix_ai_missions_status_created_id', 'status', 'created_at', 'id'),
        Index('uq_ai_mission_resume_source', 'resume_of_id', unique=True),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    agent_key: Mapped[str] = mapped_column(String(32), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, server_default='single')
    # Keep historical provenance even if a source mission is later removed.
    resume_of_id: Mapped[str | None] = mapped_column(String(36))
    resume_depth: Mapped[int] = mapped_column(Integer, nullable=False, server_default='0')
    workflow_signature: Mapped[str | None] = mapped_column(String(64))
    context_sources: Mapped[list] = mapped_column(JSON, nullable=False, server_default='[]')
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='queued')
    output: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(32))
    correlation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)


class MissionStep(Base):
    __tablename__ = 'super_agent_steps'
    __table_args__ = (
        UniqueConstraint('mission_id', 'position', name='uq_ai_step_position'),
        CheckConstraint('position BETWEEN 1 AND 7', name='ck_ai_step_position'),
        CheckConstraint("phase IN ('plan','execute','review','correct','synthesize')", name='ck_ai_step_phase'),
        CheckConstraint("agent_key IN ('super_agent','developer','quality_control')", name='ck_ai_step_agent'),
        CheckConstraint("status IN ('running','succeeded','failed','cancelled')", name='ck_ai_step_status'),
        CheckConstraint('length(instruction) <= 6000', name='ck_ai_step_instruction'),
        CheckConstraint('output IS NULL OR length(output) <= 32000', name='ck_ai_step_output'),
        Index('ix_ai_steps_mission_position', 'mission_id', 'position'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    mission_id: Mapped[str] = mapped_column(ForeignKey('super_agent_missions.id', ondelete='CASCADE'), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    agent_key: Mapped[str] = mapped_column(String(32), nullable=False)
    task_key: Mapped[str | None] = mapped_column(String(16))
    reused_from_step_id: Mapped[str | None] = mapped_column(String(36))
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    output: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
