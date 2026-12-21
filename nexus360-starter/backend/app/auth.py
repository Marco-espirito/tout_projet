import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
import jwt
from .db import get_db
from .models import ConsumedRefreshToken, User, LoginSession
from .rate_limit import enforce_auth_rate_limit
from .audit import record_event, record_failure

SECRET = os.environ.get('NEXUS_JWT_SECRET', '')
if len(SECRET) < 32:
    raise RuntimeError('NEXUS_JWT_SECRET must contain at least 32 characters')
SECURE = os.getenv('NEXUS_COOKIE_SECURE', 'false').lower() == 'true'
ACCESS_SECONDS = 900
SESSION_SECONDS = 7 * 86400
REFRESH_RACE_SECONDS = 10
ISSUER = 'nexus-identity'
AUDIENCE = 'nexus-core'
ph = PasswordHasher()
DUMMY_HASH = ph.hash(secrets.token_urlsafe(32))
router = APIRouter(prefix='/api/v1/auth', tags=['Identity'])
security_logger = logging.getLogger('nexus.security')

def now():
    return datetime.now(timezone.utc)

def csrf_guard(x_nexus_request: Annotated[str | None, Header()] = None):
    # A cross-origin browser request cannot set this header without CORS preflight.
    # No cross-origin access is enabled on the API.
    if x_nexus_request != '1':
        raise HTTPException(403, 'Missing request protection header')

def unauthorized():
    return HTTPException(401, 'Authentication required or expired')

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

class Credentials(BaseModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    password: Annotated[str, Field(min_length=12, max_length=128)]

class UserRead(BaseModel):
    id: str
    email: EmailStr

def token_for(user_id, session_id):
    t = now()
    return jwt.encode({'sub': user_id, 'sid': session_id, 'iat': t,
        'exp': t + timedelta(seconds=ACCESS_SECONDS), 'iss': ISSUER, 'aud': AUDIENCE}, SECRET, algorithm='HS256')

def set_cookies(response, user_id, session_id, refresh, remaining):
    options = dict(httponly=True, secure=SECURE, samesite='strict')
    response.set_cookie('nexus_access', token_for(user_id, session_id), max_age=min(ACCESS_SECONDS, remaining), path='/api/v1', **options)
    response.set_cookie('nexus_refresh', refresh, max_age=remaining, path='/api/v1/auth', **options)
    response.headers['Cache-Control'] = 'no-store'

def clear_cookies(response):
    response.delete_cookie('nexus_access', path='/api/v1', httponly=True, secure=SECURE, samesite='strict')
    response.delete_cookie('nexus_refresh', path='/api/v1/auth', httponly=True, secure=SECURE, samesite='strict')
    response.headers['Cache-Control'] = 'no-store'

def current_user(nexus_access: Annotated[str | None, Cookie()] = None, db: Session = Depends(get_db)) -> User:
    if not nexus_access:
        raise unauthorized()
    try:
        claims = jwt.decode(nexus_access, SECRET, algorithms=['HS256'], issuer=ISSUER, audience=AUDIENCE,
            options={'require': ['exp','iat','sub','sid','iss','aud']})
    except jwt.InvalidTokenError:
        raise unauthorized()
    user = db.scalar(select(User).join(LoginSession, LoginSession.user_id == User.id).where(
        User.id == claims['sub'], LoginSession.id == claims['sid'], LoginSession.revoked_at.is_(None), LoginSession.expires_at > now()))
    if not user:
        raise unauthorized()
    return user

@router.post('/register', response_model=UserRead, status_code=201, dependencies=[Depends(csrf_guard)])
def register(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, db, 'register', body.email)
    user = User(email=body.email.lower(), password_hash=ph.hash(body.password))
    db.add(user)
    try:
        db.flush()
        record_event(db, request, 'auth.register', actor_id=user.id, target_id=user.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        record_failure(db, request, 'auth.register', outcome='failure')
        raise HTTPException(409, 'Unable to create account')
    db.refresh(user)
    response.headers['Cache-Control'] = 'no-store'
    return user

@router.post('/login', response_model=UserRead, dependencies=[Depends(csrf_guard)])
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, db, 'login', body.email)
    # Serialize credential verification/session creation with local recovery.
    user = db.scalar(select(User).where(User.email == body.email.lower()).with_for_update())
    try:
        valid = ph.verify(user.password_hash if user else DUMMY_HASH, body.password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        valid = False
    if not user or not valid:
        record_failure(db, request, 'auth.login', outcome='failure')
        raise HTTPException(401, 'Invalid credentials')
    # History is needed only for the family's absolute lifetime.
    db.execute(delete(ConsumedRefreshToken).where(ConsumedRefreshToken.session_id.in_(
        select(LoginSession.id).where(LoginSession.expires_at <= now()))))
    refresh = secrets.token_urlsafe(48)
    session = LoginSession(user_id=user.id, refresh_hash=digest(refresh), expires_at=now()+timedelta(seconds=SESSION_SECONDS))
    if ph.check_needs_rehash(user.password_hash):
        user.password_hash = ph.hash(body.password)
    db.add(session)
    record_event(db, request, 'auth.login', actor_id=user.id, target_id=user.id)
    db.commit()
    set_cookies(response, user.id, session.id, refresh, SESSION_SECONDS)
    return user

def locked_refresh_family(db: Session, token_hash: str) -> LoginSession | None:
    session_id = db.scalar(select(LoginSession.id).where(LoginSession.refresh_hash == token_hash))
    if session_id is None:
        session_id = db.scalar(select(ConsumedRefreshToken.session_id).where(
            ConsumedRefreshToken.token_hash == token_hash))
    if session_id is None:
        return None
    # Resolve the id before waiting. Re-read by id after a concurrent rotation.
    return db.scalar(select(LoginSession).where(LoginSession.id == session_id)
        .with_for_update().execution_options(populate_existing=True))


def utc_timestamp(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def revoke_family(db: Session, request: Request, family: LoginSession, action: str,
                  outcome: str = 'success') -> None:
    session_id, user_id = family.id, family.user_id
    family.revoked_at = now()
    try:
        record_event(db, request, action, outcome=outcome, actor_id=user_id, target_id=user_id)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        # Audit unavailability must not restore access to a compromised session.
        try:
            db.execute(update(LoginSession).where(LoginSession.id == session_id)
                .values(revoked_at=now()).execution_options(synchronize_session=False))
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        security_logger.error('Security event storage unavailable during session revocation')
        raise HTTPException(503, 'Security event storage unavailable') from None


@router.post('/refresh', dependencies=[Depends(csrf_guard)])
def refresh_session(request: Request, response: Response, nexus_refresh: Annotated[str | None, Cookie()] = None, db: Session = Depends(get_db)):
    enforce_auth_rate_limit(request, db, 'refresh')
    if not nexus_refresh:
        raise unauthorized()
    old_hash = digest(nexus_refresh)
    family = locked_refresh_family(db, old_hash)
    timestamp = now()  # After the lock, not before a potentially long wait.
    if not family or family.revoked_at is not None or utc_timestamp(family.expires_at) <= timestamp:
        raise unauthorized()
    if family.refresh_hash != old_hash:
        consumed = db.get(ConsumedRefreshToken, old_hash)
        if consumed and 0 <= (timestamp - utc_timestamp(consumed.consumed_at)).total_seconds() <= REFRESH_RACE_SECONDS:
            # No cookie changes: another tab may have just installed fresh cookies.
            raise HTTPException(409, 'Refresh already completed; retry the original request', headers={'Retry-After': '1'})
        revoke_family(db, request, family, 'auth.refresh_replay', outcome='denied')
        raise unauthorized()
    new_token = secrets.token_urlsafe(48)
    result = db.execute(update(LoginSession).where(LoginSession.id == family.id, LoginSession.refresh_hash == old_hash,
        LoginSession.revoked_at.is_(None), LoginSession.expires_at > timestamp).values(refresh_hash=digest(new_token))
        .returning(LoginSession.id, LoginSession.user_id, LoginSession.expires_at)
        .execution_options(synchronize_session=False)).one_or_none()
    if not result:
        db.rollback()
        raise unauthorized()
    db.add(ConsumedRefreshToken(token_hash=old_hash, session_id=result.id, consumed_at=timestamp))
    record_event(db, request, 'auth.refresh', actor_id=result.user_id, target_id=result.user_id)
    remaining = max(1, int((utc_timestamp(result.expires_at) - timestamp).total_seconds()))
    db.commit()
    set_cookies(response, result.user_id, result.id, new_token, remaining)
    return {'status': 'refreshed'}

@router.post('/logout', dependencies=[Depends(csrf_guard)])
def logout(request: Request, response: Response, nexus_refresh: Annotated[str | None, Cookie()] = None, db: Session = Depends(get_db)):
    if nexus_refresh:
        family = locked_refresh_family(db, digest(nexus_refresh))
        if family and family.revoked_at is None:
            revoke_family(db, request, family, 'auth.logout')
    clear_cookies(response)
    return {'status': 'logged_out'}

@router.get('/me', response_model=UserRead)
def me(response: Response, user: User = Depends(current_user)):
    response.headers['Cache-Control'] = 'no-store'
    return user
