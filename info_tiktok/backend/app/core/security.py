from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ProviderUnavailable
from app.models import User

password_hasher = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


def token_for(user: User) -> str:
    settings = get_settings()
    if len(settings.jwt_secret) < 32:
        raise ProviderUnavailable("Configure JWT_SECRET with at least 32 characters")
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_expiry_minutes),
            "iss": "geoflash",
            "aud": "geoflash-dashboard",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise HTTPException(401, "Authentication required")
    settings = get_settings()
    if len(settings.jwt_secret) < 32:
        raise HTTPException(503, "JWT_SECRET is not configured")
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=["HS256"],
            issuer="geoflash",
            audience="geoflash-dashboard",
            options={"require": ["exp", "sub", "iat"]},
        )
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired session") from None
    if user is None or not user.active:
        raise HTTPException(401, "Invalid session")
    return user


def administrator(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    return user


def encrypt_credentials(value: str) -> str:
    if not get_settings().encryption_key:
        raise ProviderUnavailable(
            "Configure ENCRYPTION_KEY before connecting a channel"
        )
    return (
        Fernet(get_settings().encryption_key.encode()).encrypt(value.encode()).decode()
    )


def decrypt_credentials(value: str) -> str:
    return (
        Fernet(get_settings().encryption_key.encode()).decrypt(value.encode()).decode()
    )
