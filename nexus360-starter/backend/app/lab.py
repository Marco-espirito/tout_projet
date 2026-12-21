"""Human-reviewed execution of a single JS file and JSON test vectors."""
import difflib
import hashlib
import json
import socket
import time
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .audit import record_event
from .auth import csrf_guard, current_user
from .db import get_db
from .lab_model import LabRun
from .models import User
from .super_agent.service import now
from .transaction_guard import transaction_guard

router = APIRouter(prefix='/api/v1/lab', dependencies=[Depends(csrf_guard)])
GUARD = 782360052
RUNTIME = 'quickjs-ng-0.18.0.2-v1'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',',':'))


class Case(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    input: JsonValue
    expected: JsonValue


class Project(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    original: str = Field(max_length=12000)
    code: str = Field(min_length=1, max_length=12000)
    cases: list[Case] = Field(min_length=1, max_length=8)

    @model_validator(mode='after')
    def budget(self):
        if '\0' in self.code or '\0' in self.original:
            raise ValueError('Invalid source')
        if self.code.count('\n') > 600 or self.original.count('\n') > 600:
            raise ValueError('Too many lines')
        if not self.code.strip() or len(canonical(self.model_dump()).encode()) > 32000:
            raise ValueError('Invalid project size')
        if any(len(canonical(c.model_dump()).encode()) > 4096 for c in self.cases):
            raise ValueError('Invalid case size')
        return self


class Approval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    fingerprint: str = Field(pattern=r'^[a-f0-9]{64}$')
    project: Project


class Preview(BaseModel):
    id: str
    fingerprint: str
    expires: datetime
    diff: str


class Outcome(BaseModel):
    model_config = ConfigDict(extra='forbid')
    passed: bool
    actual: JsonValue
    error: Literal['timeout','invalid_output','SyntaxError','ReferenceError','TypeError','RangeError','runtime'] | None


def fingerprint(row, project):
    expires = row.expires.replace(tzinfo=timezone.utc).isoformat()
    value = [RUNTIME, row.id, row.owner_id, expires, project.model_dump()]
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def execute(project: Project) -> list[Outcome]:
    message = canonical({'code':project.code, 'inputs':[case.input for case in project.cases]})
    with socket.socket(socket.AF_UNIX) as channel:
        deadline = time.monotonic() + 5
        channel.settimeout(5)
        channel.connect('/ipc/runner.sock')
        channel.sendall(message.encode()+b'\n')
        data = bytearray()
        while len(data) < 65536:
            channel.settimeout(max(0,deadline-time.monotonic()))
            part = channel.recv(8192)
            if not part:
                break
            data.extend(part)
        if len(data) >= 65536:
            raise ValueError()
    items = json.loads(data)
    if not isinstance(items,list) or len(items) != len(project.cases):
        raise ValueError()
    results = []
    for case, item in zip(project.cases,items):
        if not isinstance(item,dict) or set(item) not in ({'value'},{'error'}):
            raise ValueError()
        actual = item.get('value')
        encoded = canonical(actual).encode()
        if len(encoded) > 4096 or b'\\u0000' in encoded or item.get('error', False) is None:
            raise ValueError()
        results.append(Outcome(passed='value' in item and canonical(actual)==canonical(case.expected),
                               actual=actual, error=item.get('error')))
    return results


@router.post('/preview', response_model=Preview)
def preview(project: Project, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    diff = '\n'.join(difflib.unified_diff(project.original.split('\n'), project.code.split('\n'),
        fromfile='a/solution.js', tofile='b/solution.js', lineterm=''))
    with transaction_guard(db, GUARD):
        db.execute(delete(LabRun).where(LabRun.expires < now()-timedelta(minutes=1)))
        if db.scalar(select(func.count()).select_from(LabRun).where(LabRun.owner_id == user.id)) >= 30:
            raise HTTPException(429, 'Preview quota reached')
        if db.scalar(select(func.count()).select_from(LabRun)) >= 200:
            raise HTTPException(429, 'Execution capacity reached')
        row = LabRun(id=str(uuid4()), owner_id=user.id, state='pending', expires=now()+timedelta(minutes=10))
        row.fingerprint = fingerprint(row,project)
        db.add(row)
        record_event(db,request,'tool.action.request',actor_id=user.id,target_id=row.id,details={'lab_state':'pending'})
        result = Preview(id=row.id, fingerprint=row.fingerprint, expires=row.expires, diff=diff)
        db.commit()
        return result


@router.post('/{run_id}/{choice}', response_model=list[Outcome])
def decide(run_id: str, choice: Literal['run','cancel'], body: Approval, request: Request,
           db: Session = Depends(get_db), user: User = Depends(current_user)):
    owner = user.id
    with transaction_guard(db, GUARD):
        row = db.scalar(select(LabRun).where(LabRun.id==run_id,LabRun.owner_id==owner).with_for_update())
        if row is None:
            raise HTTPException(404, 'Preview not found')
        if (row.fingerprint != body.fingerprint or fingerprint(row,body.project) != body.fingerprint
                or row.expires.replace(tzinfo=timezone.utc) <= now()):
            raise HTTPException(409, 'Review required')
        if row.state == 'done' and choice == 'run':
            return row.result
        if row.state == 'cancelled' and choice == 'cancel':
            return []
        if row.state != 'pending':
            raise HTTPException(409, 'Decision already recorded')
        if choice == 'cancel':
            row.state = 'cancelled'
            record_event(db,request,'tool.action.reject',actor_id=owner,target_id=row.id,details={'lab_state':'cancelled'})
            db.commit()
            return []
        row.state = 'running'
        record_event(db,request,'tool.action.execute',actor_id=owner,target_id=row.id,details={'lab_state':'running'})
        db.commit()
    try:
        results = execute(body.project)
    except (OSError,ValueError,RecursionError):
        results = None
    row.state = 'done' if results is not None else 'failed'
    row.result = [item.model_dump() for item in results] if results else None
    record_event(db,request,'tool.action.execute',actor_id=owner,target_id=run_id,
                 outcome='success' if results else 'failure',details={'lab_state':row.state})
    db.commit()
    if not results:
        raise HTTPException(503, 'Execution interrupted')
    current_user(request.cookies.get('nexus_access'),db)
    return results
