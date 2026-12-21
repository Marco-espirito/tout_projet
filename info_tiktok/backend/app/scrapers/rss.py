import asyncio
import calendar
import logging
from datetime import UTC, datetime
from urllib.parse import urljoin

import feedparser
import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.scrapers.base import CollectedArticle, NewsCollector

logger = logging.getLogger(__name__)


class RSSCollector(NewsCollector):
    def __init__(
        self,
        url: str,
        settings: Settings,
        language: str = "und",
        source_id: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.url = url
        self.settings = settings
        self.language = language
        self.source_id = source_id
        self.transport = transport

    async def fetch(self) -> list[CollectedArticle]:
        async with httpx.AsyncClient(
            timeout=self.settings.http_timeout_seconds,
            follow_redirects=True,
            max_redirects=5,
            transport=self.transport,
            headers={"User-Agent": "GeoFlashAI/0.1 RSS collector"},
        ) as client:
            for attempt in range(self.settings.http_retries):
                try:
                    async with client.stream("GET", self.url) as response:
                        response.raise_for_status()
                        content = bytearray()
                        async for chunk in response.aiter_bytes():
                            content.extend(chunk)
                            if len(content) > self.settings.max_feed_bytes:
                                raise ValueError("Feed exceeds size limit")
                    return self.parse(bytes(content), str(response.url))
                except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                    retryable = not isinstance(exc, httpx.HTTPStatusError) or (
                        exc.response.status_code == 429
                        or exc.response.status_code >= 500
                    )
                    if not retryable or attempt + 1 == self.settings.http_retries:
                        raise
                    await asyncio.sleep(min(2**attempt, 8))
        raise RuntimeError("No fetch attempt completed")

    def parse(self, content: bytes, base_url: str) -> list[CollectedArticle]:
        parsed = feedparser.parse(content)
        if parsed.bozo and not parsed.entries:
            raise ValueError("Invalid RSS or Atom feed")
        if not parsed.version:
            raise ValueError("Response is not an RSS or Atom feed")
        results = []
        for entry in parsed.entries:
            title = entry.get("title", "").strip()
            link = entry.get("link", "")
            if not title or not link:
                continue
            date = entry.get("published_parsed") or entry.get("updated_parsed")
            timestamp = (
                datetime.fromtimestamp(calendar.timegm(date), UTC) if date else None
            )
            contents = entry.get("content", [])
            raw = contents[0].get("value") if contents else entry.get("summary")
            media = entry.get("media_content") or entry.get("media_thumbnail") or []
            image = next((item.get("url") for item in media if item.get("url")), None)
            if image is None:
                image = next(
                    (
                        item.get("href")
                        for item in entry.get("enclosures", [])
                        if item.get("type", "").startswith("image/")
                    ),
                    None,
                )
            try:
                results.append(
                    CollectedArticle(
                        title=title,
                        url=urljoin(base_url, link),
                        external_id=entry.get("id"),
                        description=entry.get("summary"),
                        raw_content=raw,
                        author=entry.get("author"),
                        language=parsed.feed.get("language") or self.language,
                        published_at=timestamp,
                        image_url=urljoin(base_url, image) if image else None,
                    )
                )
            except ValidationError:
                logger.warning("rss_entry_invalid", extra={"source_id": self.source_id})
        return results
