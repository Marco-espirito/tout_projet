"""Private supervision tests use stored synthetic records, never real inference."""
from datetime import timedelta
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.main import app
from app.models import AuditEvent
from app.memory.models import KnowledgeNote
from app.memory.service import note_hash
from app.super_agent.models import Mission
from app.super_agent.service import now
from app.tools.models import Artifact, ToolAction
from test_super_agent import sign_in

OVERVIEW='/api/v1/supervision/overview'
ACTIONS='/api/v1/tools/actions'
SECRET_TEXT='Synthetic private content absent from summaries'


def seed(engine,owner):
    stamp=now()
    with Session(engine) as db:
        missions=[]
        for state in ['queued','running','cancel_requested','cancelled','succeeded','failed']:
            row=Mission(owner_id=owner,agent_key='super_agent',model='qwen2.5:3b',prompt=SECRET_TEXT,
                output=SECRET_TEXT if state=='succeeded' else None,status=state,
                error_code='interrupted' if state=='failed' else None,correlation_id=str(uuid4()))
            db.add(row);db.flush();missions.append(row)
        succeeded=missions[4]
        actions=[]
        for index,state in enumerate(['pending','pending','executed','rejected']):
            row=ToolAction(owner_id=owner,mission_id=succeeded.id,tool_key='mission.report',status=state,
                filename=f'nexus-rapport-{index}.md',preview=SECRET_TEXT,fingerprint='f'*64,content_hash='e'*64,
                expires_at=stamp+timedelta(minutes=10) if index==0 else stamp-timedelta(seconds=1))
            db.add(row);db.flush();actions.append(row)
        artifact=Artifact(owner_id=owner,action_id=actions[2].id,filename=actions[2].filename,
            content=SECRET_TEXT,byte_size=len(SECRET_TEXT.encode()),content_hash='e'*64)
        db.add(artifact);db.flush();actions[2].artifact_id=artifact.id
        for confirmed,archived in [(False,False),(True,False),(False,True)]:
            digest=note_hash('Private title',SECRET_TEXT)
            db.add(KnowledgeNote(owner_id=owner,title='Private title',content=SECRET_TEXT,origin='user',
                content_hash=digest,confirmed_hash=digest if confirmed else None,archived=archived))
        db.commit()
        return [row.id for row in missions],[row.id for row in actions]


def test_overview_and_action_lists_require_authentication(client):
    c,_=client
    assert c.get(OVERVIEW).status_code==401
    assert c.get(ACTIONS).status_code==401


def test_overview_and_lists_are_owned_bounded_and_content_free(client):
    c,engine=client
    owner=sign_in(c)
    mission_ids,action_ids=seed(engine,owner)
    with Session(engine) as db:
        before=db.scalar(select(func.count()).select_from(AuditEvent))
    response=c.get(OVERVIEW);assert response.status_code==200
    assert response.headers['cache-control']=='no-store'
    data=response.json()
    assert set(data['missions'].values())=={1}
    assert data['reports']=={'pending':1,'expired':1,'executed':1,'rejected':1}
    assert data['draft_notes']==1 and data['artifacts']==1
    assert {row['id'] for row in data['followed_missions']}=={mission_ids[i] for i in [0,1,2,5]}
    assert data['followed_missions'][-1]['status']=='failed'
    for state,index in [('pending',0),('expired',1),('executed',2),('rejected',3)]:
        listed=c.get(ACTIONS,params={'state':state});assert listed.status_code==200
        assert listed.headers['cache-control']=='no-store'
        row=listed.json()['items'][0]
        assert row['id']==action_ids[index] and row['effective_status']==state
        assert 'preview' not in row and 'fingerprint' not in row and 'content_hash' not in row
        assert row['expires_at'].endswith('+00:00')
        assert SECRET_TEXT not in listed.text
    assert SECRET_TEXT not in response.text and 'Private title' not in response.text
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as other:
        sign_in(other,'other-supervision@example.com')
        empty=other.get(OVERVIEW,params={'owner_id':owner}).json()
        assert set(empty['missions'].values())=={0} and set(empty['reports'].values())=={0}
        assert empty['followed_missions']==[] and empty['draft_notes']==empty['artifacts']==0
        assert other.get(ACTIONS,params={'owner_id':owner}).json()['items']==[]
        assert other.get(ACTIONS+'/'+action_ids[0]).status_code==404
    with Session(engine) as db:
        assert db.get(ToolAction,action_ids[1]).status=='pending'  # Expiry is derived, never a write.
        own_events=db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.actor_id==owner))
        assert own_events==before


def test_lists_validate_state_and_bounds_and_prioritize_active_missions(client):
    c,engine=client
    owner=sign_in(c)
    seed(engine,owner)
    for params in [{'state':'unknown'},{'limit':0},{'limit':51}]:
        assert c.get(ACTIONS,params=params).status_code==422
    with Session(engine) as db:
        for _ in range(15):
            db.add(Mission(owner_id=owner,agent_key='developer',model='qwen2.5:3b',prompt=SECRET_TEXT,
                status='failed',error_code='timeout',correlation_id=str(uuid4()),created_at=now()+timedelta(seconds=1)))
        db.commit()
    rows=c.get(OVERVIEW).json()['followed_missions']
    assert len(rows)==10 and {row['status'] for row in rows[:3]}=={'queued','running','cancel_requested'}
    assert len(c.get(ACTIONS,params={'limit':1}).json()['items'])==1


def test_counts_follow_authoritative_approval_and_remain_read_only(client):
    c,engine=client
    owner=sign_in(c)
    with Session(engine) as db:
        mission=Mission(owner_id=owner,agent_key='super_agent',model='qwen2.5:3b',prompt=SECRET_TEXT,
            output='Synthetic completed result',status='succeeded',correlation_id=str(uuid4()))
        db.add(mission);db.commit();mid=mission.id
    action=c.post(ACTIONS,json={'tool_key':'mission.report','mission_id':mid}).json()
    assert c.get(OVERVIEW).json()['reports']['pending']==1
    assert c.get(ACTIONS).json()['items'][0]['id']==action['id']
    approved=c.post(ACTIONS+'/'+action['id']+'/approve',json={'fingerprint':action['fingerprint']})
    assert approved.status_code==200
    snapshot=c.get(OVERVIEW).json()
    assert snapshot['reports']['pending']==0 and snapshot['reports']['executed']==1 and snapshot['artifacts']==1
    assert c.get(ACTIONS).json()['items']==[]
    assert c.get(ACTIONS,params={'state':'executed'}).json()['items'][0]['id']==action['id']


def test_shared_organization_does_not_share_personal_supervision(client):
    c,engine=client
    owner=sign_in(c)
    _,actions=seed(engine,owner)
    org=c.post('/api/v1/organizations',json={'name':'Supervision isolation'}).json()['id']
    invitation=c.post('/api/v1/organizations/'+org+'/invitations',json={'email':'shared-supervision@example.com','role':'viewer'}).json()['token']
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as colleague:
        sign_in(colleague,'shared-supervision@example.com')
        colleague.post('/api/v1/organizations/accept-invitation',json={'token':invitation}).raise_for_status()
        overview=colleague.get(OVERVIEW,params={'organization_id':org,'owner_id':owner}).json()
        assert overview['followed_missions']==[] and set(overview['missions'].values())=={0}
        assert set(overview['reports'].values())=={0}
        assert colleague.get(ACTIONS).json()['items']==[]
        assert colleague.get(ACTIONS+'/'+actions[0]).status_code==404
