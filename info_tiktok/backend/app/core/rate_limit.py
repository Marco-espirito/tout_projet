import hashlib
import time
from collections import defaultdict, deque

from fastapi import Request
from redis.asyncio import Redis
from starlette.responses import JSONResponse

from app.core.config import get_settings

windows: dict[str, deque[float]] = defaultdict(deque)


async def rate_limit(request: Request, call_next):
    if request.url.path.startswith("/health"):
        return await call_next(request)
    settings = get_settings()
    identity = request.client.host if request.client else "unknown"
    # Do not trust arbitrary X-Forwarded-For headers.
    limit = (
        10
        if request.url.path.endswith("/auth/login")
        else settings.rate_limit_per_minute
    )
    key = (
        "geoflash:rate:"
        + hashlib.sha256(
            (identity + (":login" if limit == 10 else "")).encode()
        ).hexdigest()
    )
    if settings.app_env == "production":
        try:
            async with Redis.from_url(settings.redis_url) as redis:
                count = await redis.eval(
                    "local n=redis.call('INCR',KEYS[1]); "
                    "if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
                    1,
                    key,
                )
        except Exception:
            return JSONResponse({"detail": "Rate limiter unavailable"}, status_code=503)
    else:
        now = time.monotonic()
        while windows[key] and windows[key][0] < now - 60:
            windows[key].popleft()
        windows[key].append(now)
        count = len(windows[key])
    if count > limit:
        return JSONResponse(
            {"detail": "Rate limit exceeded"},
            status_code=429,
            headers={"Retry-After": "60"},
        )
    return await call_next(request)
