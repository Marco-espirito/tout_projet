from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.models import Article, EventArticle, NewsEvent, Source
from app.repositories.articles import store_article
from app.scrapers.base import CollectedArticle
from app.scrapers.rss import RSSCollector
from app.services.cleaning import article_hash, clean_article
from app.services.collection import collect_news

RSS = b"""<?xml version="1.0"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
<channel><title>Fixture feed</title><language>fr</language>
<item><title>Rencontre diplomatique</title><link>https://example.org/news/1</link>
<guid>news-1</guid><pubDate>Wed, 30 Sep 2026 10:00:00 GMT</pubDate>
<description>&lt;p&gt;Discussion &lt;b&gt;officielle&lt;/b&gt;.&lt;/p&gt;</description>
<media:thumbnail url="https://example.org/image.jpg"/></item>
<item><title>Sans date</title><link>/news/2</link></item>
<item><title>Sans lien</title></item>
<item><title>Lien dangereux</title><link>javascript:alert(1)</link></item>
</channel></rss>"""


def test_cleaning_removes_markup_controls_and_navigation():
    assert (
        clean_article(
            "<nav>menu</nav><script>evil()</script><p> Un&nbsp; fait\u200b. </p>"
        )
        == "Un fait."
    )
    assert clean_article(None) == ""


def test_hash_normalization_and_source_isolation():
    assert article_hash(" TITRE  Test ", 1, "u") == article_hash("titre test", 1, "u")
    assert article_hash("Titre", 1, "u") != article_hash("Titre", 2, "u")
    assert article_hash("Titre", 1, "u") != article_hash("Titre", 1, "v")


def test_rss_metadata_missing_date_and_invalid_entry():
    entries = RSSCollector("https://example.org/rss", Settings()).parse(
        RSS, "https://example.org/rss"
    )
    assert len(entries) == 2
    assert entries[0].published_at == datetime(2026, 9, 30, 10, tzinfo=UTC)
    assert entries[0].language == "fr"
    assert entries[0].external_id == "news-1"
    assert str(entries[0].image_url) == "https://example.org/image.jpg"
    assert entries[1].published_at is None
    assert str(entries[1].url) == "https://example.org/news/2"


def test_atom_and_malformed_feed():
    collector = RSSCollector("https://example.org/rss", Settings())
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
    <entry><title>News</title><link href="https://example.org/atom"/>
    <updated>2026-09-30T10:00:00Z</updated><summary>Text</summary></entry></feed>"""
    assert len(collector.parse(atom, collector.url)) == 1
    with pytest.raises(ValueError):
        collector.parse(b"<html>Not a feed</html>", collector.url)


async def test_http_retry_and_permanent_failure(monkeypatch):
    attempts = []

    async def no_wait(delay):
        pass

    monkeypatch.setattr("app.scrapers.rss.asyncio.sleep", no_wait)

    def handler(request):
        attempts.append(request)
        return httpx.Response(503 if len(attempts) == 1 else 200, content=RSS)

    collector = RSSCollector(
        "https://example.org/rss",
        Settings(),
        transport=httpx.MockTransport(handler),
    )
    assert len(await collector.fetch()) == 2
    assert len(attempts) == 2
    attempts.clear()

    def not_found(request):
        attempts.append(request)
        return httpx.Response(404)

    collector.transport = httpx.MockTransport(not_found)
    with pytest.raises(httpx.HTTPStatusError):
        await collector.fetch()
    assert len(attempts) == 1


async def test_feed_size_limit():
    collector = RSSCollector(
        "https://example.org/rss",
        Settings(max_feed_bytes=1024),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"x" * 1025)
        ),
    )
    with pytest.raises(ValueError, match="size limit"):
        await collector.fetch()


def test_dedup_and_event_atomicity(db, source):
    article = CollectedArticle(title="Headline", url="https://example.org/1")
    assert store_article(db, source.id, article) is not None
    db.commit()
    assert store_article(db, source.id, article) is None
    # Revised headline at the same URL is still the same article.
    assert (
        store_article(db, source.id, article.model_copy(update={"title": "Revised"}))
        is None
    )
    db.commit()
    assert db.scalar(select(func.count()).select_from(Article)) == 1
    assert db.scalar(select(func.count()).select_from(NewsEvent)) == 1
    assert db.scalar(select(func.count()).select_from(EventArticle)) == 1
    event = db.scalar(select(NewsEvent))
    assert event.status == "detected"
    assert event.confidence_score is None
    assert event.summary is None

    store_article(
        db, source.id, CollectedArticle(title="Second", url="https://example.org/2")
    )
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Article)) == 1
    assert db.scalar(select(func.count()).select_from(NewsEvent)) == 1


async def test_collection_isolation_and_inactive_sources(db, source, monkeypatch):
    db.add_all(
        [
            Source(
                name="Broken", url="https://example.org", rss_url="https://broken.org"
            ),
            Source(
                name="Inactive",
                url="https://example.org",
                rss_url="https://inactive.org",
                active=False,
            ),
        ]
    )
    db.commit()

    async def fetch(self):
        if self.url == "https://broken.org":
            raise ValueError("bad feed")
        assert self.url != "https://inactive.org"
        return [CollectedArticle(title="News", url="https://example.org/1")]

    monkeypatch.setattr(RSSCollector, "fetch", fetch)
    stats = await collect_news(db, Settings())
    assert stats == {"sources": 2, "inserted": 1, "duplicates": 0, "failed": 1}
    stats = await collect_news(db, Settings())
    assert stats == {"sources": 2, "inserted": 0, "duplicates": 1, "failed": 1}


async def test_collection_rolls_back_entire_failed_source(db, source, monkeypatch):
    async def fetch(self):
        return [
            CollectedArticle(title="First", url="https://example.org/1"),
            CollectedArticle(title="Second", url="https://example.org/2"),
        ]

    real_store = store_article

    def failing_store(session, source_id, entry):
        if entry.title == "Second":
            raise RuntimeError("storage error")
        return real_store(session, source_id, entry)

    monkeypatch.setattr(RSSCollector, "fetch", fetch)
    monkeypatch.setattr("app.services.collection.store_article", failing_store)
    assert (await collect_news(db, Settings()))["failed"] == 1
    assert db.scalar(select(func.count()).select_from(Article)) == 0
    assert db.scalar(select(func.count()).select_from(NewsEvent)) == 0
