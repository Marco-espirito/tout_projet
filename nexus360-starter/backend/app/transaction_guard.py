"""Short transaction guards for bounded, shared admission decisions."""
from contextlib import contextmanager
from threading import Lock

from sqlalchemy import text

_locks = {782360050: Lock(), 782360051: Lock(), 782360052: Lock()}


@contextmanager
def transaction_guard(db, key: int):
    if key not in _locks:
        raise ValueError('Unknown transaction guard')
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': key})
        yield
    else:
        with _locks[key]:
            yield
