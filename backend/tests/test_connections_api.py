"""Integrations J2: WHOOP connections end to end against the fake WHOOP server
(docs/INTEGRATIONS.md; AC I-1, I-2, I-4). No network: the provider registry is built on
`FakeWhoop`'s MockTransport."""

import base64
import datetime as dt
import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import OAuthState, ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.integrations.fake_whoop import FakeWhoop, demo_workout
from app.integrations.registry import ProviderRegistry
from app.jobs.daily import run_daily
from tests.conftest import DEFAULT_PASSWORD, api_create_session, rate_limiters
from tests.whoop_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    NOW,
    SENTINEL_NUMBERS,
    SENTINEL_STRINGS,
    WEBHOOK,
    WHOOP_USER,
    MutableClock,
    callback,
    clock,
    connect,
    event,
    fake_whoop,
    post_webhook,
    providers,
    registry_for,
    signed,
    start,
    state_of,
    whoop_connection,
)

WORKOUTS = "/api/v1/imports/workouts"
TENNIS_ID = "ecfc6a15-4661-442f-a9a4-f160dd7afae8"
RUN_ID = "4f0a3c2e-9f3b-4d5e-8a1b-2c3d4e5f6a7b"
MAIN_SLEEP_ID = "aa11bb22-cc33-4d44-8e55-ff6677889900"


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


def _recovery(db: Session) -> dict[tuple[str, str], float]:
    return {
        (row.metric, row.date.isoformat()): row.value
        for row in _rows(db, RecoveryMetricRow)
        if row.source_app == "whoop"
    }


EXPECTED_RECOVERY = {
    ("sleep_min", "2026-10-11"): 400.0,
    ("sleep_min", "2026-10-10"): 390.0,  # main sleep 360 + nap 30 (same wake-up date)
    ("sleep_min", "2026-10-09"): 300.0,  # woke 01:30 local (+02:00): not the UTC date 10-08
    ("resting_hr", "2026-10-11"): 50.0,
    ("hrv_rmssd", "2026-10-11"): 65.0,
    ("resting_hr", "2026-10-10"): 52.0,
    ("hrv_rmssd", "2026-10-10"): 61.2,
    ("resting_hr", "2026-10-09"): 55.0,
    ("hrv_rmssd", "2026-10-09"): 58.0,
}


# --- availability -----------------------------------------------------------------------------


def test_providers_are_disabled_without_credentials(auth_client: TestClient) -> None:
    res = auth_client.get(CONNECTIONS)
    assert res.status_code == 200
    assert res.json() == {
        "providers": [
            {
                "provider": "whoop",
                "enabled": False,
                "status": "not_connected",
                "connected_at": None,
                "last_sync_at": None,
                "last_error_code": None,
            },
            {
                "provider": "garmin",
                "enabled": False,
                "status": "not_connected",
                "connected_at": None,
                "last_sync_at": None,
                "last_error_code": None,
            },
        ],
        "backfill_days": 30,
    }
    for path in ("whoop/start", "whoop/sync", "garmin/start"):
        res = auth_client.post(f"{CONNECTIONS}/{path}")
        assert res.status_code == 409, path
        assert res.json()["detail"]["code"] == "provider_disabled"


def test_connection_routes_require_login(client: TestClient) -> None:
    assert client.get(CONNECTIONS).status_code == 401
    assert client.post(f"{CONNECTIONS}/whoop/start").status_code == 401
    assert client.post(f"{CONNECTIONS}/whoop/sync").status_code == 401
    assert client.delete(f"{CONNECTIONS}/whoop").status_code == 401
    res = callback(client, code="x", state="y")
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?error=not_signed_in&provider=whoop"


def test_unknown_provider_is_422(auth_client: TestClient) -> None:
    assert auth_client.post(f"{CONNECTIONS}/fitbit/start").status_code == 422


# --- connect ----------------------------------------------------------------------------------


def test_start_returns_the_whoop_consent_url(
    auth_client: TestClient, providers: ProviderRegistry, clock: MutableClock, db_session: Session
) -> None:
    res = start(auth_client)
    assert res.status_code == 200, res.text
    url = res.json()["authorize_url"]
    assert url.startswith("https://api.prod.whoop.com/oauth/oauth2/auth?")
    assert "response_type=code" in url and "client_id=fake-whoop-client" in url
    assert "scope=offline+read%3Arecovery+read%3Asleep+read%3Aworkout+read%3Aprofile" in url
    assert (
        "redirect_uri=http%3A%2F%2Flocalhost%3A3000%2Fapi%2Fv1%2Fconnections%2Fwhoop%2Fcallback"
        in url
    )
    state = state_of(url)
    assert len(state) >= 43
    [row] = _rows(db_session, OAuthState)
    assert row.state_hash != state and state not in repr(row)  # only its hash is stored
    assert row.expires_at == NOW + dt.timedelta(minutes=10)
    assert row.redirect_after == "/you/connections"


@pytest.mark.parametrize("return_to", ["//evil.example", "https://evil.example", "/a b", "x"])
def test_start_refuses_a_return_path_off_the_app(
    auth_client: TestClient, providers: ProviderRegistry, return_to: str
) -> None:
    assert start(auth_client, return_to=return_to).status_code == 422


def test_connect_stores_encrypted_tokens_and_backfills(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = connect(auth_client, fake_whoop)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?connected=whoop"
    assert whoop_connection(auth_client) == {
        "provider": "whoop",
        "enabled": True,
        "status": "active",
        "connected_at": "2026-10-11T12:00:00Z",
        "last_sync_at": "2026-10-11T12:00:00Z",
        "last_error_code": None,
    }
    [conn] = _rows(db_session, ProviderConnection)
    assert conn.external_user_id == str(WHOOP_USER)
    assert conn.access_token_enc is not None and conn.refresh_token_enc is not None
    assert providers.cipher.decrypt(conn.access_token_enc).startswith("fake-access-")
    # Raw rows hold ciphertext only: no plaintext token anywhere in the table.
    raw = db_session.execute(text("SELECT * FROM provider_connections")).all()
    assert "fake-access-" not in repr(raw) and "fake-refresh-" not in repr(raw)

    workouts = {w.source_key: w for w in _rows(db_session, WearableWorkout)}
    assert set(workouts) == {TENNIS_ID, RUN_ID}  # the PENDING_SCORE workout is skipped
    tennis = workouts[TENNIS_ID]
    assert (tennis.source_app, tennis.workout_type, tennis.status) == (
        "whoop",
        "tennis",
        "unreviewed",
    )
    assert (tennis.duration_min, tennis.avg_hr, tennis.max_hr, tennis.distance_m) == (
        90.0,
        142.0,
        178.0,
        None,
    )
    assert tennis.local_date == dt.date(2026, 10, 9)
    assert (tennis.source, tennis.confidence) == ("wearable", 0.9)
    assert workouts[RUN_ID].distance_m == 6012.5
    assert _recovery(db_session) == EXPECTED_RECOVERY
    confidence = {r.metric: r.confidence for r in _rows(db_session, RecoveryMetricRow)}
    assert confidence == {"resting_hr": 0.9, "hrv_rmssd": 0.85, "sleep_min": 0.8}


def test_imported_whoop_workouts_go_through_review_and_count_nothing(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    before = auth_client.get("/api/v1/load/weekly", params={"start": "2026-10-05"}).json()
    connect(auth_client, fake_whoop)
    res = auth_client.get(WORKOUTS, params={"status": "unreviewed"})
    assert res.status_code == 200
    items = res.json()["items"]
    assert {i["workout"]["source_app"] for i in items} == {"whoop"}
    assert all(i["workout"]["source_deleted_at"] is None for i in items)
    after = auth_client.get("/api/v1/load/weekly", params={"start": "2026-10-05"}).json()
    assert after == before  # nothing counts until the athlete confirms a workout


def test_dropped_fields_never_reach_storage(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Sentinel: Recovery score, Strain, kilojoules, SpO2, skin temperature, respiratory rate,
    sleep performance and the profile's name and email appear in no column of any table."""
    connect(auth_client, fake_whoop)
    assert _rows(db_session, WearableWorkout)  # something was stored
    for table in Base.metadata.sorted_tables:
        for row in db_session.execute(select(table)):
            for value in tuple(row):
                if isinstance(value, float):
                    assert not any(abs(value - s) < 1e-6 for s in SENTINEL_NUMBERS), table.name
                text_value = json.dumps(value, default=str)
                for sentinel in SENTINEL_STRINGS:
                    assert sentinel not in text_value, table.name
                for number in SENTINEL_NUMBERS:
                    assert str(number) not in text_value, table.name


def test_backfill_pages_through_collections(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    user = fake_whoop.users[WHOOP_USER]
    for index in range(55):
        user.workouts.append(
            demo_workout(
                start=NOW - dt.timedelta(days=1, hours=index * 9),
                minutes=30,
                sport_name="running",
                sport_id=0,
                avg_hr=140,
                max_hr=170,
            )
        )
    connect(auth_client, fake_whoop)
    assert len(_rows(db_session, WearableWorkout)) == 57
    assert fake_whoop.count("GET", "/v2/activity/workout") == 3  # 25 + 25 + 7


def test_page_cap_stores_what_it_read_and_deletes_nothing(
    auth_client: TestClient,
    fastapi_app: FastAPI,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = registry_for(fake_whoop)
    registry.whoop.max_pages = 1
    fastapi_app.state.providers = registry
    user = fake_whoop.users[WHOOP_USER]
    for index in range(30):
        user.workouts.append(
            demo_workout(
                start=NOW - dt.timedelta(days=2, hours=index * 5),
                minutes=30,
                sport_name="running",
                sport_id=0,
                avg_hr=140,
                max_hr=170,
            )
        )
    connect(auth_client, fake_whoop)
    # One page of 25 (newest first), one of them the PENDING_SCORE fixture workout.
    assert len(_rows(db_session, WearableWorkout)) == 24
    assert fake_whoop.count("GET", "/v2/activity/workout") == 1
    registry.close()


# --- OAuth state ------------------------------------------------------------------------------


def test_state_is_single_use(
    auth_client: TestClient, providers: ProviderRegistry, fake_whoop: FakeWhoop, clock: MutableClock
) -> None:
    state = state_of(start(auth_client).json()["authorize_url"])
    first = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert first.headers["location"] == "/you/connections?connected=whoop"
    again = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert again.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"


def test_expired_state_is_refused(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    state = state_of(start(auth_client).json()["authorize_url"])
    clock.now = NOW + dt.timedelta(minutes=10, seconds=1)
    res = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert res.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert _rows(db_session, ProviderConnection) == []
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == 0  # the code was never exchanged


def test_state_of_another_athlete_is_refused(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    state = state_of(start(auth_client).json()["authorize_url"])
    res = callback(other_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert res.headers["location"] == "/you/connections?error=invalid_state&provider=whoop"
    assert _rows(db_session, ProviderConnection) == []
    # ...and the state stays usable by its own athlete.
    res = callback(auth_client, code=fake_whoop.issue_code(WHOOP_USER), state=state)
    assert res.headers["location"] == "/you/connections?connected=whoop"


@pytest.mark.parametrize("state", ["", "unknown-state", "x" * 300])
def test_unknown_state_is_refused(
    auth_client: TestClient, providers: ProviderRegistry, clock: MutableClock, state: str
) -> None:
    res = callback(auth_client, code="c", state=state)
    assert res.status_code == 303
    assert "error=invalid_state" in res.headers["location"]


def test_state_for_whoop_is_refused_on_another_provider(
    auth_client: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    state = state_of(start(auth_client).json()["authorize_url"])
    res = callback(auth_client, "garmin", code="c", state=state)
    assert res.headers["location"] == "/you/connections?error=invalid_state&provider=garmin"


def test_declined_consent_and_refused_code(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    state = state_of(start(auth_client, return_to="/onboarding").json()["authorize_url"])
    res = callback(auth_client, error="access_denied", state=state)
    assert res.headers["location"] == "/onboarding?error=access_denied&provider=whoop"
    state = state_of(start(auth_client).json()["authorize_url"])
    res = callback(auth_client, code="not-a-code", state=state)
    assert res.headers["location"] == "/you/connections?error=exchange_failed&provider=whoop"
    assert _rows(db_session, ProviderConnection) == []


def test_one_whoop_account_cannot_feed_two_athletes(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    assert connect(auth_client, fake_whoop).headers["location"].endswith("connected=whoop")
    res = connect(other_client, fake_whoop)
    assert res.headers["location"] == "/you/connections?error=account_in_use&provider=whoop"
    assert len(_rows(db_session, ProviderConnection)) == 1
    assert whoop_connection(other_client)["status"] == "not_connected"


def test_start_is_rate_limited(
    auth_client: TestClient, providers: ProviderRegistry, fastapi_app: FastAPI
) -> None:
    limiters = rate_limiters(fastapi_app)
    limiters.connection_start = limiters.connection_start.replace(max_attempts=2)
    assert start(auth_client).status_code == 200
    assert start(auth_client).status_code == 200
    res = start(auth_client)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["retry-after"]) > 0


# --- tokens and sync --------------------------------------------------------------------------


def test_sync_refreshes_once_on_401_and_rotates_the_refresh_token(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    [before] = _rows(db_session, ProviderConnection)
    old_refresh = providers.cipher.decrypt(before.refresh_token_enc)
    fake_whoop.expire_access_tokens()
    tokens_before = fake_whoop.count("POST", "/oauth/oauth2/token")
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 200, res.text
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == tokens_before + 1
    [after] = _rows(db_session, ProviderConnection)
    assert providers.cipher.decrypt(after.refresh_token_enc) != old_refresh
    body = res.json()
    assert body["connection"]["status"] == "active"
    # From two days before the last sync: the tennis workout again, already stored.
    assert body["counts"]["workouts_new"] == 0
    assert body["counts"]["workouts_existing"] == 1


def test_an_expiring_token_is_refreshed_before_the_call(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    tokens_before = fake_whoop.count("POST", "/oauth/oauth2/token")
    clock.now = NOW + dt.timedelta(minutes=59, seconds=30)  # inside the 60 s margin
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    assert fake_whoop.count("POST", "/oauth/oauth2/token") == tokens_before + 1
    unauthorized = [c for c in fake_whoop.calls if c[0] == "GET"]
    assert unauthorized  # calls were made with the fresh token (no 401 path needed)


def test_repeated_auth_failures_mark_the_connection_error(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.revoke_refresh_tokens()  # the user removed the app at WHOOP
    for attempt in range(1, 3):
        res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
        assert res.status_code == 503, attempt
        conn = whoop_connection(auth_client)
        assert (conn["status"], conn["last_error_code"]) == ("active", "auth_failed")
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "reconnect_required"
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "reauthorize")
    # Reconnecting clears it.
    assert connect(auth_client, fake_whoop).headers["location"].endswith("connected=whoop")
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", None)


def test_unreadable_token_needs_a_reconnect(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    db_session.execute(text("UPDATE provider_connections SET access_token_enc = 'garbage'"))
    db_session.commit()
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 409
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "token_unreadable")


def test_provider_outage_is_retried_then_reported(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.fail("/v2/activity/workout", 429, times=1, **{"Retry-After": "1"})
    fake_whoop.fail("/v2/activity/sleep", 502, times=2)
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200  # retried
    fake_whoop.fail("/v2/activity/workout", 503, times=3)
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "provider_unavailable"
    assert res.headers["retry-after"] == "60"
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", "provider_unavailable")


def test_sync_requires_a_connection_and_is_rate_limited(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    fastapi_app: FastAPI,
) -> None:
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "not_connected"
    connect(auth_client, fake_whoop)
    limiters = rate_limiters(fastapi_app)
    limiters.connection_sync = limiters.connection_sync.replace(max_attempts=1)
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    res = auth_client.post(f"{CONNECTIONS}/whoop/sync")
    assert res.status_code == 429 and res.json()["detail"]["code"] == "rate_limited"


def test_sync_picks_up_new_and_updated_records(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    user = fake_whoop.users[WHOOP_USER]
    user.workouts[0]["score"]["average_heart_rate"] = 139  # unreviewed: refreshed in place
    user.recoveries[0]["score"]["resting_heart_rate"] = 49  # replaced
    clock.now = NOW + dt.timedelta(hours=2)
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    tennis = next(w for w in _rows(db_session, WearableWorkout) if w.source_key == TENNIS_ID)
    assert tennis.avg_hr == 139.0
    assert _recovery(db_session)[("resting_hr", "2026-10-11")] == 49.0


def test_a_reviewed_workout_never_changes(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    tennis = next(w for w in _rows(db_session, WearableWorkout) if w.source_key == TENNIS_ID)
    assert auth_client.post(f"{WORKOUTS}/{tennis.id}/ignore").status_code == 200
    fake_whoop.users[WHOOP_USER].workouts[0]["score"]["average_heart_rate"] = 120
    assert auth_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 200
    tennis = next(w for w in _rows(db_session, WearableWorkout) if w.source_key == TENNIS_ID)
    assert (tennis.status, tennis.avg_hr) == ("ignored", 142.0)


# --- disconnect -------------------------------------------------------------------------------


def _link_tennis(client: TestClient, db: Session) -> None:
    session = api_create_session(client, session_date="2026-10-09", duration_min=90, session_rpe=6)
    tennis = next(w for w in _rows(db, WearableWorkout) if w.source_key == TENNIS_ID)
    res = client.post(f"{WORKOUTS}/{tennis.id}/link", json={"session_id": session["id"]})
    assert res.status_code == 200, res.text


def test_disconnect_revokes_and_keeps_data_by_default(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204
    assert WHOOP_USER in fake_whoop.revoked
    assert _rows(db_session, ProviderConnection) == []
    assert len(_rows(db_session, WearableWorkout)) == 2
    assert _recovery(db_session) == EXPECTED_RECOVERY
    assert whoop_connection(auth_client)["status"] == "not_connected"
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204  # idempotent


def test_disconnect_with_data_deletion_keeps_what_the_athlete_built_on(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    _link_tennis(auth_client, db_session)
    res = auth_client.delete(f"{CONNECTIONS}/whoop", params={"delete_data": "true"})
    assert res.status_code == 204
    remaining = _rows(db_session, WearableWorkout)
    assert [(w.source_key, w.status) for w in remaining] == [(TENNIS_ID, "linked")]
    assert _recovery(db_session) == {}


def test_disconnect_survives_a_failing_revoke(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.fail("/v2/user/access", 500, times=3)
    assert auth_client.delete(f"{CONNECTIONS}/whoop").status_code == 204
    assert _rows(db_session, ProviderConnection) == []
    assert WHOOP_USER not in fake_whoop.revoked


def test_another_athlete_cannot_see_or_remove_a_connection(
    auth_client: TestClient,
    other_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    assert whoop_connection(other_client)["status"] == "not_connected"
    assert other_client.post(f"{CONNECTIONS}/whoop/sync").status_code == 409
    other_client.delete(f"{CONNECTIONS}/whoop", params={"delete_data": "true"})
    assert len(_rows(db_session, ProviderConnection)) == 1
    assert len(_rows(db_session, WearableWorkout)) == 2
    assert WHOOP_USER not in fake_whoop.revoked
    assert other_client.get(WORKOUTS, params={"status": "all"}).json()["total"] == 0


# --- webhooks ---------------------------------------------------------------------------------


def _new_workout(fake: FakeWhoop) -> dict[str, Any]:
    workout = demo_workout(
        start=NOW - dt.timedelta(hours=5),
        minutes=60,
        sport_name="tennis",
        sport_id=34,
        avg_hr=130,
        max_hr=160,
    )
    fake.users[WHOOP_USER].workouts.append(workout)
    return workout


def test_webhook_stores_a_new_workout_idempotently(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    workout = _new_workout(fake_whoop)
    body = event("workout.updated", workout["id"])
    assert post_webhook(client, body).status_code == 204
    assert post_webhook(client, body).status_code == 204  # replay: nothing new
    keys = [w.source_key for w in _rows(db_session, WearableWorkout)]
    assert keys.count(workout["id"]) == 1 and len(keys) == 3


@pytest.mark.parametrize("case", ["bad", "stale", "future", "missing", "other-secret"])
def test_webhook_signature_is_required(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    case: str,
) -> None:
    connect(auth_client, fake_whoop)
    workout = _new_workout(fake_whoop)
    raw, headers = signed(event("workout.updated", workout["id"]))
    if case == "bad":
        headers["X-WHOOP-Signature"] = base64.b64encode(b"x" * 32).decode()
    elif case == "stale":
        raw, headers = signed(raw, at=NOW - dt.timedelta(minutes=5, seconds=1))
    elif case == "future":
        raw, headers = signed(raw, at=NOW + dt.timedelta(minutes=6))
    elif case == "missing":
        headers.pop("X-WHOOP-Signature")
    else:
        raw, headers = signed(raw, secret="not-the-client-secret")
    res = client.post(WEBHOOK, content=raw, headers=headers)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "invalid_signature"
    assert len(_rows(db_session, WearableWorkout)) == 2


def test_webhook_body_is_bound_to_the_signature(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    raw, headers = signed(event("workout.updated", TENNIS_ID))
    tampered = raw.replace(str(WHOOP_USER).encode(), b"10130")
    assert client.post(WEBHOOK, content=tampered, headers=headers).status_code == 401


def test_webhook_for_an_unknown_user_is_ignored(
    client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = post_webhook(client, event("workout.updated", TENNIS_ID, user_id=999))
    assert res.status_code == 204
    assert _rows(db_session, WearableWorkout) == []
    assert fake_whoop.calls == []  # nobody's token was used


def test_malformed_but_signed_webhook_is_422(
    client: TestClient, providers: ProviderRegistry, clock: MutableClock
) -> None:
    res = post_webhook(client, b'{"user_id": "x y", "id": 5}')
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_webhook"
    assert post_webhook(client, b"x" * (64 * 1024 + 1)).status_code == 413


def test_webhook_without_a_configured_provider_is_refused(client: TestClient) -> None:
    res = post_webhook(client, event("workout.updated", TENNIS_ID))
    assert res.status_code == 401


def test_deleted_workout_events(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    _link_tennis(auth_client, db_session)
    assert post_webhook(client, event("workout.deleted", RUN_ID)).status_code == 204
    assert post_webhook(client, event("workout.deleted", TENNIS_ID)).status_code == 204
    rows = _rows(db_session, WearableWorkout)
    assert [(w.source_key, w.status) for w in rows] == [(TENNIS_ID, "linked")]
    assert rows[0].source_deleted_at == NOW
    listed = auth_client.get(WORKOUTS, params={"status": "linked"}).json()["items"]
    assert listed[0]["workout"]["source_deleted_at"] == "2026-10-11T12:00:00Z"
    # A replay changes nothing.
    assert post_webhook(client, event("workout.deleted", RUN_ID)).status_code == 204


def test_sleep_and_recovery_events_resync_recent_values(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    user = fake_whoop.users[WHOOP_USER]
    main = next(s for s in user.sleeps if s["id"] == MAIN_SLEEP_ID)
    main["score"]["stage_summary"]["total_rem_sleep_time_milli"] = 7_200_000  # +20 min
    assert post_webhook(client, event("sleep.updated", MAIN_SLEEP_ID)).status_code == 204
    assert _recovery(db_session)[("sleep_min", "2026-10-11")] == 420.0
    # The sleep (and with it its recovery) is deleted at WHOOP.
    user.sleeps = [s for s in user.sleeps if s["id"] != MAIN_SLEEP_ID]
    user.recoveries = [r for r in user.recoveries if r["sleep_id"] != MAIN_SLEEP_ID]
    assert post_webhook(client, event("recovery.deleted", MAIN_SLEEP_ID)).status_code == 204
    assert post_webhook(client, event("sleep.deleted", MAIN_SLEEP_ID)).status_code == 204
    values = _recovery(db_session)
    assert ("sleep_min", "2026-10-11") not in values
    assert ("resting_hr", "2026-10-11") not in values
    assert values[("sleep_min", "2026-10-10")] == 390.0  # other dates untouched


def test_webhook_provider_failure_is_recorded_and_answered_204(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.fail("/v2/activity/workout/", 503, times=3)
    assert post_webhook(client, event("workout.updated", TENNIS_ID)).status_code == 204
    assert whoop_connection(auth_client)["last_error_code"] == "provider_unavailable"


# --- daily reconciliation ---------------------------------------------------------------------


def test_daily_job_reconciles_every_active_connection(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    workout = _new_workout(fake_whoop)
    later = NOW + dt.timedelta(hours=3)
    dry = run_daily(session_factory, clock=lambda: later, dry_run=True, providers=providers)
    assert dry.counts["provider_connections_synced"] == 1
    assert workout["id"] not in {w.source_key for w in _rows(db_session, WearableWorkout)}
    result = run_daily(session_factory, clock=lambda: later, providers=providers)
    assert result.counts["provider_connections_synced"] == 1
    assert workout["id"] in {w.source_key for w in _rows(db_session, WearableWorkout)}
    assert whoop_connection(auth_client)["last_sync_at"] == "2026-10-11T15:00:00Z"


def test_daily_job_records_failures_per_connection(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.revoke_refresh_tokens()
    later = NOW + dt.timedelta(hours=3)  # the access token has expired: a refresh is needed
    for _ in range(3):
        result = run_daily(session_factory, clock=lambda: later, providers=providers)
        assert result.status == "success"
    conn = whoop_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "reauthorize")
    result = run_daily(session_factory, clock=lambda: later, providers=providers)
    assert result.counts["provider_connections_synced"] == 0  # error connections are skipped


# --- privacy: export, deletion, logs ----------------------------------------------------------


def test_export_lists_connections_without_secrets(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    start(auth_client)  # a pending OAuth state too
    res = auth_client.get("/api/v1/account/export", params={"format": "json"})
    assert res.status_code == 200
    tables = res.json()["tables"]
    [conn] = tables["provider_connections"]
    assert conn["provider"] == "whoop" and conn["status"] == "active"
    for secret_column in ("access_token_enc", "refresh_token_enc"):
        assert secret_column not in conn
    states = tables["oauth_states"]
    assert len(states) == 2  # the used one of the connect, and the pending one
    assert all("state_hash" not in s and "code_verifier_enc" not in s for s in states)
    [stored] = _rows(db_session, ProviderConnection)
    assert stored.access_token_enc not in res.text and stored.refresh_token_enc not in res.text
    assert "fake-access-" not in res.text and "fake-refresh-" not in res.text
    csv = auth_client.get("/api/v1/account/export", params={"format": "csv"})
    assert csv.status_code == 200
    assert stored.access_token_enc.encode() not in csv.content


def test_account_deletion_revokes_and_removes_connections(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    start(auth_client)
    res = auth_client.post(
        "/api/v1/account/delete", json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"}
    )
    assert res.status_code == 204
    assert WHOOP_USER in fake_whoop.revoked
    assert _rows(db_session, ProviderConnection) == []
    assert _rows(db_session, OAuthState) == []


def test_account_deletion_survives_a_failing_revoke(
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_whoop)
    fake_whoop.fail("/v2/user/access", 503, times=3)
    res = auth_client.post(
        "/api/v1/account/delete", json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"}
    )
    assert res.status_code == 204
    assert _rows(db_session, ProviderConnection) == []


def test_tokens_never_reach_logs_or_responses(
    client: TestClient,
    auth_client: TestClient,
    providers: ProviderRegistry,
    fake_whoop: FakeWhoop,
    clock: MutableClock,
    db_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    connect(auth_client, fake_whoop)
    fake_whoop.expire_access_tokens()
    responses = [
        auth_client.get(CONNECTIONS),
        auth_client.post(f"{CONNECTIONS}/whoop/sync"),
        post_webhook(client, event("workout.updated", TENNIS_ID)),
    ]
    [conn] = _rows(db_session, ProviderConnection)
    secrets_ = [
        providers.cipher.decrypt(conn.access_token_enc),
        providers.cipher.decrypt(conn.refresh_token_enc),
        conn.access_token_enc,
        "fake-whoop-client-secret",
    ]
    text_out = caplog.text + "".join(r.text for r in responses) + repr(conn) + repr(providers)
    for value in secrets_:
        assert value not in text_out
    assert "fake-access-" not in caplog.text and "fake-refresh-" not in caplog.text
