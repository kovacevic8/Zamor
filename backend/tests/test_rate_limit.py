"""Launch readiness LR1: the shared, database-backed rate limiter (`app.core.rate_limit`,
docs/API.md "Rate limits", docs/DATA_MODEL.md "rate_limit_events").

SQLite here; the Postgres-only guarantees (advisory locks under real concurrency, the migration)
are in `test_rate_limit_postgres.py` (`make test-db`).
"""

import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_client_ip, get_settings_dep
from app.core.config import Settings, get_settings
from app.core.rate_limit import (
    DAY_SECONDS,
    DatabaseDailyQuota,
    DatabaseRateLimiter,
    Window,
    bucket_for,
    build_rate_limiters,
    consume_all,
    prune_rate_limit_events,
    rate_limit_pepper,
    retention_seconds,
)
from app.db.models import RateLimitEvent, User
from app.db.session import build_engine, create_all, get_db
from tests.conftest import (
    DEFAULT_PASSWORD,
    PARSE_URL,
    FakeClock,
    make_client,
    rate_limiters,
    signup,
    signup_payload,
)

SIGNUP = "/api/v1/auth/signup"
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
WAITLIST = "/api/v1/waitlist"
PEPPER = b"unit-test-pepper"


def _events(db: Session) -> list[RateLimitEvent]:
    db.expire_all()
    return list(db.scalars(select(RateLimitEvent).order_by(RateLimitEvent.created_at)))


def _count(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(RateLimitEvent)) or 0)


# --- buckets: keyed hashes, never raw identifiers ----------------------------------------------


def test_bucket_is_a_keyed_hash_that_depends_on_scope_key_and_pepper() -> None:
    bucket = bucket_for(PEPPER, "login", "email:ana@example.com")
    assert re.fullmatch(r"[0-9a-f]{64}", bucket)
    assert "ana" not in bucket
    assert bucket == bucket_for(PEPPER, "login", "email:ana@example.com")  # stable
    assert bucket != bucket_for(PEPPER, "waitlist", "email:ana@example.com")  # per scope
    assert bucket != bucket_for(PEPPER, "login", "email:bo@example.com")
    assert bucket != bucket_for(b"another-pepper", "login", "email:ana@example.com")


def test_pepper_comes_from_rate_limit_pepper_else_is_derived_from_the_jwt_secret() -> None:
    base = Settings(_env_file=None, jwt_secret=SecretStr("j" * 40))  # type: ignore[call-arg]
    derived = rate_limit_pepper(base)
    assert derived != b"j" * 40 and len(derived) == 32  # never the JWT secret itself
    assert rate_limit_pepper(base) == derived
    other_jwt = base.model_copy(update={"jwt_secret": SecretStr("k" * 40)})
    assert rate_limit_pepper(other_jwt) != derived
    explicit = base.model_copy(update={"rate_limit_pepper": SecretStr("p" * 40)})
    assert rate_limit_pepper(explicit) != derived
    assert rate_limit_pepper(explicit.model_copy(update={"jwt_secret": SecretStr("k" * 40)})) == (
        rate_limit_pepper(explicit)
    )  # with RATE_LIMIT_PEPPER set, rotating JWT_SECRET keeps the counts
    empty = Settings(_env_file=None, rate_limit_pepper="")  # type: ignore[call-arg]
    assert empty.rate_limit_pepper is None


def test_no_raw_email_or_ip_is_stored(
    fastapi_app: FastAPI, client: TestClient, db_session: Session
) -> None:
    """Signup, failed login, waitlist and parse with a sentinel email and a sentinel forwarded
    IP behind a trusted proxy: every stored row is a 64-hex bucket, a scope and a time; no
    column holds the email, its local part, the IP or the athlete id."""
    email = "sentinel.person.zq@example.com"
    ip = "203.0.113.77"
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: get_settings().model_copy(
        update={"trusted_proxy_ips": ["testclient"]}
    )
    headers = {"X-Forwarded-For": ip}
    assert client.post(SIGNUP, json=signup_payload(email=email), headers=headers).status_code == 201
    athlete_id = client.get("/api/v1/auth/me").json()["athlete"]["id"]
    assert client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 200
    client.post(LOGOUT)
    wrong = {"email": email, "password": "wrong password"}
    assert client.post(LOGIN, json=wrong, headers=headers).status_code == 401
    waitlist = {"email": email, "age_confirmed": True}
    assert client.post(WAITLIST, json=waitlist, headers=headers).status_code == 202

    rows = _events(db_session)
    assert {row.scope for row in rows} == {
        "signup_email",
        "signup_ip",
        "parse",
        "login",
        "waitlist",
    }
    for row in rows:
        assert re.fullmatch(r"[0-9a-f]{64}", row.bucket)
        stored = f"{row.bucket}|{row.scope}|{row.id}".lower()
        for sentinel in (email, "sentinel.person", ip, "203.0.113", athlete_id, "testclient"):
            assert sentinel.lower() not in stored


# --- the limiter itself ------------------------------------------------------------------------


def test_consume_counts_atomically_across_keys_and_refuses_without_counting(
    db_session: Session,
) -> None:
    clock = FakeClock()
    limiter = DatabaseRateLimiter.single("unit", 2, 60, pepper=PEPPER, clock=clock)
    assert limiter.consume(db_session, "a", "b") is None
    assert limiter.consume(db_session, "a") is None  # a=2, b=1
    clock.advance(10)
    assert limiter.consume(db_session, "a", "b") == 50  # a is full: neither is counted
    assert limiter.count(db_session, "b") == 1
    assert limiter.consume(db_session, "b") is None
    assert limiter.consume(db_session, "b") == 50
    assert _count(db_session) == 4


def test_retry_after_is_when_enough_events_leave_the_window(db_session: Session) -> None:
    clock = FakeClock()
    limiter = DatabaseRateLimiter.single("unit", 2, 100, pepper=PEPPER, clock=clock)
    limiter.hit(db_session, "k")  # t=0
    clock.advance(30)
    limiter.hit(db_session, "k")  # t=30
    clock.advance(10)
    limiter.hit(db_session, "k")  # t=40: three events, limit 2 (hit does not check)
    # Two of the three must leave before a slot frees: the one at t=30 leaves at t=130.
    assert limiter.check(db_session, "k") == 90
    clock.advance(60)  # t=100: the t=0 event has left, two remain
    assert limiter.check(db_session, "k") == 30
    clock.advance(30)  # t=130
    assert limiter.check(db_session, "k") is None


def test_several_windows_count_the_same_events(db_session: Session) -> None:
    """The parse limiter's shape: per hour and per day over one bucket."""
    clock = FakeClock()
    limiter = DatabaseRateLimiter(
        "unit", [Window(2, 3600), Window(3, DAY_SECONDS)], pepper=PEPPER, clock=clock
    )
    assert limiter.consume(db_session, "k") is None
    assert limiter.consume(db_session, "k") is None
    assert limiter.consume(db_session, "k") == 3600  # hourly window full
    clock.advance(3600)
    assert limiter.consume(db_session, "k") is None  # hourly free again, daily now 3/3
    assert limiter.consume(db_session, "k") == DAY_SECONDS - 3600  # the t=0 event leaves first
    assert limiter.count(db_session, "k") == 3


def test_release_gives_back_one_event_and_reset_forgets_the_key(db_session: Session) -> None:
    limiter = DatabaseRateLimiter.single("unit", 3, 60, pepper=PEPPER, clock=FakeClock())
    limiter.hit(db_session, "k", "other")
    limiter.hit(db_session, "k")
    limiter.release(db_session, "k")
    assert limiter.count(db_session, "k") == 1
    limiter.release(db_session, "nothing-here")  # no-op
    limiter.reset(db_session, "k")
    assert limiter.count(db_session, "k") == 0
    assert limiter.count(db_session, "other") == 1


def test_consume_all_mixes_limiters_with_different_limits(db_session: Session) -> None:
    clock = FakeClock()
    per_email = DatabaseRateLimiter.single("e", 1, 60, pepper=PEPPER, clock=clock)
    per_ip = DatabaseRateLimiter.single("i", 5, 60, pepper=PEPPER, clock=clock)
    assert consume_all(db_session, [(per_email, "x"), (per_ip, "1.2.3.4")]) is None
    assert consume_all(db_session, [(per_email, "x"), (per_ip, "1.2.3.4")]) == 60
    assert per_ip.count(db_session, "1.2.3.4") == 1  # the refused request counted nowhere
    assert consume_all(db_session, []) is None


def test_limiter_configuration_is_validated() -> None:
    with pytest.raises(ValueError, match="scope"):
        DatabaseRateLimiter("", [Window(1, 1)], pepper=PEPPER)
    with pytest.raises(ValueError, match="window"):
        DatabaseRateLimiter("unit", [], pepper=PEPPER)
    two = DatabaseRateLimiter("unit", [Window(1, 1), Window(2, 2)], pepper=PEPPER)
    with pytest.raises(ValueError, match="exactly one window"):
        two.replace(max_attempts=3)
    with pytest.raises(ValueError, match="limit"):
        DatabaseDailyQuota("unit", 0, pepper=PEPPER)


def test_daily_quota_buckets_by_utc_day(db_session: Session) -> None:
    quota = DatabaseDailyQuota("unit", 1, pepper=PEPPER)
    day = date(2026, 10, 11)
    assert quota.consume(db_session, "a", day)
    assert not quota.consume(db_session, "a", day)
    assert quota.consume(db_session, "a", day + timedelta(days=1))
    assert quota.with_limit(2).consume(db_session, "a", day)  # same scope, higher limit


# --- configuration -----------------------------------------------------------------------------


def test_default_limits() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    limiters = build_rate_limiters(settings)
    assert (limiters.login.max_attempts, limiters.login.window_seconds) == (10, 900)
    assert (limiters.signup_ip.max_attempts, limiters.signup_ip.window_seconds) == (10, 3600)
    assert (limiters.signup_email.max_attempts, limiters.signup_email.window_seconds) == (3, 3600)
    assert (limiters.waitlist.max_attempts, limiters.waitlist.window_seconds) == (5, 3600)
    assert limiters.guardian_redeem.max_attempts == 10
    assert (limiters.export.max_attempts, limiters.export.window_seconds) == (5, 3600)
    assert (limiters.file_import.max_attempts, limiters.file_import.window_seconds) == (5, 3600)
    assert limiters.batch_import.max_attempts == 60
    assert limiters.parse.windows == (Window(60, 3600), Window(300, DAY_SECONDS))
    assert limiters.narrative_total.limit == 20
    assert limiters.narrative_regenerate.limit == 3
    assert limiters.narrative_auto.limit == 10
    scopes = [
        limiter.scope
        for limiter in (
            limiters.login,
            limiters.signup_ip,
            limiters.signup_email,
            limiters.waitlist,
            limiters.guardian_redeem,
            limiters.export,
            limiters.file_import,
            limiters.batch_import,
            limiters.parse,
            limiters.narrative_total,
            limiters.narrative_regenerate,
            limiters.narrative_auto,
        )
    ]
    assert len(set(scopes)) == len(scopes)  # no two limiters share a count


@pytest.mark.parametrize(
    "name",
    ["login_rate_limit_attempts", "parse_rate_limit_per_hour", "narrative_daily_limit"],
)
def test_limits_must_be_positive(name: str) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, **{name: 0})  # type: ignore[arg-type]


# --- pruning -----------------------------------------------------------------------------------


def test_prune_deletes_only_rows_older_than_the_longest_window(db_session: Session) -> None:
    settings = get_settings()
    keep_for = retention_seconds(settings)
    assert keep_for == DAY_SECONDS  # the parse day window and the daily quotas
    longer = settings.model_copy(update={"export_rate_limit_window_seconds": 3 * DAY_SECONDS})
    assert retention_seconds(longer) == 3 * DAY_SECONDS

    now = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    for age in (0, 3600, DAY_SECONDS - 1, DAY_SECONDS + 1, 10 * DAY_SECONDS):
        stamp = now - timedelta(seconds=age)
        db_session.add(RateLimitEvent(bucket=f"{age:064d}", scope="unit", created_at=stamp))
    db_session.commit()
    assert prune_rate_limit_events(db_session, now, settings) == 2
    assert sorted(int(row.bucket) for row in _events(db_session)) == [0, 3600, DAY_SECONDS - 1]
    assert prune_rate_limit_events(db_session, now, settings) == 0  # idempotent


def test_a_pruned_database_still_enforces_every_live_window(db_session: Session) -> None:
    clock = FakeClock()
    limiter = DatabaseRateLimiter(
        "unit", [Window(1, 3600), Window(2, DAY_SECONDS)], pepper=PEPPER, clock=clock
    )
    assert limiter.consume(db_session, "k") is None
    clock.advance(3600)
    assert limiter.consume(db_session, "k") is None
    prune_rate_limit_events(db_session, clock.now)
    assert limiter.consume(db_session, "k") is not None  # both rows are inside the day window


# --- API: signup limits ------------------------------------------------------------------------


@pytest.fixture()
def signup_limited(fastapi_app: FastAPI) -> Iterator[tuple[TestClient, FakeClock]]:
    clock = FakeClock()
    limiters = rate_limiters(fastapi_app)
    limiters.signup_email = limiters.signup_email.replace(clock=clock)
    limiters.signup_ip = limiters.signup_ip.replace(clock=clock)
    with make_client(fastapi_app) as c:
        yield c, clock


def test_signup_is_limited_per_email_any_outcome(
    signup_limited: tuple[TestClient, FakeClock], db_session: Session
) -> None:
    client, clock = signup_limited
    assert signup(client, email="ana@example.com").status_code == 201
    assert signup(client, email="ana@example.com").status_code == 409  # taken: counts
    assert signup(client, email="ANA@example.com").status_code == 409  # normalised: same bucket
    blocked = signup(client, email="ana@example.com")
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == {
        "code": "rate_limited",
        "message": "Too many sign-up attempts. Please try again later.",
    }
    assert blocked.headers["Retry-After"] == "3600"
    assert "set-cookie" not in blocked.headers
    assert signup(client, email="bo@example.com").status_code == 201  # another email is free
    clock.advance(3600)
    assert signup(client, email="ana@example.com").status_code == 409


def test_signup_is_limited_per_client_ip_and_a_refusal_creates_nothing(
    signup_limited: tuple[TestClient, FakeClock], db_session: Session
) -> None:
    client, clock = signup_limited
    for i in range(10):
        assert signup(client, email=f"user{i}@example.com").status_code == 201
    clock.advance(1800)
    blocked = signup(client, email="eleventh@example.com")
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "1800"
    assert db_session.scalar(select(User).where(User.email == "eleventh@example.com")) is None
    clock.advance(1800)
    assert signup(client, email="eleventh@example.com").status_code == 201


def test_signup_without_a_known_ip_applies_only_the_email_bucket(
    fastapi_app: FastAPI, client: TestClient
) -> None:
    fastapi_app.dependency_overrides[get_client_ip] = lambda: None
    for i in range(12):
        assert signup(client, email=f"user{i}@example.com").status_code == 201


def test_under_13_signup_counts_too(client: TestClient, db_session: Session) -> None:
    young = {"date_of_birth": "2020-01-01"}
    for _ in range(3):
        assert signup(client, email="kid@example.com", **young).status_code == 403
    assert signup(client, email="kid@example.com", **young).status_code == 429


# --- API: parse limits -------------------------------------------------------------------------


@pytest.fixture()
def parse_limited(fastapi_app: FastAPI) -> FakeClock:
    clock = FakeClock()
    limiters = rate_limiters(fastapi_app)
    limiters.parse = limiters.parse.replace(
        windows=[Window(2, 3600), Window(3, DAY_SECONDS)], clock=clock
    )
    return clock


def _parse(client: TestClient) -> Any:
    return client.post(PARSE_URL, json={"text": "45 min side to side hitting"})


def test_parse_is_limited_per_athlete_per_hour_and_per_day(
    parse_limited: FakeClock, auth_client: TestClient, other_client: TestClient
) -> None:
    clock = parse_limited
    assert _parse(auth_client).status_code == 200
    assert _parse(auth_client).status_code == 200
    hourly = auth_client.post(PARSE_URL, json={"text": "45 min hitting"})
    assert hourly.status_code == 429
    assert hourly.headers["Retry-After"] == "3600"
    assert hourly.json()["detail"] == {
        "code": "rate_limited",
        "message": "You've reached the limit for reading sessions for now. "
        "Try again in about 60 minutes.",
    }
    assert other_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 200

    clock.advance(3600)
    assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 200
    daily = auth_client.post(PARSE_URL, json={"text": "45 min hitting"})
    assert daily.status_code == 429
    assert daily.headers["Retry-After"] == str(DAY_SECONDS - 3600)
    assert daily.json()["detail"]["message"] == (
        "You've reached the limit for reading sessions for now. Try again in about 23 hours."
    )


def test_parse_refused_by_the_limit_writes_no_parse_run(
    parse_limited: FakeClock, auth_client: TestClient, db_session: Session
) -> None:
    from app.db.models import ParseRun

    for _ in range(2):
        assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 200
    assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 429
    assert db_session.scalar(select(func.count()).select_from(ParseRun)) == 2


def test_parse_counts_survive_a_failing_request(
    fastapi_app: FastAPI, parse_limited: FakeClock, auth_client: TestClient, db_session: Session
) -> None:
    """The limiter commits in its own transaction: a provider failure (503) still counted."""
    from app.api.deps import UnavailableLLMClient, get_llm_client

    fastapi_app.dependency_overrides[get_llm_client] = UnavailableLLMClient
    assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 503
    assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 503
    assert auth_client.post(PARSE_URL, json={"text": "45 min hitting"}).status_code == 429


def test_parse_429_is_documented_in_openapi(fastapi_app: FastAPI) -> None:
    schema = fastapi_app.openapi()
    assert "429" in schema["paths"]["/api/v1/sessions/parse"]["post"]["responses"]
    assert "429" in schema["paths"]["/api/v1/auth/signup"]["post"]["responses"]


# --- shared across app instances and restarts --------------------------------------------------


def _app_on(factory: sessionmaker[Session]) -> FastAPI:
    from app.main import create_app

    application = create_app()

    def override_get_db() -> Iterator[Session]:
        with factory() as db:
            yield db

    application.dependency_overrides[get_db] = override_get_db
    return application


@pytest.fixture()
def file_engines(tmp_path: Path) -> Iterator[tuple[Engine, Engine]]:
    """Two engines (two "processes") on one SQLite file: separate connections, one database."""
    url = f"sqlite+pysqlite:///{tmp_path / 'shared.db'}"
    first, second = build_engine(url), build_engine(url)
    create_all(first)
    try:
        yield first, second
    finally:
        first.dispose()
        second.dispose()


def test_two_app_instances_share_every_count(file_engines: tuple[Engine, Engine]) -> None:
    first_engine, second_engine = file_engines
    app_a = _app_on(sessionmaker(bind=first_engine))
    app_b = _app_on(sessionmaker(bind=second_engine))
    with make_client(app_a) as a, make_client(app_b) as b:
        assert signup(a).status_code == 201
        a.post(LOGOUT)
        wrong = {"email": "ana@example.com", "password": "wrong password"}
        for i in range(10):  # alternate instances: the 10 failures land in one shared count
            assert (a if i % 2 else b).post(LOGIN, json=wrong).status_code == 401
        right = {"email": "ana@example.com", "password": DEFAULT_PASSWORD}
        assert a.post(LOGIN, json=right).status_code == 429
        assert b.post(LOGIN, json=right).status_code == 429
        # Waitlist: 5 per email per hour, split across the two instances.
        body = {"email": "w@example.com", "age_confirmed": True}
        for i in range(5):
            assert (a if i % 2 else b).post(WAITLIST, json=body).status_code == 202
        assert a.post(WAITLIST, json=body).status_code == 429
        assert b.post(WAITLIST, json=body).status_code == 429


def test_counts_survive_a_restart(file_engines: tuple[Engine, Engine]) -> None:
    first_engine, second_engine = file_engines
    before = _app_on(sessionmaker(bind=first_engine))
    with make_client(before) as c:
        for i in range(3):
            assert signup(c, email="same@example.com").status_code == (201 if i == 0 else 409)
    first_engine.dispose()  # the "process" is gone
    after = _app_on(sessionmaker(bind=second_engine))  # a fresh app, a fresh limiter object
    with make_client(after) as c:
        blocked = signup(c, email="same@example.com")
        assert blocked.status_code == 429
        assert 1 <= int(blocked.headers["Retry-After"]) <= 3600


def test_tests_start_from_an_empty_store(db_session: Session) -> None:
    """Each test's fresh database is a fresh limiter: no fixture needs to reset anything."""
    assert _count(db_session) == 0


# --- the limiter's own pool: fail closed (Postgres behaviour in test_rate_limit_postgres.py) ----


def test_sqlite_limiter_uses_the_request_bind(engine: Engine) -> None:
    """SQLite has no second engine (the in-memory StaticPool has one connection)."""
    import app.core.rate_limit as rate_limit_module

    assert rate_limit_module.limiter_engine(engine) is engine


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/v1/auth/login", {"email": "ana@example.com", "password": "whatever 123"}),
        ("post", PARSE_URL, {"text": "45 min side to side hitting"}),
    ],
)
def test_limiter_unavailable_fails_closed_with_503(
    auth_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    body: dict[str, Any],
) -> None:
    import app.core.rate_limit as rate_limit_module

    def unavailable(_bind: Any) -> Engine:
        raise rate_limit_module.RateLimitUnavailableError("no rate-limit connection available")

    monkeypatch.setattr(rate_limit_module, "limiter_engine", unavailable)
    res = getattr(auth_client, method)(path, json=body)
    assert res.status_code == 503
    assert res.headers["Retry-After"] == "5"
    assert res.json() == {
        "detail": {
            "code": "rate_limit_unavailable",
            "message": "We're busy right now. Please try again in a few seconds.",
        }
    }


def test_login_succeeds_when_the_reservation_release_is_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The up-front consume stays fail closed; the release after a verified correct password is
    best effort, so a busy rate-limit store never turns a correct login into a 503."""
    import logging

    import app.core.rate_limit as rate_limit_module

    assert signup(client, email="best@example.com").status_code == 201
    client.post("/api/v1/auth/logout")

    def unavailable(*_args: Any, **_kwargs: Any) -> None:
        raise rate_limit_module.RateLimitUnavailableError("no rate-limit connection available")

    monkeypatch.setattr(rate_limit_module.DatabaseRateLimiter, "reset", unavailable)
    monkeypatch.setattr(rate_limit_module.DatabaseRateLimiter, "release", unavailable)
    with caplog.at_level(logging.WARNING):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "best@example.com", "password": DEFAULT_PASSWORD},
        )
    assert res.status_code == 200, res.text
    assert get_settings().cookie_name in res.headers["set-cookie"]
    assert client.get("/api/v1/auth/me").status_code == 200
    assert "login reservation not released" in caplog.text
    assert "best@example.com" not in caplog.text
