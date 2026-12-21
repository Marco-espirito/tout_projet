import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta

from redis import Redis
from sqlalchemy import or_, select

from app.ai.provider import ai_provider
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import ProviderRateLimited
from app.models import Analytics, NewsEvent, Notification, Publication, Video
from app.repositories.required import required
from app.services.jobs import (
    editorial_settings,
    run_analysis,
    run_publish,
    run_render,
    sync_publication,
)
from app.services.metrics import refresh_publication_metrics
from app.services.quotas import check_video_quota
from app.services.scripts import generate_script
from app.workers.celery_app import celery_app


def notify(org_id: int | None, payload: dict) -> None:
    if org_id:
        try:
            with Redis.from_url(get_settings().redis_url) as redis:
                redis.publish(f"geoflash:news:{org_id}", json.dumps(payload))
        except Exception:
            logging.getLogger(__name__).warning("realtime_notification_failed")


@celery_app.task(name="analyze_event", soft_time_limit=240, time_limit=270)
def analyze_task(event_id: int):
    with SessionLocal() as db:
        event = required(db, NewsEvent, event_id)
        if not event:
            return
        org_id = event.organization_id
        with Redis.from_url(get_settings().redis_url) as redis:
            with redis.lock(
                f"geoflash:analysis:{org_id}", timeout=300, blocking_timeout=30
            ):
                try:
                    result = asyncio.run(run_analysis(db, event_id))
                    notify(org_id, {"type": "event_analyzed", "event_id": result.id})
                    config = get_settings()
                    tracked = editorial_settings(db, org_id)
                    eligible = (
                        not tracked.get("categories")
                        or result.category in tracked["categories"]
                    ) and (
                        not tracked.get("countries")
                        or result.country in tracked["countries"]
                    )
                    if (
                        config.auto_generate_video
                        and result.status == "verified"
                        and eligible
                        and (result.importance_score or 0)
                        >= config.auto_video_min_importance
                        and org_id
                        and not db.scalar(
                            select(Video.id).where(Video.event_id == result.id)
                        )
                    ):
                        check_video_quota(db, org_id)
                        script = asyncio.run(
                            generate_script(
                                db,
                                result,
                                60,
                                "fr",
                                ai_provider(),
                                tracked.get("prompts"),
                            )
                        )
                        video = Video(event_id=result.id, script_id=script.id)
                        db.add(video)
                        db.commit()
                        try:
                            render_task.delay(video.id)
                        except Exception:
                            video.status = "failed"
                            video.error_code = "BrokerUnavailable"
                            db.commit()
                            raise
                except Exception as exc:
                    db.rollback()
                    if org_id:
                        db.add(
                            Notification(
                                organization_id=org_id,
                                event_id=event_id,
                                message=(
                                    str(exc)
                                    if isinstance(exc, ProviderRateLimited)
                                    else f"Analyse échouée : {type(exc).__name__}"
                                ),
                            )
                        )
                        db.commit()
                    raise


@celery_app.task(name="render_video", soft_time_limit=1500, time_limit=1800)
def render_task(video_id: int):
    with SessionLocal() as db:
        result = asyncio.run(run_render(db, video_id))
        org_id = required(db, NewsEvent, result.event_id).organization_id
        notify(org_id, {"type": "video_ready", "video_id": result.id})


@celery_app.task(name="publish_video", soft_time_limit=240, time_limit=270)
def publish_task(publication_id: int):
    # External publishing is deliberately never retried automatically.
    with SessionLocal() as db:
        result = asyncio.run(run_publish(db, publication_id))
        org_id = required(
            db, NewsEvent, required(db, Video, result.video_id).event_id
        ).organization_id
        notify(org_id, {"type": "publication_updated", "publication_id": result.id})


@celery_app.task(name="sync_publications", soft_time_limit=240, time_limit=270)
def sync_publications_task():
    with Redis.from_url(get_settings().redis_url) as redis:
        lock = redis.lock("geoflash:publication-sync", timeout=300)
        if not lock.acquire(blocking=False):
            return
        try:
            with SessionLocal() as db:
                identifiers = list(
                    db.scalars(
                        select(Publication.id)
                        .where(
                            Publication.status == "processing",
                            Publication.publication_id.is_not(None),
                        )
                        .limit(10)
                    )
                )
                for identifier in identifiers:
                    publication = required(db, Publication, identifier)
                    try:
                        asyncio.run(sync_publication(db, publication))
                    except Exception:
                        db.rollback()
                        logging.getLogger(__name__).warning(
                            "publication_sync_failed",
                            extra={"publication_id": identifier},
                        )

        finally:
            lock.release()


@celery_app.task(name="sync_analytics", soft_time_limit=240, time_limit=270)
def sync_analytics_task():
    with Redis.from_url(get_settings().redis_url) as redis:
        lock = redis.lock("geoflash:analytics-sync", timeout=300)
        if not lock.acquire(blocking=False):
            return
        try:
            with SessionLocal() as db:
                identifiers = list(
                    db.scalars(
                        select(Publication.id)
                        .outerjoin(Analytics)
                        .where(
                            Publication.status == "published",
                            Publication.platform == "tiktok",
                            or_(
                                Analytics.fetched_at.is_(None),
                                Analytics.fetched_at
                                < datetime.now(UTC) - timedelta(minutes=15),
                            ),
                        )
                        .order_by(Analytics.fetched_at.asc().nulls_first())
                        .limit(5)
                    )
                )
                for identifier in identifiers:
                    publication = required(db, Publication, identifier)
                    if not publication.metadata_json.get("post_ids"):
                        item = db.get(Analytics, identifier) or Analytics(
                            publication_id=identifier
                        )
                        item.fetched_at = datetime.now(UTC)
                        db.add(item)
                        db.commit()
                        continue
                    try:
                        asyncio.run(refresh_publication_metrics(db, publication))
                    except Exception:
                        db.rollback()
                        logging.getLogger(__name__).warning(
                            "analytics_sync_failed",
                            extra={"publication_id": identifier},
                        )
        finally:
            lock.release()
