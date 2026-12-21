from unittest.mock import MagicMock

import pytest

from app.workers.pipeline import sync_publications_task
from app.workers.tasks import collect_news_task


def test_worker_skips_overlapping_collections(monkeypatch):
    redis = MagicMock()
    redis.__enter__.return_value = redis
    redis.lock.return_value.acquire.return_value = False
    monkeypatch.setattr("app.workers.tasks.Redis.from_url", lambda url: redis)
    assert collect_news_task.run() == {"skipped": "collection_already_running"}
    redis.lock.return_value.release.assert_not_called()


def test_publication_poll_does_not_overlap(monkeypatch):
    redis = MagicMock()
    redis.__enter__.return_value = redis
    redis.lock.return_value.acquire.return_value = False
    monkeypatch.setattr("app.workers.pipeline.Redis.from_url", lambda url: redis)
    assert sync_publications_task.run() is None
    redis.lock.return_value.release.assert_not_called()


def test_worker_releases_lock_after_failure(monkeypatch):
    redis = MagicMock()
    redis.__enter__.return_value = redis
    redis.lock.return_value.acquire.return_value = True
    monkeypatch.setattr("app.workers.tasks.Redis.from_url", lambda url: redis)
    session = MagicMock()
    session.__enter__.return_value = session
    monkeypatch.setattr("app.workers.tasks.SessionLocal", lambda: session)

    async def failing_collect(session, settings, organization_id=None):
        raise ValueError("Failed")

    monkeypatch.setattr("app.workers.tasks.collect_news", failing_collect)
    with pytest.raises(ValueError):
        collect_news_task.run()
    redis.lock.return_value.release.assert_called_once()
