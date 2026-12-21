from datetime import datetime
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from typing import Annotated
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from .db import get_db
from .models import Workspace, User
from .auth import router, current_user, csrf_guard
from .audit import record_event, router as audit_router
from .super_agent.routes import router as super_agent_router
from .super_agent.worker import start_worker, stop_worker
from .lab import router as lab_router
from .tools.archive import router as archive_router
from .tools.routes import router as tools_router
from .memory.web import router as research_router
from .memory.routes import router as memory_router
from .monitoring import router as monitoring_router
from .supervision import router as supervision_router
from .super_agent.history import router as mission_history_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    handle = start_worker()
    try:
        yield
    finally:
        await stop_worker(handle)

app = FastAPI(title='NEXUS 360 — Core API', version='0.4.2+ai.lab.1', lifespan=lifespan)
app.include_router(router)
app.include_router(audit_router)
app.include_router(super_agent_router)
app.include_router(tools_router)
app.include_router(lab_router)
app.include_router(archive_router)
app.include_router(memory_router)
app.include_router(research_router)
app.include_router(monitoring_router)
app.include_router(supervision_router)
app.include_router(mission_history_router)
from .organizations import router as organizations_router
app.include_router(organizations_router)

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc: RequestValidationError):
    # Never echo submitted passwords, invitation tokens or other request values.
    errors = [{key: error[key] for key in ('type', 'loc', 'msg')} for error in exc.errors()]
    return JSONResponse(status_code=422, content={'detail': errors})

@app.middleware('http')
async def private_api_responses(request, call_next):
    # Never trust a supplied correlation header or copy any request values.
    request.state.correlation_id = str(uuid4())
    response = await call_next(request)
    response.headers['X-Correlation-ID'] = request.state.correlation_id
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response

@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request, exc: SQLAlchemyError):
    # Do not let DB parameters containing credentials reach the server traceback.
    return JSONResponse(status_code=503, content={'detail': 'Service temporarily unavailable'})

class WorkspaceCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]

class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    created_at: datetime

@app.get('/api/v1/health/live')
def live():
    return {'status': 'ok', 'service': 'nexus-core'}

@app.get('/api/v1/health/ready')
def ready(db: Session = Depends(get_db)):
    try:
        db.execute(text('SELECT 1'))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail='Database unavailable')
    return {'status': 'ready', 'database': 'connected'}

@app.get('/api/v1/workspaces', response_model=list[WorkspaceRead])
def list_workspaces(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.scalars(select(Workspace).where(Workspace.owner_id == user.id).order_by(Workspace.created_at.desc(), Workspace.id)).all()

@app.post('/api/v1/workspaces', response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(csrf_guard)])
def create_workspace(body: WorkspaceCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    workspace = Workspace(name=body.name, owner_id=user.id)
    db.add(workspace)
    db.flush()
    record_event(db, request, 'workspace.create', actor_id=user.id, target_id=workspace.id)
    db.commit()
    db.refresh(workspace)
    return workspace
