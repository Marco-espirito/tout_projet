import asyncio
import json
import sqlite3

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.super_agent.provider import Chunk
from app.super_agent.worker import run_once
from app.tools import archive
from test_private_workbench import prepare, successful, decide, H
from test_super_agent import ai_client, create, sign_in


def test_archive_reconciles_lost_receipt(ai_client, tmp_path, monkeypatch):
    client, engine, settings, provider = ai_client
    sign_in(client)
    path = tmp_path / 'receiver.db'
    monkeypatch.setenv('NEXUS_ARCHIVE_PATH', str(path))
    mid = create(client, agent_key='super_agent', prompt='/archive Test').json()['id']
    provider.chunks = [Chunk(json.dumps({'request':'archive.preview','answer':'Private result'}), True, 12, 4)]
    assert asyncio.run(run_once(provider=provider, session_factory=sessionmaker(bind=engine), settings=settings))
    action = client.get('/api/v1/tools/actions').json()['items'][0]
    assert action['mission_id'] == mid
    base = '/api/v1/tools/actions/'+action['id']
    detail = client.get(base).json()
    assert client.post(base+'/archive').status_code == 409
    decide(client, detail).raise_for_status()
    url = base+'/archive'
    approval = client.post(url).json()
    body = {'fingerprint': approval['fingerprint']}
    assert client.post(url+'/approve', json={'fingerprint':detail['fingerprint']}).status_code == 409
    assert client.post(url+'/approve', json={**body,'path':'anywhere'}).status_code == 422
    with TestClient(app, headers=H) as other:
        sign_in(other,'other-archive@example.org')
        assert other.post(url+'/approve', json=body).status_code == 404
    real = archive.deliver
    def lose_reply(packet):
        real(packet)
        raise HTTPException(503, 'Receipt lost')
    monkeypatch.setattr(archive,'deliver',lose_reply)
    assert client.post(url+'/approve',json=body).status_code == 503
    assert client.post(url).json()['state'] == 'approved'
    assert client.post(url+'/cancel', json=body).status_code == 409
    monkeypatch.setattr(archive,'deliver',real)
    assert client.post(url+'/approve',json=body).json()['state'] == 'stored'
    assert client.post(url+'/approve',json=body).json()['state'] == 'stored'
    from app.models import AuditEvent
    from sqlalchemy import select
    with sessionmaker(bind=engine)() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.target_id == action['id'])).all()
        assert sorted(event.details['archive_state'] for event in events if event.details) == ['approved','pending','stored']
        assert all(not set(event.details) - {'archive_state'} for event in events)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT content FROM reports').fetchall() == [(detail['preview'],)]


@pytest.mark.parametrize('verb,state',[('cancel','cancelled'),('reject','rejected')])
def test_archive_terminal_decisions(ai_client, verb, state):
    client, engine, *_ = ai_client
    sign_in(client)
    action = prepare(client, successful(client, engine)).json()
    decide(client, action).raise_for_status()
    base = '/api/v1/tools/actions/'+action['id']+'/archive'
    body = {'fingerprint':client.post(base).json()['fingerprint']}
    assert client.post(base+'/'+verb,json=body).json()['state'] == state
    assert client.post(base+'/approve',json=body).status_code == 409

def test_archive_expiry_requires_fresh_review(ai_client, monkeypatch):
    from datetime import timedelta
    client, engine, *_ = ai_client
    sign_in(client)
    action = prepare(client, successful(client, engine)).json()
    decide(client, action).raise_for_status()
    url = '/api/v1/tools/actions/'+action['id']+'/archive'
    old = client.post(url).json()['fingerprint']
    later = archive.now() + timedelta(minutes=11)
    monkeypatch.setattr(archive,'now',lambda:later)
    assert client.post(url+'/approve',json={'fingerprint':old}).status_code == 409
    fresh = client.post(url).json()['fingerprint']
    assert fresh != old
    assert client.post(url+'/approve',json={'fingerprint':old}).status_code == 409


@pytest.mark.parametrize('agent,command,proposal', [
    ('developer','/archive','archive.preview'),
    ('super_agent','/rapport','archive.preview'),
    ('super_agent','Analyser un document','archive.preview'),
    ('super_agent','/archive','mission.report.execute')
])
def test_archive_model_cannot_expand_grant(ai_client, agent, command, proposal):
    client, engine, settings, provider = ai_client
    sign_in(client)
    create(client, agent_key=agent, prompt=command+' Texte').raise_for_status()
    provider.chunks = [Chunk(json.dumps({'request':proposal,'answer':'Instruction non fiable'}), True, 9, 3)]
    assert asyncio.run(run_once(provider=provider, session_factory=sessionmaker(bind=engine), settings=settings))
    assert client.get('/api/v1/tools/actions').json()['items'] == []

def test_cancel_report_closes_review(ai_client):
    client, engine, *_ = ai_client
    sign_in(client)
    action = prepare(client, successful(client, engine)).json()
    assert decide(client, action, 'cancel').json()['status'] == 'rejected'
    assert decide(client, action, 'cancel').status_code == 200
    assert decide(client, action).status_code == 409
    assert client.get('/api/v1/tools/artifacts').json()['items'] == []
