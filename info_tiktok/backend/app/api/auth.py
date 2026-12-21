import hashlib
import json
import secrets
import time
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from pwdlib.exceptions import UnknownHashError
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import ProviderUnavailable
from app.core.http import provider_request
from app.core.security import (
    administrator,
    current_user,
    encrypt_credentials,
    password_hasher,
    token_for,
)
from app.models import Channel, User
from app.schemas.platform import Login

router = APIRouter(prefix="/auth")
DB = Annotated[Session, Depends(get_db)]
ActiveUser = Annotated[User, Depends(current_user)]
Admin = Annotated[User, Depends(administrator)]
DUMMY_HASH = password_hasher.hash("unused-password-for-timing-only")


@router.post("/login")
def login(payload: Login, db: DB):
    user = db.scalar(select(User).where(User.email == payload.email.strip().casefold()))
    try:
        valid = password_hasher.verify(
            payload.password, user.password_hash if user else DUMMY_HASH
        )
    except UnknownHashError:
        valid = False
    if not user or not user.active or not valid:
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": token_for(user), "token_type": "bearer"}


@router.get("/me")
def me(user: ActiveUser):
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "organization_id": user.organization_id,
        "environment": get_settings().app_env,
    }


@router.post("/ws-ticket")
def ws_ticket(user: ActiveUser):
    ticket = secrets.token_urlsafe(32)
    with Redis.from_url(get_settings().redis_url) as redis:
        redis.setex(
            "geoflash:ws:" + hashlib.sha256(ticket.encode()).hexdigest(),
            30,
            str(user.id),
        )
    return {"ticket": ticket}


@router.post("/tiktok/{channel_id}/connect")
def connect_tiktok(channel_id: int, db: DB, user: Admin):
    settings = get_settings()
    channel = db.get(Channel, channel_id)
    if (
        not channel
        or channel.organization_id != user.organization_id
        or channel.platform != "tiktok"
    ):
        raise HTTPException(404, "TikTok channel not found")
    if (
        not settings.tiktok_client_id
        or not settings.tiktok_client_secret
        or not settings.encryption_key
    ):
        raise ProviderUnavailable("Configure TikTok credentials and ENCRYPTION_KEY")
    if not settings.tiktok_redirect_uri.startswith("https://"):
        raise ProviderUnavailable("TikTok requires a registered HTTPS redirect URI")
    state = secrets.token_urlsafe(32)
    with Redis.from_url(settings.redis_url) as redis:
        redis.setex(
            "geoflash:oauth:" + hashlib.sha256(state.encode()).hexdigest(),
            600,
            json.dumps({"channel_id": channel.id, "user_id": user.id}),
        )
    return {
        "url": "https://www.tiktok.com/v2/auth/authorize/?"
        + urlencode(
            {
                "client_key": settings.tiktok_client_id,
                "response_type": "code",
                "scope": "user.info.basic,video.publish,video.list",
                "redirect_uri": settings.tiktok_redirect_uri,
                "state": state,
            }
        )
    }


@router.get("/tiktok/callback")
async def tiktok_callback(
    state: str,
    request: Request,
    db: DB,
    code: str | None = None,
    error: str | None = None,
):
    settings = get_settings()
    with Redis.from_url(settings.redis_url) as redis:
        saved = redis.getdel(
            "geoflash:oauth:" + hashlib.sha256(state.encode()).hexdigest()
        )
    if not saved or error or not code:
        raise HTTPException(400, "OAuth state invalid, expired or authorization denied")
    identity = json.loads(saved)
    user = db.get(User, identity["user_id"])
    channel = db.get(Channel, identity["channel_id"])
    if (
        not user
        or not user.active
        or user.role != "admin"
        or not channel
        or channel.organization_id != user.organization_id
    ):
        raise HTTPException(403, "Account access changed")
    response = await provider_request(
        "POST",
        "https://open.tiktokapis.com/v2/oauth/token/",
        retry_safe=False,
        data={
            "client_key": settings.tiktok_client_id,
            "client_secret": settings.tiktok_client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": settings.tiktok_redirect_uri,
        },
    )
    credentials = response.json()
    if not credentials.get("access_token"):
        raise ProviderUnavailable("TikTok token exchange failed")
    credentials["expires_at"] = time.time() + credentials.get("expires_in", 0)
    channel.encrypted_credentials = encrypt_credentials(json.dumps(credentials))
    channel.account_id = credentials.get("open_id")
    db.commit()
    return {"connected": True, "channel_id": channel.id}
