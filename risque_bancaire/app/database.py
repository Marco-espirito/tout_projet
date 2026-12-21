import os
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, URL, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import NullPool

def database_url() -> str | URL:
    if configured_url := os.getenv("DATABASE_URL"):
        if os.getenv("VERCEL") and not configured_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
            raise RuntimeError("Vercel requires a persistent PostgreSQL DATABASE_URL.")
        if configured_url.startswith(("postgres://", "postgresql://")):
            configured_url = "postgresql+psycopg://" + configured_url.split("://", 1)[1]
        return configured_url
    if os.getenv("VERCEL"):
        raise RuntimeError("DATABASE_URL is required on Vercel (PostgreSQL).")
    if os.getenv("POSTGRES_HOST"):
        return URL.create(
            "postgresql+psycopg",
            username=os.getenv("POSTGRES_USER", "sentinel"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST", "db"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.getenv("POSTGRES_DB", "sentinel"),
        )
    return f"sqlite:///{(Path(__file__).resolve().parent / 'sentinel.db').as_posix()}"


DATABASE_URL = database_url()
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if str(DATABASE_URL).startswith("sqlite") else {},
    pool_pre_ping=True,
    **({"poolclass": NullPool} if os.getenv("VERCEL") else {
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "1800")),
    }),
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_alert_queue", "decision", "score", "occurred_at"),
        Index("ix_transactions_customer_history", "customer", "occurred_at"),
        Index("ix_transactions_work_queue", "case_status", "priority", "due_at"),
        Index("ix_transactions_assignee_status", "assigned_to", "case_status"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer: Mapped[str] = mapped_column(String(120), index=True)
    masked_card: Mapped[str] = mapped_column(String(24))
    merchant: Mapped[str] = mapped_column(String(120), index=True)
    city: Mapped[str] = mapped_column(String(80))
    country: Mapped[str] = mapped_column(String(2), index=True)
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    customer_average: Mapped[float] = mapped_column(Float)
    transactions_10m: Mapped[int] = mapped_column(Integer)
    new_device: Mapped[bool] = mapped_column(Boolean)
    foreign_country: Mapped[bool] = mapped_column(Boolean)
    distance_from_home_km: Mapped[float] = mapped_column(Float)
    merchant_risk: Mapped[float] = mapped_column(Float)
    hour: Mapped[int] = mapped_column(Integer)
    card_present: Mapped[bool] = mapped_column(Boolean)
    score: Mapped[int] = mapped_column(Integer, index=True)
    level: Mapped[str] = mapped_column(String(16), index=True)
    signals: Mapped[list] = mapped_column(JSON, default=list)
    model_explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    decision: Mapped[str] = mapped_column(String(16), default="review", index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    case_status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium", index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    first_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(20), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_actor_time", "username", "occurred_at"),
        Index("ix_audit_events_resource", "resource_type", "resource_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    username: Mapped[str] = mapped_column(String(80), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(120))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"

    jti_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaseComment(Base):
    __tablename__ = "case_comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), index=True)
    username: Mapped[str] = mapped_column(String(80), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class CaseEvent(Base):
    __tablename__ = "case_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), index=True)
    username: Mapped[str] = mapped_column(String(80), index=True)
    event_type: Mapped[str] = mapped_column(String(50), index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ModelMonitoringSnapshot(Base):
    __tablename__ = "model_monitoring_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_date: Mapped[date] = mapped_column(Date, unique=True, index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    model_version: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    sample_size: Mapped[int] = mapped_column(Integer)
    score_psi: Mapped[float | None] = mapped_column(Float, nullable=True)
    alert_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    alerts: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict] = mapped_column(JSON, default=dict)


def init_database() -> None:
    # PostgreSQL schemas are managed exclusively by Alembic. SQLite remains a
    # convenient, zero-configuration backend for tests and local demos.
    if engine.dialect.name == "sqlite" or os.getenv("AUTO_CREATE_SCHEMA") == "1":
        Base.metadata.create_all(engine)


def transaction_to_dict(transaction: Transaction) -> dict:
    return {
        column.name: getattr(transaction, column.name)
        for column in Transaction.__table__.columns
    }


def replace_demo_transactions(rows: list[dict]) -> None:
    with SessionLocal.begin() as session:
        session.query(CaseComment).delete()
        session.query(CaseEvent).delete()
        session.query(Transaction).delete()
        session.add_all(Transaction(**row) for row in rows)


def seed_if_empty(rows: list[dict]) -> None:
    with SessionLocal.begin() as session:
        exists = session.scalar(select(Transaction.id).limit(1))
        if not exists:
            session.add_all(Transaction(**row) for row in rows)
