from datetime import datetime, timedelta, timezone
import asyncio
from pathlib import Path
import json
import os
import secrets
import logging
from random import Random
from collections import defaultdict, deque
from threading import Lock
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from .config import settings
from .database import AuditEvent, CaseComment, CaseEvent, ModelMonitoringSnapshot, SessionLocal, Transaction, User, init_database, replace_demo_transactions, seed_if_empty, transaction_to_dict
from .security import create_token_pair, get_current_user, hash_password, require_admin, rotate_refresh_token, validate_password, verify_password
from ml.predict import explain_active_prediction, hybrid_score_transaction
from ml.monitoring import build_monitoring_report

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MODEL_METRICS_PATH = BASE_DIR.parent / "ml" / "artifacts" / "metrics.json"
app = FastAPI(title="Sentinel Fraud API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins), allow_credentials=True, allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class Review(BaseModel):
    decision: str = Field(pattern="^(fraud|legitimate|review)$")
    note: str = Field(default="", max_length=500)


class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=4096)


class WorkflowUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(new|assigned|in_progress|escalated|closed)$")
    assigned_to: str | None = Field(default=None, max_length=80)
    priority: str | None = Field(default=None, pattern="^(low|medium|high|critical)$")
    due_at: datetime | None = None


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


CASE_TRANSITIONS = {"new": {"assigned", "in_progress", "escalated", "closed"}, "assigned": {"new", "in_progress", "escalated", "closed"}, "in_progress": {"assigned", "escalated", "closed"}, "escalated": {"in_progress", "closed"}, "closed": {"in_progress"}}


class LoginLimiter:
    def __init__(self):
        self.attempts = defaultdict(deque)
        self.lock = Lock()

    def check(self, key: str) -> None:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.login_window_minutes)
        with self.lock:
            attempts = self.attempts[key]
            while attempts and attempts[0] < cutoff:
                attempts.popleft()
            if len(attempts) >= settings.login_max_attempts:
                raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez plus tard.")

    def fail(self, key: str) -> None:
        with self.lock:
            self.attempts[key].append(datetime.now(timezone.utc))

    def reset(self, key: str) -> None:
        with self.lock:
            self.attempts.pop(key, None)


login_limiter = LoginLimiter()
monitoring_task = None


def capture_monitoring_snapshot() -> dict:
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as session:
        rows = session.scalars(select(Transaction).order_by(Transaction.occurred_at)).all()
        report = build_monitoring_report(rows)
        model_version = "unknown"
        if MODEL_METRICS_PATH.is_file():
            model_version = json.loads(MODEL_METRICS_PATH.read_text(encoding="utf-8")).get("model_version", "unknown")
        performance = report["operational_performance"]
        snapshot = session.scalar(select(ModelMonitoringSnapshot).where(ModelMonitoringSnapshot.snapshot_date == now.date()))
        is_new = snapshot is None
        if snapshot is None:
            snapshot = ModelMonitoringSnapshot(snapshot_date=now.date(), captured_at=now, model_version=model_version, status=report["status"], sample_size=report["sample_size"], alerts=[], report={})
            session.add(snapshot)
        snapshot.captured_at = now
        snapshot.model_version = model_version
        snapshot.status = report["status"]
        snapshot.sample_size = report["sample_size"]
        snapshot.score_psi = report["score_drift"]["psi"]
        snapshot.alert_rate = report["alert_rate"]["current"]
        snapshot.observed_precision = performance["precision"]
        snapshot.observed_recall = performance["recall"]
        previous_codes = {item["code"] for item in (snapshot.alerts or [])}
        snapshot.alerts = report["alerts"]
        snapshot.report = report
        new_alerts = [item for item in report["alerts"] if item["code"] not in previous_codes]
        for item in new_alerts:
            session.add(AuditEvent(occurred_at=now, username="system", action="model.monitoring_alert", resource_type="model", resource_id=model_version, details=item))
        session.flush()
        return {"snapshot_date": snapshot.snapshot_date, "captured_at": snapshot.captured_at, "status": snapshot.status, "alerts": snapshot.alerts, "created": is_new}


async def monitoring_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(capture_monitoring_snapshot)
        except Exception:
            logging.exception("Model monitoring snapshot failed")
        await asyncio.sleep(settings.monitoring_interval_minutes * 60)


@app.on_event("startup")
async def start_monitoring_scheduler() -> None:
    global monitoring_task
    if os.getenv("VERCEL"):
        return  # Vercel Cron runs monitoring independently of request lifetimes.
    monitoring_task = asyncio.create_task(monitoring_loop())


@app.on_event("shutdown")
async def stop_monitoring_scheduler() -> None:
    if monitoring_task:
        monitoring_task.cancel()


def build_demo_transactions() -> list[dict]:
    rng = Random(42)
    merchants = ["Nova Market", "CloudPay", "Hôtel Meridian", "Atlas Mobile", "Maison Kora", "QuickCash"]
    cities = [("Paris", "FR"), ("Lyon", "FR"), ("Dakar", "SN"), ("Lagos", "NG"), ("Berlin", "DE"), ("Dubai", "AE")]
    customers = [
        ("Client 1842", 72), ("Client 2715", 145), ("Client 4088", 230), ("Client 5124", 95),
        ("Client 6631", 180), ("Client 7410", 54), ("Client 8293", 310), ("Client 9527", 120),
    ]
    base_time = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    rows = []
    for index in range(32):
        suspicious = index in {1, 4, 8, 13, 18, 25}
        city, country = cities[rng.randrange(len(cities))]
        customer, average = customers[index % len(customers)]
        transaction = {
            "id": f"TX-{str(uuid4())[:8].upper()}",
            "customer": customer,
            "masked_card": f"•••• {rng.randint(1000, 9999)}",
            "merchant": merchants[rng.randrange(len(merchants))],
            "city": city,
            "country": country,
            "amount": round(average * (rng.uniform(8, 15) if suspicious else rng.uniform(.2, 2.8)), 2),
            "currency": "EUR",
            "occurred_at": base_time - timedelta(minutes=index * rng.randint(2, 13)),
            "customer_average": average,
            "transactions_10m": rng.randint(5, 9) if suspicious else rng.randint(0, 3),
            "new_device": suspicious or rng.random() < .08,
            "foreign_country": suspicious and country != "FR",
            "distance_from_home_km": rng.randint(1200, 6400) if suspicious else rng.randint(1, 350),
            "merchant_risk": round(rng.uniform(.72, .98) if suspicious else rng.uniform(.05, .62), 2),
            "hour": rng.randint(0, 4) if suspicious else rng.randint(6, 23),
            "card_present": not suspicious and rng.random() > .25,
            "decision": "review",
            "review_note": "",
            "case_status": "new",
            "priority": "critical" if suspicious else "medium",
            "opened_at": base_time,
            "due_at": base_time + timedelta(hours=4 if suspicious else 24),
        }
        transaction_type = "TRANSFER" if suspicious else rng.choice(["PAYMENT", "CASH_OUT", "CASH_IN", "DEBIT"])
        old_origin = max(transaction["amount"] * rng.uniform(.8, 2.4), 1)
        transaction.update(
            step=transaction["hour"], trans_type=transaction_type,
            old_balance_orig=old_origin,
            new_balance_orig=max(0, old_origin - transaction["amount"]),
            old_balance_dest=rng.uniform(0, 500_000),
        )
        transaction["new_balance_dest"] = transaction["old_balance_dest"] + transaction["amount"]
        score, level, signals = hybrid_score_transaction(transaction)
        model_explanation = explain_active_prediction(transaction)
        for transient_field in ("step", "trans_type", "old_balance_orig", "new_balance_orig", "old_balance_dest", "new_balance_dest"):
            transaction.pop(transient_field)
        transaction.update(score=score, level=level, signals=signals, model_explanation=model_explanation)
        rows.append(transaction)
    return sorted(rows, key=lambda row: (row["score"], row["occurred_at"]), reverse=True)


if not os.getenv("VERCEL"):
    init_database()
    seed_if_empty(build_demo_transactions())


def bootstrap_users() -> None:
    with SessionLocal.begin() as session:
        username = os.getenv("SENTINEL_ADMIN_USERNAME")
        password = os.getenv("SENTINEL_ADMIN_PASSWORD")
        if username and password:
            validate_password(password)
            user = session.scalar(select(User).where(User.username == username))
            if user:
                user.password_hash, user.role, user.active = hash_password(password), "admin", True
            else:
                session.add(User(username=username, display_name=os.getenv("SENTINEL_ADMIN_DISPLAY_NAME", "Administrateur Sentinel"), password_hash=hash_password(password), role="admin", active=True))
            if settings.environment == "production":
                for demo_user in session.scalars(select(User).where(User.username.in_(["analyste", "admin"]), User.username != username)):
                    demo_user.active = False
        elif os.getenv("SEED_DEMO_USERS") == "1" and settings.environment == "development" and not session.scalar(select(User.id).limit(1)):
            session.add_all([
                User(username="analyste", display_name="Analyste fraude", password_hash=hash_password("sentinel2026"), role="analyst"),
                User(username="admin", display_name="Administrateur", password_hash=hash_password("admin2026"), role="admin"),
            ])


def audit(session, user: User, action: str, resource_type: str, resource_id: str, details: dict | None = None) -> None:
    session.add(AuditEvent(occurred_at=datetime.now(timezone.utc), username=user.username, action=action, resource_type=resource_type, resource_id=resource_id, details=details or {}))


if not os.getenv("VERCEL"):
    bootstrap_users()


@app.get("/api/health", tags=["infrastructure"])
def health_check():
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "reachable"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Base de données indisponible") from exc


@app.get("/")
def dashboard():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/auth/login")
def login(credentials: LoginRequest, request: Request):
    key = f"{request.client.host if request.client else 'unknown'}:{credentials.username.casefold()}"
    login_limiter.check(key)
    with SessionLocal.begin() as session:
        user = session.scalar(select(User).where(User.username == credentials.username, User.active.is_(True)))
        if not user or not verify_password(credentials.password, user.password_hash):
            login_limiter.fail(key)
            raise HTTPException(status_code=401, detail="Identifiants invalides")
        login_limiter.reset(key)
        return {**create_token_pair(user, session), "user": {"username": user.username, "display_name": user.display_name, "role": user.role}}


@app.post("/api/auth/refresh")
def refresh_session(payload: RefreshRequest):
    with SessionLocal.begin() as session:
        user, tokens = rotate_refresh_token(payload.refresh_token, session)
        return {**tokens, "user": {"username": user.username, "display_name": user.display_name, "role": user.role}}


@app.get("/api/auth/me")
def auth_me(user: User = Depends(get_current_user)):
    return {"username": user.username, "display_name": user.display_name, "role": user.role}


@app.get("/api/transactions")
def list_transactions(
    minimum_score: int = Query(default=0, ge=0, le=100),
    decision: str | None = None,
    case_status: str | None = None,
    assigned_to: str | None = None,
    priority: str | None = None,
    user: User = Depends(get_current_user),
):
    with SessionLocal() as session:
        statement = select(Transaction).where(Transaction.score >= minimum_score)
        if decision:
            statement = statement.where(Transaction.decision == decision)
        if case_status:
            statement = statement.where(Transaction.case_status == case_status)
        if assigned_to == "unassigned":
            statement = statement.where(Transaction.assigned_to.is_(None))
        elif assigned_to == "me":
            statement = statement.where(Transaction.assigned_to == user.username)
        elif assigned_to:
            statement = statement.where(Transaction.assigned_to == assigned_to)
        if priority:
            statement = statement.where(Transaction.priority == priority)
        statement = statement.order_by(Transaction.score.desc(), Transaction.occurred_at.desc())
        rows = session.scalars(statement).all()
        return {"items": [transaction_to_dict(row) for row in rows], "count": len(rows)}


@app.get("/api/transactions/{transaction_id}")
def get_transaction(transaction_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction introuvable")
        return transaction_to_dict(transaction)


@app.get("/api/analysts")
def list_analysts(user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        users = session.scalars(select(User).where(User.active.is_(True), User.role.in_(["analyst", "admin"])).order_by(User.display_name)).all()
        return {"items": [{"username": item.username, "display_name": item.display_name, "role": item.role} for item in users]}


def add_case_event(session, transaction_id: str, username: str, event_type: str, details: dict) -> None:
    session.add(CaseEvent(transaction_id=transaction_id, username=username, event_type=event_type, details=details, created_at=datetime.now(timezone.utc)))


@app.get("/api/transactions/{transaction_id}/case")
def case_details(transaction_id: str, user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction introuvable")
        comments = session.scalars(select(CaseComment).where(CaseComment.transaction_id == transaction_id).order_by(CaseComment.created_at.desc())).all()
        events = session.scalars(select(CaseEvent).where(CaseEvent.transaction_id == transaction_id).order_by(CaseEvent.created_at.desc())).all()
        return {"case": transaction_to_dict(transaction), "comments": [{"id": row.id, "username": row.username, "body": row.body, "created_at": row.created_at} for row in comments], "history": [{"id": row.id, "username": row.username, "event_type": row.event_type, "details": row.details, "created_at": row.created_at} for row in events]}


@app.patch("/api/transactions/{transaction_id}/workflow")
def update_workflow(transaction_id: str, update: WorkflowUpdate, user: User = Depends(get_current_user)):
    with SessionLocal.begin() as session:
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction introuvable")
        changes = {}
        if update.status and update.status != transaction.case_status:
            if update.status not in CASE_TRANSITIONS.get(transaction.case_status, set()):
                raise HTTPException(status_code=409, detail=f"Transition interdite: {transaction.case_status} vers {update.status}")
            changes["status"] = {"from": transaction.case_status, "to": update.status}
            transaction.case_status = update.status
            transaction.resolved_at = datetime.now(timezone.utc) if update.status == "closed" else None
        if "assigned_to" in update.model_fields_set and update.assigned_to != transaction.assigned_to:
            if update.assigned_to and not session.scalar(select(User.id).where(User.username == update.assigned_to, User.active.is_(True), User.role.in_(["analyst", "admin"]))):
                raise HTTPException(status_code=422, detail="Analyste inconnu ou inactif")
            changes["assigned_to"] = {"from": transaction.assigned_to, "to": update.assigned_to}
            transaction.assigned_to = update.assigned_to
            if update.assigned_to and transaction.first_assigned_at is None:
                transaction.first_assigned_at = datetime.now(timezone.utc)
            if update.assigned_to and transaction.case_status == "new" and not update.status:
                changes["status"] = {"from": "new", "to": "assigned"}
                transaction.case_status = "assigned"
        if update.priority and update.priority != transaction.priority:
            changes["priority"] = {"from": transaction.priority, "to": update.priority}; transaction.priority = update.priority
        if "due_at" in update.model_fields_set and update.due_at != transaction.due_at:
            changes["due_at"] = {"from": transaction.due_at.isoformat() if transaction.due_at else None, "to": update.due_at.isoformat() if update.due_at else None}; transaction.due_at = update.due_at
        if changes:
            add_case_event(session, transaction_id, user.username, "workflow.updated", changes)
            audit(session, user, "case.workflow.updated", "transaction", transaction_id, changes)
        session.flush()
        return transaction_to_dict(transaction)


@app.post("/api/transactions/{transaction_id}/comments", status_code=201)
def add_comment(transaction_id: str, payload: CommentCreate, user: User = Depends(get_current_user)):
    with SessionLocal.begin() as session:
        if not session.get(Transaction, transaction_id):
            raise HTTPException(status_code=404, detail="Transaction introuvable")
        now = datetime.now(timezone.utc)
        comment = CaseComment(transaction_id=transaction_id, username=user.username, body=payload.body.strip(), created_at=now)
        session.add(comment); add_case_event(session, transaction_id, user.username, "comment.added", {"length": len(comment.body)}); audit(session, user, "case.comment.added", "transaction", transaction_id)
        session.flush()
        return {"id": comment.id, "username": comment.username, "body": comment.body, "created_at": comment.created_at}


@app.get("/api/customers/{customer}/profile")
def customer_profile(customer: str, user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        transactions = session.scalars(
            select(Transaction).where(Transaction.customer == customer).order_by(Transaction.occurred_at.asc())
        ).all()
        if not transactions:
            raise HTTPException(status_code=404, detail="Client introuvable")
        amounts = [transaction.amount for transaction in transactions]
        return {
            "customer": customer,
            "transaction_count": len(transactions),
            "average_amount": round(sum(amounts) / len(amounts), 2),
            "maximum_amount": round(max(amounts), 2),
            "average_risk": round(sum(transaction.score for transaction in transactions) / len(transactions), 1),
            "countries": sorted({transaction.country for transaction in transactions}),
            "merchant_count": len({transaction.merchant for transaction in transactions}),
            "reviewed_count": sum(transaction.decision != "review" for transaction in transactions),
            "confirmed_frauds": sum(transaction.decision == "fraud" for transaction in transactions),
            "first_seen_at": transactions[0].occurred_at,
            "last_seen_at": transactions[-1].occurred_at,
        }


@app.patch("/api/transactions/{transaction_id}/review")
def review_transaction(transaction_id: str, review: Review, user: User = Depends(get_current_user)):
    with SessionLocal.begin() as session:
        transaction = session.get(Transaction, transaction_id)
        if not transaction:
            raise HTTPException(status_code=404, detail="Transaction introuvable")
        transaction.decision = review.decision
        transaction.review_note = review.note.strip()
        transaction.reviewed_at = datetime.now(timezone.utc)
        if review.decision != "review" and transaction.case_status != "closed":
            old_status = transaction.case_status; transaction.case_status = "closed"; transaction.resolved_at = transaction.reviewed_at
            add_case_event(session, transaction_id, user.username, "case.closed", {"from": old_status, "decision": review.decision})
        audit(session, user, "transaction.review", "transaction", transaction_id, {"decision": review.decision, "note": review.note.strip()})
        session.flush()
        return transaction_to_dict(transaction)


@app.get("/api/metrics")
def metrics(user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        def count_where(*conditions) -> int:
            return session.scalar(select(func.count()).select_from(Transaction).where(*conditions)) or 0

        blocked = session.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(Transaction.decision == "fraud")
        )
        now = datetime.now(timezone.utc)
        cases = session.scalars(select(Transaction)).all()
        assignment_delays = [(row.first_assigned_at - row.opened_at).total_seconds() / 60 for row in cases if row.first_assigned_at and row.opened_at]
        resolution_delays = [(row.resolved_at - row.opened_at).total_seconds() / 60 for row in cases if row.resolved_at and row.opened_at]
        reviewed_count = sum(row.decision != "review" for row in cases)
        return {
            "transactions": count_where(),
            "alerts": count_where(Transaction.score >= 60),
            "critical": count_where(Transaction.score >= 80),
            "reviewed": count_where(Transaction.decision != "review"),
            "protected_amount": round(float(blocked), 2),
            "unassigned_alerts": sum(row.score >= 60 and not row.assigned_to and row.case_status != "closed" for row in cases),
            "average_assignment_minutes": round(sum(assignment_delays) / len(assignment_delays), 1) if assignment_delays else None,
            "average_resolution_minutes": round(sum(resolution_delays) / len(resolution_delays), 1) if resolution_delays else None,
            "overdue_cases": sum(bool(row.due_at and row.due_at.replace(tzinfo=row.due_at.tzinfo or timezone.utc) < now and row.case_status != "closed") for row in cases),
            "confirmed_fraud_rate": round(sum(row.decision == "fraud" for row in cases) / reviewed_count, 4) if reviewed_count else 0,
        }


@app.get("/api/model/metrics")
def model_metrics(user: User = Depends(get_current_user)):
    if not MODEL_METRICS_PATH.is_file():
        raise HTTPException(status_code=404, detail="Aucun modèle entraîné")
    report = json.loads(MODEL_METRICS_PATH.read_text(encoding="utf-8"))
    reports_dir = MODEL_METRICS_PATH.parent / "reports"
    comparison = {}
    for scope in ("paysim_mini", "paysim_full"):
        path = reports_dir / f"{scope}-latest.json"
        if path.is_file():
            candidate = json.loads(path.read_text(encoding="utf-8"))
            selected = candidate.get("final_test", candidate["models"][candidate["selected_model"]])
            selected = selected.get("population_corrected", selected)
            comparison[scope] = {"model": candidate["selected_model"], "dataset_size": candidate["dataset_size"], "fraud_rate": candidate["fraud_rate"], "pr_auc": selected["pr_auc"], "recall": selected["recall"], "precision": selected["precision"]}
    report["comparison"] = comparison
    return report


@app.get("/api/model/monitoring")
def model_monitoring(user: User = Depends(get_current_user)):
    with SessionLocal() as session:
        rows = session.scalars(select(Transaction).order_by(Transaction.occurred_at)).all()
    report = build_monitoring_report(rows)
    report["generated_at"] = datetime.now(timezone.utc)
    return report


@app.get("/api/model/monitoring/history")
def model_monitoring_history(days: int = Query(default=30, ge=1, le=365), user: User = Depends(get_current_user)):
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=days - 1)
    with SessionLocal() as session:
        rows = session.scalars(select(ModelMonitoringSnapshot).where(ModelMonitoringSnapshot.snapshot_date >= cutoff).order_by(ModelMonitoringSnapshot.snapshot_date.desc())).all()
        return {"items": [{"snapshot_date": row.snapshot_date, "captured_at": row.captured_at, "model_version": row.model_version, "status": row.status, "sample_size": row.sample_size, "score_psi": row.score_psi, "alert_rate": row.alert_rate, "observed_precision": row.observed_precision, "observed_recall": row.observed_recall, "alerts": row.alerts} for row in rows]}


@app.post("/api/model/monitoring/snapshot")
def create_model_monitoring_snapshot(user: User = Depends(require_admin)):
    result = capture_monitoring_snapshot()
    with SessionLocal.begin() as session:
        audit(session, user, "model.monitoring_snapshot", "model", str(result["snapshot_date"]), {"status": result["status"], "alerts": len(result["alerts"])})
    return result


@app.post("/api/reset")
def reset_demo(user: User = Depends(require_admin)):
    replace_demo_transactions(build_demo_transactions())
    with SessionLocal.begin() as session:
        audit(session, user, "demo.reset", "system", "demo")
    return {"ok": True}


@app.get("/api/audit")
def audit_log(limit: int = Query(default=50, ge=1, le=200), user: User = Depends(require_admin)):
    with SessionLocal() as session:
        events = session.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(limit)).all()
        return {"items": [{"id": event.id, "occurred_at": event.occurred_at, "username": event.username, "action": event.action, "resource_type": event.resource_type, "resource_id": event.resource_id, "details": event.details} for event in events]}


@app.get("/api/cron/monitoring", include_in_schema=False)
def scheduled_model_monitoring(request: Request):
    secret = os.getenv("CRON_SECRET", "")
    supplied = request.headers.get("authorization", "")
    if not secret or not secrets.compare_digest(supplied, f"Bearer {secret}"):
        raise HTTPException(status_code=401, detail="Authentification requise")
    return capture_monitoring_snapshot()
