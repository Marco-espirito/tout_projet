import os

# Unit tests must never use credentials from the developer's ignored .env.
os.environ["AI_PROVIDER"] = "openai"
os.environ["OPENAI_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.rate_limit import windows
from app.core.security import current_user, password_hasher
from app.main import app
from app.models import Organization, Source, Subscription, User


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_fk(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add(Organization(id=1, name="Test organization"))
        session.flush()
        session.add(Subscription(organization_id=1))
        session.add(
            User(
                id=1,
                organization_id=1,
                email="admin@example.org",
                role="admin",
                password_hash=password_hasher.hash("test-password-only"),
            )
        )
        session.commit()
        yield session
    engine.dispose()


@pytest.fixture
def source(db):
    source = Source(
        name="Test feed",
        url="https://example.org/",
        rss_url="https://example.org/rss",
        language="fr",
        organization_id=1,
    )
    db.add(source)
    db.commit()
    return source


@pytest.fixture
def client(db):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = lambda: db.get(User, 1)
    windows.clear()
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
