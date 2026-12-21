"""Genuine PostgreSQL coverage isolated in a unique temporary schema."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.models import Article, NewsEvent, Source
from app.repositories.articles import store_article
from app.scrapers.base import CollectedArticle


@pytest.mark.postgres
def test_postgres_migration_concurrent_deduplication_and_downgrade(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    schema = "test_" + uuid4().hex
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    # psycopg connection options put migrations and sessions in the isolated schema.
    from sqlalchemy.engine import make_url

    scoped_url = make_url(url).update_query_dict({"options": f"-csearch_path={schema}"})
    from app.core.config import get_settings

    monkeypatch.setenv("DATABASE_URL", scoped_url.render_as_string(hide_password=False))
    get_settings.cache_clear()
    scoped_engine = create_engine(scoped_url)
    cfg = Config("alembic.ini")
    try:
        command.upgrade(cfg, "head")
        with Session(scoped_engine) as db:
            source = Source(name="Integration", url="https://example.org")
            db.add(source)
            db.commit()
            source_id = source.id
        barrier = Barrier(2)

        def insert():
            with Session(scoped_engine) as db:
                barrier.wait(timeout=10)
                result = store_article(
                    db,
                    source_id,
                    CollectedArticle(title="Same", url="https://example.org/news"),
                )
                db.commit()
                return result

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: insert(), range(2)))
        assert sum(item is not None for item in results) == 1
        with Session(scoped_engine) as db:
            assert db.scalar(select(func.count()).select_from(Article)) == 1
            assert db.scalar(select(func.count()).select_from(NewsEvent)) == 1
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    finally:
        scoped_engine.dispose()
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()
        get_settings.cache_clear()
