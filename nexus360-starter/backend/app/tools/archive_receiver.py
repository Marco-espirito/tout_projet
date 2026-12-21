"""Independent, local archive recipient. One durable record per approved intent."""
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Delivery(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: UUID
    owner: UUID
    content: str = Field(min_length=1, max_length=40000)
    checksum: str = Field(pattern=r'^[a-f0-9]{64}$')


class Receipt(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    id: UUID
    checksum: str = Field(pattern=r'^[a-f0-9]{64}$')
    status: Literal['stored']


def receive(path: Path, delivery: Delivery) -> Receipt:
    if hashlib.sha256(delivery.content.encode()).hexdigest() != delivery.checksum:
        raise ValueError('Checksum mismatch')
    key = str(delivery.id)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, owner TEXT NOT NULL, checksum TEXT NOT NULL, content TEXT NOT NULL)')
        db.execute('INSERT INTO reports VALUES (?,?,?,?) ON CONFLICT(id) DO NOTHING',
                   (key, str(delivery.owner), delivery.checksum, delivery.content))
        stored = db.execute('SELECT owner,checksum FROM reports WHERE id=?', (key,)).fetchone()
        if stored != (str(delivery.owner), delivery.checksum):
            raise ValueError('Receipt conflict')
    return Receipt(id=delivery.id, checksum=delivery.checksum, status='stored')


if __name__ == '__main__':
    try:
        data = Delivery.model_validate_json(sys.stdin.buffer.read(1000001))
        print(receive(Path(sys.argv[1]), data).model_dump_json())
    except Exception:
        sys.exit(1)
