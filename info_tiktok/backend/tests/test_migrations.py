import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import Base


def test_migration_roundtrip_and_model_consistency(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    cfg = Config("alembic.ini")
    engine = create_engine(url)
    try:
        command.upgrade(cfg, "head")
        assert set(inspect(engine).get_table_names()) == set(Base.metadata.tables) | {
            "alembic_version"
        }
        command.check(cfg)
        command.downgrade(cfg, "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
        command.upgrade(cfg, "head")
    finally:
        engine.dispose()
        get_settings.cache_clear()


def test_upgrade_preserves_existing_mvp_rows_and_checks(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'existing.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config("alembic.ini")
    engine = create_engine(url)
    try:
        command.upgrade(config, "0001")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO sources "
                    "(id,name,url,language,source_type,active,created_at,updated_at) "
                    "VALUES (1,'Existing','https://example.org','fr','rss',1,"
                    "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO news_events "
                    "(id,title,status,first_seen_at,last_updated_at,confidence_score) "
                    "VALUES (1,'Existing event','verified',CURRENT_TIMESTAMP,"
                    "CURRENT_TIMESTAMP,75)"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.execute(
                text(
                    "SELECT title,confidence_score,sensitive "
                    "FROM news_events WHERE id=1"
                )
            ).one() == ("Existing event", 75, 0)
            assert (
                connection.execute(text("SELECT name FROM sources WHERE id=1")).scalar()
                == "Existing"
            )
        for invalid in [
            "UPDATE news_events SET confidence_score=101 WHERE id=1",
            "UPDATE sources SET reliability_score=101 WHERE id=1",
        ]:
            with pytest.raises(IntegrityError), engine.begin() as connection:
                connection.execute(text(invalid))
    finally:
        engine.dispose()
        get_settings.cache_clear()
