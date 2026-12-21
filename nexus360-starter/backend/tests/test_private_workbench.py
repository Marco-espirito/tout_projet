"""Private application tools/knowledge; provider responses here are synthetic."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.main import app
from app.memory.models import KnowledgeNote
from app.models import AuditEvent
from app.super_agent.models import Mission
from app.super_agent.service import now
from app.tools.models import Artifact, ToolAction
from app.tools.registry import authorize
from test_super_agent import ai_client, sign_in, create

BASE = '/api/v1'
H = {'X-Nexus-Request': '1'}


def successful(c, engine, **kwargs):
    response = create(c, **kwargs)
    assert response.status_code == 201, response.text
    result = response.json()
    with Session(engine) as db:
        row = db.get(Mission, result['id'])
        row.status, row.output = 'succeeded', 'Résultat synthétique <script>non exécuté</script>.'
        row.finished_at = now()
        db.commit()
    return result['id']


def prepare(c, mid):
    return c.post(BASE + '/tools/actions', json={'tool_key': 'mission.report', 'mission_id': mid})


def decide(c, action, verb='approve', **kwargs):
    return c.post(BASE + '/tools/actions/' + action['id'] + '/' + verb,
        json={'fingerprint': action['fingerprint'], **kwargs})


def note(c, title='Projet repere', content='Objectif repere : apprendre SQL.'):
    response = c.post(BASE + '/memory/notes', json={'title': title, 'content': content})
    assert response.status_code == 201, response.text
    return response.json()


def mutate(c, row, verb, **body):
    return c.post(BASE + '/memory/notes/' + row['id'] + '/' + verb,
        json={'expected_hash': row['content_hash'], **body})


def test_report_exact_approval_idempotency_private_download(ai_client):
    c, engine, *_ = ai_client
    sign_in(c)
    mid = successful(c, engine)
    action = prepare(c, mid).json()
    assert action['status'] == 'pending' and action['artifact_id'] is None
    assert prepare(c, mid).json()['id'] == action['id']
    assert c.get(BASE + '/tools/artifacts').json()['items'] == []
    assert decide(c, action, fingerprint='0' * 64).status_code == 409
    assert decide(c, action, principal='super_agent').status_code == 422
    executed = decide(c, action).json()
    assert executed['status'] == 'executed'
    assert decide(c, action).json()['artifact_id'] == executed['artifact_id']
    assert decide(c, action, 'reject').status_code == 409
    download = BASE + '/tools/artifacts/' + executed['artifact_id'] + '/download'
    artifact = c.get(download)
    assert artifact.text == action['preview']
    assert artifact.headers['content-type'].startswith('text/plain')
    assert artifact.headers['content-disposition'].startswith('attachment;')
    assert artifact.headers['x-content-type-options'] == 'nosniff'
    with TestClient(app, headers=H) as other:
        sign_in(other, 'other-report@example.com')
        assert other.get(download).status_code == 404
        assert other.get(BASE + '/tools/actions/' + action['id']).status_code == 404
        assert decide(other, action).status_code == 404
        assert prepare(other, mid).status_code == 404
        assert other.get(BASE + '/tools/artifacts').json()['items'] == []
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Artifact)) == 1
        events = db.scalars(select(AuditEvent).where(AuditEvent.action.like('tool.%'))).all()
        assert sorted(event.action for event in events) == ['tool.action.execute', 'tool.action.request']
        assert all(event.details == {} for event in events)


@pytest.mark.parametrize('principal', ['super_agent', 'developer', 'quality_control', 'unknown'])
def test_profiles_have_no_tool_permissions(principal):
    with pytest.raises(HTTPException) as error:
        authorize('mission.report', principal=principal)
    assert error.value.status_code == 403
    with pytest.raises(HTTPException):
        authorize('shell.execute')


@pytest.mark.parametrize('case', ['expired', 'changed_source', 'changed_preview', 'rejected'])
def test_report_refuses_unreviewed_or_expired_content(ai_client, case):
    c, engine, *_ = ai_client
    sign_in(c)
    mid = successful(c, engine)
    action = prepare(c, mid).json()
    with Session(engine) as db:
        row = db.get(ToolAction, action['id'])
        if case == 'expired':
            row.expires_at = now() - timedelta(seconds=1)
        elif case == 'changed_source':
            db.get(Mission, mid).output = 'Changed after preview'
        elif case == 'changed_preview':
            row.preview = 'Changed preview'
        db.commit()
    if case == 'rejected':
        assert decide(c, action, 'reject').json()['status'] == 'rejected'
    assert decide(c, action).status_code == 409
    assert c.get(BASE + '/tools/artifacts').json()['items'] == []


def test_report_audit_failure_rolls_back_artifact(ai_client, monkeypatch):
    c, engine, *_ = ai_client
    sign_in(c)
    action = prepare(c, successful(c, engine)).json()
    from app.tools import service
    def fail(*args, **kwargs):
        raise RuntimeError('Synthetic audit storage failure')
    monkeypatch.setattr(service, 'record_event', fail)
    with pytest.raises(RuntimeError):
        decide(c, action)
    with Session(engine) as db:
        assert db.get(ToolAction, action['id']).status == 'pending'
        assert db.scalar(select(func.count()).select_from(Artifact)) == 0


def test_report_concurrent_approval_creates_one_artifact(ai_client):
    c, engine, *_ = ai_client
    if engine.dialect.name != 'postgresql':
        pytest.skip('PostgreSQL transaction locks required')
    owner = sign_in(c)
    action = prepare(c, successful(c, engine)).json()
    barrier = Barrier(2)
    from app.tools.service import decide as decide_service
    def approve():
        with Session(engine) as db:
            barrier.wait(timeout=10)
            return decide_service(db, None, owner, action['id'], action['fingerprint'], True).artifact_id
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: approve(), range(2)))
    assert ids[0] == ids[1]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Artifact)) == 1
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == 'tool.action.execute')) == 1


def test_note_lifecycle_confirmation_stale_edits_and_archive(ai_client):
    c, engine, *_ = ai_client
    sign_in(c)
    row = note(c)
    path = BASE + '/memory/notes/' + row['id']
    assert row['confirmed_hash'] is None
    confirmed = mutate(c, row, 'confirm').json()
    assert confirmed['confirmed_hash'] == row['content_hash']
    changed = c.patch(path, json={'title': row['title'], 'content': 'Nouveau repere.', 'expected_hash': row['content_hash']}).json()
    assert changed['confirmed_hash'] is None and changed['content_hash'] != row['content_hash']
    assert mutate(c, row, 'confirm').status_code == 409
    assert c.patch(path, json={'title': 'stale', 'content': 'stale', 'expected_hash': row['content_hash']}).status_code == 409
    assert mutate(c, changed, 'confirm').status_code == 200
    assert mutate(c, changed, 'archive', archived='false').status_code == 422
    assert mutate(c, changed, 'archive', archived=True).status_code == 200
    assert c.get(BASE + '/memory/notes?q=repere').json()['items'] == []
    assert mutate(c, changed, 'confirm').status_code == 409
    assert len(c.get(BASE + '/memory/notes?archived=true').json()['items']) == 1
    assert mutate(c, changed, 'archive', archived=False).status_code == 200
    assert len(c.get(BASE + '/memory/notes?q=repere').json()['items']) == 1
    with Session(engine) as db:
        assert all(event.details == {} for event in db.scalars(select(AuditEvent).where(AuditEvent.action.like('memory.%'))))


def test_context_only_confirmed_owned_notes_immutable_snapshot(ai_client):
    c, engine, settings, provider = ai_client
    sign_in(c)
    row = note(c)
    assert create(c, context_query='repere').status_code == 409
    assert mutate(c, row, 'confirm').status_code == 200
    response = create(c, context_query='repere')
    assert response.status_code == 201, response.text
    mission = response.json()
    assert len(mission['context_sources']) == 1
    assert mission['context_sources'][0]['content_hash'] == row['content_hash']
    assert '[S1]' in mission['prompt'] and row['content'] in mission['prompt']
    assert c.patch(BASE + '/memory/notes/' + row['id'], json={'title':'Changed','content':'New content','expected_hash':row['content_hash']}).status_code == 200
    assert c.get(BASE + '/super-agent/missions/' + mission['id']).json()['context_sources'] == mission['context_sources']
    assert create(c, context_sources=mission['context_sources']).status_code == 422
    with TestClient(app, headers=H) as other:
        sign_in(other, 'other-memory@example.com')
        assert create(other, context_query='repere').status_code == 409
        assert other.get(BASE + '/memory/notes/' + row['id']).status_code == 404
        assert mutate(other, row, 'confirm').status_code == 404
        assert other.get(BASE + '/memory/notes').json()['items'] == []


def test_import_mission_stays_draft_and_private(ai_client):
    c, engine, *_ = ai_client
    sign_in(c)
    mid = successful(c, engine)
    row = c.post(BASE + '/memory/notes/from-mission', json={'mission_id': mid}).json()
    assert row['origin'] == 'mission' and row['confirmed_hash'] is None
    assert row['source_mission_id'] == mid
    with TestClient(app, headers=H) as other:
        sign_in(other, 'other-import@example.com')
        assert other.post(BASE + '/memory/notes/from-mission', json={'mission_id':mid}).status_code == 404


def test_workbench_auth_csrf_and_validation(client):
    c, engine = client
    for url in ['/tools/catalog', '/tools/artifacts', '/memory/notes', '/system/resources']:
        assert c.get(BASE + url).status_code == 401
    sign_in(c)
    c.headers.pop('X-Nexus-Request')
    assert c.post(BASE + '/memory/notes', json={'title':'test','content':'test'}).status_code == 403
    assert c.post(BASE + '/tools/actions', json={'tool_key':'mission.report','mission_id':str(uuid4())}).status_code == 403
    c.headers.update(H)
    assert c.get(BASE + '/memory/notes?q=!!!').status_code == 422
    assert c.get(BASE + '/memory/notes?limit=500').status_code == 422
    assert c.post(BASE + '/memory/notes', json={'title':'test','content':'test','confirmed':True}).status_code == 422
    assert c.post(BASE + '/tools/actions', json={'tool_key':'shell.execute','mission_id':str(uuid4())}).status_code == 422


def test_runtime_metrics_auth_scope_and_missing_measurements(client, monkeypatch):
    c, _ = client
    sign_in(c)
    from app import monitoring
    data = {'/proc/self/status':'VmRSS:\t1234 kB\n', '/sys/fs/cgroup/memory.current':'456789',
        '/sys/fs/cgroup/memory.max':'max', '/sys/fs/cgroup/cpu.max':'200000 100000'}
    monkeypatch.setattr(monitoring, 'read_metric', lambda path:data.get(path))
    monkeypatch.setattr(monitoring, 'sampler', monitoring.RuntimeSampler())
    result = c.get(BASE + '/system/resources').json()
    assert result['process_rss_bytes'] == 1234 * 1024
    assert result['cgroup_memory_limit_bytes'] is None and result['cgroup_cpu_limit_cores'] == 2
    assert result['host_windows_measured'] is False and result['ollama_memory_measured'] is False
    assert result['queue'] == {'pending':0,'running':0}
    monkeypatch.setattr(monitoring, 'read_metric', lambda path:None)
    sample = monitoring.RuntimeSampler().sample()
    assert sample['process_rss_bytes'] is None and sample['cgroup_memory_bytes'] is None
    for value in [None, 'max', '-1', 'invalid']:
        assert monitoring.positive_int(value) is None


def test_memory_admission_limit_and_failed_audit_are_atomic(ai_client, monkeypatch):
    c, engine, *_ = ai_client
    owner = sign_in(c)
    from app.memory import service
    with Session(engine) as db:
        db.add_all([KnowledgeNote(owner_id=owner,title=f'Note {i}',content='test',
            origin='user',content_hash=service.note_hash(f'Note {i}','test')) for i in range(100)])
        db.commit()
    assert c.post(BASE + '/memory/notes',json={'title':'Over budget','content':'test'}).status_code == 429
    row = c.get(BASE + '/memory/notes').json()['items'][0]
    def fail(*args, **kwargs):
        raise RuntimeError('Synthetic audit failure')
    monkeypatch.setattr(service, 'record_event', fail)
    with pytest.raises(RuntimeError):
        mutate(c, row, 'confirm')
    with Session(engine) as db:
        assert db.get(KnowledgeNote,row['id']).confirmed_hash is None


def test_context_excludes_archived_notes_and_enforces_combined_budget(ai_client):
    c, engine, *_ = ai_client
    sign_in(c)
    row = note(c)
    mutate(c,row,'confirm').raise_for_status()
    assert create(c,prompt='p'*5999,context_query='repere').status_code == 422
    mutate(c,row,'archive',archived=True).raise_for_status()
    assert create(c,context_query='repere').status_code == 409
    mutate(c,row,'archive',archived=False).raise_for_status()
    response=create(c,prompt='Analyse le contexte.',execution_mode='orchestrated',context_query='repere')
    assert response.status_code == 201 and response.json()['context_sources'][0]['label'] == 'S1'


def test_migration_0011_preserves_audit_and_its_immutability(database_engine):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    config=Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    config.set_main_option('script_location',str(Path(__file__).resolve().parents[1] / 'alembic'))
    with database_engine.begin() as connection:
        config.attributes['connection']=connection
        command.upgrade(config,'0010')
        owner,event_id=str(uuid4()),str(uuid4())
        connection.execute(text("INSERT INTO users (id,email,password_hash) VALUES (:id,'migration-workbench@example.com','test-hash')"),{'id':owner})
        connection.execute(text("INSERT INTO audit_events (id,occurred_at,actor_id,action,outcome,correlation_id,details) VALUES (:id,CURRENT_TIMESTAMP,:owner,'auth.login','success',:correlation,:details)"),
            {'id':event_id,'owner':owner,'correlation':str(uuid4()),'details':'{}'})
        before=connection.execute(text('SELECT * FROM audit_events')).all()
        command.upgrade(config,'head')
        assert connection.execute(text('SELECT * FROM audit_events')).all() == before
        for statement in ['UPDATE audit_events SET outcome=\'failure\'', 'DELETE FROM audit_events']:
            with pytest.raises(DBAPIError), connection.begin_nested():
                connection.execute(text(statement))
