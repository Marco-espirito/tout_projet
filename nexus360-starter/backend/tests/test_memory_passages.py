"""Lexical retrieval checks; provider diagnostics are explicitly synthetic."""
import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import app
from app.memory.passages import extract_passage, search_terms
from app.super_agent.models import Mission
from test_super_agent import ai_client, create, sign_in

BASE='/api/v1/memory/notes'


def test_passage_finds_late_text_and_uses_exact_unicode_offsets():
    text='😀 Présentation sans rapport.\n'*90+'Cible documentaire : NEXUS_PASSAGE_OK.\nFin.'
    result=extract_passage(text,'CIBLE documentaire')
    assert 'NEXUS_PASSAGE_OK' in result['excerpt'] and result['excerpt_start']>350
    assert text[result['excerpt_start']:result['excerpt_end']]==result['excerpt']
    assert result['excerpt_total_chars']==len(text) and len(result['excerpt'])<=350


def test_distinct_terms_outscore_repeated_boilerplate():
    text='budget '*120+'neutre '*100+'budget calendrier équipe : passage pertinent.'
    result=extract_passage(text,'budget calendrier équipe')
    assert 'passage pertinent' in result['excerpt'] and result['excerpt_start']>350
    assert extract_passage(text,'budget calendrier équipe')==result


def test_equal_windows_choose_earliest_and_no_hit_uses_opening():
    text='cible '+ 'neutre '*100+'cible fin'
    assert extract_passage(text,'cible')['excerpt_start']==0
    assert extract_passage(text,'absent')['excerpt']==text[:350]
    assert extract_passage('Court.','Court')['excerpt']=='Court.'
    assert search_terms('a SQL SQL _data_ engineer !')==['sql','data','engineer']
    assert search_terms('un '*8+'tard')==['un']


@pytest.mark.parametrize('text,query',[
    ('',''),('ab '*4000,'ab'),('😀'*100+' ÉTÉ fin','été'),
    ('x'*12000,'x'*12000),('e\u0301 '*1500+'cible','cible'),
    ('mysql '*500+'sql fin','sql'),('<script>cible</script> '*100,'cible'),
])
def test_passage_is_a_bounded_literal_slice(text,query):
    passage=extract_passage(text,query)
    start,end=passage['excerpt_start'],passage['excerpt_end']
    assert 0<=start<=end<=len(text)
    assert end-start<=350 and passage['excerpt']==text[start:end]


def test_api_returns_relevant_preview_and_freezes_context(ai_client):
    c,engine,*_=ai_client
    sign_in(c)
    content='Introduction neutre.\n'*200+'Cible documentaire : information utile en fin de document.'
    response=c.post(BASE+'/from-document',json={'filename':'recherche.txt','content':content})
    response.raise_for_status();note=response.json()
    # Drafts are searchable by their owner but never eligible as model context.
    preview=c.get(BASE+'?q=cible').json()['items'][0]
    assert preview['excerpt_start']>350 and 'information utile' in preview['excerpt']
    assert create(c,context_query='cible').status_code==409
    c.post(BASE+'/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).raise_for_status()
    mission=create(c,context_query='cible').json();source=mission['context_sources'][0]
    assert source['excerpt']==preview['excerpt'] and source['excerpt_start']==preview['excerpt_start']
    assert source['excerpt_end']-source['excerpt_start']==len(source['excerpt'])
    assert source['excerpt_version']=='lexical-window-v1'
    assert source['excerpt'] in mission['prompt'] and 'information utile' in mission['prompt']
    c.patch(BASE+'/'+note['id'],json={'title':'Corrigé','content':'Texte remplacé','expected_hash':note['content_hash']}).raise_for_status()
    assert c.get('/api/v1/super-agent/missions/'+mission['id']).json()['context_sources'][0]==source
    with TestClient(app,headers={'X-Nexus-Request':'1'}) as other:
        sign_in(other,'other-passages@example.com')
        assert other.get(BASE+'?q=cible').json()['items']==[]
        assert create(other,context_query='cible').status_code==409


def test_relevant_excerpt_does_not_bypass_context_budget(ai_client):
    c,_,*_=ai_client
    sign_in(c)
    note=c.post(BASE,json={'title':'Budget','content':'neutre '*1000+'cible'}).json()
    c.post(BASE+'/'+note['id']+'/confirm',json={'expected_hash':note['content_hash']}).raise_for_status()
    assert create(c,prompt='p'*5990,context_query='cible').status_code==422


def test_legacy_snapshots_remain_readable_without_new_positions(ai_client):
    c,engine,*_=ai_client
    sign_in(c)
    mission=create(c).json()
    old=[{'label':'S1','note_id':str(uuid4()),'title':'Historique','excerpt':'Ancien extrait',
        'content_hash':'f'*64}]
    with Session(engine) as db:
        db.get(Mission,mission['id']).context_sources=old
        db.commit()
    read=c.get('/api/v1/super-agent/missions/'+mission['id']);read.raise_for_status()
    source=read.json()['context_sources'][0]
    assert source['excerpt']=='Ancien extrait'
    assert source['excerpt_start'] is None and source['excerpt_version'] is None
    with Session(engine) as db:
        assert db.get(Mission,mission['id']).context_sources==old
