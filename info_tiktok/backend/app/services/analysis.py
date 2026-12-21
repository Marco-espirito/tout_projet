import unicodedata
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.contracts import AnalysisOutput
from app.ai.provider import AIProvider, load_prompt
from app.core.config import get_settings
from app.core.errors import EditorialError
from app.models import (
    Article,
    Entity,
    EventArticle,
    EventEntity,
    NewsEvent,
    Notification,
    Source,
)
from app.services.scoring import (
    SourceSignal,
    calculate_confidence_score,
    calculate_importance_score,
)


def event_dossier(db: Session, event: NewsEvent) -> dict:
    rows = db.execute(
        select(Article, Source)
        .join(Source)
        .join(EventArticle, EventArticle.article_id == Article.id)
        .where(EventArticle.event_id == event.id)
    ).all()
    return {
        "event_id": event.id,
        "articles": [
            {
                "id": article.id,
                "title": article.title,
                "text": article.cleaned_content[:12000],
                "url": article.url,
                "published_at": (
                    article.published_at.isoformat() if article.published_at else None
                ),
                "publisher": source.name,
                "independence_group": (source.independence_group or source.name)
                .casefold()
                .strip(),
                "source_type": source.source_type,
                "reliability_score": source.reliability_score,
            }
            for article, source in rows
        ],
    }


def validate_evidence(result: AnalysisOutput, dossier: dict) -> None:
    articles = {article["id"]: article for article in dossier["articles"]}
    if any(source not in articles for source in result.summary.sources):
        raise EditorialError("Summary cites unknown sources")
    for name in (
        "confirmed_facts",
        "official_statements",
        "claims",
        "disputed_information",
        "estimates",
        "opinions",
    ):
        for item in getattr(result.fact_check, name):
            if any(article_id not in articles for article_id in item.article_ids):
                raise EditorialError("Evidence cites unknown articles")
            if name == "confirmed_facts":
                groups = {
                    articles[article_id]["independence_group"]
                    for article_id in item.article_ids
                }
                if len(groups) < 2:
                    raise EditorialError(
                        "A confirmed fact requires independent corroboration"
                    )
            if name == "official_statements" and not any(
                articles[i]["source_type"] == "official" for i in item.article_ids
            ):
                raise EditorialError("Official statement requires an official source")


async def analyze_event(
    db: Session,
    event: NewsEvent,
    provider: AIProvider,
    overrides: dict | None = None,
    thresholds: dict | None = None,
) -> NewsEvent:
    dossier = event_dossier(db, event)
    if not dossier["articles"]:
        raise EditorialError("No articles to analyze")
    prompt = "\n".join(
        load_prompt(name, overrides)
        for name in ("classify_news", "fact_check_event", "summarize_event")
    )
    result = await provider.structured(prompt, dossier, AnalysisOutput)
    validate_evidence(result, dossier)
    classification = result.classification
    confirmed_ids = {
        article_id
        for fact in result.fact_check.confirmed_facts
        for article_id in fact.article_ids
    }
    signals = [
        SourceSignal(
            a["independence_group"],
            a["reliability_score"],
            a["source_type"] == "official",
        )
        for a in dossier["articles"]
    ]
    settings = get_settings()
    thresholds = thresholds or {}
    event.analysis = result.model_dump(mode="json")
    event.summary = result.summary.what_happened
    event.category = classification.category
    event.region = classification.region
    event.country = classification.countries[0] if classification.countries else None
    event.sensitive = (
        classification.sensitive
        or classification.category in ("conflict", "elections", "defense")
        or bool(result.fact_check.claims)
    )
    corroborating = [
        signal
        for signal, article in zip(signals, dossier["articles"], strict=True)
        if article["id"] in confirmed_ids
    ]
    event.confidence_score = calculate_confidence_score(
        corroborating,
        len(result.fact_check.confirmed_facts),
        len(result.fact_check.disputed_information),
    )
    event.importance_score = calculate_importance_score(
        signals,
        classification.geopolitical_impact,
        max(
            (
                datetime.fromisoformat(a["published_at"])
                for a in dossier["articles"]
                if a["published_at"]
            ),
            default=None,
        ),
    )
    event.urgency_score = classification.urgency
    enough = len({signal.group for signal in corroborating}) >= (
        thresholds.get("sensitive_min_sources", settings.sensitive_min_sources)
        if event.sensitive
        else 2
    )
    event.status = (
        "verified"
        if event.confidence_score
        > thresholds.get("confidence_verified", settings.confidence_verified)
        and enough
        and not result.fact_check.disputed_information
        else (
            "uncertain"
            if event.confidence_score
            < thresholds.get("confidence_uncertain", settings.confidence_uncertain)
            else "developing"
        )
    )
    was_breaking = event.breaking
    event.breaking = (
        event.status == "verified"
        and event.importance_score > 85
        and event.urgency_score > 80
        and event.confidence_score > 70
    )
    if event.breaking and not was_breaking and event.organization_id:
        db.add(
            Notification(
                organization_id=event.organization_id,
                event_id=event.id,
                message="Breaking : " + event.title,
            )
        )
    db.execute(delete(EventEntity).where(EventEntity.event_id == event.id))
    for extracted in classification.entities:
        normalized = unicodedata.normalize("NFKC", extracted.name).casefold().strip()
        entity = db.scalar(select(Entity).where(Entity.normalized_name == normalized))
        if entity is None:
            entity = Entity(
                name=extracted.name, normalized_name=normalized, type=extracted.type
            )
            db.add(entity)
            db.flush()
        if db.get(EventEntity, (event.id, entity.id)) is None:
            db.add(
                EventEntity(
                    event_id=event.id,
                    entity_id=entity.id,
                    importance=extracted.importance,
                )
            )
            db.flush()
    return event
