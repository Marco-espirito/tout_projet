from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import rate_limit
from app.rate_limit import AuthRateLimit, enforce_auth_rate_limit


def request_for(ip: str = '192.0.2.1', forwarded_for: str | None = None) -> Request:
    headers = [] if forwarded_for is None else [(b'x-forwarded-for', forwarded_for.encode())]
    return Request({'type': 'http', 'method': 'POST', 'path': '/', 'headers': headers, 'client': (ip, 1234)})


@pytest.fixture
def rate_engine(database_engine):
    AuthRateLimit.__table__.create(database_engine)
    return database_engine


@pytest.fixture
def frozen_time(monkeypatch):
    clock = [datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(rate_limit, 'utc_now', lambda: clock[0])
    return clock


def assert_blocked(db: Session, request: Request, scope: str, email: str | None, retry: int) -> None:
    with pytest.raises(HTTPException) as raised:
        enforce_auth_rate_limit(request, db, scope, email)
    assert raised.value.status_code == 429
    assert raised.value.headers['Retry-After'] == str(retry)
    assert email is None or email not in raised.value.detail
    assert request.client.host not in raised.value.detail


def test_account_limit_normalization_and_no_window_extension(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        request = request_for()
        for _ in range(10):
            enforce_auth_rate_limit(request, db, 'login', ' Person@Example.COM ')
        assert_blocked(db, request, 'login', 'person@example.com', 300)
        frozen_time[0] += timedelta(seconds=25)
        assert_blocked(db, request, 'login', 'PERSON@example.com', 275)
        frozen_time[0] += timedelta(seconds=275)
        enforce_auth_rate_limit(request, db, 'login', 'person@example.com')
        assert max(db.scalars(select(AuthRateLimit.attempts))) == 1


def test_account_limit_cannot_be_bypassed_with_another_ip(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        for index in range(10):
            enforce_auth_rate_limit(request_for(f'192.0.2.{index + 1}'), db, 'login', 'person@example.com')
        assert_blocked(db, request_for('198.51.100.1'), 'login', 'person@example.com', 300)
        enforce_auth_rate_limit(request_for('198.51.100.1'), db, 'login', 'another@example.com')


def test_ip_limit_ignores_forwarded_headers_and_caps_account_rows(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        for index in range(30):
            enforce_auth_rate_limit(request_for(forwarded_for=f'198.51.100.{index + 1}'), db, 'login', f'person{index}@example.com')
        before = db.scalar(select(func.count()).select_from(AuthRateLimit))
        assert_blocked(db, request_for(forwarded_for='203.0.113.1'), 'login', 'other@example.com', 300)
        assert db.scalar(select(func.count()).select_from(AuthRateLimit)) == before
        enforce_auth_rate_limit(request_for('203.0.113.1'), db, 'login', 'other@example.com')


def test_scopes_are_independent_and_registration_is_limited(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        request = request_for()
        for _ in range(5):
            enforce_auth_rate_limit(request, db, 'register', 'person@example.com')
        assert_blocked(db, request, 'register', 'person@example.com', 3600)
        enforce_auth_rate_limit(request, db, 'login', 'person@example.com')
        enforce_auth_rate_limit(request, db, 'refresh')
        # Five allowed + one rejected account request have already charged IP.
        for index in range(4):
            enforce_auth_rate_limit(request, db, 'register', f'person{index}@example.com')
        assert_blocked(db, request, 'register', 'fresh@example.com', 3600)


def test_counters_persist_after_authentication_transaction_rollback(rate_engine, frozen_time):
    request = request_for()
    for _ in range(10):
        with Session(rate_engine) as db:
            enforce_auth_rate_limit(request, db, 'login', 'person@example.com')
            db.rollback()
    with Session(rate_engine) as db:
        assert_blocked(db, request, 'login', 'person@example.com', 300)


def test_storage_contains_only_keyed_hashes_and_expired_buckets_are_cleaned(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        enforce_auth_rate_limit(request_for(), db, 'login', 'person@example.com')
        keys = list(db.scalars(select(AuthRateLimit.bucket_key)))
        assert len(keys) == 2 and len(set(keys)) == 2
        assert all(len(key) == 64 and set(key) <= set('0123456789abcdef') for key in keys)
        frozen_time[0] += timedelta(seconds=301)
        enforce_auth_rate_limit(request_for('198.51.100.1'), db, 'refresh')
        assert db.scalar(select(func.count()).select_from(AuthRateLimit)) == 1


def test_expired_cleanup_is_batched(rate_engine, frozen_time):
    with Session(rate_engine) as db:
        db.add_all(AuthRateLimit(bucket_key=f'{index:064x}', attempts=1, expires_at=frozen_time[0] - timedelta(seconds=1)) for index in range(300))
        db.commit()
        enforce_auth_rate_limit(request_for(), db, 'refresh')
        assert db.scalar(select(func.count()).select_from(AuthRateLimit)) == 300 - 256 + 1
        enforce_auth_rate_limit(request_for(), db, 'refresh')
        assert db.scalar(select(func.count()).select_from(AuthRateLimit)) == 1


def test_database_failure_does_not_allow_authentication(monkeypatch, rate_engine):
    with Session(rate_engine) as db:
        def unavailable(*args, **kwargs):
            raise OperationalError('not displayed', {}, Exception('private database information'))
        monkeypatch.setattr(db, 'execute', unavailable)
        with pytest.raises(HTTPException) as raised:
            enforce_auth_rate_limit(request_for(), db, 'login', 'person@example.com')
        assert raised.value.status_code == 503
        assert raised.value.detail == 'Authentication temporarily unavailable'


def test_login_endpoint_keeps_failed_attempts_and_denies_before_argon2(client, frozen_time, monkeypatch):
    from app import auth

    c, _ = client
    original_verify = auth.ph.verify
    calls = []
    def observed_verify(self, *args, **kwargs):
        calls.append(1)
        return original_verify(*args, **kwargs)
    monkeypatch.setattr(type(auth.ph), 'verify', observed_verify)
    credentials = {'email': 'missing@example.com', 'password': 'Incorrect-password-123'}
    for _ in range(10):
        assert c.post('/api/v1/auth/login', json=credentials).status_code == 401
    assert len(calls) == 10
    response = c.post('/api/v1/auth/login', json=credentials)
    assert response.status_code == 429
    assert response.headers['Retry-After'] == '300'
    assert response.headers['Cache-Control'] == 'no-store'
    assert len(calls) == 10
    assert credentials['email'] not in response.text
    assert credentials['password'] not in response.text


def test_registration_ip_denial_happens_before_password_hash(client, frozen_time, monkeypatch):
    from app import auth
    from app.models import User

    c, engine = client
    # Exhaust the peer budget without creating users or doing password work.
    with Session(engine) as db:
        for index in range(10):
            enforce_auth_rate_limit(request_for('testclient'), db, 'register', f'person{index}@example.com')
    original_hash = auth.ph.hash
    calls = []
    def observed_hash(self, *args, **kwargs):
        calls.append(1)
        return original_hash(*args, **kwargs)
    monkeypatch.setattr(type(auth.ph), 'hash', observed_hash)
    response = c.post('/api/v1/auth/register', json={'email': 'new@example.com', 'password': 'Long-test-password-123'})
    assert response.status_code == 429
    assert response.headers['Retry-After'] == '3600'
    assert calls == []
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_refresh_route_limits_requests_even_without_a_cookie(client, frozen_time):
    from app.models import LoginSession

    c, engine = client
    for _ in range(120):
        assert c.post('/api/v1/auth/refresh').status_code == 401
    response = c.post('/api/v1/auth/refresh')
    assert response.status_code == 429
    assert response.headers['Retry-After'] == '60'
    frozen_time[0] += timedelta(seconds=60)
    assert c.post('/api/v1/auth/refresh').status_code == 401
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(LoginSession)) == 0


def test_concurrent_workers_share_account_admission_budget(rate_engine, frozen_time):
    if rate_engine.dialect.name != 'postgresql':
        pytest.skip('Concurrent admissions require PostgreSQL')
    barrier = Barrier(12)
    def attempt(index: int) -> int:
        with Session(rate_engine) as db:
            barrier.wait(timeout=10)
            try:
                enforce_auth_rate_limit(request_for(f'192.0.2.{index + 1}'), db, 'login', 'person@example.com')
                return 200
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(attempt, range(12)))
    assert results.count(200) == 10
    assert results.count(429) == 2


def test_concurrent_cleanup_releases_crossed_admission_locks(rate_engine, frozen_time, monkeypatch):
    if rate_engine.dialect.name != 'postgresql':
        pytest.skip('Crossed cleanup/admission locks require PostgreSQL')

    first_peer = '192.0.2.1'
    second_peer = '192.0.2.2'
    first_target = rate_limit._bucket_key('refresh', 'ip', first_peer)
    second_target = rate_limit._bucket_key('refresh', 'ip', second_peer)
    # Worker one deletes the first256 rows, including worker two's target.
    # SKIP LOCKED lets worker two delete the remaining44, including one's target.
    early_keys = [second_target] + [f'{index:064x}' for index in range(255)]
    late_keys = [first_target] + [f'{index:064x}' for index in range(255, 298)]
    with Session(rate_engine) as db:
        for keys, age in ((early_keys, 10), (late_keys, 1)):
            db.add_all(AuthRateLimit(bucket_key=key, attempts=1, expires_at=frozen_time[0] - timedelta(seconds=age)) for key in keys)
        db.commit()

    first_cleanup_done = Event()
    both_cleaned = Barrier(2)
    original_cleanup = rate_limit._cleanup_expired
    def coordinated_cleanup(db, timestamp):
        if db.info['cleanup_order'] == 'first':
            original_cleanup(db, timestamp)
            first_cleanup_done.set()
        else:
            assert first_cleanup_done.wait(timeout=10)
            original_cleanup(db, timestamp)
        both_cleaned.wait(timeout=10)
    monkeypatch.setattr(rate_limit, '_cleanup_expired', coordinated_cleanup)

    def attempt(peer: str, order: str) -> int:
        with Session(rate_engine) as db:
            db.info['cleanup_order'] = order
            try:
                enforce_auth_rate_limit(request_for(peer), db, 'refresh')
                return 200
            except HTTPException as exc:
                return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(attempt, first_peer, 'first')
        second = pool.submit(attempt, second_peer, 'second')
        assert [first.result(timeout=15), second.result(timeout=15)] == [200, 200]
    with Session(rate_engine) as db:
        assert db.scalar(select(func.count()).select_from(AuthRateLimit)) == 2
