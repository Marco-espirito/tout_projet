"""Copy Sentinel data from SQLite to an already-migrated PostgreSQL database."""
import argparse
import os
from pathlib import Path

from sqlalchemy import MetaData, create_engine, insert, select


def copy_table(source, target, table_name: str, batch_size: int) -> int:
    source_table = MetaData().tables.get(table_name)
    if source_table is None:
        metadata = MetaData()
        metadata.reflect(source, only=[table_name])
        source_table = metadata.tables[table_name]
    target_metadata = MetaData()
    target_metadata.reflect(target, only=[table_name])
    target_table = target_metadata.tables[table_name]

    copied = 0
    with source.connect() as source_connection, target.begin() as target_connection:
        if target_connection.scalar(select(target_table).limit(1)) is not None:
            raise RuntimeError(f"La table PostgreSQL '{table_name}' n'est pas vide; transfert annulé.")
        result = source_connection.execute(select(source_table))
        while rows := result.mappings().fetchmany(batch_size):
            target_connection.execute(insert(target_table), [dict(row) for row in rows])
            copied += len(rows)
    return copied


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=Path("app/sentinel.db"))
    parser.add_argument("--postgres-url", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--batch-size", type=int, default=1_000)
    args = parser.parse_args()
    if not args.sqlite.is_file():
        parser.error(f"Base SQLite introuvable: {args.sqlite}")
    if not args.postgres_url or not args.postgres_url.startswith("postgresql"):
        parser.error("Fournissez --postgres-url ou une DATABASE_URL PostgreSQL.")
    if args.batch_size < 1:
        parser.error("--batch-size doit être supérieur à zéro.")

    source = create_engine(f"sqlite:///{args.sqlite.resolve().as_posix()}")
    target = create_engine(args.postgres_url, pool_pre_ping=True)
    for table_name in ("users", "transactions", "audit_events"):
        count = copy_table(source, target, table_name, args.batch_size)
        print(f"{table_name}: {count} ligne(s) copiée(s)")


if __name__ == "__main__":
    main()
