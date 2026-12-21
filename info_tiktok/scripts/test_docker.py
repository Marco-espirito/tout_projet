"""Seed a localhost test account and check PostgreSQL/Redis/Celery without logging secrets."""

import json
import secrets
import shutil
import subprocess
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
DOCKER = shutil.which("docker") or str(
    Path.home() / "AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe"
)


def compose(*args: str, code: str | None = None) -> str:
    result = subprocess.run(
        [DOCKER, "compose", *args],
        cwd=ROOT,
        input=code,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError("Docker check failed: " + result.stderr[-1500:])
    return result.stdout.strip()


def main():
    credentials_path = ROOT / ".docker-local-credentials.json"
    if credentials_path.exists():
        credentials = json.loads(credentials_path.read_text(encoding="utf-8"))
    else:
        credentials = {
            "email": "admin@geoflash.local",
            "password": secrets.token_urlsafe(24),
            "url": "http://localhost:5173",
        }
        credentials_path.write_text(json.dumps(credentials, indent=2), encoding="utf-8")
    seed = """
from sqlalchemy import select
from app.core.database import SessionLocal
from app.core.security import password_hasher
from app.models import Organization, Subscription, User
from app.cli import import_sources
with SessionLocal.begin() as db:
    user = db.scalar(select(User).where(User.email == credentials['email']))
    if user is None:
        org = Organization(name='GeoFlash local Docker')
        db.add(org)
        db.flush()
        user = User(email=credentials['email'], password_hash=password_hasher.hash(credentials['password']), role='admin', organization_id=org.id)
        db.add(user)
        db.add(Subscription(organization_id=org.id))
    org_id = user.organization_id
print('Organization:', org_id)
from pathlib import Path
print('Sources:', import_sources(Path('/app/sources.example.json'), org_id))
from redis import Redis
from app.core.config import get_settings
print('Redis ping:', Redis.from_url(get_settings().redis_url).ping())
from app.workers.tasks import collect_news_task
job = collect_news_task.delay(org_id)
print('Collection task queued:', job.id)
import time
from sqlalchemy import func
from app.models import Article
for attempt in range(30):
    with SessionLocal() as db:
        count = db.scalar(select(func.count(Article.id)).where(Article.organization_id == org_id))
    if count:
        print('Collected articles in PostgreSQL:', count)
        break
    time.sleep(2)
else:
    raise RuntimeError('No articles collected within 60 seconds; inspect worker logs')
"""
    code = "credentials = " + repr(credentials) + "\n" + seed
    print(compose("exec", "-T", "backend", "python", "-", code=code))
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=20) as client:
        ready = client.get("/health/ready")
        ready.raise_for_status()
        print("Readiness:", ready.json())
        login = client.post(
            "/api/auth/login",
            json={"email": credentials["email"], "password": credentials["password"]},
        )
        login.raise_for_status()
        print("Administrator login: OK")
    print("Private login details:", credentials_path)


if __name__ == "__main__":
    main()
