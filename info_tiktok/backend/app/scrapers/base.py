from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, HttpUrl


class CollectedArticle(BaseModel):
    title: str
    url: HttpUrl
    external_id: str | None = None
    description: str | None = None
    raw_content: str | None = None
    author: str | None = None
    language: str = "und"
    published_at: datetime | None = None
    image_url: HttpUrl | None = None


class NewsCollector(ABC):
    @abstractmethod
    async def fetch(self) -> list[CollectedArticle]:
        """Fetch source metadata; never invent missing dates or content."""
