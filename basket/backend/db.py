import os
from sqlalchemy import (create_engine, MetaData, Table, Column as C, String,
                        Integer, Float, JSON, ForeignKey, DateTime)
from sqlalchemy.dialects.postgresql import insert

engine = create_engine(os.getenv("DATABASE_URL",
    "postgresql+psycopg://basket:basket-local@127.0.0.1:55436/basket"), pool_pre_ping=True)
schema = MetaData()
utc = DateTime(timezone=True)
games = Table("games", schema, C("id", String, primary_key=True), C("tip", utc, index=True),
              C("home", String), C("away", String), C("hs", Integer), C("aws", Integer),
              C("state", String), C("info", JSON))


def ref():
    return C("game", ForeignKey("games.id"), primary_key=True)


lines = Table("lines", schema, ref(), C("player", String, primary_key=True),
              C("name", String), C("team", String),
              *(C(k, Integer) for k in ("minutes","pts","reb","ast","three")), C("poss", Float))
odds = Table("odds", schema, ref(), C("observed", utc, primary_key=True),
             C("provider", String), C("home", Float), C("away", Float))
forecasts = Table("forecasts", schema, ref(), C("created", utc, primary_key=True), C("payload", JSON))
runs = Table("runs", schema, C("id", Integer, primary_key=True), C("created", utc), C("report", JSON))


def save(conn, table, rows):
    if rows:
        stmt = insert(table).values(rows)
        conn.execute(stmt.on_conflict_do_update(
            index_elements=list(table.primary_key),
            set_={c.name: stmt.excluded[c.name] for c in table.c if not c.primary_key}))
