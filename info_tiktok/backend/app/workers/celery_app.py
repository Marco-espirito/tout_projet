from celery import Celery, signals

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
celery_app = Celery(
    "geoflash",
    broker=settings.redis_url,
    include=["app.workers.tasks", "app.workers.pipeline"],
)
celery_app.conf.update(
    timezone="UTC",
    task_serializer="json",
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "collect-news": {
            "task": "collect_news",
            "schedule": settings.collection_interval_seconds,
            "options": {"expires": settings.collection_interval_seconds},
        },
        "sync-publications": {
            "task": "sync_publications",
            "schedule": 60,
            "options": {"expires": 60},
        },
        "sync-analytics": {
            "task": "sync_analytics",
            "schedule": 900,
            "options": {"expires": 900},
        },
    },
)


@signals.setup_logging.connect
def setup_logging(**kwargs):
    configure_logging()
