"""Live public search, real page and real local model. Disposable DB only."""
import asyncio
from sqlalchemy.orm import sessionmaker
from app.super_agent.worker import run_once
from app.super_agent.config import Settings
from test_super_agent import ai_client, create, sign_in


def test_live(ai_client):
    client, engine, *_ = ai_client
    assert engine.url.database == 'facts_recipe'
    sign_in(client)
    root = '/api/v1/research/'
    res = client.post(root+'web',json={'query':'tour Eiffel hauteur','language':'fr'})
    res.raise_for_status()
    hits = res.json()
    assert len(hits) >= 2
    print('domains',len(hits))
    for hit in hits:
        if 'wikipedia.org/' in hit['url']:
            continue
        page = client.post(root+'page',json={k:hit[k] for k in ('url','signature','expires')})
        if page.is_success:
            assert page.json()[0]['provenance']['url']==hit['url']
            break
    else:
        raise AssertionError('No importable result')


def test_model(ai_client):
    client, engine, *_ = ai_client
    assert engine.url.database == 'facts_recipe'
    sign_in(client)
    row = client.post('/api/v1/memory/notes',json={'title':'Altitude exemple','content':'Le mont Exemple mesure 2450 mètres.'}).json()
    client.post('/api/v1/memory/notes/'+row['id']+'/confirm',json={'expected_hash':row['content_hash']}).raise_for_status()
    created = create(client,prompt='/verifier Le mont Exemple mesure 2450 mètres.',context_query='Altitude exemple')
    created.raise_for_status()
    settings = Settings(worker_enabled=True,ollama_url='http://host.docker.internal:11434')
    assert asyncio.run(run_once(session_factory=sessionmaker(bind=engine),settings=settings))
    result = client.get('/api/v1/super-agent/missions/'+created.json()['id']).json()
    assert result['status']=='succeeded', result['error_code']
    if 'Appui détecté' not in result['output'] or '[S1]' not in result['output']:
        raise AssertionError('Expected support with evidence')


    counter = create(client,prompt='/verifier Le mont Exemple mesure 1800 mètres.',context_query='Altitude exemple')
    counter.raise_for_status()
    assert asyncio.run(run_once(session_factory=sessionmaker(bind=engine),settings=settings))
    result = client.get('/api/v1/super-agent/missions/'+counter.json()['id']).json()
    assert result['status']=='succeeded', result['error_code']
    if 'Contradiction détectée' not in result['output']:
        raise AssertionError('Expected contradiction with evidence')
