"""Private SSE invalidations from committed state, without long DB transactions."""
import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from threading import Lock

from fastapi import HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.responses import StreamingResponse

from ..auth import current_user
from ..db import SessionLocal
from .models import Mission, MissionStep
from .service import TERMINAL


@dataclass(frozen=True)
class EventPolicy:
    duration_seconds: float = 25
    poll_seconds: float = 1
    heartbeat_seconds: float = 5


def event_policy() -> EventPolicy:
    return EventPolicy()


def event_sessions():
    return SessionLocal


class StreamLimits:
    """Per API process, bounded dictionary; no connection pinned per stream."""
    def __init__(self, total: int = 8, per_user: int = 2):
        self.total, self.per_user = total, per_user
        self.owners: dict[str, int] = {}
        self.lock = Lock()

    def acquire(self, owner_id: str) -> Callable[[], None]:
        with self.lock:
            own = self.owners.get(owner_id, 0)
            if own >= self.per_user or sum(self.owners.values()) >= self.total:
                raise HTTPException(429, 'Mission event capacity reached', headers={'Retry-After': '5'})
            self.owners[owner_id] = own + 1
        released = False
        def release():
            nonlocal released
            with self.lock:
                if released:
                    return
                released = True
                remaining = self.owners[owner_id] - 1
                if remaining:
                    self.owners[owner_id] = remaining
                else:
                    del self.owners[owner_id]
        return release


stream_limits = StreamLimits()


class MissionEventResponse(StreamingResponse):
    def __init__(self, content, release: Callable[[], None], status_code: int = 200):
        super().__init__(content, status_code=status_code, media_type='text/event-stream', headers={
            'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no',
            'X-Content-Type-Options': 'nosniff',
        })
        self.release = release

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Also release when ASGI fails before the generator is first read.
            self.release()


def snapshot(session_factory: Callable[[], Session], access: str | None,
             owner_id: str, mission_id: str) -> tuple[str, str]:
    with session_factory() as db:
        if db.get_bind().dialect.name == 'postgresql':
            db.execute(text("SET LOCAL statement_timeout = '2000ms'"))
        if current_user(nexus_access=access, db=db).id != owner_id:
            raise HTTPException(401, 'Authentication required or expired')
        mission = db.execute(select(Mission.status, Mission.updated_at).where(
            Mission.id == mission_id, Mission.owner_id == owner_id)).one_or_none()
        if mission is None:
            raise HTTPException(404, 'Mission not found')
        # Select metadata only. Prompts, instructions and results never enter SSE.
        steps = db.execute(select(MissionStep.id, MissionStep.status, MissionStep.started_at,
            MissionStep.finished_at).where(MissionStep.mission_id == mission_id)
            .order_by(MissionStep.position).limit(7)).all()
        version = json.dumps([mission_id, mission.status, str(mission.updated_at),
            [[step.id, step.status, str(step.started_at), str(step.finished_at)] for step in steps]])
        return mission.status, hashlib.sha256(version.encode()).hexdigest()


def frame(event: str, data: dict, revision: str | None = None) -> str:
    return (f'id: {revision}\n' if revision else '') + f'event: {event}\ndata: ' + json.dumps(data) + '\n\n'


async def mission_events(request: Request, session_factory: Callable[[], Session], access: str | None, owner_id: str,
                         mission_id: str, last_event_id: str | None, policy: EventPolicy) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    started = heartbeat = loop.time()
    previous = last_event_id
    while loop.time() - started < policy.duration_seconds:
        if await request.is_disconnected():
            return
        try:
            # Synchronous SQL must not block other streams or the AI worker loop.
            status, revision = await asyncio.to_thread(snapshot, session_factory, access, owner_id, mission_id)
        except HTTPException as error:
            # No resource metadata is sent after authorization fails.
            yield frame('reauthenticate' if error.status_code == 401 else 'access_lost',
                {'status': error.status_code})
            return
        except SQLAlchemyError:
            yield frame('unavailable', {})
            return
        if revision != previous or status in TERMINAL:
            yield frame('mission', {'mission_id': mission_id, 'status': status}, revision)
            previous = revision
        if status in TERMINAL:
            return
        if loop.time() - heartbeat >= policy.heartbeat_seconds:
            yield ': heartbeat\n\n'
            heartbeat = loop.time()
        await asyncio.sleep(policy.poll_seconds)
    yield frame('renew', {})
