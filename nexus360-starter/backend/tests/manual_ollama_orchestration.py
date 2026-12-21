"""Explicit manual check with real Ollama, excluded from default test discovery.

Run only against the disposable PostgreSQL container on port 55439.
No prompts, generated contents, credentials or cookies are printed.
"""
import asyncio
import time

from sqlalchemy.orm import sessionmaker

from app.super_agent.config import Settings
from app.super_agent.provider import OllamaProvider
from app.super_agent.routes import settings_dependency
from app.super_agent.worker import run_once


def test_real_local_orchestration(client):
    c, engine = client
    assert engine.url.host == '127.0.0.1' and engine.url.port == 55439
    settings = Settings(worker_enabled=True)
    from app.main import app
    app.dependency_overrides[settings_dependency] = lambda: settings
    try:
        import secrets
        credentials = {'email': 'real-graph-' + secrets.token_hex(6) + '@example.com',
            'password': secrets.token_urlsafe(24)}
        c.post('/api/v1/auth/register', json=credentials).raise_for_status()
        c.post('/api/v1/auth/login', json=credentials).raise_for_status()
        status = c.get('/api/v1/super-agent/status')
        status.raise_for_status()
        # The test fixture disables the background worker; run_once below is real.
        print('Local provider:', status.json()['provider_status'], flush=True)
        assert status.json()['provider_status'] == 'ready'
        started = time.monotonic()
        response = c.post('/api/v1/super-agent/missions', json={
            'prompt': 'Propose un petit plan pour apprendre SQL. Décompose en deux sous-tâches textuelles : identifier les notions essentielles puis proposer un exercice simple basé sur ces notions. Aucune action externe.',
            'agent_key': 'super_agent', 'execution_mode': 'orchestrated'})
        response.raise_for_status()
        mission_id = response.json()['id']
        assert asyncio.run(run_once(provider=OllamaProvider(settings), settings=settings,
            session_factory=sessionmaker(bind=engine)))
        mission = c.get('/api/v1/super-agent/missions/' + mission_id).json()
        steps = c.get('/api/v1/super-agent/missions/' + mission_id + '/steps').json()['items']
        print({key: mission[key] for key in ('status', 'model', 'error_code', 'input_tokens', 'output_tokens')}, flush=True)
        print('Elapsed seconds:', round(time.monotonic() - started, 2), flush=True)
        print('Confirmed steps:', [(step['phase'], step['status']) for step in steps], flush=True)
        if mission['error_code'] == 'invalid_plan' and steps and steps[0]['output']:
            from app.super_agent.orchestration import Plan
            from pydantic import ValidationError
            try:
                Plan.model_validate_json(steps[0]['output'])
            except ValidationError as error:
                print('Plan validation issue types:', [(item['loc'], item['type']) for item in error.errors()], flush=True)
        assert mission['status'] == 'succeeded' and bool(mission['output'].strip())
        assert 4 <= len(steps) <= 7 and all(step['status'] == 'succeeded' for step in steps)
        assert {step['agent_key'] for step in steps} == {'super_agent', 'developer', 'quality_control'}
    finally:
        app.dependency_overrides.pop(settings_dependency, None)
