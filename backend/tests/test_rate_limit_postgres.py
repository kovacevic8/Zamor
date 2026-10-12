"""Launch readiness LR1 on Postgres (`make test-db`): advisory-lock serialisation under real
concurrency, the limiter's own transaction, two app instances on one database, pruning.

Like `test_migrations.py`, these FAIL rather than skip when DATABASE_URL is not Postgres. Every
test uses a random pepper, so its buckets never meet rows left by earlier runs.
"""

import threading
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.orm import Session, sessionmaker

import app.core.rate_limit as rate_limit_module
from alembic import command
from app.api.deps import get_client_ip
from app.core.config import get_settings
from app.core.rate_limit import (
    DatabaseDailyQuota,
    DatabaseRateLimiter,
    build_rate_limiters,
    prune_rate_limit_events,
)
from app.db.models import RateLimitEvent, User
from app.db.session import get_db
from tests.conftest import DEFAULT_PASSWORD, make_client, signup
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres


@pytest.fixture()
def pg(postgres_url: str) -> Iterator[Engine]:  # noqa: F811
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url, pool_size=20, max_overflow=10)
    try:
        yield engine
    finally:
        engine.dispose()


def _slow_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Widen the count-then-insert window, so a missing lock would let extra requests through."""
    real = rate_limit_module._count_since

    def slow(session: Session, bucket: str, since: datetime) -> int:
        found = real(session, bucket, since)
        time.sleep(0.02)
        return found

    monkeypatch.setattr(rate_limit_module, "_count_since", slow)


def _in_threads(count: int, target: Any) -> list[Any]:
    barrier = threading.Barrier(count, timeout=10)
    results: list[Any] = [None] * count

    def run(index: int) -> None:
        barrier.wait()
        results[index] = target(index)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads)
    return results


def test_concurrent_requests_never_exceed_the_limit(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _slow_counts(monkeypatch)
    limiter = DatabaseRateLimiter.single("unit", 5, 3600, pepper=uuid.uuid4().bytes)

    def attempt(_index: int) -> int | None:
        with Session(pg) as db:  # the "request" session; the limiter opens its own
            return limiter.consume(db, "same-bucket")

    results = _in_threads(16, attempt)
    assert results.count(None) == 5
    assert all(isinstance(wait, int) and wait >= 1 for wait in results if wait is not None)
    with Session(pg) as db:
        assert limiter.count(db, "same-bucket") == 5


def test_multi_bucket_requests_in_opposite_orders_do_not_deadlock(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _slow_counts(monkeypatch)
    limiter = DatabaseRateLimiter.single("unit", 4, 3600, pepper=uuid.uuid4().bytes)

    def attempt(index: int) -> int | None:
        keys = ("a", "b") if index % 2 else ("b", "a")
        with Session(pg) as db:
            return limiter.consume(db, *keys)

    results = _in_threads(10, attempt)
    assert results.count(None) == 4
    with Session(pg) as db:
        assert limiter.count(db, "a") == limiter.count(db, "b") == 4


def test_concurrent_daily_quota_consumers_never_overspend(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    quota = DatabaseDailyQuota("unit", 3, pepper=uuid.uuid4().bytes)
    real_used = DatabaseDailyQuota._used

    def slow(session: Session, bucket: str) -> int:
        found = real_used(session, bucket)
        time.sleep(0.02)
        return found

    monkeypatch.setattr(DatabaseDailyQuota, "_used", staticmethod(slow))
    day = date(2026, 10, 11)

    def attempt(_index: int) -> bool:
        with Session(pg) as db:
            return quota.consume(db, "athlete", day)

    assert _in_threads(12, attempt).count(True) == 3


def test_limiter_commits_independently_of_the_request_transaction(pg: Engine) -> None:
    """The request's transaction rolls back (a failed request); the counted attempt stays, and
    the limiter never committed the request's own pending row."""
    limiter = DatabaseRateLimiter.single("unit", 3, 3600, pepper=uuid.uuid4().bytes)
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    with Session(pg) as request_db:
        request_db.add(User(email=email, password_hash="x", is_active=True))
        request_db.flush()  # the request holds an open transaction with a pending insert
        assert limiter.consume(request_db, "k") is None
        request_db.rollback()
    with Session(pg) as db:
        assert limiter.count(db, "k") == 1
        assert db.scalar(select(User).where(User.email == email)) is None


def _app_on(engine: Engine, pepper: str) -> FastAPI:
    from app.main import create_app

    application = create_app()
    factory = sessionmaker(bind=engine)

    def override_get_db() -> Iterator[Session]:
        with factory() as db:
            yield db

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_client_ip] = lambda: None  # email buckets only
    application.state.rate_limiters = build_rate_limiters(
        get_settings().model_copy(update={"rate_limit_pepper": SecretStr(pepper)})
    )
    return application


def test_two_app_instances_on_postgres_share_counts_and_survive_a_restart(
    postgres_url: str,  # noqa: F811
    pg: Engine,
) -> None:
    pepper = uuid.uuid4().hex
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    second_engine = create_engine(postgres_url)
    try:
        app_a, app_b = _app_on(pg, pepper), _app_on(second_engine, pepper)
        with make_client(app_a) as a, make_client(app_b) as b:
            assert signup(a, email=email).status_code == 201
            a.post("/api/v1/auth/logout")
            wrong = {"email": email, "password": "wrong password"}
            for i in range(10):
                assert (a if i % 2 else b).post("/api/v1/auth/login", json=wrong).status_code == 401
            right = {"email": email, "password": DEFAULT_PASSWORD}
            assert a.post("/api/v1/auth/login", json=right).status_code == 429
            assert b.post("/api/v1/auth/login", json=right).status_code == 429
        restarted = _app_on(second_engine, pepper)
        with make_client(restarted) as c:
            right = {"email": email, "password": DEFAULT_PASSWORD}
            assert c.post("/api/v1/auth/login", json=right).status_code == 429
    finally:
        second_engine.dispose()
        with Session(pg) as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()


def test_prune_on_postgres(pg: Engine) -> None:
    now = datetime.now(UTC)
    scope = f"t{uuid.uuid4().hex[:8]}"
    with Session(pg) as db:
        for age_hours in (1, 23, 25, 24 * 7):
            db.add(
                RateLimitEvent(
                    bucket=uuid.uuid4().hex * 2,
                    scope=scope,
                    created_at=now - timedelta(hours=age_hours),
                )
            )
        db.commit()
        assert prune_rate_limit_events(db, now) >= 2
        left = db.scalar(
            select(func.count()).select_from(RateLimitEvent).where(RateLimitEvent.scope == scope)
        )
        assert left == 2
        db.execute(delete(RateLimitEvent).where(RateLimitEvent.scope == scope))
        db.commit()


# --- the limiter's own pool (no second connection from the request pool) ----------------------

PARSE = "/api/v1/sessions/parse"


def _cleanup_users(engine: Engine, *emails: str) -> None:
    with Session(engine) as db:
        db.execute(delete(User).where(User.email.in_(emails)))
        db.commit()


def test_a_one_connection_request_pool_still_serves_limited_requests(
    postgres_url: str,  # noqa: F811
    pg: Engine,
) -> None:
    """Regression: the limiter used to open a second session on the request's bind, so each
    limited request needed two connections from the request pool. With a request pool of one
    connection (and no overflow), signup, parse and login must all still succeed."""
    tiny = create_engine(postgres_url, pool_size=1, max_overflow=0, pool_timeout=2)
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    try:
        with make_client(_app_on(tiny, uuid.uuid4().hex)) as client:
            assert signup(client, email=email).status_code == 201
            res = client.post(PARSE, json={"text": "45 min side to side hitting"})
            assert res.status_code == 200, res.text
            client.post("/api/v1/auth/logout")
            login = {"email": email, "password": DEFAULT_PASSWORD}
            assert client.post("/api/v1/auth/login", json=login).status_code == 200
            assert client.get("/api/v1/auth/me").status_code == 200
    finally:
        tiny.dispose()
        _cleanup_users(pg, email)


def test_parallel_parses_on_a_small_request_pool_complete(
    postgres_url: str,  # noqa: F811
    pg: Engine,
) -> None:
    """One account firing 10 parses at once against a request pool of 2: every request holds
    one request connection and the limiter takes its own, so none waits for a connection that
    another waiting request holds (no pool TimeoutError, no stalled worker)."""
    small = create_engine(postgres_url, pool_size=2, max_overflow=0, pool_timeout=30)
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    application = _app_on(small, uuid.uuid4().hex)
    try:
        with make_client(application) as owner:
            assert signup(owner, email=email).status_code == 201
            name = get_settings().cookie_name
            token = owner.cookies.get(name)
            assert token

        def parse(_index: int) -> int:
            with make_client(application) as client:
                client.cookies.set(name, token, domain="testserver.local")
                return client.post(PARSE, json={"text": "45 min hitting"}).status_code

        started = time.monotonic()
        codes = _in_threads(10, parse)
        assert codes == [200] * 10
        assert time.monotonic() - started < 25  # well under the request pool's timeout
    finally:
        small.dispose()
        _cleanup_users(pg, email)


def test_limiter_fails_closed_when_its_pool_is_exhausted(
    postgres_url: str,  # noqa: F811
    pg: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No limiter connection within the timeout: login is refused with 503
    rate_limit_unavailable and Retry-After, never let through uncounted."""
    exhausted = create_engine(postgres_url, pool_size=1, max_overflow=0, pool_timeout=0.5)
    key = pg.url.render_as_string(hide_password=False)
    monkeypatch.setattr(rate_limit_module, "_LIMITER_ENGINES", {key: exhausted})
    email = f"rl-{uuid.uuid4().hex[:8]}@example.com"
    held = None
    try:
        with make_client(_app_on(pg, uuid.uuid4().hex)) as client:
            assert signup(client, email=email).status_code == 201
            client.post("/api/v1/auth/logout")
            held = exhausted.connect()  # the limiter's only connection is busy
            res = client.post(
                "/api/v1/auth/login", json={"email": email, "password": DEFAULT_PASSWORD}
            )
            assert res.status_code == 503
            assert res.headers["Retry-After"] == "5"
            assert res.json()["detail"]["code"] == "rate_limit_unavailable"
            assert client.get("/api/v1/auth/me").status_code == 401  # no session was issued
    finally:
        if held is not None:
            held.close()
        exhausted.dispose()
        _cleanup_users(pg, email)


def test_limiter_engine_is_separate_and_built_once_per_database(pg: Engine) -> None:
    first = rate_limit_module.limiter_engine(pg)
    with pg.connect() as connection:
        assert rate_limit_module.limiter_engine(connection) is first
    assert first is not pg
    assert first.pool is not pg.pool
