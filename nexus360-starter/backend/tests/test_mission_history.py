"""Private keyset history using synthetic stored records, no model inference."""
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.main import app
from app.models import AuditEvent
from app.page_cursor import InvalidCursor, decode_cursor, encode_cursor
from app.super_agent.history import DOMAIN
from app.super_agent.models import Mission, STATUSES
from test_super_agent import sign_in

URL='/api/v1/super-agent/history'
STAMP=datetime(2026,12,13,tzinfo=timezone.utc)


def seed(engine,owner,count=35):
    with Session(engine) as db:
        for i in range(count):
            profile=('super_agent','developer','quality_control')[i%3]
            db.add(Mission(id=str(UUID(int=i+1)),owner_id=owner,agent_key=profile,
                execution_mode='orchestrated' if profile=='super_agent' else 'single',model='qwen2.5:3b',
                prompt=f'Mission historique {i+1:02d}. '+('x'*130)+' HIDDEN_TAIL_PRIVATE',
                output='HIDDEN_OUTPUT_PRIVATE' if STATUSES[i%6]=='succeeded' else None,
                context_sources=[{'label':'S1','note_id':str(uuid4()),'title':'Private source',
                    'excerpt':'HIDDEN_SOURCE_PRIVATE','content_hash':'f'*64}],
                status=STATUSES[i%6],correlation_id=str(uuid4()),created_at=STAMP,updated_at=STAMP))
        db.commit()


def test_history_is_authenticated_private_lightweight_and_tie_stable(client):
    c,engine=client
    assert c.get(URL).status_code==401
    owner=sign_in(c);seed(engine,owner)
    seen=[];cursor=None
    with Session(engine) as db:
        before=db.scalar(select(func.count()).select_from(AuditEvent))
    while True:
        params={'limit':7,**({'cursor':cursor} if cursor else {})}
        response=c.get(URL,params=params);assert response.status_code==200
        assert response.headers['cache-control']=='no-store'
        for forbidden in ('HIDDEN_TAIL_PRIVATE','HIDDEN_OUTPUT_PRIVATE','HIDDEN_SOURCE_PRIVATE'):
            assert forbidden not in response.text
        page=response.json();seen.extend(row['id'] for row in page['items'])
        for row in page['items']:
            assert len(row['prompt_excerpt'])==120 and row['created_at'].endswith('+00:00')
            assert not {'prompt','output','context_sources','workflow_signature'} & set(row)
        cursor=page['next_cursor']
        if not cursor:break
    assert seen==[str(UUID(int=i)) for i in range(35,0,-1)] and len(set(seen))==35
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent))==before
    # Existing full-detail/list contracts remain available to their owner.
    assert 'output' in c.get('/api/v1/super-agent/missions?limit=1').json()['items'][0]


def test_history_cursor_is_bound_to_owner_filters_and_domain(client):
    c,engine=client
    owner=sign_in(c);seed(engine,owner)
    first=c.get(URL,params={'limit':2}).json();cursor=first['next_cursor']
    for params in [{'state':'failed'},{'agent_key':'developer'},{'execution_mode':'single'},
        {'since':'2026-12-12T00:00:00Z'},{'until':'2026-12-14T00:00:00Z'}]:
        assert c.get(URL,params={**params,'cursor':cursor}).status_code==422
    assert c.get(URL,params={'cursor':cursor[:-1]+('a' if cursor[-1]!='a' else 'b')}).status_code==422
    assert c.get('/api/v1/auth/audit-events',params={'cursor':cursor}).status_code==422
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as other:
        sign_in(other,'other-history@example.com')
        assert other.get(URL,params={'cursor':cursor}).status_code==422
        assert other.get(URL,params={'owner_id':owner}).json()['items']==[]


def test_filters_dates_and_insertions_between_pages(client):
    c,engine=client
    owner=sign_in(c);seed(engine,owner)
    filters={'state':'failed','agent_key':'quality_control','execution_mode':'single',
        'since':STAMP.isoformat(),'until':STAMP.isoformat(),'limit':2}
    page=c.get(URL,params=filters).json()
    assert page['items'] and all(row['status']=='failed' and row['agent_key']=='quality_control' for row in page['items'])
    equivalent={**filters,'since':'2026-12-13T01:00:00+01:00','cursor':page['next_cursor']}
    assert c.get(URL,params=equivalent).status_code==200
    first=c.get(URL,params={'limit':5}).json()
    with Session(engine) as db:
        db.add(Mission(id=str(UUID(int=999)),owner_id=owner,agent_key='developer',execution_mode='single',
            model='qwen2.5:3b',prompt='Newer synthetic record',status='queued',correlation_id=str(uuid4()),created_at=STAMP+timedelta(days=1)))
        db.commit()
    second=c.get(URL,params={'limit':5,'cursor':first['next_cursor']}).json()
    assert not {row['id'] for row in first['items']} & {row['id'] for row in second['items']}
    assert str(UUID(int=999)) not in [row['id'] for row in second['items']]
    assert c.get(URL).json()['items'][0]['id']==str(UUID(int=999))


@pytest.mark.parametrize('params',[{'limit':0},{'limit':51},{'state':'unknown'},{'agent_key':'shell'},
    {'execution_mode':'auto'},{'since':'2026-12-13T01:00:00'},
    {'since':'2026-12-14T00:00:00Z','until':'2026-12-13T00:00:00Z'},
    {'since':'9999-12-31T23:59:59-14:00'},{'cursor':'invalid'},{'cursor':'x'*2049}])
def test_invalid_history_requests_are_rejected(client,params):
    c,_=client;sign_in(c)
    assert c.get(URL,params=params).status_code==422


def test_shared_cursor_keeps_legacy_audit_signatures_compatible():
    from app.audit import _decode_cursor, _encode_cursor
    owner,record=str(uuid4()),str(uuid4())
    filters={'action':'auth.login','outcome':None,'actor_id':None,'since':None,'until':None}
    scope='user:'+owner
    # Independent copy of the pre-refactor wire format; no key is printed.
    raw=json.dumps({'v':1,'scope':scope,'filters':filters,'at':STAMP.isoformat(),'id':record},sort_keys=True,separators=(',',':')).encode()
    encoded=base64.urlsafe_b64encode(raw).decode().rstrip('=')
    key=hmac.new(os.environ['NEXUS_JWT_SECRET'].encode(),b'nexus-audit-cursor-v1',hashlib.sha256).digest()
    old=encoded+'.'+hmac.new(key,encoded.encode(),hashlib.sha256).hexdigest()
    assert _encode_cursor(scope,filters,SimpleNamespace(occurred_at=STAMP,id=record))==old
    assert _decode_cursor(old,scope,filters)==(STAMP,record)
    with pytest.raises(InvalidCursor):decode_cursor(DOMAIN,old,scope,filters)


def test_common_organization_does_not_share_history(client):
    c,engine=client;owner=sign_in(c);seed(engine,owner,3)
    org=c.post('/api/v1/organizations',json={'name':'History isolation'}).json()['id']
    token=c.post('/api/v1/organizations/'+org+'/invitations',json={'email':'history-colleague@example.com','role':'admin'}).json()['token']
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as colleague:
        sign_in(colleague,'history-colleague@example.com')
        colleague.post('/api/v1/organizations/accept-invitation',json={'token':token}).raise_for_status()
        assert colleague.get(URL,params={'organization_id':org,'owner_id':owner}).json()['items']==[]
