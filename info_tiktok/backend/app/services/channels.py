import json
import time

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ProviderUnavailable
from app.core.http import provider_request
from app.core.security import decrypt_credentials, encrypt_credentials
from app.models import Channel


async def access_credentials(db: Session, channel: Channel) -> dict:
    if not channel.encrypted_credentials:
        raise ProviderUnavailable("Connect the social channel first")
    credentials = json.loads(decrypt_credentials(channel.encrypted_credentials))
    if credentials.get("expires_at", float("inf")) > time.time() + 120:
        return credentials
    if channel.platform != "tiktok" or not credentials.get("refresh_token"):
        raise ProviderUnavailable("Account token expired; reconnect the channel")
    settings = get_settings()
    response = await provider_request(
        "POST",
        "https://open.tiktokapis.com/v2/oauth/token/",
        retry_safe=False,
        data={
            "client_key": settings.tiktok_client_id,
            "client_secret": settings.tiktok_client_secret,
            "grant_type": "refresh_token",
            "refresh_token": credentials["refresh_token"],
        },
    )
    refreshed = response.json()
    if not refreshed.get("access_token"):
        raise ProviderUnavailable("TikTok token refresh failed")
    credentials.update(refreshed)
    credentials["expires_at"] = time.time() + refreshed.get("expires_in", 0)
    channel.encrypted_credentials = encrypt_credentials(json.dumps(credentials))
    db.commit()
    return credentials
