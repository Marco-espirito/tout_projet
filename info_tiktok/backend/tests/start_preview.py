"""Local browser QA with an empty disposable SQLite database and test credentials."""

import os
import secrets
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./.preview-test.db"
os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
os.environ["APP_ENV"] = "test"
os.environ["MEDIA_STORAGE_PATH"] = str(Path(".preview-media").resolve())

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import password_hasher
from app.models import Organization, Subscription, User

command.upgrade(Config("alembic.ini"), "head")
with SessionLocal.begin() as db:
    if not db.scalar(select(User.id).where(User.email == "qa@example.org")):
        org = Organization(name="Browser QA — empty test workspace")
        db.add(org)
        db.flush()
        db.add(
            User(
                email="qa@example.org",
                password_hash=password_hasher.hash("geoflash-browser-test"),
                role="admin",
                organization_id=org.id,
            )
        )
        db.add(Subscription(organization_id=org.id))

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, access_log=False)
