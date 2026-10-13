"""Integrations review fixes (docs/INTEGRATIONS.md sections 5, 6 and 8): the in-request fetch
time budget (`complete: false`, the daily job finishes), WHOOP sleep / recovery webhooks resynced
after the `204`, a sync racing a disconnect answers `409 not_connected`, and the connections
list carries `backfill_days`. No network: everything runs against the fake WHOOP server."""

import datetime as dt
from collections.abc import Callable, Iterator
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.integrations.fake_garmin import FakeGarmin
from app.integrations.fake_whoop import FakeWhoop
from app.integrations.http import (
    BudgetExhaustedError,
    FetchBudget,
    ProviderHttpClient,
    ProviderUnavailableError,
)
from app.integrations.registry import ProviderRegistry, build_providers
from app.jobs.daily import run_daily
from app.services import connections as service
from tests.garmin_helpers import connect as garmin_connect
from tests.garmin_helpers import fake_garmin, garmin_connection  # noqa: F401  (fixture)
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    NOW,
    WHOOP_USER,
    MutableClock,
    clock,
    connect,
    event,
    fake_whoop,
    post_webhook,
    providers,
    signed,
    whoop_connection,
)

MAIN_SLEEP_ID = "aa11bb22-cc33-4d44-8e55-ff6677889900"


class FakeTime:
    """A monotonic clock that only moves when the HTTP client sleeps or a hook advances it."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _registry(
    fake: FakeWhoop,
    time: FakeTime,
    hook: Callable[[httpx2.Request], httpx2.Response | None] | None = None,
) -> ProviderRegistry:
    """The app's registry on the fake WHOOP with a fake clock; `hook` may answer a request
    (or advance the clock) before the fake does."""
    registry = build_providers(get_settings(), fake_whoop=fake, sleep=time.sleep, clock=time.clock)
    if hook is not None:

        def handler(request: httpx2.Request) -> httpx2.Response:
            answer = hook(request)
            return answer if answer is not None else fake.handle(request)

        registry.whoop.http.close()
        registry.whoop.http = ProviderHttpClient(
            timeout_seconds=5,
            transport=httpx2.MockTransport(handler),
            sleep=time.sleep,
            clock=time.clock,
        )
    return registry


@pytest.fixture()
def fake_time() -> FakeTime:
    return FakeTime()


@pytest.fixture()
def timed(
    fastapi_app: FastAPI, fake_whoop: FakeWhoop, fake_time: FakeTime
) -> Iterator[ProviderRegistry]:
    registry = _registry(fake_whoop, fake_time)
    fastapi_app.state.providers = registry
    yield registry
    registry.close()


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


def _whoop_recovery(db: Session) -> dict[tuple[str, str], float]:
    return {
        (row.metric, row.date.isoformat()): row.value
        for row in _rows(db, RecoveryMetricRow)
        if row.source_app == "whoop"
    }


# --- the HTTP client's budget -----------------------------------------------------------------


def test_a_retry_wait_that_outlasts_the_budget_is_not_made(fake_time: FakeTime) -> None:
    calls: list[str] = []

    def always_429(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.path)
        return httpx2.Response(429, headers={"Retry-After": "30"})

    client = ProviderHttpClient(
        timeout_seconds=5,
        transport=httpx2.MockTransport(always_429),
        sleep=fake_time.sleep,
        clock=fake_time.clock,
    )
    budget = client.budget(45)
    with pytest.raises(BudgetExhaustedError):
        client.request("GET", "https://whoop.test/x", budget=budget)
    # One 30 s wait fits in 45 s; the second would not, so it is never slept.
    assert fake_time.slept == [30.0] and len(calls) == 2
    # An exhausted budget makes no call at all.
    fake_time.now += 15
    with pytest.raises(BudgetExhaustedError):
        client.request("GET", "https://whoop.test/x", budget=budget)
    assert len(calls) == 2
    # Without a budget the same responses are the usual provider_unavailable after retries.
    fake_time.slept.clear()
    with pytest.raises(ProviderUnavailableError):
        client.request("GET", "https://whoop.test/x")
    assert fake_time.slept == [30.0, 30.0]
    client.close()


def test_budget_counts_down_on_its_clock(fake_time: FakeTime) -> None:
    budget = FetchBudget(60, clock=fake_time.clock)
    assert budget.remaining() == 60 and not budget.exhausted()
    fake_time.now += 60
    assert budget.exhausted()
    assert "FetchBudget" in repr(budget)


# --- connect backfill and sync under a slow provider ------------------------------------------


def test_connect_backfill_out_of_time_stores_workouts_and_the_daily_job_finishes(
    auth_client: TestClient,
    fake_whoop: FakeWhoop,
    timed: ProviderRegistry,
    fake_time: FakeTime,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    # Workouts arrive; the sleep collection answers 429 with Retry-After 30 twice: the first
    # wait fits in the 60 s budget, the second does not.
    fake_whoop.fail("/v2/activity/sleep", 429, times=2, **{"Retry-After": "30"})
    res = connect(auth_client, fake_whoop)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?connected=whoop"
    assert fake_time.slept == [30.0]
    conn = whoop_connection(auth_client)
    # Connected and healthy, but not marked synced: the rest is still to come.
    assert (conn["status"], conn["last_error_code"], conn["last_sync_at"]) == (
        "active",
        None,
        None,
    )
    assert {w.source_app for w in _rows(db_session, WearableWorkout)} == {"whoop"}
    assert _whoop_recovery(db_session) == {}  # a partial sleep list is never stored

    later = NOW + dt.timedelta(hours=3)
    result = run_daily(session_factory, clock=lambda: later, providers=timed)
    assert result.counts["provider_connections_synced"] == 1
    assert _whoop_recovery(db_session)[("sleep_min", "2026-10-11")] == 400.0
    assert whoop_connection(auth_client)["last_sync_at"] == "2026-10-11T15:00:00Z"


def test_sync_out_of_time_answers_200_with_complete_false(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    fake_time: FakeTime,
    clock: MutableClock,
    db_session: Session,
) -> None:
    slow = {"on": False}

    def slow_provider(request: httpx2.Request) -> httpx2.Response | None:
        if slow["on"]:
            fake_time.now += 25  # every call takes 25 s
        return None

    registry = _registry(fake_whoop, fake_time, slow_provider)
    fastapi_app.state.providers = registry
    connect(auth_client, fake_whoop)
    synced_at = whoop_connection(auth_client)["last_sync_at"]
    assert synced_at == "2026-10-11T12:00:00Z"

    slow["on"] = True
    clock.now = NOW + dt.timedelta(hours=2)
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["complete"] is False
    assert body["connection"]["status"] == "active"
    assert body["connection"]["last_error_code"] is None
    assert body["connection"]["last_sync_at"] == synced_at  # not advanced
    assert set(body["counts"]) == {
        "workouts_new",
        "workouts_existing",
        "recovery_days",
        "recovery_existing",
        "skipped",
    }
    # The token refresh (expired after 2 h), workouts and sleeps take 75 s: past the 60 s
    # budget, so the recovery collection is never called and no recovery value is stored.
    assert fake_whoop.count("GET", "/v2/recovery") == 1  # the connect backfill's only

    slow["on"] = False
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 200
    assert res.json()["complete"] is True
    assert res.json()["connection"]["last_sync_at"] == "2026-10-11T14:00:00Z"
    registry.close()


def test_a_fast_sync_is_complete(
    auth_client: TestClient,
    fake_whoop: FakeWhoop,
    timed: ProviderRegistry,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 200 and res.json()["complete"] is True
    assert fake_time.slept == []


# --- WHOOP sleep / recovery webhooks run after the 204 ----------------------------------------


def test_sleep_and_recovery_webhooks_defer_the_resync(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    calls = len(fake_whoop.calls)
    raw, headers = signed(event("sleep.updated", MAIN_SLEEP_ID))
    result = service.handle_whoop_webhook(
        db_session,
        body=raw,
        signature=headers["X-WHOOP-Signature"],
        timestamp=headers["X-WHOOP-Signature-Timestamp"],
        registry=providers,
        settings=get_settings(),
        now=NOW,
    )
    # Answered without a single provider call: the resync is handed back to run later.
    assert result.outcome == "deferred"
    assert result.resync is not None and result.resync.sleep_id == MAIN_SLEEP_ID
    assert len(fake_whoop.calls) == calls

    user = fake_whoop.users[WHOOP_USER]
    main = next(s for s in user.sleeps if s["id"] == MAIN_SLEEP_ID)
    main["score"]["stage_summary"]["total_rem_sleep_time_milli"] = 7_200_000  # +20 min
    outcome = service.run_whoop_resync(
        db_session, result.resync, registry=providers, settings=get_settings(), now=NOW
    )
    assert outcome == "resynced"
    assert _whoop_recovery(db_session)[("sleep_min", "2026-10-11")] == 420.0
    assert fake_whoop.count("GET", f"/v2/activity/sleep/{MAIN_SLEEP_ID}") == 1

    raw, headers = signed(event("recovery.deleted", MAIN_SLEEP_ID))
    deleted = service.handle_whoop_webhook(
        db_session,
        body=raw,
        signature=headers["X-WHOOP-Signature"],
        timestamp=headers["X-WHOOP-Signature-Timestamp"],
        registry=providers,
        settings=get_settings(),
        now=NOW,
    )
    assert deleted.outcome == "deferred"
    assert deleted.resync is not None and deleted.resync.sleep_id is None


def test_a_deferred_resync_after_a_disconnect_does_nothing(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    [conn] = _rows(db_session, ProviderConnection)
    job = service.WhoopResync(conn.id, conn.external_user_id, MAIN_SLEEP_ID)
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204
    calls = len(fake_whoop.calls)
    assert (
        service.run_whoop_resync(
            db_session, job, registry=providers, settings=get_settings(), now=NOW
        )
        == "ignored"
    )
    assert len(fake_whoop.calls) == calls


def test_a_deferred_resync_records_a_provider_failure(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.fail("/v2/activity/sleep", 503, times=3)
    # The route answers 204 first; the TestClient then runs the background task.
    assert post_webhook(client, event("sleep.deleted", MAIN_SLEEP_ID)).status_code == 204
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", "provider_unavailable")


# --- a sync racing a disconnect ---------------------------------------------------------------


def test_sync_when_the_connection_vanishes_during_the_refresh_is_409_not_connected(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    fake_time: FakeTime,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
) -> None:
    armed = {"on": False}

    def disconnect_then_401(request: httpx2.Request) -> httpx2.Response | None:
        if armed["on"] and request.url.path.endswith("/v2/activity/workout"):
            armed["on"] = False
            # The athlete disconnects (another request) while this sync is in flight; the
            # provider then answers 401, so the sync re-reads the row to refresh.
            with session_factory() as other:
                other.execute(delete(ProviderConnection))
                other.commit()
            return httpx2.Response(401, json={})
        return None

    registry = _registry(fake_whoop, fake_time, disconnect_then_401)
    fastapi_app.state.providers = registry
    connect(auth_client, fake_whoop)
    armed["on"] = True
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 409, res.text
    assert res.json()["detail"]["code"] == "not_connected"
    assert whoop_connection(auth_client)["status"] == "not_connected"
    registry.close()


# --- backfill_days ----------------------------------------------------------------------------


def test_connections_list_carries_backfill_days(
    auth_client: TestClient,
    providers: ProviderRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    res = auth_client.get(CONNECTIONS)
    assert res.status_code == 200 and res.json()["backfill_days"] == 30
    monkeypatch.setenv("INTEGRATION_BACKFILL_DAYS", "14")
    get_settings.cache_clear()
    try:
        assert auth_client.get(CONNECTIONS).json()["backfill_days"] == 14
    finally:
        monkeypatch.delenv("INTEGRATION_BACKFILL_DAYS")
        get_settings.cache_clear()


def test_connections_list_still_requires_login(client: TestClient) -> None:
    assert client.get(CONNECTIONS).status_code == 401


# --- launch final L4: the whole callback under one budget -------------------------------------


def _slow(
    fake_time: FakeTime, seconds_by_path: dict[str, float]
) -> Callable[[httpx2.Request], httpx2.Response | None]:
    """A hook making each call whose path contains a key take that many (fake) seconds."""

    def hook(request: httpx2.Request) -> httpx2.Response | None:
        for fragment, seconds in seconds_by_path.items():
            if fragment in request.url.path:
                fake_time.now += seconds
        return None

    return hook


def test_a_slow_code_exchange_leaves_no_time_for_the_user_lookup(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    fake_time: FakeTime,
    clock: MutableClock,
    db_session: Session,
) -> None:
    registry = _registry(fake_whoop, fake_time, _slow(fake_time, {"/oauth/oauth2/token": 61}))
    fastapi_app.state.providers = registry
    res = connect(auth_client, fake_whoop)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?error=provider_unavailable&provider=whoop"
    assert fake_whoop.count("GET", "/v2/user/profile/basic") == 0  # never started
    assert _rows(db_session, ProviderConnection) == []
    registry.close()


def test_a_token_endpoint_retry_that_outlasts_the_budget_is_not_made(
    auth_client: TestClient,
    fake_whoop: FakeWhoop,
    timed: ProviderRegistry,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    # Two 429s with Retry-After 30: the first wait fits in the 60 s budget, the second does not.
    fake_whoop.fail("/oauth/oauth2/token", 429, times=2, **{"Retry-After": "30"})
    res = connect(auth_client, fake_whoop)
    assert res.headers["location"] == "/you/connections?error=provider_unavailable&provider=whoop"
    assert fake_time.slept == [30.0]  # the second 30 s wait was never started
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 2


def test_the_backfill_gets_only_what_the_exchange_left(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    fake_time: FakeTime,
    clock: MutableClock,
    db_session: Session,
) -> None:
    # Exchange 30 s + profile 25 s: 5 s left, and the first workout page takes 10 s.
    hook = _slow(
        fake_time,
        {"/oauth/oauth2/token": 30, "/v2/user/profile/basic": 25, "/v2/activity/workout": 10},
    )
    registry = _registry(fake_whoop, fake_time, hook)
    fastapi_app.state.providers = registry
    started = fake_time.now
    res = connect(auth_client, fake_whoop)
    assert res.headers["location"] == "/you/connections?connected=whoop"
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"], conn["last_sync_at"]) == ("active", None, None)
    assert fake_whoop.count("GET", "/v2/activity/workout") == 1
    assert fake_whoop.count("GET", "/v2/activity/sleep") == 0  # out of time: never started
    assert fake_time.now - started <= 65  # bounded: no call started after the 60 s budget
    registry.close()


def test_the_old_account_revocation_is_under_the_same_budget(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    registry = _registry(fake_whoop, fake_time)
    fastapi_app.state.providers = registry
    assert connect(auth_client, fake_whoop).headers["location"].endswith("connected=whoop")
    registry.close()

    # Reconnect as another WHOOP account; the exchange and lookup use up the budget.
    other = fake_whoop.add_user()
    hook = _slow(fake_time, {"/oauth/oauth2/token": 35, "/v2/user/profile/basic": 30})
    registry = _registry(fake_whoop, fake_time, hook)
    fastapi_app.state.providers = registry
    res = connect(auth_client, fake_whoop, other.user_id)
    assert res.headers["location"] == "/you/connections?connected=whoop"
    assert fake_whoop.count("DELETE", "/v2/user/access") == 0  # not started: out of time
    assert WHOOP_USER not in fake_whoop.revoked
    conn = whoop_connection(auth_client)
    assert conn["status"] == "active" and conn["last_error_code"] is None
    registry.close()


def test_a_fast_reconnect_still_revokes_the_old_account(
    auth_client: TestClient,
    fake_whoop: FakeWhoop,
    timed: ProviderRegistry,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    assert connect(auth_client, fake_whoop).headers["location"].endswith("connected=whoop")
    other = fake_whoop.add_user()
    assert (
        connect(auth_client, fake_whoop, other.user_id)
        .headers["location"]
        .endswith("connected=whoop")
    )
    assert WHOOP_USER in fake_whoop.revoked


def _garmin_registry(
    fake: FakeGarmin, time: FakeTime, seconds_by_path: dict[str, float]
) -> ProviderRegistry:
    registry = build_providers(get_settings(), fake_garmin=fake, sleep=time.sleep, clock=time.clock)
    hook = _slow(time, seconds_by_path)

    def handler(request: httpx2.Request) -> httpx2.Response:
        hook(request)
        return fake.handle(request)

    registry.garmin.http.close()
    registry.garmin.http = ProviderHttpClient(
        timeout_seconds=5,
        transport=httpx2.MockTransport(handler),
        sleep=time.sleep,
        clock=time.clock,
    )
    return registry


def test_garmin_callback_slow_exchange_is_provider_unavailable(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_garmin: FakeGarmin,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    registry = _garmin_registry(fake_garmin, fake_time, {"/oauth/token": 61})
    fastapi_app.state.providers = registry
    res = garmin_connect(auth_client, fake_garmin, deliver=False)
    assert res.headers["location"] == "/you/connections?error=provider_unavailable&provider=garmin"
    assert fake_garmin.count("GET", "user/id") == 0
    registry.close()


def test_garmin_backfill_out_of_time_still_connects_without_an_error(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_garmin: FakeGarmin,
    fake_time: FakeTime,
    clock: MutableClock,
) -> None:
    registry = _garmin_registry(fake_garmin, fake_time, {"/backfill/": 25})
    fastapi_app.state.providers = registry
    res = garmin_connect(auth_client, fake_garmin, deliver=False)
    assert res.headers["location"] == "/you/connections?connected=garmin"
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", None)
    # 25 s per backfill request: the third would start after the 60 s budget, so it never does.
    assert fake_garmin.count("GET", "/backfill/") == 3
    registry.close()
