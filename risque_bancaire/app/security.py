from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select

from .config import settings
from .database import RefreshSession, SessionLocal, User

JWT_ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)


def validate_password(password: str) -> None:
    rules = ((len(password) >= 12, "12 caractères"), (bool(re.search(r"[a-z]", password)), "une minuscule"), (bool(re.search(r"[A-Z]", password)), "une majuscule"), (bool(re.search(r"\d", password)), "un chiffre"), (bool(re.search(r"[^A-Za-z0-9]", password)), "un caractère spécial"))
    missing = [label for valid, label in rules if not valid]
    if missing:
        raise ValueError("Le mot de passe doit contenir " + ", ".join(missing) + ".")


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, expected = encoded.split("$", 1)
        computed = hash_password(password, salt_hex).split("$", 1)[1]
        return hmac.compare_digest(computed, expected)
    except (ValueError, TypeError):
        return False


def _encode(user: User, token_type: str, lifetime: timedelta, jti: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user.username, "role": user.role, "type": token_type, "iat": now, "exp": now + lifetime}
    if jti:
        payload["jti"] = jti
    return jwt.encode(payload, settings.secret_key, algorithm=JWT_ALGORITHM)


def create_token_pair(user: User, session) -> dict[str, str | int]:
    jti = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    refresh_lifetime = timedelta(days=settings.refresh_token_expire_days)
    session.add(RefreshSession(jti_hash=hashlib.sha256(jti.encode()).hexdigest(), username=user.username, created_at=now, expires_at=now + refresh_lifetime))
    return {"access_token": _encode(user, "access", timedelta(minutes=settings.access_token_expire_minutes)), "refresh_token": _encode(user, "refresh", refresh_lifetime, jti), "token_type": "bearer", "expires_in": settings.access_token_expire_minutes * 60}


def rotate_refresh_token(token: str, session) -> tuple[User, dict[str, str | int]]:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "refresh":
            raise jwt.InvalidTokenError
        username, jti = payload["sub"], payload["jti"]
    except (jwt.InvalidTokenError, KeyError) as exc:
        raise HTTPException(status_code=401, detail="Jeton de renouvellement invalide") from exc
    record = session.get(RefreshSession, hashlib.sha256(jti.encode()).hexdigest())
    now = datetime.now(timezone.utc)
    if not record or record.revoked_at is not None or record.expires_at.replace(tzinfo=record.expires_at.tzinfo or timezone.utc) <= now:
        raise HTTPException(status_code=401, detail="Jeton de renouvellement expiré ou révoqué")
    user = session.scalar(select(User).where(User.username == username, User.active.is_(True)))
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur inactif")
    record.revoked_at = now
    return user, create_token_pair(user, session)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise")
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise jwt.InvalidTokenError
        username = payload["sub"]
    except (jwt.InvalidTokenError, KeyError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalide")
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.username == username, User.active.is_(True)))
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Utilisateur inactif")
        session.expunge(user)
        return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Rôle administrateur requis")
    return user
