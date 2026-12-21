"""Explicit real-provider recovery check, excluded from default test discovery.

Only disposable PostgreSQL on 55439. Fault injection stops the worker after two
real completed generations. No credentials, prompts or outputs are printed.
"""
import asyncio
import secrets
import time

import pytest
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.super_agent.config import Settings
from app.super_agent.provider import OllamaProvider
from app.super_agent.routes import settings_dependency
from app.super_agent.worker import run_once


class InterruptRealProvider(OllamaProvider):
    def __init__(self, settings):
        super().__init__(settings)
        self.forwarded = 0
        self.blocked = asyncio.Event()

    async def stream(self, **kwargs):
        if self.forwarded == 2:
            self.blocked.set()
            await asyncio.Event().wait()
        self.forwarded += 1
        async for chunk in super().stream(**kwargs):
            yield chunk


class CountingRealProvider(OllamaProvider):
    def __init__(self, settings):
        super().__init__(settings)
        self.forwarded = 0

    async def stream(self, **kwargs):
        self.forwarded += 1
        async for chunk in super().stream(**kwargs):
            yield chunk


def test_real_local_checkpoint_resume(client):
    c, engine = client
    assert engine.url.host == '127.0.0.1' and engine.url.port == 55439
    settings = Settings(worker_enabled=True)
    app.dependency_overrides[settings_dependency] = lambda: settings
    try:
        credentials = {'email': 'real-resume-' + secrets.token_hex(6) + '@example.com',
            'password': secrets.token_urlsafe(24)}
        c.post('/api/v1/auth/register', json=credentials).raise_for_status()
        c.post('/api/v1/auth/login', json=credentials).raise_for_status()
        started = time.monotonic()
        response = c.post('/api/v1/super-agent/missions', json={
            'prompt': 'Propose un petit plan pour apprendre SQL. Décompose en deux sous-tâches textuelles : identifier les notions essentielles puis proposer un exercice simple basé sur ces notions. Aucune action externe.',
            'execution_mode': 'orchestrated'})
        response.raise_for_status()
        source_id = response.json()['id']
        first_provider = InterruptRealProvider(settings)
        async def interrupt():
            task = asyncio.create_task(run_once(provider=first_provider, settings=settings,
                session_factory=sessionmaker(bind=engine)))
            waiting = asyncio.create_task(first_provider.blocked.wait())
            try:
                done, _ = await asyncio.wait({task, waiting}, timeout=185, return_when=asyncio.FIRST_COMPLETED)
                if waiting not in done:
                    raise RuntimeError('Worker stopped before the expected checkpoint')
            finally:
                task.cancel()
                waiting.cancel()
            await task
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(interrupt())
        prefix = c.get('/api/v1/super-agent/missions/' + source_id + '/steps').json()['items']
        source = c.get('/api/v1/super-agent/missions/' + source_id).json()
        assert source['status'] == 'failed' and source['error_code'] == 'interrupted'
        assert [row['status'] for row in prefix] == ['succeeded', 'succeeded', 'failed']
        print('Source interrupted after real generations:', first_provider.forwarded, flush=True)
        resumed_at = time.monotonic()
        child_response = c.post('/api/v1/super-agent/missions/' + source_id + '/resume')
        child_response.raise_for_status()
        child_id = child_response.json()['id']
        repeated = c.post('/api/v1/super-agent/missions/' + source_id + '/resume')
        assert repeated.status_code == 200 and repeated.json()['id'] == child_id
        provider = CountingRealProvider(settings)
        assert asyncio.run(run_once(provider=provider, settings=settings, session_factory=sessionmaker(bind=engine)))
        child = c.get('/api/v1/super-agent/missions/' + child_id).json()
        steps = c.get('/api/v1/super-agent/missions/' + child_id + '/steps').json()['items']
        print({'status': child['status'], 'error_code': child['error_code'],
            'reused_steps': sum(row['reused_from_step_id'] is not None for row in steps),
            'new_real_calls': provider.forwarded, 'resume_seconds': round(time.monotonic() - resumed_at, 2),
            'total_seconds': round(time.monotonic() - started, 2)}, flush=True)
        assert child['status'] == 'succeeded' and child['output'].strip()
        assert all(row['status'] == 'succeeded' for row in steps)
        assert [row['reused_from_step_id'] for row in steps[:2]] == [row['id'] for row in prefix[:2]]
        assert provider.forwarded == len(steps) - 2
        assert c.get('/api/v1/super-agent/missions/' + source_id + '/steps').json()['items'] == prefix
    finally:
        app.dependency_overrides.pop(settings_dependency, None)
