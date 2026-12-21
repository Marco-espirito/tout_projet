import asyncio
import hashlib
import json
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import User

router = APIRouter()


@router.websocket("/ws/news")
async def live_news(websocket: WebSocket, ticket: str):
    settings = get_settings()
    async with Redis.from_url(settings.redis_url) as redis:
        user_id = await redis.getdel(
            "geoflash:ws:" + hashlib.sha256(ticket.encode()).hexdigest()
        )
        if not user_id:
            await websocket.close(code=4401)
            return
        with SessionLocal() as db:
            user = db.get(User, int(user_id))
            if not user or not user.active:
                await websocket.close(code=4401)
                return
            org_id = user.organization_id
        await websocket.accept()
        deadline = time.monotonic() + settings.jwt_expiry_minutes * 60
        try:
            async with redis.pubsub() as pubsub:
                await pubsub.subscribe(f"geoflash:news:{org_id}")
                while time.monotonic() < deadline:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=15
                    )
                    if message:
                        await websocket.send_json(json.loads(message["data"]))
                    else:
                        await websocket.send_json({"type": "heartbeat"})
                        await asyncio.sleep(0.1)
            await websocket.close(code=4401)
        except (WebSocketDisconnect, RuntimeError):
            pass
