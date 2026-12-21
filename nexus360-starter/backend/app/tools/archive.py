import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from ..audit import record_event
from ..auth import csrf_guard, current_user
from ..db import get_db
from ..models import User
from ..super_agent.service import now
from ..transaction_guard import transaction_guard
from .archive_models import ArchiveIntent
from .archive_receiver import Delivery, Receipt
from .registry import authorize
from .routes import Decision
from .service import GUARD, digest, owned_action

router = APIRouter(prefix='/api/v1/tools/actions', tags=['Archive locale'])


_delivery_slots = BoundedSemaphore(2)


class ArchiveView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    state: Literal['pending','approved','stored','cancelled','rejected']
    fingerprint: str
    expires_at: datetime


def signature(action, expires):
    expires = expires.replace(tzinfo=timezone.utc) if expires.tzinfo is None else expires.astimezone(timezone.utc)
    fields = ['report.archive', 1, 'archive-locale-v1', action.id, action.owner_id,
              action.filename, action.content_hash, expires.isoformat()]
    return digest(json.dumps(fields))


def stage_archive(db, request, action):
    intent = db.get(ArchiveIntent, action.id)
    if intent:
        return intent
    expiry = now() + timedelta(minutes=10)
    intent = ArchiveIntent(action_id=action.id, state='pending', expires_at=expiry,
                           fingerprint=signature(action, expiry))
    db.add(intent)
    record_event(db, request, 'tool.action.request', actor_id=action.owner_id, target_id=action.id,
                 details={'archive_state': 'pending'})
    return intent


def deliver(packet: Delivery):
    path = os.environ.get('NEXUS_ARCHIVE_PATH')
    if not path:
        raise HTTPException(503, 'Archive destination unavailable')
    try:
        proc = subprocess.run([sys.executable, '-m', 'app.tools.archive_receiver', path],
            input=packet.model_dump_json().encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=8, check=True)
        receipt = Receipt.model_validate_json(proc.stdout)
        if receipt.id != packet.id or receipt.checksum != packet.checksum:
            raise ValueError('Receipt mismatch')
    except (OSError, ValueError, subprocess.SubprocessError):
        raise HTTPException(503, 'Archive receipt unavailable; retry the approved delivery') from None


@router.post('/{action_id}/archive', response_model=ArchiveView, dependencies=[Depends(csrf_guard)])
def prepare_archive(action_id: str, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    authorize('report.archive')
    with transaction_guard(db, GUARD):
        action = owned_action(db, action_id, user.id, lock=True)
        if action.status != 'executed':
            raise HTTPException(409, 'Approve the report first')
        intent = stage_archive(db, request, action)
        if intent.state == 'pending' and intent.expires_at.replace(tzinfo=timezone.utc) <= now():
            intent.expires_at = now() + timedelta(minutes=10)
            intent.fingerprint = signature(action, intent.expires_at)
        db.commit()
        return intent


@router.post('/{action_id}/archive/{decision}', response_model=ArchiveView, dependencies=[Depends(csrf_guard)])
def resolve(action_id: str, decision: Literal['approve','reject','cancel'], body: Decision,
            request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    authorize('report.archive')
    owner = user.id
    with transaction_guard(db, GUARD):
        action = owned_action(db, action_id, owner, lock=True)
        intent = db.get(ArchiveIntent, action_id)
        if not intent or action.status != 'executed':
            raise HTTPException(409, 'Archive unavailable')
        if body.fingerprint != intent.fingerprint or signature(action, intent.expires_at) != body.fingerprint:
            raise HTTPException(409, 'Archive intent changed')
        target = {'approve':'stored','reject':'rejected','cancel':'cancelled'}[decision]
        if intent.state == target:
            return intent
        if intent.state != 'pending' and not (decision == 'approve' and intent.state == 'approved'):
            raise HTTPException(409, 'Decision conflicts with recorded intent')
        if decision != 'approve':
            intent.state = target
            record_event(db, request, 'tool.action.reject', actor_id=owner, target_id=action_id,
                         details={'archive_state': intent.state})
            db.commit()
            return intent
        if digest(action.preview) != action.content_hash:
            raise HTTPException(409, 'Archive content changed')
        packet = Delivery(id=UUID(action.id), owner=UUID(owner), content=action.preview, checksum=action.content_hash)
        if intent.state == 'pending':
            if intent.expires_at.replace(tzinfo=timezone.utc) <= now():
                raise HTTPException(409, 'Archive intent expired')
            intent.state = 'approved'
            record_event(db, request, 'tool.action.request', actor_id=owner, target_id=action_id,
                         details={'archive_state': 'approved'})
        db.commit()
    if not _delivery_slots.acquire(blocking=False):
        raise HTTPException(429, 'Archive receiver busy', headers={'Retry-After': '5'})
    try:
        deliver(packet)
    finally:
        _delivery_slots.release()
    with transaction_guard(db, GUARD):
        owned_action(db, action_id, owner, lock=True)
        intent = db.get(ArchiveIntent, action_id, populate_existing=True)
        if intent.state == 'approved':
            intent.state = 'stored'
            record_event(db, request, 'tool.action.execute', actor_id=owner, target_id=action_id,
                         details={'archive_state': intent.state})
        db.commit()
        return intent
