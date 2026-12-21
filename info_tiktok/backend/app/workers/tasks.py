import asyncio

from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockNotOwnedError

from app.ai.provider import ai_configured
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.collection import collect_news
from app.workers.celery_app import celery_app


@celery_app.task(
    name="collect_news",
    autoretry_for=(RedisConnectionError,),
    retry_backoff=True,
    max_retries=3,
    soft_time_limit=240,
    time_limit=270,
)
def collect_news_task(organization_id: int | None = None):
    settings = get_settings()
    # Lock out overlapping Beat/manual runs. TTL exceeds the hard task time limit.
    with Redis.from_url(settings.redis_url) as redis:
        lock = redis.lock("geoflash:collect_news", timeout=300, blocking_timeout=0)
        if not lock.acquire(blocking=False):
            return {"skipped": "collection_already_running"}
        try:
            with SessionLocal() as session:
                from sqlalchemy import select

                from app.models import NewsEvent
                from app.workers.pipeline import analyze_task, notify

                result = asyncio.run(collect_news(session, settings, organization_id))
                query = select(NewsEvent).where(NewsEvent.status == "detected")
                if organization_id is not None:
                    query = query.where(NewsEvent.organization_id == organization_id)
                for event in session.scalars(
                    query.order_by(NewsEvent.id.desc()).limit(50)
                ):
                    notify(
                        event.organization_id,
                        {"type": "news_collected", "event_id": event.id},
                    )
                    if settings.auto_analyze and ai_configured():
                        analyze_task.delay(event.id)
                return result
        finally:
            try:
                lock.release()
            except LockNotOwnedError:
                pass
