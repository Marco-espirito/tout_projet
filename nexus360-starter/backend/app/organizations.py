import secrets
from contextlib import contextmanager
from datetime import timedelta
from uuid import UUID
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .auth import csrf_guard, current_user, digest, now
from .db import get_db
from .models import Organization, Membership, OrganizationWorkspace, Invitation, User
from .audit import record_event, record_failure

router = APIRouter(prefix='/api/v1/organizations', tags=['Organizations'])
Name = Annotated[str, StringConstraints(strip_whitespace=True,min_length=2,max_length=100)]
Role = Literal['admin','member','viewer']
class Named(BaseModel):
    name: Name
class InviteBody(BaseModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    role: Role = 'member'
class AcceptBody(BaseModel):
    token: Annotated[str, Field(min_length=32,max_length=128)]
class RoleBody(BaseModel):
    role: Role

def _audit_id(value: str | None) -> str | None:
    try:
        return str(UUID(value)) if value else None
    except (ValueError, TypeError, AttributeError):
        return None

@contextmanager
def audited_write(db: Session, request: Request, user: User, action: str,
                  org_id: str | None = None, target_id: str | None = None):
    actor_id = user.id  # Capture scalars before a possible rollback expires ORM data.
    # Scalar lookup avoids caching Membership before the permission lock/recheck.
    known_tenant = db.scalar(select(Membership.organization_id).where(
        Membership.organization_id == org_id, Membership.user_id == actor_id)) if org_id else None
    try:
        yield
    except HTTPException as exc:
        # Outsider attempts stay in the actor's personal scope, never the victim's log.
        record_failure(db, request, action, outcome='denied' if exc.status_code in (403, 404) else 'failure',
            actor_id=actor_id, organization_id=_audit_id(known_tenant), target_id=_audit_id(target_id))
        raise

def access(db, org_id, user_id, allowed=None, lock=False):
    # Serialize tenant mutations on the organization row in PostgreSQL.
    if lock:
        db.scalar(select(Organization).where(Organization.id==org_id).with_for_update())
    membership = db.get(Membership,(org_id,user_id))
    if not membership:
        raise HTTPException(404,'Organization not found')
    if allowed is not None and membership.role not in allowed:
        raise HTTPException(403,'Insufficient permissions')
    return membership

def org_data(org,role):
    return {'id':org.id,'name':org.name,'role':role}

def ws_data(w):
    return {'id':w.id,'name':w.name,'created_at':w.created_at}

@router.get('')
def list_orgs(db:Session=Depends(get_db), user:User=Depends(current_user)):
    rows=db.execute(select(Organization,Membership.role).join(Membership,Membership.organization_id==Organization.id).where(Membership.user_id==user.id).order_by(Organization.name)).all()
    return [org_data(o,r) for o,r in rows]

@router.post('',status_code=201,dependencies=[Depends(csrf_guard)])
def create_org(body:Named, request:Request, db:Session=Depends(get_db), user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.create'):
        org=Organization(name=body.name);db.add(org);db.flush()
        db.add(Membership(organization_id=org.id,user_id=user.id,role='owner'))
        record_event(db, request, 'organization.create', actor_id=user.id,
            organization_id=org.id, target_id=org.id, details={'role': 'owner'})
        db.commit()
        return org_data(org,'owner')

@router.get('/{org_id}/members')
def members(org_id:str,db:Session=Depends(get_db),user:User=Depends(current_user)):
    access(db,org_id,user.id,['owner','admin'])
    rows=db.execute(select(Membership,User.email).join(User,User.id==Membership.user_id).where(Membership.organization_id==org_id)).all()
    return [{'user_id':m.user_id,'email':email,'role':m.role} for m,email in rows]

@router.get('/{org_id}/workspaces')
def workspaces(org_id:str,db:Session=Depends(get_db),user:User=Depends(current_user)):
    access(db,org_id,user.id)
    return [ws_data(w) for w in db.scalars(select(OrganizationWorkspace).where(OrganizationWorkspace.organization_id==org_id).order_by(OrganizationWorkspace.created_at.desc()))]

@router.post('/{org_id}/workspaces',status_code=201,dependencies=[Depends(csrf_guard)])
def create_ws(org_id:str,body:Named,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.workspace.create', org_id):
        access(db,org_id,user.id,['owner','admin','member'],lock=True)
        w=OrganizationWorkspace(organization_id=org_id,name=body.name);db.add(w);db.flush()
        record_event(db, request, 'organization.workspace.create', actor_id=user.id,
            organization_id=org_id, target_id=w.id)
        db.commit();db.refresh(w)
        return ws_data(w)

@router.post('/{org_id}/invitations',status_code=201,dependencies=[Depends(csrf_guard)])
def invite(org_id:str,body:InviteBody,request:Request,response:Response,db:Session=Depends(get_db),user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.invitation.create', org_id):
        actor=access(db,org_id,user.id,['owner','admin'],lock=True)
        if actor.role=='admin' and body.role=='admin': raise HTTPException(403,'Insufficient permissions')
        token=secrets.token_urlsafe(32)
        invitation=Invitation(organization_id=org_id,invited_by=user.id,email=body.email.lower(),role=body.role,token_hash=digest(token),expires_at=now()+timedelta(hours=24))
        db.add(invitation);db.flush()
        record_event(db, request, 'organization.invitation.create', actor_id=user.id,
            organization_id=org_id, target_id=invitation.id, details={'role': body.role})
        db.commit();response.headers['Cache-Control']='no-store'
        return {'token':token,'expires_in_hours':24}

@router.post('/accept-invitation',dependencies=[Depends(csrf_guard)])
def accept(body:AcceptBody,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.invitation.accept'):
        inv=db.scalar(select(Invitation).where(Invitation.token_hash==digest(body.token)))
        if not inv or inv.email!=user.email: raise HTTPException(404,'Invitation unavailable')
        org_id=inv.organization_id
        db.scalar(select(Organization).where(Organization.id==org_id).with_for_update())
        inviter=db.get(Membership,(org_id,inv.invited_by))
        if not inviter or inviter.role not in ('owner','admin') or (inv.role=='admin' and inviter.role!='owner'):
            raise HTTPException(404,'Invitation unavailable')
        result=db.execute(update(Invitation).where(Invitation.id==inv.id,Invitation.used_at.is_(None),Invitation.expires_at>now()).values(used_at=now()).returning(Invitation.role).execution_options(synchronize_session=False)).scalar_one_or_none()
        if not result: raise HTTPException(404,'Invitation unavailable')
        if db.get(Membership,(org_id,user.id)): raise HTTPException(409,'Already a member')
        db.add(Membership(organization_id=org_id,user_id=user.id,role=result))
        record_event(db, request, 'organization.invitation.accept', actor_id=user.id,
            organization_id=org_id, target_id=inv.id, details={'role': result})
        try: db.commit()
        except IntegrityError:
            db.rollback();raise HTTPException(409,'Already a member')
        return {'status':'accepted','organization_id':org_id}

@router.patch('/{org_id}/members/{member_id}',dependencies=[Depends(csrf_guard)])
def change_role(org_id:str,member_id:str,body:RoleBody,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.member.role_change', org_id, member_id):
        access(db,org_id,user.id,['owner'],lock=True)
        m=db.get(Membership,(org_id,member_id))
        if not m: raise HTTPException(404,'Member not found')
        if m.role=='owner': raise HTTPException(403,'Owner role is protected')
        previous_role=m.role
        if m.role=='admin' and body.role!='admin':
            db.execute(update(Invitation).where(Invitation.organization_id==org_id,Invitation.invited_by==member_id,Invitation.used_at.is_(None)).values(used_at=now()).execution_options(synchronize_session=False))
        m.role=body.role
        record_event(db, request, 'organization.member.role_change', actor_id=user.id,
            organization_id=org_id, target_id=member_id, details={'role': body.role, 'previous_role': previous_role})
        db.commit();return {'status':'updated'}

@router.delete('/{org_id}/members/{member_id}',dependencies=[Depends(csrf_guard)])
def remove_member(org_id:str,member_id:str,request:Request,db:Session=Depends(get_db),user:User=Depends(current_user)):
    with audited_write(db, request, user, 'organization.member.remove', org_id, member_id):
        access(db,org_id,user.id,['owner'],lock=True)
        m=db.get(Membership,(org_id,member_id))
        if not m: raise HTTPException(404,'Member not found')
        if m.role=='owner': raise HTTPException(403,'Owner role is protected')
        target=db.get(User,member_id)
        if target:
            db.execute(update(Invitation).where(Invitation.organization_id==org_id,Invitation.email==target.email,Invitation.used_at.is_(None)).values(used_at=now()).execution_options(synchronize_session=False))
        db.execute(update(Invitation).where(Invitation.organization_id==org_id,Invitation.invited_by==member_id,Invitation.used_at.is_(None)).values(used_at=now()).execution_options(synchronize_session=False))
        db.delete(m)
        record_event(db, request, 'organization.member.remove', actor_id=user.id,
            organization_id=org_id, target_id=member_id)
        db.commit();return {'status':'removed'}
