"""Domain-separated, scope-bound pagination cursors; never authentication tokens."""
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from uuid import UUID


class InvalidCursor(ValueError):
    pass


def utc(value: datetime) -> datetime:
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _key(domain: str) -> bytes:
    secret = os.environ.get('NEXUS_JWT_SECRET', '')
    if len(secret) < 32:
        raise RuntimeError('NEXUS_JWT_SECRET must contain at least 32 characters')
    return hmac.new(secret.encode(), domain.encode(), hashlib.sha256).digest()


def encode_cursor(domain: str, scope: str, filters: dict, at: datetime, record_id: str) -> str:
    payload = json.dumps({'v': 1, 'scope': scope, 'filters': filters,
        'at': utc(at).isoformat(), 'id': record_id}, sort_keys=True, separators=(',', ':')).encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip('=')
    signature = hmac.new(_key(domain), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + '.' + signature


def decode_cursor(domain: str, cursor: str, scope: str, filters: dict) -> tuple[datetime, str]:
    try:
        encoded, supplied = cursor.split('.')
        expected = hmac.new(_key(domain), encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied, expected):
            raise ValueError
        payload = json.loads(base64.b64decode(encoded + '=' * (-len(encoded) % 4), altchars=b'-_', validate=True))
        if payload['v'] != 1 or payload['scope'] != scope or payload['filters'] != filters:
            raise ValueError
        at = datetime.fromisoformat(payload['at'])
        if at.tzinfo is None:
            raise ValueError
        return utc(at), str(UUID(payload['id']))
    except (ValueError, KeyError, TypeError, OverflowError):
        raise InvalidCursor('Invalid pagination cursor') from None
