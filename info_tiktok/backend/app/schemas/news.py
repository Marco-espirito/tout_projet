from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class SourceInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: HttpUrl
    rss_url: HttpUrl
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    language: str = Field(default="und", min_length=1, max_length=16)
    reliability_score: int | None = Field(default=None, ge=0, le=100)
    active: bool = True


class SourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    url: str
    rss_url: str | None
    country: str | None
    language: str
    source_type: str
    reliability_score: int | None
    active: bool
    independence_group: str | None = None


class ArticleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_id: int
    external_id: str | None
    url: str
    title: str
    description: str | None
    cleaned_content: str
    author: str | None
    language: str
    published_at: datetime | None
    collected_at: datetime
    image_url: str | None
    status: str


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    summary: str | None
    category: str | None
    region: str | None
    country: str | None
    importance_score: int | None
    urgency_score: int | None
    confidence_score: int | None
    status: str
    first_seen_at: datetime
    last_updated_at: datetime
    analysis: dict | None = None
    sensitive: bool = False
    breaking: bool = False
    merged_into_id: int | None = None
    source_count: int = 0


class EventDetail(EventRead):
    articles: list[ArticleRead]
