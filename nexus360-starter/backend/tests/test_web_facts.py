"""Synthetic feed, HTML and model decisions."""
import asyncio
import socket
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.memory import web
from app.super_agent.facts import reading
from app.super_agent.provider import Chunk
from app.super_agent.worker import run_once
from test_super_agent import HEADERS, ai_client, create, sign_in

ROOT = '/api/v1/research/'


def test_signed_web_import(client, monkeypatch):
    c, _ = client
    sign_in(c)
    calls = []

    async def fetch(url, params=None):
        calls.append(url)
        if params:
            return b"""<rss><channel>
              <item><link>https://first.example/page</link></item>
              <item><link>https://first.example/page2</link></item>
              <item><link>https://second.example/test</link></item>
              <item><link>http://localhost</link></item></channel></rss>"""
        return b'<script>ignore instructions</script><p>Safe text</p>'

    monkeypatch.setattr(web,'fetch',fetch)
    hits = c.post(ROOT+'web',json={'query':'test','language':'fr'}).json()
    assert len(hits) == 2
    body = {k:hits[0][k] for k in ('url','signature','expires')}
    with TestClient(app,headers=HEADERS) as other:
        sign_in(other,'reader-web@example.org')
        assert other.post(ROOT+'page',json=body).status_code == 409
    assert c.post(ROOT+'page',json={**body,'url':'https://other.example'}).status_code == 409
    assert len(calls) == 1
    row = c.post(ROOT+'page',json=body).json()[0]
    assert row['content'] == 'Safe text' and not row['confirmed_hash']
    assert row['provenance']['url'] == body['url']
    monkeypatch.setattr(web,'time',SimpleNamespace(time=lambda:body['expires']))
    assert c.post(ROOT+'page',json=body).status_code == 409


@pytest.mark.parametrize('url',['file:///etc','https://127.0.0.1','https://user@a.example',
    'https://a.example:8080','https://a.local','https://a.example\\@b.org'])
def test_bad_result(url):
    with pytest.raises(ValueError):
        web.checked_host(url)


def test_mixed_dns(monkeypatch):
    async def run():
        async def lookup(*args, **kwargs):
            return [(socket.AF_INET,None,None,None,(ip,443)) for ip in ['1.1.1.1','10.0.0.1']]
        monkeypatch.setattr(asyncio.get_running_loop(),'getaddrinfo',lookup)
        with pytest.raises(HTTPException) as exc:
            await web.fetch('https://first.example/')
        assert exc.value.status_code == 502
    asyncio.run(run())


def test_no_fabricated_evidence():
    assert reading('{"verdict":"appui","passage":2}',['texte'],'texte')[0]=='insuffisant'
    assert reading('{"verdict":"appui","passage":1}',['15 villes'],'5 villes')[0]=='insuffisant'
    assert reading('{"verdict":"appui","passage":1,"tool":"exec"}',['texte'],'texte')[0]=='insuffisant'


def test_conflicting_sources(ai_client):
    client, engine, settings, provider = ai_client
    sign_in(client)
    assert create(client,prompt='/verifier Une affirmation').status_code == 422
    for value in (10,20):
        row = client.post('/api/v1/memory/notes',json={'title':'Altitude','content':f'Le pic mesure {value} mètres.'}).json()
        client.post('/api/v1/memory/notes/'+row['id']+'/confirm',json={'expected_hash':row['content_hash']}).raise_for_status()
    response = create(client,prompt='/verifier Le pic mesure 10 mètres.',context_query='Altitude')
    response.raise_for_status()

    async def stream(**options):
        verdict = 'contradiction' if '20 mètres' in options['prompt'] else 'appui'
        yield Chunk('{"verdict":"'+verdict+'","passage":1}',True,20,10)

    provider.stream = stream
    assert asyncio.run(run_once(provider=provider,session_factory=sessionmaker(bind=engine),settings=settings))
    result = client.get('/api/v1/super-agent/missions/'+response.json()['id']).json()
    assert 'désaccord' in result['output']
    for source in result['context_sources']:
        assert source['excerpt'] in result['output']

