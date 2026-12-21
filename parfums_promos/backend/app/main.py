"""API FastAPI : expose les codes promo et déclenche les collectes."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import select

from .config import API_HOST, API_PORT, CORS_ORIGINS, MERCHANTS, REFRESH_INTERVAL_MINUTES
from .db import init_db, session_scope
from .ingest import run_ingestion
from .models import PromoCode

scheduler: Optional[BackgroundScheduler] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Première collecte au démarrage si la base est vide.
    with session_scope() as session:
        empty = session.exec(select(PromoCode)).first() is None
    if empty:
        run_ingestion()

    global scheduler
    if REFRESH_INTERVAL_MINUTES > 0:
        scheduler = BackgroundScheduler(timezone="UTC")
        scheduler.add_job(run_ingestion, "interval", minutes=REFRESH_INTERVAL_MINUTES, id="refresh")
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Parfums Promos API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/merchants")
def merchants() -> list[dict]:
    return [{"key": k, "label": v["label"]} for k, v in MERCHANTS.items()]


@app.get("/api/promos")
def list_promos(
    merchant: Optional[str] = None,
    verified: Optional[bool] = None,
    active_only: bool = Query(True, description="Exclure les codes expirés"),
    search: Optional[str] = None,
    limit: int = Query(100, le=500),
) -> dict:
    now = datetime.now(timezone.utc)

    def _is_active(p: PromoCode) -> bool:
        if not p.valid_until:
            return True
        vu = p.valid_until
        if vu.tzinfo is None:
            vu = vu.replace(tzinfo=timezone.utc)
        return vu >= now

    # Tout est lu et sérialisé DANS la session (sinon DetachedInstanceError).
    with session_scope() as session:
        stmt = select(PromoCode)
        if merchant:
            stmt = stmt.where(PromoCode.merchant == merchant)
        if verified is not None:
            stmt = stmt.where(PromoCode.verified == verified)
        rows = session.exec(stmt).all()

        items = [p for p in rows if (not active_only or _is_active(p))]

        if search:
            s = search.lower()
            items = [p for p in items if s in (p.title or "").lower() or s in (p.code or "").lower()]

        # Tri : vérifiés d'abord, puis les plus récents.
        items.sort(key=lambda p: (p.verified, p.updated_at), reverse=True)
        items = items[:limit]

        payload = [p.model_dump() for p in items]

    return {"count": len(payload), "items": payload}


@app.post("/api/refresh")
def refresh() -> dict:
    """Déclenche une collecte manuelle immédiate."""
    return run_ingestion()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=API_HOST, port=API_PORT, reload=True)
