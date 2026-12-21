"""Synthetic responses, no real network in the default suite."""
import asyncio
import socket
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import app
from app.memory import research
from test_super_agent import ai_client, create, sign_in, HEADERS

ROOT = '/api/v1/research/'
NOTES = '/api/v1/memory/notes/'


def test_private_fragments_and_citations(ai_client, monkeypatch):
    client, *_ = ai_client
    sign_in(client)

    async def pages(body):
        return [{'pageid': 42, 'title':'Source', 'extract':'x'*10000 + ' motrare passage utile'}]

    monkeypatch.setattr(research, 'wikipedia', pages)
    result = client.post(ROOT+'search', json={'language':'fr','query':'test'}).json()[0]
    assert result['url'] == 'https://fr.wikipedia.org/?curid=42'
    rows = client.post(ROOT+'article', json={'language':'fr','page':42}).json()
    assert len(rows) == 2 and rows[1]['provenance']['part'] == 2
    assert create(client, context_query='motrare').status_code == 409
    row = rows[1]
    path = NOTES+row['id']
    with TestClient(app, headers=HEADERS) as other:
        sign_in(other,'reader@example.org')
        assert other.get(path).status_code == 404
    client.post(path+'/confirm', json={'expected_hash':row['content_hash']}).raise_for_status()
    mission = create(client, context_query='motrare').json()
    source = mission['context_sources'][0]
    assert source['provenance']['url'] == result['url']
    assert source['provenance']['consulted']
    assert 'motrare' in source['excerpt']
    client.patch(path,json={'title':'New','content':'different','expected_hash':row['content_hash']}).raise_for_status()
    assert client.get('/api/v1/super-agent/missions/'+mission['id']).json()['context_sources'] == [source]


@pytest.mark.parametrize('address',['127.0.0.1','169.254.169.254','10.3.2.1','224.0.0.1'])
def test_private_resolution_refused(monkeypatch, address):
    async def run():
        async def lookup(*args, **kwargs):
            return [(socket.AF_INET, None, None, None, (address,443))]
        monkeypatch.setattr(asyncio.get_running_loop(),'getaddrinfo', lookup)
        with pytest.raises(HTTPException) as error:
            await research.wikipedia(research.Search(language='fr',query='Paris'))
        assert error.value.status_code == 502
    asyncio.run(run())


def test_document_bounds_and_access(client, monkeypatch):
    c, _ = client
    assert c.post(ROOT+'search',json={'language':'fr','query':'ok'}).status_code == 401
    sign_in(c)
    assert c.post(ROOT+'article',json={'language':'fr','page':1,'url':'http://localhost'}).status_code == 422
    for name in ['../bad.pdf','x.docm','a.exe','a%2fb.pdf']:
        assert c.post(ROOT+'document',headers={'X-Document-Name':name},content=b'x').status_code == 422
    assert c.post(ROOT+'document',headers={'X-Document-Name':'f.pdf'},content=b'x'*8388609).status_code == 413

    async def parsed(client, method, url, **kwargs):
        assert url == 'http://parser:8080/pdf'
        return {'text':'Page 1 exemple', 'ocr':True}
    monkeypatch.setattr(research,'bounded_json',parsed)
    row = c.post(ROOT+'document',headers={'X-Document-Name':'f.pdf'},content=b'x').json()[0]
    assert row['provenance']['ocr'] and not row['confirmed_hash']

