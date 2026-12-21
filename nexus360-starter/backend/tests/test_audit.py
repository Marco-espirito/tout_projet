from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app import audit
from app.audit_models import AuditEvent
from app.main import app
from app.models import Membership, Organization, User

HEADERS = {'X-Nexus-Request': '1'}
PASSWORD = 'Audit-test-password-2026'


def signed_in(client, email='audit-owner@example.com'):
    body = {'email': email, 'password': PASSWORD}
    assert client.post('/api/v1/auth/register', json=body).status_code == 201
    assert client.post('/api/v1/auth/login', json=body).status_code == 200
    return client.get('/api/v1/auth/me').json()['id']


def request():
    result = Request({'type': 'http', 'headers': []})
    result.state.correlation_id = str(uuid4())
    return result


def event(db, *, actor_id=None, organization_id=None, action='organization.create', outcome='success',
          timestamp=None, event_id=None):
    added = audit.record_event(db, request(), action, outcome, actor_id, organization_id)
    if timestamp is not None:
        added.occurred_at = timestamp
    if event_id is not None:
        added.id = event_id
    return added


def organization(client):
    response = client.post('/api/v1/organizations', json={'name': 'Audit organization'})
    assert response.status_code == 201
    return response.json()['id']


def test_record_event_is_strict_and_never_commits_business_work(client):
    _, engine = client
    actor = str(uuid4())
    req = request()
    with Session(engine) as db:
        added = audit.record_event(db, req, 'auth.login', actor_id=actor)
        assert added.correlation_id == req.state.correlation_id
        assert UUID(added.id) and added.occurred_at.tzinfo is not None
        db.flush()
        db.rollback()
    with Session(engine) as db:
        assert list(db.scalars(select(AuditEvent))) == []
        for kwargs in (
            {'action': 'password=private'},
            {'action': 'auth.login', 'details': {'password': 'private'}},
            {'action': 'auth.login', 'details': {'role': 'private-token'}},
            {'action': 'auth.login', 'target_id': 'private-token'},
            {'action': 'auth.login', 'actor_id': 'someone@example.com'},
            {'action': 'auth.login', 'organization_id': 'raw-untrusted-path'},
        ):
            with pytest.raises(ValueError):
                audit.record_event(db, req, **kwargs)
        assert list(db.scalars(select(AuditEvent))) == []


def test_failure_event_rolls_back_business_mutation_and_commits_independently(client):
    _, engine = client
    org_id = str(uuid4())
    with Session(engine) as db:
        db.add(Organization(id=org_id, name='Must roll back'))
        audit.record_failure(db, request(), 'auth.login')
    with Session(engine) as db:
        assert db.get(Organization, org_id) is None
        rows = list(db.scalars(select(AuditEvent)))
        assert len(rows) == 1 and rows[0].outcome == 'failure'
        assert rows[0].actor_id is None and rows[0].organization_id is None


def test_failure_storage_failure_is_generic_and_not_silently_lost(client, monkeypatch):
    _, engine = client
    with Session(engine) as db:
        def fail():
            raise DBAPIError('secret statement', {}, RuntimeError('private storage details'))
        monkeypatch.setattr(db, 'commit', fail)
        with pytest.raises(HTTPException) as raised:
            audit.record_failure(db, request(), 'auth.login')
        assert raised.value.status_code == 503
        assert raised.value.detail == 'Security event storage unavailable'


@pytest.mark.parametrize('statement', [
    "UPDATE audit_events SET outcome = 'denied'", 'DELETE FROM audit_events',
])
def test_audit_table_rejects_sql_mutation(client, statement):
    _, engine = client
    with Session(engine) as db:
        added = event(db)
        event_id = added.id
        db.commit()
    with Session(engine) as db:
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()
        assert db.get(AuditEvent, event_id).outcome == 'success'


def test_postgresql_audit_table_rejects_truncate(client):
    _, engine = client
    if engine.dialect.name != 'postgresql':
        pytest.skip('TRUNCATE is a PostgreSQL operation')
    with Session(engine) as db:
        event(db)
        db.commit()
    with Session(engine) as db:
        with pytest.raises(DBAPIError):
            db.execute(text('TRUNCATE TABLE audit_events'))
        db.rollback()
        assert len(list(db.scalars(select(AuditEvent)))) == 1


def test_sqlite_replace_cannot_rewrite_an_event(client):
    _, engine = client
    if engine.dialect.name != 'sqlite':
        pytest.skip('INSERT OR REPLACE is a SQLite operation')
    with Session(engine) as db:
        original = event(db)
        event_id = original.id
        db.commit()
    with Session(engine) as db:
        with pytest.raises(DBAPIError):
            db.execute(text("""INSERT OR REPLACE INTO audit_events
                SELECT id, occurred_at, actor_id, organization_id, action, 'denied',
                correlation_id, target_id, details FROM audit_events WHERE id = :id"""), {'id': event_id})
        db.rollback()
        assert db.get(AuditEvent, event_id).outcome == 'success'


def test_migration_installs_the_same_append_only_guards(database_engine):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / 'alembic.ini'))
    config.set_main_option('script_location', str(backend / 'alembic'))
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0005')
        command.upgrade(config, '0006')
        connection.execute(AuditEvent.__table__.insert().values(
            id=str(uuid4()), occurred_at=datetime.now(timezone.utc),
            action='auth.login', outcome='success', correlation_id=str(uuid4()), details={}))
    statements = ["UPDATE audit_events SET outcome = 'denied'", 'DELETE FROM audit_events']
    if database_engine.dialect.name == 'postgresql':
        statements.append('TRUNCATE TABLE audit_events')
    else:
        statements.append("""INSERT OR REPLACE INTO audit_events
            SELECT id, occurred_at, actor_id, organization_id, action, 'denied',
            correlation_id, target_id, details FROM audit_events""")
    for statement in statements:
        with Session(database_engine) as db:
            with pytest.raises(DBAPIError):
                db.execute(text(statement))
            db.rollback()
            assert list(db.scalars(select(AuditEvent.outcome))) == ['success']


def test_audit_queries_require_authentication_and_authorized_org_role(client):
    c, engine = client
    assert c.get('/api/v1/auth/audit-events').status_code == 401
    assert c.get('/api/v1/organizations/' + str(uuid4()) + '/audit-events').status_code == 401
    owner = signed_in(c)
    org_id = organization(c)
    path = '/api/v1/organizations/' + org_id + '/audit-events'
    assert c.get(path).status_code == 200
    with TestClient(app, headers=HEADERS) as other:
        user_id = signed_in(other, 'audit-other@example.com')
        assert other.get(path).status_code == 404
        for role in ('viewer', 'member', 'admin'):
            with Session(engine) as db:
                membership = db.get(Membership, (org_id, user_id))
                if membership is None:
                    db.add(Membership(organization_id=org_id, user_id=user_id, role=role))
                else:
                    membership.role = role
                db.commit()
            assert other.get(path).status_code == (200 if role == 'admin' else 403)
        with Session(engine) as db:
            db.delete(db.get(Membership, (org_id, user_id)))
            db.commit()
        assert other.get(path).status_code == 404
    assert c.get(path + '?actor_id=' + owner).status_code == 200


def test_audit_scopes_do_not_expose_personal_other_tenant_or_anonymous_events(client):
    c, engine = client
    user_id = signed_in(c)
    org_id = organization(c)
    other_org = str(uuid4())
    other_user = str(uuid4())
    with Session(engine) as db:
        own_org = event(db, actor_id=user_id, organization_id=org_id)
        other_tenant = event(db, actor_id=user_id, organization_id=other_org)
        own_personal = event(db, actor_id=user_id, action='auth.logout')
        other_personal = event(db, actor_id=other_user, action='auth.login')
        anonymous = event(db, action='auth.login', outcome='failure')
        own_org_id, own_personal_id = own_org.id, own_personal.id
        excluded = {other_tenant.id, other_personal.id, anonymous.id}
        db.commit()
    org_rows = c.get('/api/v1/organizations/' + org_id + '/audit-events').json()['items']
    assert own_org_id in {row['id'] for row in org_rows}
    assert all(row['organization_id'] == org_id for row in org_rows)
    personal_rows = c.get('/api/v1/auth/audit-events').json()['items']
    assert own_personal_id in {row['id'] for row in personal_rows}
    assert all(row['actor_id'] == user_id and row['organization_id'] is None for row in personal_rows)
    assert not excluded.intersection({row['id'] for row in org_rows + personal_rows})
    assert c.get('/api/v1/auth/audit-events?actor_id=' + other_user).status_code == 422


def test_keyset_pages_are_tie_stable_and_cursor_is_scope_and_filter_bound(client):
    c, engine = client
    user_id = signed_in(c)
    org_id = organization(c)
    path = '/api/v1/organizations/' + org_id + '/audit-events'
    timestamp = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    expected = [str(UUID(int=index)) for index in (3, 2, 1)]
    with Session(engine) as db:
        for event_id in expected:
            event(db, actor_id=user_id, organization_id=org_id,
                action='organization.member.role_change', timestamp=timestamp, event_id=event_id)
        db.commit()
    query = {'action': 'organization.member.role_change', 'page_size': 1}
    first = c.get(path, params=query).json()
    assert [row['id'] for row in first['items']] == expected[:1]
    second = c.get(path, params={**query, 'cursor': first['next_cursor']}).json()
    assert [row['id'] for row in second['items']] == expected[1:2]
    third = c.get(path, params={**query, 'cursor': second['next_cursor']}).json()
    assert [row['id'] for row in third['items']] == expected[2:]
    assert third['next_cursor'] is None
    assert c.get(path, params={**query, 'cursor': first['next_cursor'][:-1] + 'x'}).status_code == 422
    assert c.get(path, params={'page_size': 1, 'cursor': first['next_cursor']}).status_code == 422
    second_org = organization(c)
    assert c.get('/api/v1/organizations/' + second_org + '/audit-events', params={**query, 'cursor': first['next_cursor']}).status_code == 422
    assert c.get('/api/v1/auth/audit-events', params={**query, 'cursor': first['next_cursor']}).status_code == 422


def test_filters_use_utc_bounds_and_reject_invalid_inputs(client):
    c, engine = client
    user_id = signed_in(c)
    org_id = organization(c)
    path = '/api/v1/organizations/' + org_id + '/audit-events'
    with Session(engine) as db:
        middle = event(db, actor_id=user_id, organization_id=org_id,
            action='organization.member.remove', outcome='denied',
            timestamp=datetime(2026, 11, 25, 12, tzinfo=timezone.utc))
        wanted = middle.id
        event(db, actor_id=user_id, organization_id=org_id, action='organization.member.remove',
            timestamp=datetime(2026, 11, 25, 11, tzinfo=timezone.utc))
        db.commit()
    response = c.get(path, params={'action': 'organization.member.remove', 'outcome': 'denied', 'actor_id': user_id,
        'since': '2026-11-25T13:00:00+01:00', 'until': '2026-11-25T13:00:00+01:00'})
    assert response.status_code == 200
    assert [row['id'] for row in response.json()['items']] == [wanted]
    for query in ({'page_size': 0}, {'page_size': 101}, {'outcome': 'secret'}, {'action': 'secret'},
        {'since': '2026-11-25T12:00:00'}, {'actor_id': 'not-a-uuid'},
        {'since': '2026-11-26T12:00:00Z', 'until': '2026-11-25T12:00:00Z'}, {'cursor': 'invalid'}):
        assert c.get(path, params=query).status_code == 422


def test_audit_api_has_no_mutation_routes_and_does_not_return_secrets(client):
    c, _ = client
    signed_in(c)
    org_id = organization(c)
    path = '/api/v1/organizations/' + org_id + '/audit-events'
    for method in ('POST', 'PATCH', 'DELETE'):
        assert c.request(method, path, json={'details': {'password': 'private'}}).status_code == 405
    response = c.get(path)
    assert response.status_code == 200 and response.headers['Cache-Control'] == 'no-store'
    assert PASSWORD not in response.text
    assert 'nexus_access' not in response.text and 'nexus_refresh' not in response.text
    assert 'audit-owner@example.com' not in response.text
