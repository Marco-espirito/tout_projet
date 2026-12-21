import logging

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import Article, EventArticle, NewsEvent, Source
from app.repositories.required import required
from app.scrapers.base import CollectedArticle
from app.services.cleaning import article_hash, clean_article, detect_language

logger = logging.getLogger(__name__)


def store_article(
    session: Session, source_id: int, collected: CollectedArticle
) -> int | None:
    """The caller owns the transaction: article and event commit atomically."""
    dialect = session.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    url = str(collected.url)
    title = clean_article(collected.title)
    values = collected.model_dump(exclude={"url", "image_url", "description", "title"})
    values.update(
        organization_id=required(session, Source, source_id).organization_id,
        source_id=source_id,
        title=title,
        url=url,
        description=clean_article(collected.description) or None,
        image_url=str(collected.image_url) if collected.image_url else None,
        cleaned_content=clean_article(collected.raw_content),
        hash=article_hash(title, source_id, url),
        status="collected",
    )
    values["language"] = detect_language(
        title + " " + values["cleaned_content"], collected.language
    )
    # No pre-check race: PostgreSQL UNIQUE constraints arbitrate concurrent imports.
    article_id = session.scalar(
        insert(Article).values(**values).on_conflict_do_nothing().returning(Article.id)
    )
    if article_id is None:
        return None
    # Provisional event only. No semantic grouping, fact-checking or invented scores.
    event = NewsEvent(
        title=title, status="detected", organization_id=values["organization_id"]
    )
    session.add(event)
    session.flush()
    session.add(EventArticle(event_id=event.id, article_id=article_id))
    return article_id
