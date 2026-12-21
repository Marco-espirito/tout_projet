import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Source
from app.repositories.articles import store_article
from app.scrapers.adapters import APICollector, HTMLCollector, PlaywrightCollector
from app.scrapers.base import NewsCollector
from app.scrapers.rss import RSSCollector

logger = logging.getLogger(__name__)


async def collect_news(
    session: Session, settings: Settings, organization_id: int | None = None
) -> dict[str, int]:
    sources = list(
        session.scalars(
            select(Source).where(
                Source.active.is_(True),
            )
        )
    )
    if organization_id is not None:
        sources = [
            source for source in sources if source.organization_id == organization_id
        ]
    stats = {"sources": len(sources), "inserted": 0, "duplicates": 0, "failed": 0}
    for source in sources:
        source_id = source.id
        try:
            collector: NewsCollector
            if source.rss_url:
                collector = RSSCollector(
                    source.rss_url, settings, source.language, source_id
                )
            elif source.source_type == "api":
                collector = APICollector(
                    source.url, source.adapter_config or {}, source.language
                )
            else:
                adapter = (
                    PlaywrightCollector
                    if (source.adapter_config or {}).get("browser")
                    else HTMLCollector
                )
                collector = adapter(
                    source.url, source.adapter_config or {}, source.language
                )
            entries = await collector.fetch()
            inserted = duplicates = 0
            for entry in entries:
                if store_article(session, source_id, entry) is None:
                    duplicates += 1
                else:
                    inserted += 1
            session.commit()
            stats["inserted"] += inserted
            stats["duplicates"] += duplicates
            logger.info(
                "news_collected", extra={"source_id": source_id, "count": inserted}
            )
        except Exception as exc:
            session.rollback()
            stats["failed"] += 1
            logger.error(
                "rss_collection_failed",
                extra={"source_id": source_id, "error_type": type(exc).__name__},
            )
    return stats
