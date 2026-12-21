import hashlib
import json
from datetime import timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from ..audit import record_event
from ..super_agent.service import now, owned_mission
from ..transaction_guard import transaction_guard
from .models import Artifact, ToolAction
from .registry import authorize

GUARD = 782360050


def digest(content: str) -> str:
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def intent_fingerprint(action, spec) -> str:
    expiry = action.expires_at
    expiry = expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry.astimezone(timezone.utc)
    intent = {'id': action.id, 'owner': action.owner_id, 'tool': spec.key, 'version': spec.version,
        'mission': action.mission_id, 'content_hash': action.content_hash,
        'filename': action.filename, 'expires': expiry.isoformat()}
    return digest(json.dumps(intent, sort_keys=True))


def report(mission) -> str:
    if mission.status != 'succeeded' or not mission.output:
        raise HTTPException(409, 'A successful mission is required')
    content = (f'# Rapport NEXUS 360\n\nMission : {mission.id}\nModèle : {mission.model}\n\n'
        'Contenu généré par un modèle : les affirmations restent à vérifier.\n\n'
        f'## Demande\n\n{mission.prompt}\n\n## Résultat\n\n{mission.output}\n')
    if len(content) > 40000 or len(content.encode('utf-8')) > 160000:
        raise HTTPException(413, 'Report exceeds storage budget')
    return content


def owned_action(db, action_id: str, owner: str, *, lock=False):
    stmt = select(ToolAction).where(ToolAction.id == action_id, ToolAction.owner_id == owner)
    row = db.scalar((stmt.with_for_update() if lock else stmt).execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, 'Action not found')
    return row


def prepare(db, request, owner: str, mission_id: str):
    spec = authorize('mission.report')
    with transaction_guard(db, GUARD):
        mission = owned_mission(db, mission_id, owner, lock=True)
        action = stage_report(db, request, mission, spec)
        db.commit()
        return action


def stage_report(db, request, mission, spec):
    """Caller owns the action guard, mission lock and transaction."""
    owner, mission_id = mission.owner_id, mission.id
    content = report(mission)
    content_hash = digest(content)
    existing = db.scalar(select(ToolAction).where(ToolAction.owner_id == owner,
        ToolAction.mission_id == mission_id, ToolAction.content_hash == content_hash,
        ((ToolAction.status == 'executed') | ((ToolAction.status == 'pending') & (ToolAction.expires_at > now()))))
        .order_by(ToolAction.created_at.desc()).limit(1))
    if existing:
        return existing
    own = db.scalar(select(func.count()).select_from(ToolAction).where(ToolAction.owner_id == owner))
    total = db.scalar(select(func.count()).select_from(ToolAction))
    pending = db.scalar(select(func.count()).select_from(ToolAction).where(ToolAction.owner_id == owner,
        ToolAction.status == 'pending', ToolAction.expires_at > now()))
    if own >= 50 or total >= 500 or pending >= 5:
        raise HTTPException(429, 'Action storage or pending budget reached', headers={'Retry-After': '60'})
    action_id, expiry = str(uuid4()), now() + timedelta(minutes=10)
    action = ToolAction(id=action_id, owner_id=owner, mission_id=mission_id, tool_key=spec.key,
        status='pending', content_hash=content_hash,
        preview=content, filename=f'nexus-rapport-{mission_id[:8]}.md', expires_at=expiry)
    action.fingerprint = intent_fingerprint(action, spec)
    db.add(action)
    record_event(db, request, 'tool.action.request', actor_id=owner, target_id=action_id)
    return action


def decide(db, request, owner: str, action_id: str, fingerprint: str, approve: bool, *, cancel: bool = False):
    with transaction_guard(db, GUARD):
        action = owned_action(db, action_id, owner, lock=True)
        spec = authorize(action.tool_key)
        if action.fingerprint != fingerprint or intent_fingerprint(action, spec) != fingerprint:
            raise HTTPException(409, 'Action parameters do not match the reviewed intent')
        if action.status == 'executed':
            if not approve:
                raise HTTPException(409, 'An executed action cannot be rejected')
            return action
        if action.status == 'rejected':
            if approve:
                raise HTTPException(409, 'Action was rejected')
            return action
        expiry = action.expires_at
        expiry = expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry
        if expiry <= now():
            raise HTTPException(409, 'Action expired; prepare a new preview')
        if approve:
            mission = owned_mission(db, action.mission_id, owner, lock=True)
            if digest(report(mission)) != action.content_hash or digest(action.preview) != action.content_hash:
                raise HTTPException(409, 'Source changed; prepare a new preview')
            size = len(action.preview.encode('utf-8'))
            own, used = db.execute(select(func.count(), func.coalesce(func.sum(Artifact.byte_size), 0))
                .where(Artifact.owner_id == owner)).one()
            total = db.scalar(select(func.count()).select_from(Artifact))
            if own >= 10 or used + size > 1_000_000 or total >= 100:
                raise HTTPException(429, 'Artifact storage budget reached', headers={'Retry-After': '60'})
            artifact = Artifact(id=str(uuid4()), owner_id=owner, action_id=action.id,
                filename=action.filename, content=action.preview, byte_size=size, content_hash=action.content_hash)
            db.add(artifact)
            action.artifact_id, action.status = artifact.id, 'executed'
        else:
            action.status = 'rejected'
        action.decided_at = now()
        record_event(db, request, 'tool.action.execute' if approve else 'tool.action.reject',
            actor_id=owner, target_id=action.id, details={'report_state':'cancelled'} if cancel else None)
        db.commit()
        db.refresh(action)
        return action
