from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import auth
from app.main import app
from app.models import ConsumedRefreshToken, LoginSession

HEADERS = {'X-Nexus-Request': '1'}
CREDENTIALS = {'email': 'session@example.com', 'password': 'Long-test-password-123'}


def login(client):
    assert client.post('/api/v1/auth/register', json=CREDENTIALS).status_code == 201
    assert client.post('/api/v1/auth/login', json=CREDENTIALS).status_code == 200


def refresh_with(token):
    with TestClient(app, headers=HEADERS) as requester:
        requester.cookies.set('nexus_refresh', token)
        return requester.post('/api/v1/auth/refresh')


def test_racing_refresh_is_rejected_without_cookie_changes_or_revocation(client):
    c, engine = client
    login(c)
    old = c.cookies.get('nexus_refresh')
    with Session(engine) as db:
        expires_before = db.scalar(select(LoginSession.expires_at))
    assert c.post('/api/v1/auth/refresh').status_code == 200
    response = refresh_with(old)
    assert response.status_code == 409
    assert response.headers['Retry-After'] == '1'
    assert 'set-cookie' not in response.headers
    with Session(engine) as db:
        family = db.scalar(select(LoginSession))
        assert family.revoked_at is None and family.expires_at == expires_before
        history = db.scalar(select(ConsumedRefreshToken))
        assert history.token_hash == auth.digest(old) and history.token_hash != old
    assert c.get('/api/v1/auth/me').status_code == 200
    assert c.post('/api/v1/auth/refresh').status_code == 200


def test_replay_revokes_only_its_family_and_persists_after_error(client):
    c, engine = client
    login(c)
    old = c.cookies.get('nexus_refresh')
    original_access = c.cookies.get('nexus_access')
    assert c.post('/api/v1/auth/refresh').status_code == 200
    with TestClient(app, headers=HEADERS) as other:
        assert other.post('/api/v1/auth/login', json=CREDENTIALS).status_code == 200
        with Session(engine) as db:
            history = db.get(ConsumedRefreshToken, auth.digest(old))
            history.consumed_at = auth.now() - timedelta(seconds=auth.REFRESH_RACE_SECONDS + 1)
            family_id = history.session_id
            db.commit()
        response = refresh_with(old)
        assert response.status_code == 401 and 'set-cookie' not in response.headers
        with Session(engine) as db:
            assert db.get(LoginSession, family_id).revoked_at is not None
        assert c.get('/api/v1/auth/me').status_code == 401
        assert c.post('/api/v1/auth/refresh').status_code == 401
        with TestClient(app, headers=HEADERS) as stolen_access:
            stolen_access.cookies.set('nexus_access', original_access)
            assert stolen_access.get('/api/v1/auth/me').status_code == 401
        assert other.get('/api/v1/auth/me').status_code == 200
        assert other.post('/api/v1/auth/refresh').status_code == 200


def test_logout_with_consumed_refresh_revokes_the_rotated_session(client):
    c, _ = client
    login(c)
    old = c.cookies.get('nexus_refresh')
    assert c.post('/api/v1/auth/refresh').status_code == 200
    with TestClient(app, headers=HEADERS) as old_tab:
        old_tab.cookies.set('nexus_refresh', old)
        response = old_tab.post('/api/v1/auth/logout')
        assert response.status_code == 200
        assert len(response.headers.get_list('set-cookie')) == 2
    assert c.get('/api/v1/auth/me').status_code == 401
    assert c.post('/api/v1/auth/refresh').status_code == 401


def test_unknown_refresh_cannot_revoke_a_session(client):
    c, _ = client
    login(c)
    assert refresh_with('unknown-token-' * 4).status_code == 401
    assert c.get('/api/v1/auth/me').status_code == 200


def test_absolute_expiry_blocks_current_and_consumed_tokens(client):
    c, engine = client
    login(c)
    old = c.cookies.get('nexus_refresh')
    assert c.post('/api/v1/auth/refresh').status_code == 200
    with Session(engine) as db:
        family = db.scalar(select(LoginSession))
        family.expires_at = auth.now() - timedelta(seconds=1)
        db.commit()
    assert refresh_with(old).status_code == 401
    assert c.post('/api/v1/auth/refresh').status_code == 401
    assert c.get('/api/v1/auth/me').status_code == 401


def test_login_cleans_history_of_expired_families(client):
    c, engine = client
    login(c)
    assert c.post('/api/v1/auth/refresh').status_code == 200
    with Session(engine) as db:
        family = db.scalar(select(LoginSession))
        family.expires_at = auth.now() - timedelta(seconds=1)
        db.commit()
    assert c.post('/api/v1/auth/login', json=CREDENTIALS).status_code == 200
    with Session(engine) as db:
        assert list(db.scalars(select(ConsumedRefreshToken))) == []


def test_existing_v03_session_works_after_migration(database_engine):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from app.db import get_db
    from app.models import User

    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / 'alembic.ini'))
    config.set_main_option('script_location', str(backend / 'alembic'))
    old_refresh = 'existing-v03-refresh-' * 3
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0003')
        with Session(bind=connection) as db:
            user = User(email='legacy-session@example.com', password_hash=auth.ph.hash(CREDENTIALS['password']))
            db.add(user)
            db.flush()
            family = LoginSession(user_id=user.id, refresh_hash=auth.digest(old_refresh), expires_at=auth.now() + timedelta(days=7))
            db.add(family)
            db.flush()
            old_access = auth.token_for(user.id, family.id)
            db.commit()
        command.upgrade(config, 'head')
    def test_db():
        with Session(database_engine) as db:
            yield db
    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app, headers=HEADERS) as c:
            c.cookies.set('nexus_access', old_access)
            c.cookies.set('nexus_refresh', old_refresh)
            assert c.get('/api/v1/auth/me').status_code == 200
            assert c.post('/api/v1/auth/refresh').status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_logout_serializes_with_refresh(client):
    c, engine = client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Concurrent family operations require PostgreSQL')
    login(c)
    token = c.cookies.get('nexus_refresh')
    barrier = Barrier(2)
    def request(path):
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_refresh', token)
            barrier.wait(timeout=10)
            return requester.post('/api/v1/auth/' + path).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        refreshed, logged_out = list(pool.map(request, ['refresh', 'logout']))
    assert refreshed in (200, 401) and logged_out == 200
    with Session(engine) as db:
        assert db.scalar(select(LoginSession.revoked_at)) is not None
    assert c.get('/api/v1/auth/me').status_code == 401


def test_concurrent_refresh_winner_remains_authenticated(client):
    c, engine = client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Concurrent family operations require PostgreSQL')
    login(c)
    token = c.cookies.get('nexus_refresh')
    barrier = Barrier(2)
    def attempt(_):
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_refresh', token)
            barrier.wait(timeout=10)
            response = requester.post('/api/v1/auth/refresh')
            return response.status_code, requester.get('/api/v1/auth/me').status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, range(2)))
    assert sorted(code for code, _ in outcomes) == [200, 409]
    assert next(me for code, me in outcomes if code == 200) == 200
