import json
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app import auth, organizations
from app.main import app
from app.models import AuditEvent, ConsumedRefreshToken, LoginSession, Organization, User
import pytest

HEADERS = {'X-Nexus-Request': '1'}
PASSWORD = 'Audit-test-password-12345'


def sign_in(c, email='audit-owner@example.com'):
    body = {'email': email, 'password': PASSWORD}
    assert c.post('/api/v1/auth/register', json=body).status_code == 201
    assert c.post('/api/v1/auth/login', json=body).status_code == 200
    return c.get('/api/v1/auth/me').json()['id']


def test_login_failures_are_global_and_never_contain_credentials(client):
    c, engine = client
    user_id = sign_in(c)
    secret = 'Wrong-audit-password-12345'
    response = c.post('/api/v1/auth/login', json={'email': 'audit-owner@example.com', 'password': secret},
        headers={'X-Correlation-ID': 'untrusted-secret-value'})
    assert response.status_code == 401
    correlation = response.headers['X-Correlation-ID']
    assert str(UUID(correlation)) == correlation
    assert correlation != 'untrusted-secret-value'
    with Session(engine) as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.correlation_id == correlation))
        assert event.action == 'auth.login' and event.outcome == 'failure'
        assert event.actor_id is None and event.organization_id is None
        serialized = json.dumps({column.name: str(getattr(event, column.name)) for column in AuditEvent.__table__.columns})
        for value in (secret, PASSWORD, 'audit-owner@example.com', 'untrusted-secret-value'):
            assert value not in serialized
    personal = c.get('/api/v1/auth/audit-events').json()['items']
    assert personal and all(row['actor_id'] == user_id and row['organization_id'] is None for row in personal)
    assert correlation not in {row['correlation_id'] for row in personal}


def test_tenant_mutations_are_audited_without_names_emails_or_invitation_tokens(client):
    c, engine = client
    owner_id = sign_in(c)
    created = c.post('/api/v1/organizations', json={'name': 'CONFIDENTIAL-ORG-NAME'})
    org_id = created.json()['id']
    base = '/api/v1/organizations/' + org_id
    workspace = c.post(base + '/workspaces', json={'name': 'CONFIDENTIAL-WORKSPACE-NAME'})
    invitation = c.post(base + '/invitations', json={'email': 'audit-member@example.com', 'role': 'viewer'})
    token = invitation.json()['token']
    with TestClient(app, headers=HEADERS) as member:
        member_id = sign_in(member, 'audit-member@example.com')
        accepted = member.post('/api/v1/organizations/accept-invitation', json={'token': token})
        assert accepted.status_code == 200
        assert member.post(base + '/workspaces', json={'name': 'DENIED-NAME-SECRET'}).status_code == 403
        assert c.patch(base + '/members/' + member_id, json={'role': 'member'}).status_code == 200
        assert c.delete(base + '/members/' + member_id).status_code == 200
    response = c.get(base + '/audit-events')
    assert response.status_code == 200
    rows = response.json()['items']
    actions = {(row['action'], row['outcome']) for row in rows}
    assert actions >= {
        ('organization.create', 'success'), ('organization.workspace.create', 'success'),
        ('organization.workspace.create', 'denied'), ('organization.invitation.create', 'success'),
        ('organization.invitation.accept', 'success'), ('organization.member.role_change', 'success'),
        ('organization.member.remove', 'success'),
    }
    assert all(row['organization_id'] == org_id for row in rows)
    assert any(row['correlation_id'] == created.headers['X-Correlation-ID'] for row in rows)
    assert any(row['correlation_id'] == workspace.headers['X-Correlation-ID'] for row in rows)
    changed = next(row for row in rows if row['action'] == 'organization.member.role_change')
    assert changed['details'] == {'role': 'member', 'previous_role': 'viewer'}
    content = json.dumps(rows)
    for secret in (token, auth.digest(token), PASSWORD, 'audit-member@example.com', 'CONFIDENTIAL-ORG-NAME', 'CONFIDENTIAL-WORKSPACE-NAME', 'DENIED-NAME-SECRET'):
        assert secret not in content
    assert all(row['organization_id'] is None for row in c.get('/api/v1/auth/audit-events').json()['items'])


def test_outsider_denial_does_not_pollute_victim_organization_log(client):
    owner, engine = client
    sign_in(owner)
    org_id = owner.post('/api/v1/organizations', json={'name': 'Victim organization'}).json()['id']
    base = '/api/v1/organizations/' + org_id
    with TestClient(app, headers=HEADERS) as outsider:
        outsider_id = sign_in(outsider, 'audit-outsider@example.com')
        denied = outsider.post(base + '/workspaces', json={'name': 'Blocked request'})
        assert denied.status_code == 404
        personal = outsider.get('/api/v1/auth/audit-events').json()['items']
        assert any(row['action'] == 'organization.workspace.create' and row['outcome'] == 'denied' for row in personal)
    with Session(engine) as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.correlation_id == denied.headers['X-Correlation-ID']))
        assert event.actor_id == outsider_id and event.organization_id is None
    victim_rows = owner.get(base + '/audit-events').json()['items']
    assert denied.headers['X-Correlation-ID'] not in {row['correlation_id'] for row in victim_rows}


def test_malformed_url_identifiers_are_not_saved_as_audit_data(client):
    c, engine = client
    sign_in(c)
    org_id = c.post('/api/v1/organizations', json={'name': 'Safe IDs'}).json()['id']
    value = 'do-not-record-this-secret'
    response = c.delete('/api/v1/organizations/' + org_id + '/members/' + value)
    assert response.status_code == 404
    with Session(engine) as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.correlation_id == response.headers['X-Correlation-ID']))
        assert event.target_id is None
        assert value not in json.dumps(event.details)


def test_failed_audit_write_rolls_back_the_business_mutation(client, monkeypatch):
    c, engine = client
    sign_in(c)
    original = organizations.record_event
    with Session(engine) as db:
        before = db.scalar(select(func.count()).select_from(AuditEvent))
    def unavailable(*args, **kwargs):
        original(*args, **kwargs)
        raise SQLAlchemyError('private connection information must not be returned')
    monkeypatch.setattr(organizations, 'record_event', unavailable)
    response = c.post('/api/v1/organizations', json={'name': 'Must roll back'})
    assert response.status_code == 503
    assert 'private connection information' not in response.text
    assert response.headers['Cache-Control'] == 'no-store'
    assert str(UUID(response.headers['X-Correlation-ID']))
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Organization)) == 0
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == before


def test_replay_revocation_and_audit_commit_together_before_401(client):
    c, engine = client
    user_id = sign_in(c)
    old = c.cookies.get('nexus_refresh')
    assert c.post('/api/v1/auth/refresh').status_code == 200
    with Session(engine) as db:
        history = db.get(ConsumedRefreshToken, auth.digest(old))
        history.consumed_at = auth.now() - timedelta(seconds=auth.REFRESH_RACE_SECONDS + 1)
        family_id = history.session_id
        db.commit()
    with TestClient(app, headers=HEADERS) as attacker:
        attacker.cookies.set('nexus_refresh', old)
        response = attacker.post('/api/v1/auth/refresh')
        assert response.status_code == 401
    with Session(engine) as db:
        assert db.get(LoginSession, family_id).revoked_at is not None
        event = db.scalar(select(AuditEvent).where(AuditEvent.correlation_id == response.headers['X-Correlation-ID']))
        assert event.action == 'auth.refresh_replay' and event.outcome == 'denied'
        assert event.actor_id == user_id and event.target_id == user_id
        assert family_id not in json.dumps(event.details)


def test_private_workspace_and_logout_are_personal_events(client):
    c, engine = client
    user_id = sign_in(c)
    created = c.post('/api/v1/workspaces', json={'name': 'Private name excluded'})
    assert created.status_code == 201
    response = c.post('/api/v1/auth/logout')
    assert response.status_code == 200
    with Session(engine) as db:
        rows = list(db.scalars(select(AuditEvent).where(AuditEvent.actor_id == user_id)))
        assert {row.action for row in rows} >= {'auth.register', 'auth.login', 'workspace.create', 'auth.logout'}
        assert all(row.organization_id is None for row in rows)
        logged_out = next(row for row in rows if row.action == 'auth.logout')
        assert logged_out.correlation_id == response.headers['X-Correlation-ID']


@pytest.mark.parametrize('operation', ['logout', 'refresh'])
def test_audit_failure_does_not_restore_a_session_being_revoked(client, monkeypatch, operation, caplog):
    c, engine = client
    sign_in(c)
    old = c.cookies.get('nexus_refresh')
    if operation == 'refresh':
        assert c.post('/api/v1/auth/refresh').status_code == 200
        with Session(engine) as db:
            history = db.get(ConsumedRefreshToken, auth.digest(old))
            history.consumed_at = auth.now() - timedelta(seconds=auth.REFRESH_RACE_SECONDS + 1)
            db.commit()
    def unavailable(*args, **kwargs):
        raise SQLAlchemyError('secret audit storage credentials')
    monkeypatch.setattr(auth, 'record_event', unavailable)
    with TestClient(app, headers=HEADERS) as requester:
        requester.cookies.set('nexus_refresh', old)
        response = requester.post('/api/v1/auth/' + operation)
        assert response.status_code == 503
        assert 'secret audit storage credentials' not in response.text
    with Session(engine) as db:
        assert db.scalar(select(LoginSession.revoked_at)) is not None
    assert c.get('/api/v1/auth/me').status_code == 401
    assert 'Security event storage unavailable during session revocation' in caplog.text
    assert 'secret audit storage credentials' not in caplog.text
