from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import ActiveUser
from app.core.database import get_db
from app.models import Article, EventArticle, NewsEvent, Source
from app.schemas.news import ArticleRead, EventDetail, EventRead, Page, SourceRead

router = APIRouter()
DB = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def event_rows(db: Session, items: list[NewsEvent]) -> list[dict]:
    counts = {
        event_id: count
        for event_id, count in db.execute(
            select(EventArticle.event_id, func.count(func.distinct(Article.source_id)))
            .join(Article, Article.id == EventArticle.article_id)
            .where(EventArticle.event_id.in_([item.id for item in items]))
            .group_by(EventArticle.event_id)
        ).all()
    }
    return [
        {
            **EventRead.model_validate(item).model_dump(),
            "source_count": counts.get(item.id, 0),
        }
        for item in items
    ]


@router.get("/news", response_model=Page[ArticleRead])
def news(
    db: DB,
    user: ActiveUser,
    limit: Limit = 20,
    offset: Offset = 0,
    source_id: int | None = None,
):
    query = select(Article).where(Article.organization_id == user.organization_id)
    if source_id is not None:
        query = query.where(Article.source_id == source_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(Article.collected_at.desc(), Article.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/events", response_model=Page[EventRead])
def events(
    db: DB,
    user: ActiveUser,
    limit: Limit = 20,
    offset: Offset = 0,
    status: Annotated[
        str | None,
        Query(
            pattern="^(detected|analyzing|verified|uncertain|rejected|video_ready|published|developing|merged)$"
        ),
    ] = None,
):
    query = select(NewsEvent).where(NewsEvent.organization_id == user.organization_id)
    if status != "merged":
        query = query.where(NewsEvent.status != "merged")
    if status is not None:
        query = query.where(NewsEvent.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(NewsEvent.first_seen_at.desc(), NewsEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": event_rows(db, list(items)),
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/events/{event_id}", response_model=EventDetail)
def event_detail(event_id: int, db: DB, user: ActiveUser):
    event = db.get(NewsEvent, event_id)
    if event is None or event.organization_id != user.organization_id:
        raise HTTPException(status_code=404, detail="Event not found")
    articles = db.scalars(
        select(Article)
        .join(EventArticle, EventArticle.article_id == Article.id)
        .where(EventArticle.event_id == event_id)
        .order_by(Article.id)
    ).all()
    return EventDetail(
        **event_rows(db, [event])[0],
        articles=[ArticleRead.model_validate(article) for article in articles],
    )


@router.get("/sources", response_model=Page[SourceRead])
def sources(db: DB, user: ActiveUser, limit: Limit = 20, offset: Offset = 0):
    query = select(Source).where(Source.organization_id == user.organization_id)
    items = db.scalars(query.order_by(Source.id).limit(limit).offset(offset))
    return {
        "items": list(items),
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
        "limit": limit,
        "offset": offset,
    }
