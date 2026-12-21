"""Database-backed admission limits for expensive authentication operations.

Call before reading or changing account/session state: admission counters commit
independently of the later authentication transaction, including failed logins.
Only keyed digests are stored; forwarded headers are intentionally ignored.
"""

import hashlib
import hmac
import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import HTTPException, Request
from sqlalchemy import CheckConstraint, DateTime, Integer, String, case, delete, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

AuthScope = Literal['login', 'register', 'refresh']
SubjectKind = Literal['ip', 'account']


class AuthRateLimit(Base):
    __tablename__ = 'auth_rate_limits'
    __table_args__ = (
        CheckConstraint('attempts >= 1', name='ck_auth_rate_limit_attempts'),
    )

    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


@dataclass(frozen=True)
class AdmissionLimit:
    subject: SubjectKind
    requests: int
    seconds: int


POLICIES: dict[AuthScope, tuple[AdmissionLimit, ...]] = {
    'login': (AdmissionLimit('ip', 30, 300), AdmissionLimit('account', 10, 300)),
    'register': (AdmissionLimit('ip', 10, 3600), AdmissionLimit('account', 5, 3600)),
    'refresh': (AdmissionLimit('ip', 120, 60),),
}
CLEANUP_BATCH_SIZE = 256


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _bucket_key(scope: AuthScope, subject: SubjectKind, value: str) -> str:
    secret = os.environ.get('NEXUS_JWT_SECRET', '')
    if len(secret) < 32:
        raise RuntimeError('NEXUS_JWT_SECRET must contain at least 32 characters')
    message = '\0'.join(('nexus-auth-rate-limit-v1', scope, subject, value)).encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def _cleanup_expired(db: Session, timestamp: datetime) -> None:
    expired_keys = (
        select(AuthRateLimit.bucket_key)
        .where(AuthRateLimit.expires_at <= timestamp)
        .order_by(AuthRateLimit.expires_at, AuthRateLimit.bucket_key)
        .limit(CLEANUP_BATCH_SIZE)
    )
    if db.get_bind().dialect.name == 'postgresql':
        # Avoid waiting on another worker's in-flight admissions or cleanup.
        expired_keys = expired_keys.with_for_update(skip_locked=True)
    db.execute(
        delete(AuthRateLimit)
        .where(AuthRateLimit.bucket_key.in_(expired_keys))
        .execution_options(synchronize_session=False)
    )


def _admit(db: Session, key: str, limit: AdmissionLimit, timestamp: datetime) -> int | None:
    dialect = db.get_bind().dialect.name
    if dialect == 'postgresql':
        insert = postgresql_insert
    elif dialect == 'sqlite':
        insert = sqlite_insert
    else:
        raise RuntimeError('Authentication rate limits require PostgreSQL or SQLite')

    expires_at = timestamp + timedelta(seconds=limit.seconds)
    expired = AuthRateLimit.expires_at <= timestamp
    statement = (
        insert(AuthRateLimit)
        .values(bucket_key=key, attempts=1, expires_at=expires_at)
        .on_conflict_do_update(
            index_elements=[AuthRateLimit.bucket_key],
            set_={
                'attempts': case((expired, 1), else_=AuthRateLimit.attempts + 1),
                'expires_at': case((expired, expires_at), else_=AuthRateLimit.expires_at),
            },
            where=expired | (AuthRateLimit.attempts < limit.requests),
        )
        .returning(AuthRateLimit.expires_at)
    )
    if db.execute(statement).scalar_one_or_none() is not None:
        return None

    deadline = db.scalar(select(AuthRateLimit.expires_at).where(AuthRateLimit.bucket_key == key))
    if deadline is None:
        return 1
    if deadline.tzinfo is None:  # SQLite does not preserve timezone information.
        deadline = deadline.replace(tzinfo=timezone.utc)
    return max(1, math.ceil((deadline - timestamp).total_seconds()))


def enforce_auth_rate_limit(
    request: Request,
    db: Session,
    scope: AuthScope,
    email: str | None = None,
) -> None:
    """Charge an attempted request, or reject it without doing password work.

    One database row serializes all workers for a subject/window. A caller must
    invoke this before any account/session query or mutation on ``db``. Expired
    rows are removed in bounded batches; successful admissions start no session.
    """
    if scope not in POLICIES:
        raise ValueError('Unknown authentication rate-limit scope')
    if scope in ('login', 'register') and email is None:
        raise ValueError('An account identifier is required for this scope')

    timestamp = utc_now()
    peer = request.client.host if request.client else '<unknown>'
    account = email.strip().lower() if email is not None else ''
    retry_after: int | None = None
    try:
        _cleanup_expired(db, timestamp)
        # Release cleanup's row locks before acquiring IP/account bucket locks.
        # Otherwise workers cleaning disjoint expired batches can each wait on
        # an admission target deleted by the other worker's open transaction.
        db.commit()
        for limit in POLICIES[scope]:
            value = peer if limit.subject == 'ip' else account
            retry_after = _admit(db, _bucket_key(scope, limit.subject, value), limit, timestamp)
            if retry_after is not None:
                break
        # A failed password check or later HTTP error must not refund admission.
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, 'Authentication temporarily unavailable') from None

    if retry_after is not None:
        raise HTTPException(
            429,
            'Too many authentication requests. Try again later.',
            headers={'Retry-After': str(retry_after)},
        )
