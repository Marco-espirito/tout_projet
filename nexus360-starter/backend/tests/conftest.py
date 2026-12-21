import os
from uuid import uuid4

os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['NEXUS_JWT_SECRET'] = 'test-only-secret-not-for-production-123456'
os.environ['NEXUS_AI_WORKER_ENABLED'] = 'false'

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.db import Base, get_db
from app.main import app

HEADERS = {'X-Nexus-Request': '1'}


@pytest.fixture
def database_engine():
    test_url = os.getenv('NEXUS_TEST_DATABASE_URL')
    if test_url:
        admin = create_engine(test_url)
        schema = 'nexus_test_' + uuid4().hex
        with admin.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        engine = create_engine(test_url, connect_args={'options': f'-csearch_path={schema}'})
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.begin() as connection:
                connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
            admin.dispose()
    else:
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        @event.listens_for(engine, 'connect')
        def enable_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
        try:
            yield engine
        finally:
            engine.dispose()


@pytest.fixture
def client(database_engine):
    Base.metadata.create_all(database_engine)
    def test_db():
        with Session(database_engine) as db:
            yield db
    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app, headers=HEADERS) as c:
            yield c, database_engine
    finally:
        app.dependency_overrides.clear()
