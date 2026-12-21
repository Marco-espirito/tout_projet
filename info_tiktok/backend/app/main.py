import logging
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import router as auth_router
from app.api.platform import router as platform_router
from app.api.realtime import router as realtime_router
from app.api.routes import router
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import EditorialError, ProviderRateLimited, ProviderUnavailable
from app.core.logging import configure_logging
from app.core.rate_limit import rate_limit

configure_logging()
app = FastAPI(title="GeoFlash AI", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["Content-Type", "Authorization"],
)
app.include_router(router)
app.include_router(router, prefix="/api", include_in_schema=False)
app.include_router(auth_router, prefix="/api")
app.include_router(platform_router, prefix="/api")
app.include_router(realtime_router)
app.middleware("http")(rate_limit)


@app.exception_handler(ProviderUnavailable)
async def provider_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=503)


@app.exception_handler(ProviderRateLimited)
async def provider_rate_error(request, exc):
    headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
    return JSONResponse(
        {
            "detail": str(exc),
            "code": "provider_daily_quota" if exc.daily else "provider_rate_limited",
            "provider": exc.provider,
            "retry_after": exc.retry_after,
        },
        status_code=429,
        headers=headers,
    )


@app.exception_handler(RedisError)
async def redis_error(request, exc):
    logging.getLogger(__name__).error("redis_unavailable")
    return JSONResponse(
        {"detail": "Realtime and task services are temporarily unavailable"},
        status_code=503,
    )


@app.exception_handler(EditorialError)
async def editorial_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(IntegrityError)
async def conflict_error(request, exc):
    return JSONResponse({"detail": "Database constraint conflict"}, status_code=409)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/ready")
def ready(db: Annotated[Session, Depends(get_db)]):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logging.getLogger(__name__).error("database_unavailable")
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ready"}
