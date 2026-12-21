import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.provider import AIProvider, embedding_identity
from app.core.config import get_settings
from app.models import Article, EventArticle, NewsEvent


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if (
        len(left) != len(right)
        or not left
        or any(not math.isfinite(x) for x in left + right)
    ):
        raise ValueError("Invalid embedding vectors")
    norm = math.sqrt(sum(x * x for x in left) * sum(x * x for x in right))
    return sum(a * b for a, b in zip(left, right, strict=True)) / norm if norm else 0


async def cluster_event(
    db: Session, event: NewsEvent, provider: AIProvider, threshold: float | None = None
) -> NewsEvent:
    settings = get_settings()
    articles = list(
        db.scalars(
            select(Article).join(EventArticle).where(EventArticle.event_id == event.id)
        )
    )
    if not articles:
        return event
    for article in articles:
        if article.embedding is None or article.embedding_model != embedding_identity():
            article.embedding = (
                await provider.embeddings(
                    [article.title + "\n" + article.cleaned_content[:4000]]
                )
            )[0]
            article.embedding_model = embedding_identity()
    earliest = datetime.now(UTC) - timedelta(hours=settings.clustering_window_hours)
    candidates = db.execute(
        select(Article, EventArticle.event_id)
        .join(EventArticle)
        .join(NewsEvent, NewsEvent.id == EventArticle.event_id)
        .where(
            Article.organization_id == event.organization_id,
            Article.embedding_model == embedding_identity(),
            Article.collected_at >= earliest,
            EventArticle.event_id < event.id,
            NewsEvent.status.in_(["detected", "uncertain", "developing", "verified"]),
        )
    ).all()
    best = None
    for candidate, event_id in candidates:
        if candidate.embedding:
            similarity = max(
                cosine_similarity(a.embedding or [], candidate.embedding)
                for a in articles
            )
            if similarity >= (threshold or settings.semantic_threshold) and (
                best is None or similarity > best[0]
            ):
                best = (similarity, event_id)
    if best:
        target = db.get(NewsEvent, best[1])
        if target is None:
            raise ValueError("Cluster target disappeared")
        db.execute(
            update(EventArticle)
            .where(EventArticle.event_id == event.id)
            .values(event_id=target.id, similarity_score=best[0])
        )
        event.status = "merged"
        event.merged_into_id = target.id
        # New evidence requires a fresh editorial assessment.
        target.status = "detected"
        target.breaking = False
        target.last_updated_at = datetime.now(UTC)
        return target
    return event
