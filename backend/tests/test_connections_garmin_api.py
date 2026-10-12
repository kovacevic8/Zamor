"""Integrations J3: Garmin connections end to end against the fake Garmin server
(docs/INTEGRATIONS.md section 12; AC I-1, I-2, I-4). No network: the provider registry is
built on `FakeGarmin`'s MockTransport and notifications are posted to the real webhook route."""

import datetime as dt
import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import OAuthState, ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.integrations.fake_garmin import FakeGarmin, s256
from app.integrations.registry import ProviderRegistry
from app.jobs.daily import run_daily
from tests.conftest import DEFAULT_PASSWORD, signup
from tests.garmin_helpers import (  # noqa: F401  (fixtures)
    CONNECTIONS,
    EXPECTED_RECOVERY,
    GARMIN_USER,
    SENTINEL_NUMBERS,
    SENTINEL_STRINGS,
    WEBHOOK,
    callback,
    connect,
    deliver_all,
    fake_garmin,
    garmin_connection,
    garmin_providers,
    load,
    post_notification,
    query_of,
    start,
)
from tests.whoop_helpers import NOW, MutableClock, clock  # noqa: F401  (fixtures)

WORKOUTS = "/api/v1/imports/workouts"
TENNIS_ID = "5001968355"
RUN_ID = "5001968356"
STRENGTH_ID = "x153a9f3-5a9478d4-6"


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


def _recovery(db: Session) -> dict[tuple[str, str], float]:
    return {
        (row.metric, row.date.isoformat()): row.value
        for row in _rows(db, RecoveryMetricRow)
        if row.source_app == "garmin"
    }


def _push(kind: str, user_id: str = GARMIN_USER, **changes: Any) -> dict[str, Any]:
    body = load(f"{kind}.json")
    for item in body[kind]:
        item["userId"] = user_id
        item.update(changes)
    return body


# --- availability and OAuth (PKCE) ------------------------------------------------------------


def test_garmin_is_disabled_without_credentials(auth_client: TestClient) -> None:
    garmin = garmin_connection(auth_client)
    assert garmin["enabled"] is False and garmin["status"] == "not_connected"
    res = auth_client.post(f"{CONNECTIONS}/garmin/start")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "provider_disabled"
    assert post_notification(auth_client, _push("dailies")).status_code == 404


def test_start_returns_the_pkce_consent_url_and_stores_the_verifier_encrypted(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = start(auth_client)
    assert res.status_code == 200
    url = res.json()["authorize_url"]
    assert url.startswith("https://connect.garmin.com/oauth2Confirm?")
    query = query_of(url)
    assert query["client_id"] == "fake-garmin-client"
    assert query["response_type"] == "code"
    assert query["code_challenge_method"] == "S256"
    assert query["redirect_uri"] == "http://localhost:3000/api/v1/connections/garmin/callback"
    assert len(query["state"]) >= 43
    assert "code_verifier" not in query and "client_secret" not in url
    [row] = _rows(db_session, OAuthState)
    assert row.provider == "garmin" and row.code_verifier_enc is not None
    verifier = garmin_providers.cipher.decrypt(row.code_verifier_enc)
    assert 43 <= len(verifier) <= 128
    assert s256(verifier) == query["code_challenge"]
    raw = db_session.execute(text("SELECT * FROM oauth_states")).all()
    assert verifier not in repr(raw) and query["state"] not in repr(raw)


def test_connect_exchanges_with_the_verifier_and_requests_a_backfill(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = connect(auth_client, fake_garmin, deliver=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?connected=garmin"
    assert garmin_connection(auth_client) == {
        "provider": "garmin",
        "enabled": True,
        "status": "active",
        "connected_at": "2026-10-11T12:00:00Z",
        "last_sync_at": None,  # nothing has arrived yet: Garmin delivers asynchronously
        "last_error_code": None,
    }
    [conn] = _rows(db_session, ProviderConnection)
    assert conn.external_user_id == GARMIN_USER
    assert garmin_providers.cipher.decrypt(conn.access_token_enc).startswith("fake-garmin-access-")
    raw = db_session.execute(text("SELECT * FROM provider_connections")).all()
    assert "fake-garmin-access-" not in repr(raw) and "fake-garmin-refresh-" not in repr(raw)
    for kind in ("dailies", "sleeps", "hrv", "activities"):
        assert fake_garmin.count("GET", f"/wellness-api/rest/backfill/{kind}") == 1
    assert fake_garmin.count("GET", "/user/permissions") == 1
    assert _rows(db_session, WearableWorkout) == []  # nothing stored by the request itself

    deliver_all(auth_client, fake_garmin)
    workouts = {w.source_key: w for w in _rows(db_session, WearableWorkout)}
    assert set(workouts) == {TENNIS_ID, RUN_ID, STRENGTH_ID}  # the 0-second one is skipped
    tennis = workouts[TENNIS_ID]
    assert (tennis.source_app, tennis.workout_type, tennis.status) == (
        "garmin",
        "tennis",
        "unreviewed",
    )
    assert (tennis.duration_min, tennis.avg_hr, tennis.max_hr, tennis.distance_m) == (
        90.0,
        142.0,
        178.0,
        None,
    )
    assert tennis.start_at.replace(tzinfo=dt.UTC) == dt.datetime(2026, 10, 9, 16, tzinfo=dt.UTC)
    assert tennis.local_date == dt.date(2026, 10, 9)
    assert (tennis.source, tennis.confidence) == ("wearable", 0.9)
    assert workouts[RUN_ID].distance_m == 6012.5 and workouts[RUN_ID].workout_type == "running"
    assert workouts[STRENGTH_ID].family == "strength"
    assert _recovery(db_session) == EXPECTED_RECOVERY
    confidence = {r.metric: r.confidence for r in _rows(db_session, RecoveryMetricRow)}
    assert confidence == {"resting_hr": 0.9, "hrv_rmssd": 0.85, "sleep_min": 0.8}
    assert garmin_connection(auth_client)["last_sync_at"] == "2026-10-11T12:00:00Z"


def test_imported_garmin_workouts_go_through_review_and_hrv_is_rmssd(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    before = auth_client.get("/api/v1/load/weekly", params={"start": "2026-10-05"}).json()
    connect(auth_client, fake_garmin)
    items = auth_client.get(WORKOUTS, params={"status": "all"}).json()["items"]
    assert {i["workout"]["source_app"] for i in items} == {"garmin"}
    after = auth_client.get("/api/v1/load/weekly", params={"start": "2026-10-05"}).json()
    assert after == before  # nothing counts until the athlete confirms a workout
    recovery = auth_client.get("/api/v1/recovery").json()
    rmssd = next(m for m in recovery["metrics"] if m["metric"] == "hrv_rmssd")
    assert rmssd["source_app"] == "garmin" and rmssd["summary"]["latest_value"] == 65.0
    sdnn = next(m for m in recovery["metrics"] if m["metric"] == "hrv_sdnn")
    assert sdnn["series"] == []  # never mixed with SDNN


def test_a_wrong_verifier_is_refused(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    query = query_of(start(auth_client).json()["authorize_url"])
    code = fake_garmin.issue_code(GARMIN_USER, s256("another-verifier-" + "x" * 40))
    res = callback(auth_client, code=code, state=query["state"])
    assert res.headers["location"] == "/you/connections?error=exchange_failed&provider=garmin"
    assert _rows(db_session, ProviderConnection) == []


def test_state_is_single_use_and_bound_to_the_provider(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    whoop_state = query_of(auth_client.post(f"{CONNECTIONS}/whoop/start").json()["authorize_url"])
    res = callback(auth_client, code="x", state=whoop_state["state"])
    assert res.headers["location"] == "/you/connections?error=invalid_state&provider=garmin"
    query = query_of(start(auth_client).json()["authorize_url"])
    code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
    assert (
        "connected=garmin"
        in callback(auth_client, code=code, state=query["state"]).headers["location"]
    )
    again = callback(auth_client, code=code, state=query["state"])
    assert again.headers["location"] == "/you/connections?error=invalid_state&provider=garmin"
    denied_state = query_of(start(auth_client).json()["authorize_url"])["state"]
    denied = callback(auth_client, error="access_denied", state=denied_state)
    assert denied.headers["location"] == "/you/connections?error=access_denied&provider=garmin"


def test_another_athletes_state_is_refused(
    client: TestClient,
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    query = query_of(start(auth_client).json()["authorize_url"])
    assert signup(client, email="bo@example.com").status_code == 201
    code = fake_garmin.issue_code(GARMIN_USER, query["code_challenge"])
    res = callback(client, code=code, state=query["state"])
    assert res.headers["location"] == "/you/connections?error=invalid_state&provider=garmin"


def test_one_garmin_account_cannot_feed_two_athletes(
    client: TestClient,
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    assert signup(client, email="bo@example.com").status_code == 201
    res = connect(client, fake_garmin, deliver=False)
    assert res.headers["location"] == "/you/connections?error=account_in_use&provider=garmin"


def test_missing_permissions_at_connect_need_a_reconnect(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    fake_garmin.users[GARMIN_USER].permissions = ["ACTIVITY_EXPORT"]
    res = connect(auth_client, fake_garmin, deliver=False)
    assert res.headers["location"] == "/you/connections?connected=garmin"
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "permissions_missing")
    assert fake_garmin.count("GET", "/backfill/") == 0
    assert fake_garmin.outbox == []
    res = auth_client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "reconnect_required"


# --- tokens, sync, disconnect -----------------------------------------------------------------


def test_sync_refreshes_once_on_401_and_requests_a_backfill(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    [before] = _rows(db_session, ProviderConnection)
    old_refresh = garmin_providers.cipher.decrypt(before.refresh_token_enc)
    fake_garmin.expire_access_tokens()
    clock.now = NOW + dt.timedelta(hours=1)
    res = auth_client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["counts"] == {
        "workouts_new": 0,
        "workouts_existing": 0,
        "recovery_days": 0,
        "recovery_existing": 0,
        "skipped": 0,
    }
    assert body["connection"]["status"] == "active"
    assert fake_garmin.count("POST", "/oauth/token") == 2  # exchange + one refresh
    [after] = _rows(db_session, ProviderConnection)
    assert garmin_providers.cipher.decrypt(after.refresh_token_enc) != old_refresh  # rotated
    assert fake_garmin.count("GET", "/backfill/dailies") == 2
    deliver_all(auth_client, fake_garmin)  # the re-sent window is idempotent
    assert len(_rows(db_session, WearableWorkout)) == 3
    assert _recovery(db_session) == EXPECTED_RECOVERY


def test_a_duplicate_backfill_request_is_not_an_error(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_garmin)
    clock.now = NOW  # the same window again: the fake answers 409 like Garmin
    res = auth_client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 200
    assert garmin_connection(auth_client)["last_error_code"] is None


def test_repeated_auth_failures_mark_the_connection_error(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_garmin)
    fake_garmin.revoke_refresh_tokens()
    codes = []
    for minute in range(3):
        clock.now = NOW + dt.timedelta(minutes=minute)
        codes.append(auth_client.post(f"{CONNECTIONS}/garmin/sync").status_code)
    assert codes == [503, 503, 409]
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "reauthorize")


def test_disconnect_deregisters_and_keeps_data_by_default(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    assert auth_client.delete(f"{CONNECTIONS}/garmin").status_code == 204
    assert GARMIN_USER in fake_garmin.deregistered
    assert fake_garmin.count("DELETE", "/wellness-api/rest/user/registration") == 1
    assert _rows(db_session, ProviderConnection) == []
    assert len(_rows(db_session, WearableWorkout)) == 3
    assert _recovery(db_session) == EXPECTED_RECOVERY
    assert auth_client.delete(f"{CONNECTIONS}/garmin").status_code == 204  # idempotent


def test_disconnect_with_data_deletion(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    res = auth_client.delete(f"{CONNECTIONS}/garmin", params={"delete_data": "true"})
    assert res.status_code == 204
    assert _rows(db_session, WearableWorkout) == [] and _recovery(db_session) == {}


def test_disconnect_survives_a_failing_deregistration(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    fake_garmin.fail("/user/registration", 503, times=3)
    assert auth_client.delete(f"{CONNECTIONS}/garmin").status_code == 204
    assert _rows(db_session, ProviderConnection) == []


# --- notifications: path secret, push, ping ---------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/webhooks/garmin/wrong-secret",
        "/api/v1/webhooks/garmin/" + "fake-garmin-webhook-path-secret-012345678",  # one short
        "/api/v1/webhooks/garmin/" + "fake-garmin-webhook-path-secret-01234567890",  # one more
        "/api/v1/webhooks/garmin/",
    ],
)
def test_only_the_secret_path_accepts_notifications(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    path: str,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    res = post_notification(auth_client, _push("activities"), path=path)
    assert res.status_code in (404, 405)
    assert _rows(db_session, WearableWorkout) == []


def test_push_for_an_unknown_user_is_ignored(
    client: TestClient,
    garmin_providers: ProviderRegistry,
    clock: MutableClock,
    db_session: Session,
) -> None:
    res = post_notification(client, _push("activities", user_id="someone-else"))
    assert res.status_code == 200
    res = post_notification(client, _push("dailies"))  # GARMIN_USER, but not connected
    assert res.status_code == 200
    assert _rows(db_session, WearableWorkout) == [] and _rows(db_session, RecoveryMetricRow) == []


def test_push_is_idempotent_and_updates_unreviewed_records(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    for _ in range(2):
        assert post_notification(auth_client, _push("activities")).status_code == 200
        assert post_notification(auth_client, _push("dailies")).status_code == 200
    assert len(_rows(db_session, WearableWorkout)) == 3
    assert len(_recovery(db_session)) == 3
    updated = _push("dailies")
    updated["dailies"][-1]["restingHeartRateInBeatsPerMinute"] = 49
    activities = _push("activities")
    activities["activities"][0]["averageHeartRateInBeatsPerMinute"] = 139
    post_notification(auth_client, updated)
    post_notification(auth_client, activities)
    assert _recovery(db_session)[("resting_hr", "2026-10-11")] == 49.0
    tennis = next(w for w in _rows(db_session, WearableWorkout) if w.source_key == TENNIS_ID)
    assert tennis.avg_hr == 139.0 and len(_rows(db_session, WearableWorkout)) == 3


def test_a_mixed_notification_only_stores_known_users(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = _push("dailies")
    stranger = _push("dailies", user_id="stranger-id")["dailies"][0]
    stranger["restingHeartRateInBeatsPerMinute"] = 77
    body["dailies"].append(stranger)
    body["dailies"].append({"summaryId": "no-user", "calendarDate": "2026-10-11"})
    body["stressDetails"] = [{"userId": GARMIN_USER, "stressLevelValues": {"0": 31.333}}]
    assert post_notification(auth_client, body).status_code == 200
    assert 77.0 not in _recovery(db_session).values()
    assert len(_recovery(db_session)) == 3


def test_ping_is_fetched_with_the_users_token(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    fake_garmin.ping_kinds = {"dailies", "sleeps", "hrv", "activities"}
    connect(auth_client, fake_garmin)
    assert fake_garmin.count("GET", "/wellness-api/rest/dailies") == 1
    assert fake_garmin.count("GET", "/wellness-api/rest/activities") == 1
    assert _recovery(db_session) == EXPECTED_RECOVERY
    assert len(_rows(db_session, WearableWorkout)) == 3


@pytest.mark.parametrize(
    "url",
    [
        "http://apis.garmin.com/wellness-api/rest/dailies?token=t",
        "https://evil.example/wellness-api/rest/dailies?token=t",
        "https://apis.garmin.com.evil.example/wellness-api/rest/dailies?token=t",
        "https://apis.garmin.com@evil.example/wellness-api/rest/dailies?token=t",
        "https://user:pass@apis.garmin.com/wellness-api/rest/dailies?token=t",
        "https://evil.example\\@apis.garmin.com/wellness-api/rest/dailies?token=t",
        "https://apis.garmin.com:8443/wellness-api/rest/dailies?token=t",
        "https://apis.garmin.com/wellness-api/rest/user/registration",
        "https://apis.garmin.com/wellness-api/rest/sleeps?token=t",  # not the ping's own type
        "https://apis.garmin.com/other/dailies?token=t",
        "https://127.0.0.1/wellness-api/rest/dailies?token=t",
        "//apis.garmin.com/wellness-api/rest/dailies?token=t",
        "https://apis.garmin.com/wellness-api/rest/dailies?token=t#frag",
        "https://apis.garmin.com/wellness-api/rest/dailies?x=<script>",
        "https://apis.garmin.com\t/wellness-api/rest/dailies",
    ],
)
def test_ping_urls_off_the_garmin_api_host_are_never_fetched(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    url: str,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    calls = len(fake_garmin.calls)
    body = {"dailies": [{"userId": GARMIN_USER, "callbackURL": url}]}
    assert post_notification(auth_client, body).status_code == 200
    assert len(fake_garmin.calls) == calls  # no outbound request at all
    assert _recovery(db_session) == {}


def test_a_failing_ping_is_recorded_and_still_answered_200(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = fake_garmin.ping_body(GARMIN_USER, "dailies", [])
    fake_garmin.fail("/wellness-api/rest/dailies", 503, times=3)
    assert post_notification(auth_client, body).status_code == 200
    assert garmin_connection(auth_client)["last_error_code"] == "provider_unavailable"


def test_deregistration_revokes_and_deletes_tokens(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = {"deregistrations": [{"userId": GARMIN_USER, "userAccessToken": "ignored"}]}
    assert post_notification(auth_client, body).status_code == 200
    [conn] = _rows(db_session, ProviderConnection)
    assert conn.status == "revoked"
    assert (conn.access_token_enc, conn.refresh_token_enc) == (None, None)
    assert garmin_connection(auth_client)["status"] == "revoked"
    assert post_notification(auth_client, _push("activities")).status_code == 200
    assert _rows(db_session, WearableWorkout) == []  # nothing stored for a revoked connection
    res = auth_client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "reconnect_required"
    assert auth_client.delete(f"{CONNECTIONS}/garmin").status_code == 204
    assert fake_garmin.count("DELETE", "/user/registration") == 0  # no tokens left to call with
    # Reconnecting works again.
    assert "connected=garmin" in connect(auth_client, fake_garmin).headers["location"]
    assert garmin_connection(auth_client)["status"] == "active"


def test_permission_changes(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    removed = {
        "userPermissionsChange": [
            {"userId": GARMIN_USER, "summaryId": "p1", "permissions": ["ACTIVITY_EXPORT"]}
        ]
    }
    assert post_notification(auth_client, removed).status_code == 200
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "permissions_missing")
    assert post_notification(auth_client, _push("dailies")).status_code == 200
    assert _recovery(db_session) == {}  # not active: nothing stored
    restored = {
        "userPermissionsChange": [
            {
                "userId": GARMIN_USER,
                "summaryId": "p2",
                "permissions": ["ACTIVITY_EXPORT", "HEALTH_EXPORT", "WORKOUT_IMPORT"],
            }
        ]
    }
    assert post_notification(auth_client, restored).status_code == 200
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", None)


def test_malformed_and_oversized_notifications(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    clock: MutableClock,
) -> None:
    assert post_notification(auth_client, b"not json").status_code == 422
    assert post_notification(auth_client, b"[1, 2]").status_code == 422
    assert post_notification(auth_client, {"dailies": "x", "sleeps": [1, "a"]}).status_code == 200
    big = json.dumps({"dailies": [{"pad": "x" * (2 * 1024 * 1024)}]}).encode()
    assert post_notification(auth_client, big).status_code == 413


def test_dropped_fields_never_reach_storage(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    stored: list[str] = []
    for table in Base.metadata.sorted_tables:
        for row in db_session.execute(text(f"SELECT * FROM {table.name}")).all():
            stored.extend(repr(value) for value in row)
    blob = " ".join(stored)
    numbers = {float(v) for v in stored if _is_number(v)}
    for sentinel in SENTINEL_NUMBERS:
        assert sentinel not in numbers, sentinel
    for word in SENTINEL_STRINGS:
        assert word not in blob
    assert len(_rows(db_session, WearableWorkout)) == 3  # the data itself did arrive


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


# --- owner-only, daily job, privacy -----------------------------------------------------------


def test_another_athlete_cannot_see_or_remove_a_garmin_connection(
    client: TestClient,
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    assert signup(client, email="bo@example.com").status_code == 201
    assert garmin_connection(client)["status"] == "not_connected"
    assert client.get(WORKOUTS, params={"status": "all"}).json()["items"] == []
    res = client.post(f"{CONNECTIONS}/garmin/sync")
    assert res.status_code == 409 and res.json()["detail"]["code"] == "not_connected"
    assert client.delete(f"{CONNECTIONS}/garmin").status_code == 204
    assert len(_rows(db_session, ProviderConnection)) == 1
    assert GARMIN_USER not in fake_garmin.deregistered


def test_daily_job_refreshes_tokens_and_checks_permissions_without_pulling(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
) -> None:
    connect(auth_client, fake_garmin)
    later = NOW + dt.timedelta(days=2)  # the 24 h access token has expired
    backfills = fake_garmin.count("GET", "/backfill/")
    result = run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    assert result.counts["provider_connections_synced"] == 1
    assert fake_garmin.count("POST", "/oauth/token") == 2  # refreshed
    assert fake_garmin.count("GET", "/backfill/") == backfills  # no pull, no backfill
    fake_garmin.users[GARMIN_USER].permissions = ["ACTIVITY_EXPORT"]
    result = run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    assert result.counts["provider_connections_synced"] == 0
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "permissions_missing")


def test_daily_job_restores_a_connection_when_the_permissions_are_granted_again(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
) -> None:
    """Garmin may not notify a re-grant: the daily job re-reads the permissions of connections
    in `error` / `permissions_missing` (tokens kept) and restores them."""
    connect(auth_client, fake_garmin)
    later = NOW + dt.timedelta(days=2)
    user = fake_garmin.users[GARMIN_USER]
    user.permissions = ["ACTIVITY_EXPORT"]
    run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "permissions_missing")
    dry = run_daily(session_factory, clock=lambda: later, dry_run=True, providers=garmin_providers)
    assert dry.counts["provider_connections_synced"] == 1  # still checked daily

    # A failing check keeps the state (the athlete's next step is still a re-grant).
    fake_garmin.fail("user/permissions", 503, times=3)
    run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("error", "permissions_missing")

    user.permissions = ["ACTIVITY_EXPORT", "HEALTH_EXPORT"]
    result = run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    assert result.counts["provider_connections_synced"] == 1
    conn = garmin_connection(auth_client)
    assert (conn["status"], conn["last_error_code"]) == ("active", None)


def test_daily_job_skips_other_error_connections(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    session_factory: sessionmaker[Session],
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    [row] = list(db_session.scalars(select(ProviderConnection)))
    row.status, row.last_error_code = "error", "reauthorize"
    db_session.commit()
    checks = fake_garmin.count("GET", "user/permissions")
    later = NOW + dt.timedelta(days=2)
    result = run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    assert result.counts["provider_connections_synced"] == 0
    assert fake_garmin.count("GET", "user/permissions") == checks
    # Permissions missing but tokens gone (e.g. deregistered): nothing to check with.
    row.last_error_code, row.access_token_enc = "permissions_missing", None
    db_session.commit()
    result = run_daily(session_factory, clock=lambda: later, providers=garmin_providers)
    assert result.counts["provider_connections_synced"] == 0
    assert fake_garmin.count("GET", "user/permissions") == checks


def test_export_lists_the_garmin_connection_without_secrets(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    start(auth_client)  # a pending state with an encrypted verifier
    res = auth_client.get("/api/v1/account/export", params={"format": "json"})
    assert res.status_code == 200
    tables = res.json()["tables"]
    [conn] = tables["provider_connections"]
    assert conn["provider"] == "garmin"
    assert "access_token_enc" not in conn and "refresh_token_enc" not in conn
    assert all(
        "code_verifier_enc" not in s and "state_hash" not in s for s in tables["oauth_states"]
    )
    [stored] = _rows(db_session, ProviderConnection)
    verifiers = [s.code_verifier_enc for s in _rows(db_session, OAuthState) if s.code_verifier_enc]
    for secret in (stored.access_token_enc, stored.refresh_token_enc, *verifiers):
        assert secret not in res.text
    assert "fake-garmin-access-" not in res.text and "fake-garmin-refresh-" not in res.text
    assert {w["source_app"] for w in tables["wearable_workouts"]} == {"garmin"}


def test_account_deletion_deregisters_and_removes_the_connection(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    connect(auth_client, fake_garmin)
    start(auth_client)
    res = auth_client.post(
        "/api/v1/account/delete", json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"}
    )
    assert res.status_code == 204
    assert GARMIN_USER in fake_garmin.deregistered
    assert _rows(db_session, ProviderConnection) == [] and _rows(db_session, OAuthState) == []


def test_tokens_and_secrets_never_reach_logs_or_responses(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    fake_garmin.ping_kinds = {"dailies"}
    connect(auth_client, fake_garmin)
    fake_garmin.expire_access_tokens()
    clock.now = NOW + dt.timedelta(hours=1)
    responses = [
        auth_client.get(CONNECTIONS),
        auth_client.post(f"{CONNECTIONS}/garmin/sync"),
        post_notification(auth_client, _push("dailies")),
    ]
    [conn] = _rows(db_session, ProviderConnection)
    secrets_ = [
        garmin_providers.cipher.decrypt(conn.access_token_enc),
        garmin_providers.cipher.decrypt(conn.refresh_token_enc),
        conn.access_token_enc,
        "fake-garmin-client-secret",
        "fake-garmin-webhook-path-secret",
        GARMIN_USER,
    ]
    # The server's own log records only: `httpx` is the test client logging the URL it calls
    # (production runs uvicorn with --no-access-log and the proxy keeps no access log).
    server_log = "\n".join(
        record.getMessage() for record in caplog.records if record.name != "httpx"
    )
    text_out = (
        server_log
        + "".join(r.text for r in responses)
        + repr(conn)
        + repr(garmin_providers)
        + repr(garmin_providers.garmin)
    )
    for value in secrets_:
        assert value not in text_out
    assert "fake-garmin-access-" not in server_log and "token=" not in server_log
    assert any(record.name.startswith("app.") for record in caplog.records)


# --- J6 decisions -----------------------------------------------------------------------------


def test_reconnecting_with_a_different_garmin_account_ends_the_old_ones_access(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Decision (a): the old account is deregistered (best effort; nobody else holds it) and
    the data imported from it stays under the same source."""
    connect(auth_client, fake_garmin)
    second = fake_garmin.add_user("second-garmin-user")
    assert second.user_id == "second-garmin-user"
    res = connect(auth_client, fake_garmin, user_id="second-garmin-user")
    assert res.headers["location"] == "/you/connections?connected=garmin"
    assert GARMIN_USER in fake_garmin.deregistered
    assert "second-garmin-user" not in fake_garmin.deregistered
    [conn] = _rows(db_session, ProviderConnection)
    assert (conn.external_user_id, conn.status) == ("second-garmin-user", "active")
    assert len(_rows(db_session, WearableWorkout)) == 3  # the first account's data stays
    assert _recovery(db_session) == EXPECTED_RECOVERY


def test_a_repeated_summary_id_in_one_push_keeps_the_last(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Decision (b): last wins, for activities (by `summaryId`) as for recovery values."""
    connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    body = _push("activities")
    later = dict(body["activities"][0], averageHeartRateInBeatsPerMinute=131)
    body["activities"].append(later)
    dailies = _push("dailies")
    dailies["dailies"].append(dict(dailies["dailies"][-1], restingHeartRateInBeatsPerMinute=47))
    assert post_notification(auth_client, {**body, **dailies}).status_code == 200
    tennis = [w for w in _rows(db_session, WearableWorkout) if w.source_key == TENNIS_ID]
    assert len(tennis) == 1 and tennis[0].avg_hr == 131.0
    assert _recovery(db_session)[("resting_hr", "2026-10-11")] == 47.0


def test_a_rotated_refresh_token_is_committed_before_any_other_work(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """Decision (c): the refresh's new tokens are committed in their own transaction as soon
    as the provider answers, so a later failure in the same request never loses them."""
    connect(auth_client, fake_garmin)
    [before] = _rows(db_session, ProviderConnection)
    old_refresh = garmin_providers.cipher.decrypt(before.refresh_token_enc)
    fake_garmin.expire_access_tokens()
    fake_garmin.fail("/backfill/dailies", 503, times=3)  # fails after the refresh
    clock.now = NOW + dt.timedelta(hours=1)
    assert auth_client.post(f"{CONNECTIONS}/garmin/sync").status_code == 503
    [after] = _rows(db_session, ProviderConnection)
    new_refresh = garmin_providers.cipher.decrypt(after.refresh_token_enc)
    assert new_refresh != old_refresh
    assert fake_garmin.count("POST", "/oauth/token") == 2
    clock.now = NOW + dt.timedelta(hours=2)
    assert auth_client.post(f"{CONNECTIONS}/garmin/sync").status_code == 200  # still works
