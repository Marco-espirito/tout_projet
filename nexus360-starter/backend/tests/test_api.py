from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db import Base
from app.main import app
from app.models import User, Workspace
import pytest

HEADERS={'X-Nexus-Request':'1'}
PASSWORD='Long-test-password-123'
def sign_in(c,email='one@example.com'):
    body={'email':email,'password':PASSWORD}
    assert c.post('/api/v1/auth/register',json=body).status_code==201
    assert c.post('/api/v1/auth/login',json=body).status_code==200

def test_health(client):
    c,_=client
    assert c.get('/api/v1/health/live').json()['status']=='ok'
    assert c.get('/api/v1/health/ready').json()['database']=='connected'

def test_unauthenticated(client):
    c,_=client
    assert c.get('/api/v1/workspaces').status_code==401
    assert c.post('/api/v1/workspaces',json={'name':'test'}).status_code==401

def test_register_login_and_hash(client):
    c,engine=client
    sign_in(c)
    assert c.get('/api/v1/auth/me').json()['email']=='one@example.com'
    with Session(engine) as db:
        assert db.scalar(select(User)).password_hash.startswith('$argon2id$')
    assert c.post('/api/v1/auth/register',json={'email':'one@example.com','password':PASSWORD}).status_code==409
    assert c.post('/api/v1/auth/login',json={'email':'one@example.com','password':'incorrect-123456'}).status_code==401


def test_duplicate_registration_preserves_existing_credentials(client):
    c, _ = client
    sign_in(c)
    assert c.post('/api/v1/auth/logout').status_code == 200
    duplicate = c.post('/api/v1/auth/register', json={
        'email': 'one@example.com', 'password': 'Different-test-password-456',
    })
    assert duplicate.status_code == 409
    assert c.get('/api/v1/auth/me').status_code == 401
    assert c.post('/api/v1/auth/login', json={
        'email': 'one@example.com', 'password': PASSWORD,
    }).status_code == 200


def test_isolation_and_legacy(client):
    c,engine=client
    with Session(engine) as db:
        db.add(Workspace(name='legacy'));db.commit()
    sign_in(c)
    assert c.get('/api/v1/workspaces').json()==[]
    r=c.post('/api/v1/workspaces',json={'name':' NEXUS AI '})
    assert r.status_code==201 and r.json()['name']=='NEXUS AI'
    assert c.get('/api/v1/workspaces').json()==[r.json()]
    with TestClient(app,headers=HEADERS) as other:
        sign_in(other,'two@example.com')
        assert other.get('/api/v1/workspaces').json()==[]

def test_refresh_rotation_and_logout(client):
    c,_=client
    sign_in(c)
    old=c.cookies.get('nexus_refresh')
    access=c.cookies.get('nexus_access')
    assert c.post('/api/v1/auth/refresh').status_code==200
    assert c.cookies.get('nexus_refresh')!=old
    with TestClient(app,headers=HEADERS) as attacker:
        attacker.cookies.set('nexus_refresh',old)
        assert attacker.post('/api/v1/auth/refresh').status_code==409
    assert c.post('/api/v1/auth/logout').status_code==200
    assert c.get('/api/v1/auth/me').status_code==401
    with TestClient(app,headers=HEADERS) as attacker:
        attacker.cookies.set('nexus_access',access)
        assert attacker.get('/api/v1/auth/me').status_code==401

def test_csrf(client):
    c,_=client
    assert c.post('/api/v1/auth/register',headers={'X-Nexus-Request':''},json={'email':'one@example.com','password':PASSWORD}).status_code==403

@pytest.mark.parametrize('name',['',' ','a','x'*101])
def test_invalid_name(client,name):
    c,_=client
    sign_in(c)
    assert c.post('/api/v1/workspaces',json={'name':name}).status_code==422


def test_organization_roles_and_isolation(client):
    c,_=client
    sign_in(c)
    base='/api/v1/organizations'
    o=c.post(base,json={'name':'Company A'}).json()
    p=base+'/'+o['id']
    assert o['role']=='owner'
    assert c.post(p+'/workspaces',json={'name':'Shared A'}).status_code==201
    assert c.get('/api/v1/workspaces').json()==[]
    invitation=c.post(p+'/invitations',json={'email':'two@example.com','role':'viewer'}).json()['token']
    with TestClient(app,headers=HEADERS) as other:
        sign_in(other,'two@example.com')
        assert other.get(p+'/workspaces').status_code==404
        assert other.get(base).json()==[]
        assert other.post(base+'/accept-invitation',json={'token':invitation}).status_code==200
        assert other.post(base+'/accept-invitation',json={'token':invitation}).status_code==404
        assert other.get(p+'/workspaces').json()[0]['name']=='Shared A'
        assert other.post(p+'/workspaces',json={'name':'Forbidden'}).status_code==403
        uid=other.get('/api/v1/auth/me').json()['id']
        assert other.patch(p+'/members/'+uid,json={'role':'admin'}).status_code==403
        assert c.patch(p+'/members/'+uid,json={'role':'member'}).status_code==200
        assert other.post(p+'/workspaces',json={'name':'Allowed'}).status_code==201
        assert c.delete(p+'/members/'+uid).status_code==200
        assert other.get(p+'/workspaces').status_code==404
    owner=c.get('/api/v1/auth/me').json()['id']
    assert c.delete(p+'/members/'+owner).status_code==403
    assert c.patch(p+'/members/'+owner,json={'role':'viewer'}).status_code==403


def test_invitation_email_and_admin_limits(client):
    c,_=client;sign_in(c)
    base='/api/v1/organizations';p=base+'/'+c.post(base,json={'name':'Company B'}).json()['id']
    token=c.post(p+'/invitations',json={'email':'admin@example.com','role':'admin'}).json()['token']
    with TestClient(app,headers=HEADERS) as other:
        sign_in(other,'wrong@example.com')
        assert other.post(base+'/accept-invitation',json={'token':token}).status_code==404
    with TestClient(app,headers=HEADERS) as admin:
        sign_in(admin,'admin@example.com')
        assert admin.post(base+'/accept-invitation',json={'token':token}).status_code==200
        assert admin.post(p+'/invitations',json={'email':'x@example.com','role':'admin'}).status_code==403
        assert admin.post(p+'/invitations',json={'email':'x@example.com','role':'member'}).status_code==201
        assert admin.get(p+'/members').status_code==200
        assert admin.post(p+'/workspaces',headers={'X-Nexus-Request':''},json={'name':'Denied'}).status_code==403


def test_admin_demotion_revokes_invitation(client):
    c,_=client;sign_in(c)
    base='/api/v1/organizations';p=base+'/'+c.post(base,json={'name':'Company C'}).json()['id']
    t=c.post(p+'/invitations',json={'email':'admin@example.com','role':'admin'}).json()['token']
    with TestClient(app,headers=HEADERS) as admin:
        sign_in(admin,'admin@example.com');assert admin.post(base+'/accept-invitation',json={'token':t}).status_code==200
        uid=admin.get('/api/v1/auth/me').json()['id']
        pending=admin.post(p+'/invitations',json={'email':'new@example.com','role':'member'}).json()['token']
        assert c.patch(p+'/members/'+uid,json={'role':'viewer'}).status_code==200
    with TestClient(app,headers=HEADERS) as new:
        sign_in(new,'new@example.com')
        assert new.post(base+'/accept-invitation',json={'token':pending}).status_code==404


def test_validation_does_not_echo_credentials(client):
    c, _ = client
    secret = 'tiny-secret'
    response = c.post('/api/v1/auth/register', json={'email': 'one@example.com', 'password': secret})
    assert response.status_code == 422
    assert secret not in response.text


def test_private_responses_are_not_cached(client):
    c, _ = client
    sign_in(c)
    for path in ('/api/v1/workspaces', '/api/v1/organizations'):
        assert c.get(path).headers.get('cache-control') == 'no-store'


def test_migrations_preserve_legacy_and_identity(database_engine):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import text

    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'alembic'))
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0001')
        connection.execute(text("INSERT INTO workspaces (id, name) VALUES ('legacy', 'espirito')"))
        command.upgrade(config, '0002')
        connection.execute(text("INSERT INTO users (id, email, password_hash) VALUES ('existing', 'existing@example.com', 'test-hash')"))
        connection.execute(text("INSERT INTO workspaces (id, name, owner_id) VALUES ('private', 'Private', 'existing')"))
        command.upgrade(config, '0003')
        connection.execute(text("INSERT INTO login_sessions (id, user_id, refresh_hash, expires_at) VALUES ('existing-session', 'existing', :refresh_hash, :expires_at)"), {'refresh_hash': 'f' * 64, 'expires_at': '2030-01-01 00:00:00+00:00'})
        command.upgrade(config, 'head')
        assert connection.scalar(text('SELECT version_num FROM alembic_version')) == '0015'
        assert connection.execute(text('SELECT name, owner_id FROM workspaces ORDER BY id')).all() == [('espirito', None), ('Private', 'existing')]
        assert connection.scalar(text('SELECT count(*) FROM users')) == 1
        assert connection.scalar(text("SELECT refresh_hash FROM login_sessions WHERE id = 'existing-session'")) == 'f' * 64
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_invitation_expiry_and_member_list_permissions(client):
    from datetime import timedelta
    from app.auth import digest, now
    from app.models import Invitation

    c, engine = client
    sign_in(c)
    base = '/api/v1/organizations'
    path = base + '/' + c.post(base, json={'name': 'Permissions'}).json()['id']
    def invite(email):
        return c.post(path + '/invitations', json={'email': email, 'role': 'member'}).json()['token']
    expired = invite('member@example.com')
    with Session(engine) as db:
        inv = db.scalar(select(Invitation).where(Invitation.token_hash == digest(expired)))
        inv.expires_at = now() - timedelta(seconds=1)
        db.commit()
    valid = invite('member@example.com')
    with TestClient(app, headers=HEADERS) as member:
        sign_in(member, 'member@example.com')
        assert member.post(base + '/accept-invitation', json={'token': expired}).status_code == 404
        assert member.post(base + '/accept-invitation', json={'token': valid}).status_code == 200
        assert member.get(path + '/members').status_code == 403
        assert member.post(path + '/invitations', json={'email': 'other@example.com'}).status_code == 403


def test_concurrent_invitation_consumption(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    c, engine = client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Row locking requires PostgreSQL')
    sign_in(c)
    base = '/api/v1/organizations'
    org_id = c.post(base, json={'name': 'Concurrent'}).json()['id']
    token = c.post(base + '/' + org_id + '/invitations', json={'email': 'member@example.com'}).json()['token']
    with TestClient(app, headers=HEADERS) as member:
        sign_in(member, 'member@example.com')
        access = member.cookies.get('nexus_access')
    barrier = Barrier(2)
    def accept_once(_):
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_access', access)
            barrier.wait(timeout=10)
            return requester.post(base + '/accept-invitation', json={'token': token}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(accept_once, range(2))) == [200, 404]


def test_concurrent_refresh_rotation(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    c, engine = client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Concurrent updates require PostgreSQL')
    sign_in(c)
    token = c.cookies.get('nexus_refresh')
    barrier = Barrier(2)
    def refresh_once(_):
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_refresh', token)
            barrier.wait(timeout=10)
            return requester.post('/api/v1/auth/refresh').status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(refresh_once, range(2))) == [200, 409]
