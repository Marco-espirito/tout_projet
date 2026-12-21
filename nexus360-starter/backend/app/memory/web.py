"""Public HTTPS results. Imports require an expiring selection bound to the user."""
import asyncio
import hmac
import ipaddress
import json
import os
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import User
from ..super_agent.service import now
from .research import Search, router, save_fragments, web_slots
from .routes import NoteRead


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    url: str = Field(min_length=1, max_length=1800)
    expires: int = Field(gt=0, lt=10**11)
    signature: str = Field(pattern=r'^[a-f0-9]{64}$')


class Result(Selection):
    title: str
    excerpt: str
    consulted: str


def sign(owner: str, url: str, expires: int) -> str:
    payload = json.dumps(['nexus-web-result-v1', owner, url, expires]).encode()
    return hmac.digest(os.environ['NEXUS_JWT_SECRET'].encode(), payload, 'sha256').hex()


def checked_host(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ''
    if (len(url) > 1800 or parts.scheme != 'https' or parts.netloc.lower() != host
            or re.search(r'[\s\\\x00-\x1f\x7f]', url)
            or not re.fullmatch(r'(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}', host)
            or host.endswith(('.internal', '.local', '.localhost', '.home', '.lan'))):
        raise ValueError('Invalid public HTTPS result')
    return host


async def fetch(url: str, params=None) -> bytes:
    if web_slots.locked():
        raise HTTPException(429, 'Search busy')
    try:
        host = checked_host(url)
        async with web_slots, asyncio.timeout(15), httpx.AsyncClient(trust_env=False, timeout=9) as client:
            records = await asyncio.get_running_loop().getaddrinfo(host, 443, family=socket.AF_INET,
                                                                    type=socket.SOCK_STREAM)
            ips = [ipaddress.ip_address(row[4][0]) for row in records]
            if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
                raise ValueError()
            target = httpx.URL(url).copy_with(host=str(ips[0]))
            headers = {'Host':host, 'Accept-Encoding':'identity', 'User-Agent':'Nexus360Research/1.0'}
            async with client.stream('GET', target, params=params, headers=headers,
                                     extensions={'sni_hostname':host}) as response:
                response.raise_for_status()
                mime = response.headers.get('content-type','').split(';')[0].strip().lower()
                if params is None and mime not in ('text/html','text/plain','application/xhtml+xml'):
                    raise ValueError()
                if response.headers.get('content-encoding','identity') != 'identity':
                    raise ValueError()
                data = bytearray()
                async for chunk in response.aiter_raw():
                    if len(data)+len(chunk) > 2_000_000:
                        raise HTTPException(413, 'Page too large')
                    data.extend(chunk)
                return bytes(data)
    except (TimeoutError, OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        raise HTTPException(502, 'Public source unavailable') from None


class Reader(HTMLParser):
    excluded = {'head','style','script','noscript','nav','footer','svg','form','template','iframe'}

    def __init__(self):
        super().__init__()
        self.skip = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.excluded:
            self.skip.append(tag)
        elif not self.skip and tag in ('p','div','br','li','h1','h2','h3','tr'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if self.skip and self.skip[-1] == tag:
            self.skip.pop()

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self, data: str):
        self.feed(data)
        self.close()
        lines = (re.sub(r'\s+', ' ', line).strip() for line in ' '.join(self.parts).splitlines())
        return '\n'.join(filter(None, lines))


def results(raw: bytes, owner: str) -> list[Result]:
    if b'<!DOCTYPE' in raw.upper() or b'\x00' in raw:
        raise HTTPException(502, 'Invalid search feed')
    try:
        root = ElementTree.fromstring(raw.decode('utf-8-sig'))
    except (ValueError, ElementTree.ParseError):
        raise HTTPException(502, 'Invalid search feed') from None
    if root.tag != 'rss':
        raise HTTPException(502, 'Unexpected search response')
    hits = []
    seen = set()
    expires = int(time.time()) + 600
    for item in root.findall('channel/item')[:20]:
        url = item.findtext('link','').split('#')[0]
        try:
            host = checked_host(url)
        except ValueError:
            continue
        if host in seen:
            continue
        seen.add(host)
        hits.append(Result(url=url, expires=expires, signature=sign(owner,url,expires),
            consulted=now().isoformat(), title=item.findtext('title','')[:180] or host,
            excerpt=item.findtext('description','')[:550]))
        if len(hits) == 8:
            break
    return hits


@router.post('/web', response_model=list[Result])
async def web_search(body: Search, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.rollback()
    raw = await fetch('https://www.bing.com/search', {'format':'rss','q':body.query.strip(),'setlang':body.language})
    return results(raw, current_user(request.cookies.get('nexus_access'),db).id)


@router.post('/page', response_model=list[NoteRead])
async def import_page(body: Selection, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    owner = user.id
    if body.expires <= time.time() or not hmac.compare_digest(body.signature, sign(owner,body.url,body.expires)):
        raise HTTPException(409, 'Refresh search results')
    db.rollback()
    raw = await fetch(body.url)
    try:
        content = Reader().text(raw.decode('utf-8-sig'))
    except (ValueError, AssertionError):
        raise HTTPException(422, 'Invalid page') from None
    if current_user(request.cookies.get('nexus_access'),db).id != owner:
        raise HTTPException(403, 'Access denied')
    return save_fragments(db,request,owner,checked_host(body.url),content,
                          {'url':body.url,'format':'web','ocr':False})
