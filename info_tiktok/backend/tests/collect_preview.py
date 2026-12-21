"""Collect actual public news into the browser QA database, with no AI calls."""

import asyncio
import os

os.environ["DATABASE_URL"] = "sqlite:///./.preview-test.db"

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.collection import collect_news

with SessionLocal() as db:
    print(asyncio.run(collect_news(db, get_settings(), organization_id=1)))
