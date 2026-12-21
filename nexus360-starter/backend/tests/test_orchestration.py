"""Provider responses here are controlled fixtures, never real model validation."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
import httpx
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.audit_models import AuditEvent
from app.main import app
from app.super_agent.config import Settings
from app.super_agent.models import Mission, MissionStep
from app.super_agent.orchestration import parse_plan
from app.super_agent.provider import Chunk, OllamaProvider, ProviderError, ProviderStatus
from app.super_agent.routes import provider_dependency, settings_dependency
from app.super_agent.worker import run_once

HEADERS = {'X-Nexus-Request': '1'}
PLAN = {'tasks': [
    {'id': 't1', 'agent_key': 'developer', 'instruction': 'Analyser la demande.', 'depends_on': []},
    {'id': 't2', 'agent_key': 'developer', 'instruction': 'Proposer une solution.', 'depends_on': ['t1']},
]}
APPROVE = json.dumps({'approved': True, 'feedback': 'Cohérent, à vérifier humainement.'})
REJECT = json.dumps({'approved': False, 'feedback': 'Corriger les hypothèses non justifiées.'})


class ScriptedProvider:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    async def diagnostics(self):
        return ProviderStatus('ready', [])

    async def stream(self, **kwargs):
        if getattr(self, 'require_private_tracing', False):
            from langsmith.utils import tracing_is_enabled
            assert tracing_is_enabled() is False
        self.calls.append(kwargs)
        assert self.answers, 'Unexpected additional inference'
        yield Chunk(self.answers.pop(0), True, 30, 20)


@pytest.fixture
def orchestration_client(client):
    c, engine = client
    settings = Settings(worker_enabled=True)
    app.dependency_overrides[settings_dependency] = lambda: settings
    app.dependency_overrides[provider_dependency] = lambda: ScriptedProvider([])
    try:
        body = {'email': 'orchestrator@example.com', 'password': 'Orchestration-test-password-2026'}
        assert c.post('/api/v1/auth/register', json=body).status_code == 201
        assert c.post('/api/v1/auth/login', json=body).status_code == 200
        yield c, engine, settings
    finally:
        app.dependency_overrides.pop(settings_dependency, None)
        app.dependency_overrides.pop(provider_dependency, None)


def create(c, **extra):
    response = c.post('/api/v1/super-agent/missions', json={
        'prompt': 'Analyse un pipeline ETL minimal.', 'execution_mode': 'orchestrated', **extra})
    assert response.status_code == 201
    return response.json()['id']


def run(engine, settings, provider):
    assert asyncio.run(run_once(provider=provider, settings=settings,
        session_factory=sessionmaker(bind=engine)))


def test_real_graph_order_dependencies_quality_and_private_audit(orchestration_client, monkeypatch):
    c, engine, settings = orchestration_client
    # Even explicitly enabled host tracing must not export mission contents.
    monkeypatch.setenv('LANGSMITH_TRACING', 'true')
    monkeypatch.setenv('LANGCHAIN_TRACING_V2', 'true')
    mission_id = create(c)
    provider = ScriptedProvider([json.dumps(PLAN), 'Analyse étape un.', 'Solution étape deux.', APPROVE, 'Synthèse finale.'])
    provider.require_private_tracing = True
    run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == 'succeeded' and mission['output'] == 'Synthèse finale.'
    assert mission['input_tokens'] == 150 and mission['output_tokens'] == 100
    steps = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items']
    assert [step['phase'] for step in steps] == ['plan', 'execute', 'execute', 'review', 'synthesize']
    assert all(step['status'] == 'succeeded' for step in steps)
    assert [step['task_key'] for step in steps[1:3]] == ['t1', 't2']
    assert 'Analyse étape un.' in provider.calls[2]['prompt']
    assert 'response_schema' in provider.calls[0] and 'response_schema' in provider.calls[3]
    assert [call['max_output_tokens'] for call in provider.calls] == [256, 128, 128, 128, 160]
    assert all(call['keep_alive_seconds'] == 30 for call in provider.calls[:-1])
    assert provider.calls[-1]['keep_alive_seconds'] == 0
    with Session(engine) as db:
        for event in db.scalars(select(AuditEvent)):
            assert event.details == {}
            assert 'Analyse un pipeline' not in str(event.__dict__)


@pytest.mark.parametrize('last_review,expected_status,expected_error,calls', [
    (APPROVE, 'succeeded', None, 7), (REJECT, 'failed', 'quality_rejected', 6),
])
def test_only_one_correction_and_no_false_validated_result(orchestration_client, last_review, expected_status, expected_error, calls):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    provider = ScriptedProvider([json.dumps(PLAN), 'Analyse.', 'Solution.', REJECT,
        'Version corrigée.', last_review, 'Synthèse finale.'])
    run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == expected_status and mission['error_code'] == expected_error
    assert len(provider.calls) == calls
    assert (mission['output'] is not None) == (expected_status == 'succeeded')
    steps = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items']
    assert len(steps) == calls and sum(step['phase'] == 'correct' for step in steps) == 1


@pytest.mark.parametrize('value', [
    'not JSON', '{}',
    json.dumps({'tasks': [dict(PLAN['tasks'][0], tools=['shell'])]}),
    json.dumps({'tasks': [dict(PLAN['tasks'][0], depends_on=['t1'])]}),
    json.dumps({'tasks': [PLAN['tasks'][0], PLAN['tasks'][0]]}),
    json.dumps({'tasks': [dict(PLAN['tasks'][0], agent_key='security')]}),
    json.dumps({'tasks': [*PLAN['tasks'], PLAN['tasks'][1]]}),
    json.dumps({'tasks': [dict(PLAN['tasks'][0], instruction=' ')]}),
])
def test_untrusted_or_cyclic_plans_rejected(value):
    with pytest.raises(ProviderError, match='invalid_plan'):
        parse_plan(value)


def test_invalid_plan_does_not_dispatch_any_task(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    provider = ScriptedProvider(['{"tasks": []}'])
    run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == 'failed' and mission['error_code'] == 'invalid_plan'
    assert len(provider.calls) == 1
    steps = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items']
    assert len(steps) == 1 and steps[0]['status'] == 'failed'


def test_steps_private_and_request_cannot_supply_graph_or_tools(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    base = '/api/v1/super-agent/missions'
    for extra in ({'tools': ['shell']}, {'execution_mode': 'arbitrary'}, {'plan': PLAN},
            {'execution_mode': 'orchestrated', 'agent_key': 'developer'},
            {'execution_mode': 'orchestrated', 'prompt': 'x' * 1201}):
        assert c.post(base, json={'prompt': 'Test', **extra}).status_code == 422
    with TestClient(app, headers=HEADERS) as other:
        body = {'email': 'other-orchestrator@example.com', 'password': 'Other-test-password-2026'}
        assert other.post('/api/v1/auth/register', json=body).status_code == 201
        assert other.post('/api/v1/auth/login', json=body).status_code == 200
        assert other.get(base + '/' + mission_id + '/steps').status_code == 404
    with TestClient(app) as anonymous:
        assert anonymous.get(base + '/' + mission_id + '/steps').status_code == 401


def test_cancel_between_steps_stops_next_inference(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    provider = ScriptedProvider([json.dumps(PLAN)])
    # Place a confirmed cancellation between graph nodes.
    from app.super_agent import worker
    original = worker._finish_step
    def finish_then_cancel(*args):
        original(*args)
        with Session(engine) as db, db.begin():
            db.get(Mission, mission_id).status = 'cancel_requested'
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(worker, '_finish_step', finish_then_cancel)
        run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == 'cancelled' and mission['output'] is None
    assert len(provider.calls) == 1


def test_migration_preserves_existing_missions(database_engine):
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / 'alembic.ini'))
    config.set_main_option('script_location', str(backend / 'alembic'))
    from sqlalchemy import text
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0008')
        uid, mid = str(uuid4()), str(uuid4())
        connection.execute(text('INSERT INTO users (id,email,password_hash) VALUES (:id,:email,:hash)'),
            {'id': uid, 'email': 'migration@example.com', 'hash': 'test-only-hash'})
        connection.execute(text("INSERT INTO super_agent_missions (id, owner_id, agent_key, model, prompt, status, output, correlation_id) VALUES (:id,:owner,'developer','qwen2.5:3b','Existing prompt','succeeded','Existing result',:correlation)"),
            {'id': mid, 'owner': uid, 'correlation': str(uuid4())})
        command.upgrade(config, 'head')
        assert connection.execute(text('SELECT owner_id,prompt,output,execution_mode FROM super_agent_missions WHERE id=:id'), {'id': mid}).one() == (uid, 'Existing prompt', 'Existing result', 'single')


def test_restart_marks_running_step_failed_without_replaying(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    with Session(engine) as db, db.begin():
        db.get(Mission, mission_id).status = 'running'
        db.add(MissionStep(mission_id=mission_id, position=1, phase='plan', agent_key='super_agent',
            instruction='Interrupted plan', status='running', started_at=datetime.now(timezone.utc)))
    provider = ScriptedProvider([])
    assert not asyncio.run(run_once(provider=provider, settings=settings, session_factory=sessionmaker(bind=engine)))
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == 'failed' and mission['error_code'] == 'interrupted'
    step = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items'][0]
    assert step['status'] == 'failed' and step['output'] is None
    assert provider.calls == []


def test_cancel_during_inference_cancels_running_step(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    class CancellingProvider(ScriptedProvider):
        async def stream(self, **kwargs):
            self.calls.append(kwargs)
            with Session(engine) as db, db.begin():
                db.get(Mission, mission_id).status = 'cancel_requested'
            yield Chunk('Unfinished response')
            await asyncio.sleep(10)
    provider = CancellingProvider([])
    run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['status'] == 'cancelled' and mission['output'] is None
    step = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items'][0]
    assert step['status'] == 'cancelled' and step['output'] is None


def test_invalid_review_does_not_invent_approval(orchestration_client):
    c, engine, settings = orchestration_client
    mission_id = create(c)
    provider = ScriptedProvider([json.dumps(PLAN), 'Analyse.', 'Solution.', '{"approved":"true","feedback":"x"}'])
    run(engine, settings, provider)
    mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert mission['error_code'] == 'invalid_response' and mission['output'] is None
    steps = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items']
    assert [step['status'] for step in steps] == ['succeeded', 'succeeded', 'succeeded', 'failed']


def test_structured_provider_options_are_bounded_and_sent_locally():
    def handler(request):
        assert str(request.url) == 'http://127.0.0.1:11434/api/chat'
        payload = json.loads(request.content)
        assert payload['format'] == {'type': 'object'}
        assert payload['keep_alive'] == 30
        assert payload['options'] == {'num_ctx': 2048, 'num_predict': 128, 'temperature': 0}
        return httpx.Response(200, content=b'{"done":true,"message":{"content":"{}"}}\n')
    async def exercise():
        provider = OllamaProvider(Settings(), httpx.MockTransport(handler))
        chunks = [chunk async for chunk in provider.stream(model='qwen2.5:3b', system_prompt='Text only',
            prompt='Bounded schema', response_schema={'type': 'object'}, max_output_tokens=128, keep_alive_seconds=30)]
        assert chunks[-1].done
        for options in ({'max_output_tokens': 385}, {'max_output_tokens': True},
                {'max_output_tokens': 0}, {'keep_alive_seconds': -1}, {'keep_alive_seconds': 3600}):
            with pytest.raises(ProviderError, match='configuration_error'):
                async for _ in provider.stream(model='qwen2.5:3b', system_prompt='Text only', prompt='Test', **options):
                    pytest.fail('Invalid options must not reach the network')
    asyncio.run(exercise())
