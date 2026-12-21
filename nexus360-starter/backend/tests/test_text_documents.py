"""Text import tests use synthetic documents and controlled provider diagnostics."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app
from test_super_agent import ai_client, sign_in, create

BASE='/api/v1/memory/notes'


def imported(c,filename='repere.md',content='Repere : document privé.'):
    return c.post(BASE+'/from-document',content=json.dumps({'filename':filename,'content':content},ensure_ascii=True),headers={'Content-Type':'application/json'})


def test_import_stays_draft_records_provenance_and_private_context(ai_client):
    c,engine,*_=ai_client
    sign_in(c)
    response=imported(c,content='\ufeffRepere : document privé.\r\nLigne deux.\r\n')
    assert response.status_code==201,response.text
    note=response.json()
    assert note['origin']=='document' and note['confirmed_hash'] is None
    assert note['source_filename']=='repere.md' and note['content']=='Repere : document privé.\nLigne deux.'
    original_hash=hashlib.sha256(note['content'].encode()).hexdigest()
    assert note['source_text_hash']==original_hash
    assert create(c,context_query='repere').status_code==409
    c.post(BASE+'/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).raise_for_status()
    mission=create(c,context_query='repere').json()
    snapshot=mission['context_sources'][0]
    assert snapshot['source_filename']=='repere.md' and snapshot['source_text_hash']==original_hash
    changed=c.patch(BASE+'/'+note['id'],json={'title':'Titre corrigé','content':'Texte modifié', 'expected_hash':note['content_hash']}).json()
    assert changed['source_text_hash']==original_hash and changed['confirmed_hash'] is None
    assert c.get('/api/v1/super-agent/missions/'+mission['id']).json()['context_sources'][0]==snapshot
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as other:
        sign_in(other,'other-document@example.com')
        assert other.get(BASE+'/'+note['id']).status_code==404
        assert other.get(BASE+'?q=repere').json()['items']==[]
        assert other.post(BASE+'/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).status_code==404


@pytest.mark.parametrize('filename,content',[
    ('../file.txt','test'),('D:\\file.txt','test'),('file.pdf','test'),('.env','test'),
    ('file.txt\n','test'),('file.txt','\x00binary'),('file.md','\x1bterminal'),
    ('file.txt',' '*100),('file.md','x'*12001),('file.md','😀'*12001),('file.md','\ud800'),
    ('file.md','x'*48001),('file.html','<script>test</script>'),('\ud800.txt','text'),
])
def test_rejects_unsupported_or_invalid_documents(client,filename,content):
    c,_=client
    sign_in(c)
    response=imported(c,filename,content)
    assert response.status_code==422,response.text
    assert 'binary' not in response.text and '<script>' not in response.text
    assert c.get(BASE).json()['items']==[]


def test_import_needs_auth_csrf_and_refuses_permissions(client):
    c,_=client
    assert imported(c).status_code==401
    sign_in(c)
    assert c.post(BASE+'/from-document',json={'filename':'file.md','content':'test','confirmed':True}).status_code==422
    c.headers.pop('X-Nexus-Request')
    assert imported(c).status_code==403


def test_windows_line_endings_and_raw_byte_budget(client):
    c,_=client
    sign_in(c)
    assert imported(c,content='repere\r\n'*1500).status_code==201
    assert imported(c,content='😀'*12000).status_code==201


def test_note_edits_cannot_reintroduce_binary_content(client):
    c,_=client
    sign_in(c)
    assert c.post(BASE,json={'title':'titre','content':'\x00binary'}).status_code==422
    row=imported(c).json()
    assert c.patch(BASE+'/'+row['id'],json={'title':row['title'],'content':'\x00binary','expected_hash':row['content_hash']}).status_code==422


def test_migration_preserves_confirmed_notes_and_no_historical_source(database_engine):
    config=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'))
    config.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'alembic'))
    with database_engine.begin() as db:
        config.attributes['connection']=db
        command.upgrade(config,'0011')
        owner,nid=str(uuid4()),str(uuid4())
        db.execute(text("INSERT INTO users (id,email,password_hash) VALUES (:id,'migration-document@example.com','test-hash')"),{'id':owner})
        db.execute(text("INSERT INTO knowledge_notes (id,owner_id,title,content,origin,content_hash,confirmed_hash) VALUES (:id,:owner,'Ancienne note','Contenu confirmé','user',:hash,:hash)"),{'id':nid,'owner':owner,'hash':'f'*64})
        before=db.execute(text('SELECT id,owner_id,title,content,origin,content_hash,confirmed_hash,archived,created_at,updated_at,confirmed_at FROM knowledge_notes')).all()
        command.upgrade(config,'head')
        assert db.execute(text('SELECT id,owner_id,title,content,origin,content_hash,confirmed_hash,archived,created_at,updated_at,confirmed_at FROM knowledge_notes')).all()==before
        assert db.execute(text('SELECT source_filename,source_text_hash FROM knowledge_notes')).one()==(None,None)
