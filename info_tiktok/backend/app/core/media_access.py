from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import jwt
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.errors import ProviderUnavailable
from app.models import Video


def approved_media_url(video: Video) -> str:
    config = get_settings()
    base = config.public_media_url.rstrip("/")
    if urlparse(base).scheme != "https" or len(config.jwt_secret) < 32:
        raise ProviderUnavailable(
            "Instagram requires PUBLIC_MEDIA_URL as the public HTTPS API base"
        )
    token = jwt.encode(
        {
            "sub": str(video.id),
            "digest": video.approved_digest,
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "iss": "geoflash",
            "aud": "approved-media",
        },
        config.jwt_secret,
        algorithm="HS256",
    )
    return f"{base}/videos/{video.id}/share?ticket={token}"


def validate_media_ticket(video: Video, ticket: str) -> None:
    try:
        data = jwt.decode(
            ticket,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            issuer="geoflash",
            audience="approved-media",
            options={"require": ["exp", "sub", "digest"]},
        )
        if data["sub"] != str(video.id) or data["digest"] != video.approved_digest:
            raise ValueError("Wrong approved video")
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired media ticket") from None
