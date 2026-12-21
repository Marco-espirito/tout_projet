"""Human-initiated research. All destinations are server-owned."""
import asyncio
import hashlib
import ipaddress
import json
import re
import socket
from typing import Literal
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import record_event
from ..auth import csrf_guard, current_user
from ..db import get_db
from ..models import User
from ..super_agent.service import now
from ..transaction_guard import transaction_guard
from .models import KnowledgeNote
from .routes import CreateNote, NoteRead
from .service import GUARD, note_hash

router = APIRouter(prefix='/api/v1/research', dependencies=[Depends(csrf_guard)])
web_slots = asyncio.Semaphore(2)
parser_slot = asyncio.Semaphore(1)
LANGUAGES = {'fr': 'fr.wikipedia.org', 'en': 'en.wikipedia.org'}
FORMATS = {'pdf', 'docx', 'odt', 'xlsx', 'pptx', 'png', 'jpg', 'jpeg', 'csv', 'txt', 'md'}


class Source(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Literal['fr', 'en']


class Search(Source):
    query: str = Field(min_length=2, max_length=120, pattern=r'^[^\x00-\x1f\x7f]+$')


class Article(Source):
    page: int = Field(strict=True, gt=0, le=2147483647)


class Hit(Article):
    url: str
    title: str
    excerpt: str
    consulted: str


async def bounded_json(client, method, url, host=None, **kwargs):
    async with client.stream(method, url, headers={**({'Host': host} if host else {}), 'Accept-Encoding':'identity',
            'User-Agent':'Nexus360Research/1.0 (local document reader)'}, **kwargs) as response:
        if response.status_code != 200:
            raise HTTPException(422 if response.status_code in (408, 413, 422) else 502, 'Source unavailable')
        if response.headers.get('content-encoding', 'identity') != 'identity':
            raise ValueError()
        data = bytearray()
        async for part in response.aiter_raw():
            if len(data) + len(part) > 1_000_000:
                raise HTTPException(413, 'Source too large')
            data.extend(part)
        return json.loads(data)


async def wikipedia(body: Search | Article):
    host = LANGUAGES[body.language]
    params = dict(action='query', format='json', formatversion=2, prop='extracts', explaintext=1)
    if isinstance(body, Search):
        params.update(generator='search', gsrsearch=body.query.strip(), gsrnamespace=0,
                      gsrlimit=5, exintro=1, exlimit=5)
    else:
        params.update(pageids=body.page)
    if web_slots.locked():
        raise HTTPException(429, 'Search busy')
    try:
        async with web_slots, asyncio.timeout(15), httpx.AsyncClient(trust_env=False, timeout=8) as client:
            records = await asyncio.get_running_loop().getaddrinfo(host, 443, family=socket.AF_INET,
                                                                    type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(row[4][0]) for row in records]
            if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
                raise ValueError()
            # Connect to the checked address, retaining TLS verification against the allowed name.
            result = await bounded_json(client, 'GET', f'https://{addresses[0]}/w/api.php',
                params=params, host=host, extensions={'sni_hostname':host})
            if 'error' in result:
                raise ValueError()
            pages = result.get('query', {}).get('pages', [])
            return sorted([p for p in pages if p.get('ns') == 0 and p.get('extract') and
                           isinstance(p.get('pageid'), int) and p.get('title')], key=lambda p:p.get('index', 0))
    except (TimeoutError, OSError, httpx.HTTPError, ValueError, TypeError, AttributeError, RecursionError):
        raise HTTPException(502, 'Search source unavailable') from None


def save_fragments(db, request, owner, title, text, provenance):
    text = text.replace('\r\n','\n').replace('\r','\n').strip()
    if not text or len(text) > 120000:
        raise HTTPException(413, 'Source empty or too long')
    try:
        chunks = [CreateNote(title=f'{title[:99]} · {i//10000+1}/{(len(text)+9999)//10000}',
                             content=text[i:i+10000]) for i in range(0,len(text),10000) if text[i:i+10000].strip()]
    except ValueError:
        raise HTTPException(422, 'Invalid source text') from None
    provenance.update(consulted=now().isoformat(), sha256=hashlib.sha256(text.encode()).hexdigest())
    rows = []
    with transaction_guard(db, GUARD):
        total = db.scalar(select(func.count()).select_from(KnowledgeNote))
        own = db.scalar(select(func.count()).select_from(KnowledgeNote).where(KnowledgeNote.owner_id == owner))
        if total + len(chunks) > 500 or own + len(chunks) > 100:
            raise HTTPException(429, 'Knowledge storage budget reached')
        for index, chunk in enumerate(chunks, 1):
            fingerprint = note_hash(chunk.title, chunk.content)
            row = KnowledgeNote(owner_id=owner, title=chunk.title, content=chunk.content,
                content_hash=fingerprint, origin='document', source_filename=title[:120],
                source_text_hash=hashlib.sha256(chunk.content.encode()).hexdigest(),
                provenance={**provenance, 'part':index, 'parts':len(chunks), 'original':fingerprint})
            db.add(row)
            db.flush()
            record_event(db, request, 'memory.create', actor_id=owner, target_id=row.id)
            rows.append(NoteRead.model_validate(row))
        db.commit()
    return rows


@router.post('/search', response_model=list[Hit])
async def search(body: Search, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.rollback()
    pages = await wikipedia(body)
    current_user(request.cookies.get('nexus_access'), db)
    return [Hit(page=p['pageid'], language=body.language, title=p['title'][:180],
                url=f"https://{LANGUAGES[body.language]}/?curid={p['pageid']}",
                excerpt=p['extract'][:550], consulted=now().isoformat()) for p in pages[:5]]


@router.post('/article', response_model=list[NoteRead])
async def article(body: Article, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.rollback()
    pages = await wikipedia(body)
    if not pages or pages[0]['pageid'] != body.page:
        raise HTTPException(422, 'Page unavailable')
    page = pages[0]
    owner = current_user(request.cookies.get('nexus_access'), db).id
    return save_fragments(db, request, owner, page['title'], page['extract'],
        {'url':f'https://{LANGUAGES[body.language]}/?curid={body.page}', 'format':'web', 'ocr':False})


@router.post('/document', response_model=list[NoteRead])
async def document(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    filename = unquote(request.headers.get("X-Document-Name", ""))
    kind = filename.rsplit('.',1)[-1].lower()
    if (kind not in FORMATS or '.' not in filename or filename.startswith('.') or
            not 1 <= len(filename) <= 120 or re.search(r'[\\/:<>"|?*\x00-\x1f\x7f]', filename)):
        raise HTTPException(422, 'Invalid document name')
    if parser_slot.locked():
        raise HTTPException(429, 'Parser busy')
    db.rollback()
    try:
        async with parser_slot, asyncio.timeout(55), httpx.AsyncClient(trust_env=False, timeout=45) as client:
            data = bytearray()
            async for part in request.stream():
                if len(data)+len(part) > 8388608:
                    raise HTTPException(413, 'Document too large')
                data.extend(part)
            result = await bounded_json(client, 'POST', 'http://parser:8080/'+kind, content=bytes(data))
            if not isinstance(result['text'],str) or not isinstance(result['ocr'],bool):
                raise ValueError()
    except (TimeoutError, httpx.HTTPError, KeyError, ValueError, TypeError):
        raise HTTPException(502, 'Extractor unavailable') from None
    owner = current_user(request.cookies.get('nexus_access'), db).id
    return save_fragments(db, request, owner, filename, result['text'], {'format':kind, 'ocr':result['ocr']})
