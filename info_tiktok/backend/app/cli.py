"""Trusted local administration: no unauthenticated HTTP mutation endpoints."""

import argparse
import getpass
import json
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import password_hasher
from app.models import Article, NewsEvent, Organization, Source, Subscription, User
from app.schemas.news import SourceInput


def import_sources(path: Path, organization_id: int | None = None) -> int:
    sources = TypeAdapter(list[SourceInput]).validate_python(
        json.loads(path.read_text(encoding="utf-8-sig"))
    )
    with SessionLocal.begin() as session:
        for item in sources:
            source = session.scalar(
                select(Source).where(
                    Source.name == item.name, Source.organization_id == organization_id
                )
            )
            if source is None:
                source = Source(
                    name=item.name, source_type="rss", organization_id=organization_id
                )
                session.add(source)
            for key, value in item.model_dump(mode="json").items():
                setattr(source, key, value)
    return len(sources)


def main() -> None:
    parser = argparse.ArgumentParser(description="GeoFlash AI administration")
    sub = parser.add_subparsers(dest="command", required=True)
    sources_parser = sub.add_parser("import-sources")
    sources_parser.add_argument("path", type=Path)
    sources_parser.add_argument("--organization-id", type=int)
    sub.add_parser("collect")
    admin_parser = sub.add_parser("create-admin")
    admin_parser.add_argument("email")
    admin_parser.add_argument("--organization", default="GeoFlash")
    args = parser.parse_args()
    if args.command == "import-sources":
        print(f"Imported {import_sources(args.path, args.organization_id)} sources")
    elif args.command == "create-admin":
        password = getpass.getpass("Password (minimum 12 characters): ")
        if len(password) < 12:
            parser.error("Password must contain at least 12 characters")
        with SessionLocal.begin() as session:
            organization = Organization(name=args.organization)
            session.add(organization)
            session.flush()
            session.add(
                User(
                    email=args.email.strip().casefold(),
                    password_hash=password_hasher.hash(password),
                    organization_id=organization.id,
                    role="admin",
                )
            )
            session.add(Subscription(organization_id=organization.id))
            from sqlalchemy import update

            for model in (Source, Article, NewsEvent):
                session.execute(
                    update(model)
                    .where(model.organization_id.is_(None))
                    .values(organization_id=organization.id)
                )
            print(f"Administrator created for organization {organization.id}")
    else:
        from app.workers.tasks import collect_news_task

        print(f"Queued collection: {collect_news_task.delay().id}")


if __name__ == "__main__":
    main()
