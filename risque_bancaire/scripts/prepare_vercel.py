"""Validate configuration, migrate PostgreSQL and bootstrap a fresh demo."""
import os


def main() -> None:
    required = ("DATABASE_URL", "SENTINEL_SECRET_KEY", "SENTINEL_ADMIN_USERNAME",
                "SENTINEL_ADMIN_PASSWORD", "CRON_SECRET")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing Vercel variables: " + ", ".join(missing))
    os.environ["VERCEL"] = "1"
    from app.config import settings
    from app.security import validate_password
    validate_password(os.environ["SENTINEL_ADMIN_PASSWORD"])
    if len(os.environ["CRON_SECRET"]) < 32:
        raise RuntimeError("CRON_SECRET must contain at least 32 random characters.")

    from alembic import command
    from alembic.config import Config
    command.upgrade(Config("alembic.ini"), "head")

    from sqlalchemy import select
    from app.database import SessionLocal, Transaction, seed_if_empty
    from app.main import bootstrap_users, build_demo_transactions
    bootstrap_users()
    with SessionLocal() as session:
        empty = session.scalar(select(Transaction.id).limit(1)) is None
    if empty:
        seed_if_empty(build_demo_transactions())
    print("Configuration validated, migrations applied and administrator ready.")


if __name__ == "__main__":
    main()
