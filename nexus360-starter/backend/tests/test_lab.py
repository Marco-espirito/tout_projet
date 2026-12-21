"""Ordinary suite uses controlled runner responses. See manual_lab for real execution."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import lab
from app.main import app
from app.models import AuditEvent
from test_super_agent import HEADERS, sign_in

BASE = '/api/v1/lab/'
PROJECT = {'original':'', 'code':'function solve(n){return n*2}', 'cases':[{'input':3,'expected':6}]}


def prepare(client, project=PROJECT):
    response = client.post(BASE+'preview',json=project)
    response.raise_for_status()
    review = response.json()
    assert review['diff'].startswith('--- a/solution.js')
    return BASE+review['id'], {'fingerprint':review['fingerprint'],'project':project}


def test_lab_permissions_and_exact_review(client, monkeypatch):
    c, engine = client
    assert c.post(BASE+'preview',json=PROJECT).status_code == 401
    sign_in(c)
    path, body = prepare(c)
    with TestClient(app,headers=HEADERS) as other:
        sign_in(other,'other-lab@example.com')
        assert other.post(path+'/run',json=body).status_code == 404
    calls = []
    def execute(project):
        calls.append(project)
        return [lab.Outcome(passed=True,actual=6,error=None)]
    monkeypatch.setattr(lab,'execute',execute)
    for change in [{'code':'throw 1'}, {'original':'different'}, {'cases':[{'input':5,'expected':10}]}]:
        assert c.post(path+'/run',json={**body,'project':{**PROJECT,**change}}).status_code == 409
    assert c.post(path+'/run',json={**body,'allow_network':True}).status_code == 422
    assert not calls
    assert c.post(path+'/run',json=body).json()[0]['passed']
    assert c.post(path+'/run',json=body).json()[0]['actual']==6
    assert len(calls)==1
    assert c.post(path+'/cancel',json=body).status_code==409
    with Session(engine) as db:
        events=list(db.scalars(select(AuditEvent).where(AuditEvent.target_id==path.split('/')[-1])))
        assert {e.details['lab_state'] for e in events} == {'pending','running','done'}
        assert all(list(e.details)==['lab_state'] for e in events)


def test_lab_cancel_expiry_failure(client,monkeypatch):
    c,engine=client
    sign_in(c)
    path,body=prepare(c)
    assert c.post(path+'/cancel',json=body).status_code==200
    assert c.post(path+'/run',json=body).status_code==409
    path,body=prepare(c)
    with monkeypatch.context() as m:
        later=lab.now()+timedelta(minutes=11)
        m.setattr(lab,'now',lambda:later)
        assert c.post(path+'/run',json=body).status_code==409
    def unavailable(project):
        raise TimeoutError()
    monkeypatch.setattr(lab,'execute',unavailable)
    assert c.post(path+'/run',json=body).status_code==503
    assert c.post(path+'/run',json=body).status_code==409


def test_lab_concurrent(client,monkeypatch):
    c, engine=client
    if engine.dialect.name!='postgresql':
        pytest.skip('PostgreSQL locking')
    sign_in(c)
    path,body=prepare(c)
    calls=[]
    def execute(project):
        calls.append(1)
        return [lab.Outcome(passed=False,actual=2,error=None)]
    monkeypatch.setattr(lab,'execute',execute)
    with ThreadPoolExecutor(2) as pool:
        statuses=list(pool.map(lambda _:c.post(path+'/run',json=body).status_code, range(2)))
    assert 200 in statuses and set(statuses)<={200,409} and len(calls)==1


@pytest.mark.parametrize('bad',[{'file':'/secret'},{'code':' '},{'cases':[]},{'cases':PROJECT['cases']*9},
    {'cases':[{'input':1,'expected':2,'command':'test'}]},{'code':'x'*12001}])
def test_closed_project_contract(client,bad):
    c,_=client
    sign_in(c)
    assert c.post(BASE+'preview',json={**PROJECT,**bad}).status_code==422

