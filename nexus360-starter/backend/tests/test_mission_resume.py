"""Controlled provider fixtures for checkpoint recovery; no real inference here."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from app.super_agent import worker
from app.super_agent.models import Mission, MissionStep
from app.super_agent.routes import provider_dependency
from test_orchestration import (APPROVE, REJECT, PLAN, ScriptedProvider,
    orchestration_client, create, run)

ANSWERS = [json.dumps(PLAN), 'Première analyse.', 'Seconde analyse.', APPROVE, 'Synthèse.']
HEADERS = {'X-Nexus-Request': '1'}


class InterruptProvider(ScriptedProvider):
    def __init__(self, completed, answers=ANSWERS):
        super().__init__(answers)
        self.completed = completed
        self.blocked = asyncio.Event()

    async def stream(self, **kwargs):
        if len(self.calls) == self.completed:
            self.blocked.set()
            await asyncio.Event().wait()
        async for chunk in super().stream(**kwargs):
            yield chunk


def interrupt_run(engine, settings, provider):
    async def exercise():
        task = asyncio.create_task(worker.run_once(provider=provider, settings=settings,
            session_factory=sessionmaker(bind=engine)))
        try:
            await asyncio.wait_for(provider.blocked.wait(), timeout=10)
        finally:
            task.cancel()
        await task
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(exercise())


def interrupted(fixture, completed=2, answers=ANSWERS):
    c, engine, settings = fixture
    mid = create(c)
    interrupt_run(engine, settings, InterruptProvider(completed, answers))
    assert c.get('/api/v1/super-agent/missions/' + mid).json()['error_code'] == 'interrupted'
    return mid


def url(mid):
    return '/api/v1/super-agent/missions/' + mid


def test_resume_preserves_original_context_after_note_archive(orchestration_client):
    c, engine, settings = orchestration_client
    response=c.post('/api/v1/memory/notes',json={'title':'Repere SQL','content':'Début général. '*100+'Le repere porte sur SQL.'})
    response.raise_for_status();note=response.json()
    c.post('/api/v1/memory/notes/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).raise_for_status()
    response=c.post('/api/v1/super-agent/missions',json={'prompt':'Analyse la source.',
        'execution_mode':'orchestrated','context_query':'repere'})
    response.raise_for_status();source=response.json()
    assert source['context_sources'][0]['excerpt_start']>350
    interrupt_run(engine,settings,InterruptProvider(2))
    c.post('/api/v1/memory/notes/'+note['id']+'/archive',json={'expected_hash':note['content_hash'],'archived':True}).raise_for_status()
    response=c.post(url(source['id'])+'/resume');response.raise_for_status();child=response.json()
    assert child['context_sources']==source['context_sources'] and child['prompt']==source['prompt']
    provider=ScriptedProvider(ANSWERS[2:]);run(engine,settings,provider)
    assert c.get(url(child['id'])).json()['status']=='succeeded' and len(provider.calls)==3


@pytest.mark.parametrize('completed', [1, 2, 3, 4])
def test_resume_reuses_verified_prefix_without_repeating_inferences(orchestration_client, completed):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client, completed)
    before = c.get(url(source) + '/steps').json()['items']
    response = c.post(url(source) + '/resume')
    assert response.status_code == 201
    child = response.json()
    assert child['id'] != source and child['resume_of_id'] == source and child['resume_depth'] == 1
    copied = c.get(url(child['id']) + '/steps').json()['items']
    assert [row['reused_from_step_id'] for row in copied] == [row['id'] for row in before[:completed]]
    provider = ScriptedProvider(ANSWERS[completed:])
    run(engine, settings, provider)
    result = c.get(url(child['id'])).json()
    assert result['status'] == 'succeeded' and result['output'] == ANSWERS[-1]
    assert len(provider.calls) == len(ANSWERS) - completed
    assert result['input_tokens'] == (len(ANSWERS) - completed) * 30
    assert c.get(url(source) + '/steps').json()['items'] == before
    assert c.get(url(source)).json()['status'] == 'failed'
    assert len(c.get(url(child['id']) + '/steps').json()['items']) == 5


def test_full_checkpoint_finishes_without_any_provider_or_diagnostic(orchestration_client, monkeypatch):
    c, engine, settings = orchestration_client
    source = create(c)
    finish = worker._finish
    def interrupt_commit(factory, work, status, **kwargs):
        if status == 'succeeded':
            raise asyncio.CancelledError()
        return finish(factory, work, status, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(worker, '_finish', interrupt_commit)
        with pytest.raises(asyncio.CancelledError):
            run(engine, settings, ScriptedProvider(ANSWERS))
    class NoProvider(ScriptedProvider):
        async def diagnostics(self):
            pytest.fail('A complete checkpoint requires no provider')
    provider = NoProvider([])
    app.dependency_overrides[provider_dependency] = lambda: provider
    response = c.post(url(source) + '/resume')
    assert response.status_code == 201
    mid = response.json()['id']
    run(engine, settings, provider)
    result = c.get(url(mid)).json()
    assert result['status'] == 'succeeded' and result['output'] == ANSWERS[-1]
    assert result['input_tokens'] == 0 and result['output_tokens'] == 0
    assert provider.calls == []


def test_second_resume_is_bounded_and_preserves_original_provenance(orchestration_client):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client, 1)
    original_step = c.get(url(source) + '/steps').json()['items'][0]['id']
    first = c.post(url(source) + '/resume').json()
    interrupt_run(engine, settings, InterruptProvider(0, []))
    second_response = c.post(url(first['id']) + '/resume')
    assert second_response.status_code == 201
    second = second_response.json()
    assert second['resume_depth'] == 2
    assert c.get(url(second['id']) + '/steps').json()['items'][0]['reused_from_step_id'] == original_step
    interrupt_run(engine, settings, InterruptProvider(0, []))
    assert c.post(url(second['id']) + '/resume').status_code == 409
    repeated = c.post(url(source) + '/resume')
    assert repeated.status_code == 200 and repeated.json()['id'] == first['id']
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Mission)) == 3


def test_resume_does_not_reset_the_quality_correction_budget(orchestration_client):
    c, engine, settings = orchestration_client
    answers = [json.dumps(PLAN), 'Analyse.', 'Solution.', REJECT, 'Correction.', APPROVE, 'Synthèse.']
    source = interrupted(orchestration_client, 5, answers)
    response = c.post(url(source) + '/resume')
    assert response.status_code == 201
    mid = response.json()['id']
    provider = ScriptedProvider([REJECT])
    run(engine, settings, provider)
    mission = c.get(url(mid)).json()
    assert mission['status'] == 'failed' and mission['error_code'] == 'quality_rejected'
    assert len(provider.calls) == 1
    steps = c.get(url(mid) + '/steps').json()['items']
    assert sum(step['phase'] == 'correct' for step in steps) == 1


@pytest.mark.parametrize('change', ['instruction', 'output', 'timestamp', 'single', 'cancelled', 'timeout', 'legacy'])
def test_incompatible_or_ineligible_sources_fail_without_admission(orchestration_client, change):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client, 1)
    with Session(engine) as db, db.begin():
        mission = db.get(Mission, source)
        step = db.scalar(select(MissionStep).where(MissionStep.mission_id == source, MissionStep.position == 1))
        if change == 'instruction':
            step.instruction += ' Changed server contract'
        elif change == 'output':
            step.output = '{"tasks": []}'
        elif change == 'timestamp':
            step.finished_at = None
        elif change == 'single':
            mission.execution_mode = 'single'
        elif change == 'cancelled':
            mission.status, mission.error_code = 'cancelled', None
        elif change == 'legacy':
            mission.workflow_signature = None
        else:
            mission.error_code = 'timeout'
    assert c.post(url(source) + '/resume').status_code == 409
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Mission)) == 1


def test_no_completed_checkpoint_is_not_presented_as_resumable(orchestration_client):
    c, _, _ = orchestration_client
    source = interrupted(orchestration_client, 0)
    assert c.post(url(source) + '/resume').status_code == 409


def test_permissions_csrf_and_server_owned_resume_contract(orchestration_client):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client)
    assert c.post(url(source) + '/resume', headers={'X-Nexus-Request': ''}).status_code == 403
    for body in ({'model': 'remote:cloud'}, {'permissions': ['shell']}, {'checkpoint': {}}, {'prompt': 'Override'}):
        assert c.post(url(source) + '/resume', json=body).status_code == 422
    with TestClient(app) as visitor:
        assert visitor.post(url(source) + '/resume', headers=HEADERS).status_code == 401
    with TestClient(app, headers=HEADERS) as other:
        body = {'email': 'other-resume@example.com', 'password': 'Other-resume-password-2026'}
        assert other.post('/api/v1/auth/register', json=body).status_code == 201
        assert other.post('/api/v1/auth/login', json=body).status_code == 200
        assert other.post(url(source) + '/resume').status_code == 404


def test_idempotent_resume_survives_queue_full_and_provider_unavailability(orchestration_client):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client)
    queued = [create(c) for _ in range(5)]
    assert c.post(url(source) + '/resume').status_code == 429
    assert c.post(url(queued[0]) + '/cancel').status_code == 200
    first = c.post(url(source) + '/resume')
    assert first.status_code == 201
    class Offline(ScriptedProvider):
        async def diagnostics(self):
            pytest.fail('Existing continuation must return before diagnostics or quota checks')
    app.dependency_overrides[provider_dependency] = lambda: Offline([])
    repeated = c.post(url(source) + '/resume')
    assert repeated.status_code == 200 and repeated.json()['id'] == first.json()['id']
    assert c.post(url(first.json()['id']) + '/cancel').status_code == 200
    assert c.post(url(source) + '/resume').json()['status'] == 'cancelled'


def test_audit_failure_rolls_back_continuation_and_copied_steps(orchestration_client, monkeypatch):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client)
    from app.super_agent import service
    def fail(*args, **kwargs):
        raise SQLAlchemyError('Controlled audit failure')
    monkeypatch.setattr(service, 'record_event', fail)
    assert c.post(url(source) + '/resume').status_code == 503
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Mission).where(Mission.resume_of_id == source)) == 0
        assert db.scalar(select(func.count()).select_from(MissionStep).where(MissionStep.reused_from_step_id.is_not(None))) == 0


def test_worker_rechecks_cached_contract_before_any_new_call(orchestration_client):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client)
    child = c.post(url(source) + '/resume').json()['id']
    with Session(engine) as db, db.begin():
        step = db.scalar(select(MissionStep).where(MissionStep.mission_id == child, MissionStep.position == 1))
        step.instruction += ' Incompatible'
    class NoProvider(ScriptedProvider):
        async def diagnostics(self):
            pytest.fail('Invalid cache must fail before provider calls')
    provider = NoProvider([])
    run(engine, settings, provider)
    assert c.get(url(child)).json()['error_code'] == 'configuration_error'
    assert provider.calls == []


def test_concurrent_resume_admits_exactly_one_child(orchestration_client):
    c, engine, settings = orchestration_client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Concurrent row/admission locking requires PostgreSQL')
    source = interrupted(orchestration_client)
    access = c.cookies.get('nexus_access')
    barrier = Barrier(2)
    def submit():
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_access', access)
            barrier.wait(timeout=10)
            response = requester.post(url(source) + '/resume')
            return response.status_code, response.json()['id']
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        results = [future.result(timeout=20) for future in futures]
    assert sorted(status for status, _ in results) == [200, 201]
    assert len({mid for _, mid in results}) == 1


def test_migration_preserves_existing_steps_and_legacy_rows(database_engine):
    config = Config(str(Path(__file__).resolve().parents[1] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'alembic'))
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0009')
        owner, mid, step_id = str(uuid4()), str(uuid4()), str(uuid4())
        connection.execute(text("INSERT INTO users (id,email,password_hash) VALUES (:id,'migration-resume@example.com','test-only-hash')"), {'id': owner})
        connection.execute(text("INSERT INTO workspaces (id,name) VALUES ('legacy-recovery','Legacy ownerless')"))
        connection.execute(text("INSERT INTO super_agent_missions (id,owner_id,agent_key,execution_mode,model,prompt,status,error_code,correlation_id) VALUES (:id,:owner,'super_agent','orchestrated','qwen2.5:3b','Existing prompt','failed','interrupted',:correlation)"), {'id': mid, 'owner': owner, 'correlation': str(uuid4())})
        connection.execute(text("INSERT INTO super_agent_steps (id,mission_id,position,phase,agent_key,instruction,output,status,started_at,finished_at) VALUES (:id,:mid,1,'plan','super_agent','Existing instruction','Existing result','succeeded',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"), {'id': step_id, 'mid': mid})
        before = connection.execute(text('SELECT * FROM super_agent_steps')).all()
        command.upgrade(config, 'head')
        assert connection.execute(text('SELECT id,mission_id,position,phase,agent_key,task_key,instruction,output,status,started_at,finished_at FROM super_agent_steps')).all() == before
        assert connection.execute(text('SELECT resume_of_id,resume_depth FROM super_agent_missions')).one() == (None, 0)
        assert connection.scalar(text("SELECT owner_id FROM workspaces WHERE id='legacy-recovery'")) is None
        assert connection.scalar(text('SELECT reused_from_step_id FROM super_agent_steps')) is None
        assert connection.scalar(text('SELECT workflow_signature FROM super_agent_missions')) is None
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(text('UPDATE super_agent_missions SET resume_depth=3 WHERE id=:id'), {'id': mid})


def test_changed_system_profile_invalidates_recovery_before_any_provider_call(orchestration_client, monkeypatch):
    c, engine, settings = orchestration_client
    source = interrupted(orchestration_client)
    from dataclasses import replace
    from app.super_agent.registry import PROFILES
    old = PROFILES['quality_control']
    monkeypatch.setitem(PROFILES, 'quality_control', replace(old, system_prompt=old.system_prompt + ' New policy'))
    assert c.post(url(source) + '/resume').status_code == 409


def test_legacy_queued_mission_still_runs_without_recovery_metadata(orchestration_client):
    c, engine, settings = orchestration_client
    mid = create(c)
    with Session(engine) as db, db.begin():
        db.get(Mission, mid).workflow_signature = None
    run(engine, settings, ScriptedProvider(ANSWERS))
    assert c.get(url(mid)).json()['status'] == 'succeeded'
