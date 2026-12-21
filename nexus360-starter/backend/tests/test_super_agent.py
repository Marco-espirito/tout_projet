import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from app.main import app
from app.models import AuditEvent, User
from app.super_agent.config import Settings
from app.super_agent.models import Mission
from app.super_agent.provider import Chunk, OllamaProvider, ProviderError, ProviderStatus
from app.super_agent.routes import provider_dependency, settings_dependency
from app.super_agent.worker import inference_slot, run_once

HEADERS = {'X-Nexus-Request': '1'}
PASSWORD = 'Local-ai-tests-password-2026'


class FakeProvider:
    """Explicitly synthetic provider used only in automated tests."""
    def __init__(self, chunks=None, status='ready', error=None):
        self.chunks = chunks if chunks is not None else [Chunk('Réponse de test.', True, 12, 4)]
        self.status = status
        self.error = error
        self.calls = []
        self.closed = False

    async def diagnostics(self):
        return ProviderStatus(self.status, [])

    async def stream(self, **kwargs):
        self.calls.append(kwargs)
        try:
            if self.error:
                raise self.error
            for chunk in self.chunks:
                yield chunk
        finally:
            self.closed = True


@pytest.fixture
def ai_client(client):
    c, engine = client
    settings = Settings(worker_enabled=True)
    provider = FakeProvider()
    app.dependency_overrides[settings_dependency] = lambda: settings
    app.dependency_overrides[provider_dependency] = lambda: provider
    try:
        yield c, engine, settings, provider
    finally:
        app.dependency_overrides.pop(settings_dependency, None)
        app.dependency_overrides.pop(provider_dependency, None)


def sign_in(c, email='ai-owner@example.com'):
    credentials = {'email': email, 'password': PASSWORD}
    assert c.post('/api/v1/auth/register', json=credentials).status_code == 201
    assert c.post('/api/v1/auth/login', json=credentials).status_code == 200
    return c.get('/api/v1/auth/me').json()['id']


def create(c, **body):
    return c.post('/api/v1/super-agent/missions', json={'prompt': 'Analyse cette demande.', **body})


@pytest.mark.parametrize('url', [
    'https://example.com', 'http://example.com', 'http://169.254.169.254',
    'http://localhost@evil.example', 'http://user:password@localhost:11434',
    'http://localhost:11434/private', 'http://localhost:11434?target=evil',
    'http://localhost:11434#fragment', 'file:///etc/passwd',
])
def test_provider_url_is_local_and_not_a_user_controlled_proxy(url):
    with pytest.raises(ValueError):
        Settings(ollama_url=url)


@pytest.mark.parametrize('values', [{'timeout_seconds': 0}, {'timeout_seconds': 181},
    {'num_ctx': 8192}, {'num_predict': 0}, {'num_predict': 1000},
    {'global_queue_limit': 1000}, {'per_user_queue_limit': 1000}, {'worker_enabled': 'false'}])
def test_resource_limits_cannot_exceed_the_local_budget(values):
    with pytest.raises(ValueError):
        Settings(**values)


@pytest.mark.parametrize('model', ['qwen3:cloud', 'gpt-oss:120b-cloud', 'https://remote/model', 'a?model=b', '../model'])
def test_remote_or_malformed_models_are_rejected(model):
    with pytest.raises(ValueError):
        Settings(model=model)


def test_protocol_uses_real_ollama_chat_contract_and_bounded_options():
    seen = []
    def handler(request):
        seen.append(str(request.url))
        if request.url.path == '/api/version':
            return httpx.Response(200, json={'version': 'test-protocol'})
        if request.url.path == '/api/tags':
            return httpx.Response(200, json={'models': [{'name': 'qwen2.5:3b', 'size': 1_900_000_000, 'details': {'format': 'gguf'}}]})
        if request.url.path == '/api/ps':
            return httpx.Response(200, json={'models': []})
        assert request.url.path == '/api/chat'
        body = json.loads(request.content)
        assert body == {'model': 'qwen2.5:3b', 'messages': [
            {'role': 'system', 'content': 'Text only'}, {'role': 'user', 'content': 'Bonjour'}],
            'stream': True, 'keep_alive': 0, 'options': {'num_ctx': 2048, 'num_predict': 384}}
        return httpx.Response(200, content=(json.dumps({'message': {'content': 'Équipe '}, 'done': False}) + '\n' +
            json.dumps({'message': {'content': 'locale.'}, 'done': True, 'prompt_eval_count': 11, 'eval_count': 3}) + '\n').encode())
    async def exercise():
        provider = OllamaProvider(Settings(), httpx.MockTransport(handler))
        assert (await provider.diagnostics()).status == 'ready'
        chunks = [chunk async for chunk in provider.stream(model='qwen2.5:3b', system_prompt='Text only', prompt='Bonjour')]
        assert ''.join(chunk.text for chunk in chunks) == 'Équipe locale.'
        assert chunks[-1].done and chunks[-1].output_tokens == 3
    asyncio.run(exercise())
    assert all(url.startswith('http://127.0.0.1:11434/') for url in seen)


@pytest.mark.parametrize('metadata', [
    {'remote_model': 'cloud-model'}, {'remote_host': 'https://remote.example'},
    {'size': 0}, {'details': {'format': 'remote'}},
])
def test_diagnostics_refuses_cloud_or_nonlocal_model_metadata(metadata):
    def handler(request):
        if request.url.path == '/api/version':
            return httpx.Response(200, json={'version': 'test'})
        entry = {'name': 'qwen2.5:3b', 'size': 1_900_000_000, 'details': {'format': 'gguf'}, **metadata}
        return httpx.Response(200, json={'models': [entry]})
    provider = OllamaProvider(Settings(), httpx.MockTransport(handler))
    assert asyncio.run(provider.diagnostics()).status == 'unsafe_model'


def test_redirect_is_not_followed_and_provider_is_unavailable():
    calls = []
    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(302, headers={'Location': 'https://remote.example/steal'})
    provider = OllamaProvider(Settings(), httpx.MockTransport(handler))
    assert asyncio.run(provider.diagnostics()).status == 'unavailable'
    assert len(calls) == 1


@pytest.mark.parametrize('payload,expected', [
    (b'not-json\n', 'invalid_response'),
    (b'{"message":{"content":"partial"},"done":false}\n', 'invalid_response'),
    (b'{"error":"private provider details"}\n', 'invalid_response'),
    (b'x' * 65_000, 'response_too_large'),
])
def test_protocol_rejects_malformed_unfinished_and_oversized_streams(payload, expected):
    provider = OllamaProvider(Settings(), httpx.MockTransport(lambda request: httpx.Response(200, content=payload)))
    async def consume():
        return [chunk async for chunk in provider.stream(model='qwen2.5:3b', system_prompt='Safe', prompt='Question')]
    with pytest.raises(ProviderError) as raised:
        asyncio.run(consume())
    assert raised.value.code == expected
    assert 'private provider details' not in str(raised.value)


def test_provider_timeout_is_generic():
    def timeout(request):
        raise httpx.ReadTimeout('private transport credentials')
    provider = OllamaProvider(Settings(), httpx.MockTransport(timeout))
    async def consume():
        return [chunk async for chunk in provider.stream(model='qwen2.5:3b', system_prompt='Safe', prompt='Question')]
    with pytest.raises(ProviderError) as raised:
        asyncio.run(consume())
    assert str(raised.value) == 'timeout'


def test_authentication_csrf_and_no_client_tools_or_model_override(ai_client):
    c, _, _, _ = ai_client
    assert c.get('/api/v1/super-agent/missions').status_code == 401
    assert create(c).status_code == 401
    sign_in(c)
    assert c.post('/api/v1/super-agent/missions', headers={'X-Nexus-Request': ''}, json={'prompt': 'Question'}).status_code == 403
    for extra in ({'url': 'https://evil.example'}, {'model': 'cloud'}, {'tools': ['shell']}, {'permissions': ['admin']}):
        assert create(c, **extra).status_code == 422
    assert create(c, agent_key='unregistered').status_code == 422
    assert create(c, prompt=' ' * 3).status_code == 422
    assert create(c, prompt='x' * 6001).status_code == 422


def test_creation_fixed_model_isolation_and_cancellation(ai_client):
    c, engine, _, provider = ai_client
    owner_id = sign_in(c)
    response = create(c)
    assert response.status_code == 201
    mission = response.json()
    assert mission['model'] == 'qwen2.5:3b' and mission['status'] == 'queued'
    assert provider.calls == []  # Enqueue never pretends that inference has completed.
    path = '/api/v1/super-agent/missions/' + mission['id']
    with TestClient(app, headers=HEADERS) as other:
        sign_in(other, 'ai-other@example.com')
        assert other.get(path).status_code == 404
        assert other.post(path + '/cancel').status_code == 404
        assert other.get('/api/v1/super-agent/missions').json() == {'items': []}
    cancelled = c.post(path + '/cancel')
    assert cancelled.status_code == 200 and cancelled.json()['status'] == 'cancelled'
    assert c.post(path + '/cancel').json()['status'] == 'cancelled'
    with Session(engine) as db:
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.target_id == mission['id'])))
        assert {event.action for event in events} == {'ai.mission.create', 'ai.mission.cancel'}
        assert all(event.actor_id == owner_id and event.details == {} for event in events)
        assert all(mission['prompt'] not in json.dumps(event.details) for event in events)


def test_per_user_queue_limit_releases_slot_on_cancel(ai_client):
    c, _, _, _ = ai_client
    sign_in(c)
    missions = [create(c) for _ in range(5)]
    assert all(response.status_code == 201 for response in missions)
    response = create(c)
    assert response.status_code == 429 and response.headers['Retry-After'] == '5'
    c.post('/api/v1/super-agent/missions/' + missions[0].json()['id'] + '/cancel')
    assert create(c).status_code == 201


def test_global_queue_limit_applies_across_accounts(ai_client):
    c, _, _, _ = ai_client
    app.dependency_overrides[settings_dependency] = lambda: Settings(worker_enabled=True,
        global_queue_limit=2, per_user_queue_limit=2)
    sign_in(c)
    assert create(c).status_code == 201 and create(c).status_code == 201
    with TestClient(app, headers=HEADERS) as other:
        sign_in(other, 'ai-global-quota@example.com')
        assert create(other).status_code == 429


def test_disabled_worker_and_unavailable_provider_never_enqueue(ai_client):
    c, engine, _, provider = ai_client
    sign_in(c)
    app.dependency_overrides[settings_dependency] = lambda: Settings(worker_enabled=False)
    assert create(c).status_code == 503
    app.dependency_overrides[settings_dependency] = lambda: Settings(worker_enabled=True)
    provider.status = 'unavailable'
    assert create(c).status_code == 503
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Mission)) == 0


def test_worker_persists_real_protocol_result_and_token_counts(ai_client):
    c, engine, settings, provider = ai_client
    sign_in(c)
    mission_id = create(c, agent_key='developer').json()['id']
    factory = sessionmaker(bind=engine)
    assert asyncio.run(run_once(provider=provider, session_factory=factory, settings=settings))
    result = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert result['status'] == 'succeeded' and result['output'] == 'Réponse de test.'
    assert result['input_tokens'] == 12 and result['output_tokens'] == 4
    assert provider.closed
    assert provider.calls[0]['model'] == settings.model
    assert 'aucun outil' in provider.calls[0]['system_prompt']
    with Session(engine) as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.target_id == mission_id, AuditEvent.action == 'ai.mission.complete'))
        assert event.outcome == 'success' and event.details == {}


@pytest.mark.parametrize('error,expected', [(ProviderError('timeout'), 'timeout'), (RuntimeError('sensitive prompt leaked?'), 'inference_failed')])
def test_worker_stores_generic_errors_and_never_fabricates_an_answer(ai_client, error, expected, caplog):
    c, engine, settings, _ = ai_client
    sign_in(c)
    mission_id = create(c).json()['id']
    assert asyncio.run(run_once(provider=FakeProvider(error=error), session_factory=sessionmaker(bind=engine), settings=settings))
    result = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert result['status'] == 'failed' and result['error_code'] == expected and result['output'] is None
    assert 'sensitive prompt leaked?' not in caplog.text


def test_worker_cancellation_closes_stream_and_cannot_be_overwritten(ai_client):
    c, engine, settings, _ = ai_client
    sign_in(c)
    mission_id = create(c).json()['id']
    class CancelProvider(FakeProvider):
        async def stream(self, **kwargs):
            try:
                with Session(engine) as db:
                    db.execute(update(Mission).where(Mission.id == mission_id).values(status='cancel_requested'))
                    db.commit()
                yield Chunk('Late result', True)
            finally:
                self.closed = True
    provider = CancelProvider()
    asyncio.run(run_once(provider=provider, session_factory=sessionmaker(bind=engine), settings=settings))
    result = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert result['status'] == 'cancelled' and result['output'] is None and provider.closed


def test_cancel_before_first_chunk_closes_pending_read_and_keeps_one_worker(ai_client):
    c, engine, settings, _ = ai_client
    sign_in(c)
    first = create(c).json()['id']
    # Force deterministic FIFO in SQLite, where server timestamps have seconds.
    with Session(engine) as db:
        db.execute(update(Mission).where(Mission.id == first).values(created_at=datetime.now(timezone.utc) - timedelta(seconds=5)))
        db.commit()
    second = create(c).json()['id']
    factory = sessionmaker(bind=engine)
    class BlockedProvider(FakeProvider):
        def __init__(self):
            super().__init__()
            self.started = asyncio.Event()
        async def stream(self, **kwargs):
            self.calls.append(kwargs)
            try:
                self.started.set()
                await asyncio.Event().wait()  # No first network chunk will arrive.
                yield Chunk('Never delivered', True)
            finally:
                self.closed = True
    async def exercise():
        provider = BlockedProvider()
        task = asyncio.create_task(run_once(provider=provider, session_factory=factory, settings=settings))
        await asyncio.wait_for(provider.started.wait(), timeout=2)
        another = FakeProvider()
        assert not await run_once(provider=another, session_factory=factory, settings=settings)
        assert another.calls == []
        with Session(engine) as db:
            db.execute(update(Mission).where(Mission.id == first).values(status='cancel_requested'))
            db.commit()
        assert await asyncio.wait_for(task, timeout=2)
        assert provider.closed
    asyncio.run(exercise())
    assert c.get('/api/v1/super-agent/missions/' + first).json()['status'] == 'cancelled'
    assert c.get('/api/v1/super-agent/missions/' + second).json()['status'] == 'queued'


def test_generation_total_deadline_is_enforced(ai_client):
    c, engine, _, _ = ai_client
    sign_in(c)
    mission_id = create(c).json()['id']
    class SlowProvider(FakeProvider):
        async def diagnostics(self):
            await asyncio.sleep(10)
            return ProviderStatus('ready', [])
    asyncio.run(run_once(provider=SlowProvider(), session_factory=sessionmaker(bind=engine),
        settings=Settings(worker_enabled=True, timeout_seconds=1)))
    result = c.get('/api/v1/super-agent/missions/' + mission_id).json()
    assert result['status'] == 'failed' and result['error_code'] == 'timeout'


def test_concurrent_queue_admission_cannot_exceed_owner_quota(ai_client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    c, engine, _, _ = ai_client
    if engine.dialect.name != 'postgresql':
        pytest.skip('Atomic admissions across database connections require PostgreSQL')
    sign_in(c)
    for _ in range(4):
        assert create(c).status_code == 201
    access = c.cookies.get('nexus_access')
    barrier = Barrier(4)
    def attempt(_):
        with TestClient(app, headers=HEADERS) as requester:
            requester.cookies.set('nexus_access', access)
            barrier.wait(timeout=10)
            return create(requester).status_code
    with ThreadPoolExecutor(max_workers=4) as pool:
        result = list(pool.map(attempt, range(4)))
    assert result.count(201) == 1 and result.count(429) == 3
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Mission)) == 5


def test_worker_recovers_abandoned_rows_without_resuming_unknown_work(ai_client):
    c, engine, settings, provider = ai_client
    sign_in(c)
    abandoned = create(c).json()['id']
    with Session(engine) as db:
        db.execute(update(Mission).where(Mission.id == abandoned).values(status='running'))
        db.commit()
    assert not asyncio.run(run_once(provider=provider, session_factory=sessionmaker(bind=engine), settings=settings))
    result = c.get('/api/v1/super-agent/missions/' + abandoned).json()
    assert result['status'] == 'failed' and result['error_code'] == 'interrupted'
    assert provider.calls == []


def test_single_inference_slot_prevents_another_worker_claim(ai_client):
    c, engine, settings, provider = ai_client
    sign_in(c)
    mission_id = create(c).json()['id']
    factory = sessionmaker(bind=engine)
    with inference_slot(factory) as owned:
        assert owned
        assert not asyncio.run(run_once(provider=provider, session_factory=factory, settings=settings))
    assert c.get('/api/v1/super-agent/missions/' + mission_id).json()['status'] == 'queued'
    assert provider.calls == []


def test_migration_preserves_audit_history_and_guards(database_engine):
    from alembic import command
    from alembic.config import Config
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from app.db import Base
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / 'alembic.ini'))
    config.set_main_option('script_location', str(backend / 'alembic'))
    event_id = str(uuid4())
    with database_engine.begin() as connection:
        config.attributes['connection'] = connection
        command.upgrade(config, '0006')
        connection.execute(AuditEvent.__table__.insert().values(id=event_id, occurred_at=datetime.now(timezone.utc),
            action='auth.login', outcome='failure', correlation_id=str(uuid4()), details={}))
        command.upgrade(config, '0007')
        command.upgrade(config, 'head')
        assert connection.scalar(select(func.count()).select_from(AuditEvent)) == 1
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(AuditEvent.__table__.update().where(AuditEvent.id == event_id).values(outcome='success'))
        with pytest.raises(DBAPIError), connection.begin_nested():
            connection.execute(AuditEvent.__table__.delete().where(AuditEvent.id == event_id))
        assert connection.scalar(select(AuditEvent.outcome).where(AuditEvent.id == event_id)) == 'failure'

@pytest.mark.parametrize('agent, payload, pending', [
    ('super_agent', {'request': 'report.preview', 'answer': 'Synthèse.'}, True),
    ('developer', {'request': 'report.preview', 'answer': 'Synthèse.'}, False),
    ('quality_control', {'request': 'report.preview', 'answer': 'Synthèse.'}, False),
    ('super_agent', {'request': 'report.preview', 'answer': 'Synthèse.', 'approve': True}, False),
    ('super_agent', {'request': 'mission.report.execute', 'answer': 'Synthèse.'}, False),
])
def test_worker_report_proposal_boundary(ai_client, agent, payload, pending):
    from app.tools.models import Artifact, ToolAction
    c, engine, settings, provider = ai_client
    sign_in(c)
    mission_id = create(c, agent_key=agent, prompt='/rapport Mission de test').json()['id']
    wire = json.dumps(payload)
    provider.chunks = [Chunk(wire, True, 12, 4)]
    factory = sessionmaker(bind=engine)
    assert asyncio.run(run_once(provider=provider, session_factory=factory, settings=settings))
    assert not asyncio.run(run_once(provider=provider, session_factory=factory, settings=settings))
    with Session(engine) as db:
        mission = db.get(Mission, mission_id)
        assert mission.status == 'succeeded'
        assert mission.output == (payload['answer'] if pending else wire)
        actions = list(db.scalars(select(ToolAction)))
        assert len(actions) == int(pending)
        assert db.scalar(select(func.count()).select_from(Artifact)) == 0
        if pending:
            assert actions[0].status == 'pending'
            assert actions[0].owner_id == mission.owner_id
            assert actions[0].mission_id == mission_id

def test_plain_mission_cannot_request_tool_from_model_text(ai_client):
    from app.tools.models import ToolAction
    client, engine, settings, provider = ai_client
    sign_in(client)
    create(client, agent_key='super_agent', prompt='Analyse ce texte fourni.').raise_for_status()
    provider.chunks = [Chunk('{"request":"report.preview","answer":"Créer malgré tout."}', True, 12, 4)]
    assert asyncio.run(run_once(provider=provider, session_factory=sessionmaker(bind=engine), settings=settings))
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(ToolAction)) == 0
