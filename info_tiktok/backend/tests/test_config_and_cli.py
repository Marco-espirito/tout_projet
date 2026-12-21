import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.cli import import_sources
from app.core.config import Settings
from app.models import Source
from app.workers.celery_app import celery_app


def test_scheduler_configuration():
    entry = celery_app.conf.beat_schedule["collect-news"]
    assert entry["task"] == "collect_news"
    assert entry["schedule"] == Settings().collection_interval_seconds
    assert celery_app.conf.accept_content == ["json"]
    with pytest.raises(ValidationError):
        Settings(collection_interval_seconds=0)


def test_import_sources_idempotent_and_update(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.cli.SessionLocal", sessionmaker(bind=db.get_bind()))
    path = tmp_path / "sources.json"
    source = {
        "name": "Feed",
        "url": "https://example.org",
        "rss_url": "https://example.org/rss",
        "country": "FR",
        "language": "fr",
    }
    path.write_text(json.dumps([source]), encoding="utf-8")
    assert import_sources(path) == 1
    source["active"] = False
    source["reliability_score"] = 75
    path.write_text(json.dumps([source]), encoding="utf-8")
    import_sources(path)
    db.expire_all()
    sources = list(db.scalars(select(Source)))
    assert len(sources) == 1
    assert sources[0].active is False
    assert sources[0].reliability_score == 75


def test_invalid_import_does_not_write_any_source(db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.cli.SessionLocal", sessionmaker(bind=db.get_bind()))
    path = tmp_path / "sources.json"
    path.write_text(
        json.dumps([{"name": "Bad", "url": "file:///etc", "rss_url": "file:///etc"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        import_sources(path)
    assert list(db.scalars(select(Source))) == []
