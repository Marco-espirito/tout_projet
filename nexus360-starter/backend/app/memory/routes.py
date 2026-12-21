from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_serializer, field_validator
from sqlalchemy.orm import Session
from ..auth import csrf_guard, current_user
from ..db import get_db
from ..models import User
from .service import change_note, create_note, find_notes, owned_note
from .passages import extract_passage

router = APIRouter(prefix='/api/v1/memory', tags=['Private knowledge'])
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12000)]
Hash = Annotated[str, StringConstraints(pattern=r'^[a-f0-9]{64}$')]


class CreateNote(BaseModel):
    model_config = ConfigDict(extra='forbid')
    title: Title
    content: Content

    @field_validator('title', 'content')
    @classmethod
    def plain_unicode(cls, value):
        try:
            value.encode('utf-8')
        except UnicodeEncodeError:
            raise ValueError('Valid Unicode text is required') from None
        if any(ord(char) < 32 and char not in '\n\t' or ord(char) == 127 for char in value):
            raise ValueError('Plain text without binary controls is required')
        return value


class FromMission(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mission_id: UUID


class FromDocument(BaseModel):
    model_config = ConfigDict(extra='forbid')
    filename: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    content: Annotated[str, StringConstraints(min_length=1, max_length=48000)]


class Expected(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_hash: Hash


class EditNote(CreateNote, Expected):
    pass


class ArchiveNote(Expected):
    archived: StrictBool


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    content: str
    origin: str
    source_mission_id: str | None
    provenance: dict | None = None
    source_filename: str | None
    source_text_hash: str | None
    content_hash: str
    confirmed_hash: str | None
    archived: bool
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None

    @field_serializer('created_at', 'updated_at', 'confirmed_at')
    def utc_time(self, value):
        return None if value is None else (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


@router.get('/notes')
def notes(q: Annotated[str, Query(max_length=80)] = '', archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=50)] = 20, db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = find_notes(db, user.id, q, archived=archived, limit=limit)
    return {'items': [{'id': row.id, 'title': row.title, **extract_passage(row.content, q), 'origin': row.origin,
        'archived': row.archived, 'confirmed': row.confirmed_hash == row.content_hash,
        'content_hash': row.content_hash} for row in rows]}


@router.post('/notes', response_model=NoteRead, status_code=201, dependencies=[Depends(csrf_guard)])
def create(body: CreateNote, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create_note(db, request, user.id, body.title, body.content)


@router.post('/notes/from-mission', response_model=NoteRead, status_code=201, dependencies=[Depends(csrf_guard)])
def from_mission(body: FromMission, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create_note(db, request, user.id, '', '', str(body.mission_id))


@router.post('/notes/from-document', response_model=NoteRead, status_code=201, dependencies=[Depends(csrf_guard)])
def from_document(body: FromDocument, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return create_note(db, request, user.id, '', body.content, document_filename=body.filename)


@router.get('/notes/{note_id}', response_model=NoteRead)
def note(note_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return owned_note(db, note_id, user.id)


@router.patch('/notes/{note_id}', response_model=NoteRead, dependencies=[Depends(csrf_guard)])
def edit(note_id: str, body: EditNote, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return change_note(db, request, user.id, note_id, body.expected_hash, title=body.title, content=body.content)


@router.post('/notes/{note_id}/confirm', response_model=NoteRead, dependencies=[Depends(csrf_guard)])
def confirm(note_id: str, body: Expected, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return change_note(db, request, user.id, note_id, body.expected_hash, confirm=True)


@router.post('/notes/{note_id}/archive', response_model=NoteRead, dependencies=[Depends(csrf_guard)])
def archive(note_id: str, body: ArchiveNote, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return change_note(db, request, user.id, note_id, body.expected_hash, archived=body.archived)
