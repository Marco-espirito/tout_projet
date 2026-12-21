"""Live runner on isolated Docker volume and disposable database."""
import asyncio
import re
from sqlalchemy.orm import sessionmaker

from app.super_agent.worker import run_once
from app.super_agent.config import Settings
from test_super_agent import ai_client, create, sign_in
from test_lab import prepare, PROJECT


def test_runner(client):
    c,engine=client
    assert engine.url.database=='lab_recipe'
    sign_in(c)
    path,body=prepare(c,{**PROJECT,'code':'function solve(){globalThis.x=(globalThis.x||0)+1;return globalThis.x}',
                         'cases':[{'input':3,'expected':1}]*2})
    rows=c.post(path+'/run',json=body).json()
    assert len(rows)==2 and all(r['passed'] for r in rows)
    for code,error in [
        ('function solve(n){return n*2}',None),
        ('function solve(n){while(true){}}','timeout'),
        ('function solve(n){return NaN}','runtime'),
        ('async function solve(n){return 6}','invalid_output'),
        ('function solve(n){return globalThis.secret}','invalid_output'),
        ('function solve(n){return new ArrayBuffer(30000000)}','runtime'),
        ('function solve(n){return process.env}','ReferenceError'),
        ('function solve(n){return fetch("https://example.com")}','ReferenceError'),
        ('function solve(n){return require("fs")}','ReferenceError'),
        ('function solve(n){return "x".repeat(5000)}','invalid_output'),
        ('function solve(n){return n*2}',None)
    ]:
        path,body=prepare(c,{**PROJECT,'code':code})
        result=c.post(path+'/run',json=body)
        result.raise_for_status()
        assert result.json()[0]['error']==error
        assert result.json()[0]['passed']==(error is None)


def test_model_to_runner(ai_client):
    c,engine,*_=ai_client
    assert engine.url.database=='lab_recipe'
    sign_in(c)
    mission=create(c,agent_key='developer',prompt='/code Retourner n multiplié par 2 au lieu de n plus 2. function solve(n){return n+2}')
    mission.raise_for_status()
    settings=Settings(worker_enabled=True,ollama_url='http://host.docker.internal:11434')
    assert asyncio.run(run_once(session_factory=sessionmaker(bind=engine),settings=settings))
    result=c.get('/api/v1/super-agent/missions/'+mission.json()['id']).json()
    assert result['status']=='succeeded',result['error_code']
    code=re.sub(r'^\x60{3}(?:javascript|js)?\s*|\s*\x60{3}$','',result['output'].strip())
    path,body=prepare(c,{**PROJECT,'code':code,'original':'function solve(n){return n+2}'})
    executed=c.post(path+'/run',json=body)
    executed.raise_for_status()
    assert executed.json()[0]['passed']

