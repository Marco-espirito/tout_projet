import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import auth
from app.main import app
from app.models import LoginSession, User
from app.super_agent.events import (EventPolicy, MissionEventResponse, StreamLimits,
    event_policy, event_sessions, mission_events, snapshot, stream_limits)
from app.super_agent.models import Mission, MissionStep

HEADERS = {'X-Nexus-Request': '1'}


@pytest.fixture
def event_client(client):
    c, engine = client
    body = {'email': 'events@example.com', 'password': 'Events-test-password-2026'}
    assert c.post('/api/v1/auth/register', json=body).status_code == 201
    assert c.post('/api/v1/auth/login', json=body).status_code == 200
    owner = c.get('/api/v1/auth/me').json()['id']
    with Session(engine) as db, db.begin():
        mission = Mission(owner_id=owner, prompt='Private mission prompt', model='qwen2.5:3b',
            agent_key='super_agent', execution_mode='orchestrated', status='queued', correlation_id=str(uuid4()))
        db.add(mission)
        db.flush()
        mission_id = mission.id
    factory = sessionmaker(bind=engine)
    app.dependency_overrides[event_sessions] = lambda: factory
    app.dependency_overrides[event_policy] = lambda: EventPolicy(0.012, 0.001, 0.003)
    try:
        yield c, engine, factory, owner, mission_id
    finally:
        app.dependency_overrides.pop(event_sessions, None)
        app.dependency_overrides.pop(event_policy, None)


def event_url(mid):
    return '/api/v1/super-agent/missions/' + mid + '/events'


async def connected():
    return False


def test_sse_headers_minimal_data_and_resume_from_committed_state(event_client):
    c, engine, factory, owner, mid = event_client
    first = c.get(event_url(mid))
    assert first.status_code == 200
    assert first.headers['content-type'].startswith('text/event-stream')
    assert first.headers['cache-control'] == 'no-store'
    assert first.headers['x-accel-buffering'] == 'no'
    assert 'Private mission prompt' not in first.text
    revision = next(line[4:] for line in first.text.splitlines() if line.startswith('id: '))
    assert len(revision) == 64 and 'event: mission' in first.text and 'event: renew' in first.text
    same = c.get(event_url(mid), headers={'Last-Event-ID': revision})
    assert 'event: mission' not in same.text
    with Session(engine) as db, db.begin():
        db.get(Mission, mid).status = 'running'
        db.add(MissionStep(mission_id=mid, position=1, phase='plan', agent_key='super_agent',
            instruction='Private instruction', output='Private answer', status='succeeded', started_at=auth.now()))
    newer = c.get(event_url(mid), headers={'Last-Event-ID': revision})
    assert 'event: mission' in newer.text and '"status": "running"' in newer.text
    assert all(value not in newer.text for value in ('Private instruction', 'Private answer', 'Private mission prompt'))
    assert owner not in stream_limits.owners


def test_step_start_alone_changes_revision(event_client):
    c, engine, factory, owner, mid = event_client
    token = c.cookies.get('nexus_access')
    status, before = snapshot(factory, token, owner, mid)
    with Session(engine) as db, db.begin():
        db.add(MissionStep(mission_id=mid, position=1, phase='plan', agent_key='super_agent',
            instruction='Private instruction', status='running', started_at=auth.now()))
    assert snapshot(factory, token, owner, mid) != (status, before)


def test_terminal_snapshot_closes_even_with_matching_cursor(event_client):
    c, engine, factory, owner, mid = event_client
    with Session(engine) as db, db.begin():
        mission = db.get(Mission, mid)
        mission.status, mission.output = 'succeeded', 'Private final response'
    _, revision = snapshot(factory, c.cookies.get('nexus_access'), owner, mid)
    response = c.get(event_url(mid), headers={'Last-Event-ID': revision})
    assert response.text.count('event: mission') == 1 and 'event: renew' not in response.text
    assert 'Private final response' not in response.text


def test_authentication_and_owner_check_before_streaming(event_client):
    c, engine, factory, owner, mid = event_client
    with TestClient(app) as visitor:
        assert visitor.get(event_url(mid)).status_code == 401
    with TestClient(app, headers=HEADERS) as other:
        body = {'email': 'other-events@example.com', 'password': 'Other-events-password-2026'}
        assert other.post('/api/v1/auth/register', json=body).status_code == 201
        assert other.post('/api/v1/auth/login', json=body).status_code == 200
        assert other.get(event_url(mid)).status_code == 404
    assert c.get(event_url(str(uuid4()))).status_code == 404
    for cursor in ('x' * 65, 'not-a-revision', '<script>'):
        assert c.get(event_url(mid), headers={'Last-Event-ID': cursor}).status_code == 422


@pytest.mark.parametrize('change', ['revoke', 'expire', 'owner'])
def test_stream_rechecks_access_before_next_event(event_client, change):
    c, engine, factory, owner, mid = event_client
    access = c.cookies.get('nexus_access')
    async def exercise():
        iterator = mission_events(SimpleNamespace(is_disconnected=connected), factory, access, owner, mid,
            None, EventPolicy(5, 0.001, 0))
        first = await anext(iterator)
        assert 'event: mission' in first
        with Session(engine) as db, db.begin():
            if change == 'revoke':
                db.scalar(select(LoginSession).where(LoginSession.user_id == owner)).revoked_at = auth.now()
            elif change == 'expire':
                db.scalar(select(LoginSession).where(LoginSession.user_id == owner)).expires_at = auth.now() - timedelta(seconds=1)
            else:
                another = User(email='transferred@example.com', password_hash='test-only-hash')
                db.add(another)
                db.flush()
                db.get(Mission, mid).owner_id = another.id
        # A comment can already be pending after the first snapshot's event.
        # Force that scheduling branch rather than depending on SQL taking <100ms.
        # It contains no private data; the next actual event must recheck access.
        assert await anext(iterator) == ': heartbeat\n\n'
        second = await anext(iterator)
        assert ('event: reauthenticate' if change != 'owner' else 'event: access_lost') in second
        assert 'event: mission' not in second and mid not in second
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)
    asyncio.run(exercise())


def test_expired_jwt_is_not_kept_alive_by_the_stream(event_client):
    c, engine, factory, owner, mid = event_client
    import jwt
    access = c.cookies.get('nexus_access')
    claims = jwt.decode(access, auth.SECRET, algorithms=['HS256'], audience=auth.AUDIENCE, issuer=auth.ISSUER)
    claims['exp'] = auth.now() - timedelta(seconds=1)
    expired = jwt.encode(claims, auth.SECRET, algorithm='HS256')
    async def exercise():
        iterator = mission_events(SimpleNamespace(is_disconnected=connected), factory, expired, owner, mid,
            None, EventPolicy(1, 0.001, 0.1))
        assert 'event: reauthenticate' in await anext(iterator)
        await iterator.aclose()
    asyncio.run(exercise())


def test_stream_limits_and_release_on_asgi_failure():
    limits = StreamLimits(total=2, per_user=1)
    release = limits.acquire('owner')
    with pytest.raises(HTTPException) as limited:
        limits.acquire('owner')
    assert limited.value.status_code == 429
    second = limits.acquire('other')
    with pytest.raises(HTTPException):
        limits.acquire('third')
    async def broken_send(message):
        raise RuntimeError('Controlled connection failure')
    async def receive():
        return {'type': 'http.disconnect'}
    async def empty():
        yield 'data: {}\n\n'
    async def exercise():
        response = MissionEventResponse(empty(), release)
        with pytest.raises(RuntimeError):
            await response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, receive, broken_send)
    asyncio.run(exercise())
    release()  # Idempotent.
    assert limits.owners == {'other': 1}
    second()
    assert limits.owners == {}


def test_disconnect_stops_without_another_database_read(event_client):
    c, engine, factory, owner, mid = event_client
    async def disconnected():
        return True
    def forbidden_session():
        pytest.fail('A disconnected stream must not read the database')
    async def exercise():
        iterator = mission_events(SimpleNamespace(is_disconnected=disconnected), forbidden_session, None,
            owner, mid, None, EventPolicy())
        with pytest.raises(StopAsyncIteration):
            await anext(iterator)
    asyncio.run(exercise())


def test_route_capacity_returns_retry_after_without_leaking_lease(event_client):
    c, engine, factory, owner, mid = event_client
    release_one, release_two = stream_limits.acquire(owner), stream_limits.acquire(owner)
    try:
        response = c.get(event_url(mid))
        assert response.status_code == 429 and response.headers['retry-after'] == '5'
    finally:
        release_one()
        release_two()
    assert owner not in stream_limits.owners


def test_stream_database_failure_contains_no_exception_data(event_client, monkeypatch):
    c, engine, factory, owner, mid = event_client
    from app.super_agent import events
    from sqlalchemy.exc import SQLAlchemyError
    def broken(*args):
        raise SQLAlchemyError('private-database-exception-data')
    monkeypatch.setattr(events, 'snapshot', broken)
    response = c.get(event_url(mid))
    assert 'event: unavailable' in response.text
    assert 'private-database-exception-data' not in response.text
    assert owner not in stream_limits.owners


def test_no_connection_is_pinned_between_events(event_client):
    c, engine, factory, owner, mid = event_client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Connection pool accounting requires PostgreSQL')
    async def exercise():
        iterator = mission_events(SimpleNamespace(is_disconnected=connected), factory,
            c.cookies.get('nexus_access'), owner, mid, None, EventPolicy())
        assert 'event: mission' in await anext(iterator)
        assert engine.pool.checkedout() == 0
        await iterator.aclose()
    asyncio.run(exercise())


def test_openapi_still_builds_and_declares_streaming_response(client):
    c, _ = client
    response = c.get('/openapi.json')
    assert response.status_code == 200
    schema = response.json()
    route = schema['paths']['/api/v1/super-agent/missions/{mission_id}/events']['get']
    assert 'text/event-stream' in route['responses']['200']['content']
