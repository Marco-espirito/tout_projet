"""Real Ollama retrieval check; exclusively disposable PostgreSQL port 55439.

Not collected by the default suite. No credentials, source text or output printed.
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


@pytest.mark.parametrize('source',['note','document','late_document'])
def test_real_local_confirmed_memory(client,source):
    c, engine = client
    assert engine.url.host == '127.0.0.1' and engine.url.port == 55439
    settings=Settings(worker_enabled=True)
    app.dependency_overrides[settings_dependency]=lambda:settings
    try:
        credentials={'email':'real-memory-'+secrets.token_hex(6)+'@example.com','password':secrets.token_urlsafe(24)}
        c.post('/api/v1/auth/register',json=credentials).raise_for_status()
        c.post('/api/v1/auth/login',json=credentials).raise_for_status()
        content='Le code de validation du repere est NEXUS_MEMORY_OK.'
        if source=='late_document':
            content='Introduction générale au projet.\n'*140+content
        response=(c.post('/api/v1/memory/notes/from-document',json={'filename':'repere.txt','content':content})
            if source in ('document','late_document') else c.post('/api/v1/memory/notes',json={'title':'Repere recette locale','content':content}))
        response.raise_for_status();note=response.json()
        c.post('/api/v1/memory/notes/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).raise_for_status()
        started=time.monotonic()
        response=c.post('/api/v1/super-agent/missions',json={
            'prompt':'Donne uniquement le code de validation présent dans la source et cite son repère entre crochets.',
            'context_query':'repere'})
        response.raise_for_status();mid=response.json()['id']
        if source=='late_document' and response.json()['context_sources'][0]['excerpt_start']<=350:
            pytest.fail('Expected a passage beyond the beginning of the document',pytrace=False)
        assert asyncio.run(run_once(provider=OllamaProvider(settings),settings=settings,session_factory=sessionmaker(bind=engine)))
        mission=c.get('/api/v1/super-agent/missions/'+mid).json()
        if not (mission['status']=='succeeded' and mission['output'] and 'NEXUS_MEMORY_OK' in mission['output'] and '[S1]' in mission['output']):
            pytest.fail('Real provider did not return the expected marker and source citation',pytrace=False)
        response=c.post('/api/v1/tools/actions',json={'tool_key':'mission.report','mission_id':mid})
        response.raise_for_status();action=response.json()
        response=c.post('/api/v1/tools/actions/'+action['id']+'/approve',json={'fingerprint':action['fingerprint']})
        response.raise_for_status();artifact=response.json()['artifact_id']
        response=c.get('/api/v1/tools/artifacts/'+artifact+'/download');response.raise_for_status()
        if response.text!=action['preview'] or 'NEXUS_MEMORY_OK' not in response.text:
            pytest.fail('Downloaded report differs from the reviewed content',pytrace=False)
        print({'provider':'real_local_ollama','status':mission['status'],'elapsed_seconds':round(time.monotonic()-started,2),
            'sources':len(mission['context_sources']),'citation_present':True,'report_download_verified':True,
            'late_document':source=='late_document'},flush=True)
    finally:
        app.dependency_overrides.pop(settings_dependency,None)
