"""Integrations J3: Garmin adapter units (docs/INTEGRATIONS.md section 12): PKCE, field mapping,
notification parsing, the ping URL guard, settings, and the fake mode end to end."""

import base64
import datetime as dt
import hashlib
from collections.abc import Iterator
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.config import Settings, get_settings
from app.db.models import ProviderConnection, RecoveryMetricRow, WearableWorkout
from app.db.session import get_db
from app.integrations.garmin import (
    code_challenge,
    map_activity,
    map_summaries,
    new_code_verifier,
    parse_notification,
    path_secret_matches,
    safe_callback_url,
)
from tests.conftest import make_client, signup
from tests.garmin_helpers import GARMIN_USER, load
from tests.test_connections_units import PROD
from tests.whoop_helpers import NOW

NOT_BEFORE = NOW - dt.timedelta(days=365)
NOT_AFTER = NOW + dt.timedelta(days=1)
API = "https://apis.garmin.com"


def _map(kind: Any, records: list[dict[str, Any]]) -> Any:
    return map_summaries(
        kind,
        records,
        not_before=NOT_BEFORE,
        not_after=NOT_AFTER,
        first=NOT_BEFORE.date(),
        last=NOT_AFTER.date(),
    )


# --- PKCE -------------------------------------------------------------------------------------


def test_code_challenge_is_s256_base64url_without_padding() -> None:
    verifier = new_code_verifier()
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    expected = base64.b64encode(digest).decode().translate(str.maketrans("+/", "-_")).rstrip("=")
    assert code_challenge(verifier) == expected and len(expected) == 43
    assert 43 <= len(verifier) <= 128 and verifier != new_code_verifier()
    assert set(verifier) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


# --- mapping ----------------------------------------------------------------------------------


def test_activity_mapping_copies_only_the_kept_fields() -> None:
    record = load("activities.json")["activities"][0]
    workout = map_activity(record, not_before=NOT_BEFORE, not_after=NOT_AFTER)
    assert workout is not None
    assert workout.source_key == "5001968355" and workout.workout_type == "tennis"
    assert workout.start == dt.datetime(2026, 10, 9, 16, 0, tzinfo=dt.UTC)
    assert workout.end == dt.datetime(2026, 10, 9, 17, 30, tzinfo=dt.UTC)
    assert (workout.avg_hr, workout.max_hr, workout.distance_m) == (142.0, 178.0, None)
    assert set(vars(workout)) == {
        "source_key",
        "workout_type",
        "start",
        "end",
        "avg_hr",
        "max_hr",
        "distance_m",
    }


@pytest.mark.parametrize(
    ("change", "kept"),
    [
        ({}, True),
        ({"durationInSeconds": 0}, False),
        ({"durationInSeconds": 25 * 3600}, False),
        ({"durationInSeconds": "5400"}, False),
        ({"startTimeInSeconds": None}, False),
        ({"startTimeInSeconds": True}, False),
        ({"summaryId": "bad id with spaces"}, False),
        ({"summaryId": 5001968355}, False),
        ({"startTimeInSeconds": int((NOW - dt.timedelta(days=400)).timestamp())}, False),
        ({"activityType": None}, True),
    ],
)
def test_activity_mapping_skips_what_it_cannot_keep(change: dict[str, Any], kept: bool) -> None:
    record = {**load("activities.json")["activities"][0], **change}
    assert (map_activity(record, not_before=NOT_BEFORE, not_after=NOT_AFTER) is not None) is kept


def test_implausible_heart_rate_and_distance_are_dropped_not_the_workout() -> None:
    record = {
        **load("activities.json")["activities"][1],
        "averageHeartRateInBeatsPerMinute": 300,
        "maxHeartRateInBeatsPerMinute": float("nan"),
        "distanceInMeters": -5,
    }
    workout = map_activity(record, not_before=NOT_BEFORE, not_after=NOT_AFTER)
    assert workout is not None
    assert (workout.avg_hr, workout.max_hr, workout.distance_m) == (None, None, None)


def test_garmin_activity_types_use_the_engines_mapping() -> None:
    base = load("activities.json")["activities"][0]
    types = {}
    for raw in ("TENNIS", "RUNNING", "STRENGTH_TRAINING", "TREADMILL_RUNNING", "NOT_A_SPORT"):
        workout = map_activity(
            {**base, "activityType": raw}, not_before=NOT_BEFORE, not_after=NOT_AFTER
        )
        assert workout is not None
        types[raw] = workout.workout_type
    assert types["TENNIS"] == "tennis" and types["NOT_A_SPORT"] == "other"
    assert types["RUNNING"] == "running"


def test_recovery_mapping_by_calendar_date() -> None:
    dailies = _map("dailies", load("dailies.json")["dailies"])
    assert {(v.metric, v.date.isoformat(), v.value) for v in dailies.recovery} == {
        ("resting_hr", "2026-10-09", 55.0),
        ("resting_hr", "2026-10-10", 52.0),
        ("resting_hr", "2026-10-11", 50.0),
    }
    sleeps = _map("sleeps", load("sleeps.json")["sleeps"])
    assert {(v.date.isoformat(), v.value) for v in sleeps.recovery} == {
        ("2026-10-10", 360.0),
        ("2026-10-11", 400.0),
    }
    hrv = _map("hrv", load("hrv.json")["hrv"])
    assert {(v.metric, v.value) for v in hrv.recovery} == {("hrv_rmssd", 61.2), ("hrv_rmssd", 65)}
    assert {v.confidence for v in hrv.recovery} == {0.85}
    assert dailies.skipped == sleeps.skipped == hrv.skipped == 0


def test_recovery_mapping_skips_and_replaces() -> None:
    records = [
        {"calendarDate": "2026-10-11", "restingHeartRateInBeatsPerMinute": 60},
        {"calendarDate": "2026-10-11", "restingHeartRateInBeatsPerMinute": 58},  # later wins
        {"calendarDate": "2026-10-10"},  # no resting HR: nothing kept, not skipped
        {"calendarDate": "2026-10-09", "restingHeartRateInBeatsPerMinute": 5},  # implausible
        {"calendarDate": "11/10/2026", "restingHeartRateInBeatsPerMinute": 50},  # bad date
        {"calendarDate": "2024-01-01", "restingHeartRateInBeatsPerMinute": 50},  # too old
    ]
    mapped = _map("dailies", records)
    assert [(v.date.isoformat(), v.value) for v in mapped.recovery] == [("2026-10-11", 58.0)]
    assert mapped.skipped == 3
    sleeps = _map(
        "sleeps",
        [
            {"calendarDate": "2026-10-11", "deepSleepDurationInSeconds": -1},
            {
                "calendarDate": "2026-10-10",
                "deepSleepDurationInSeconds": 3600,
                "lightSleepDurationInSeconds": 7200,
            },  # REM missing (older devices): counted as 0
        ],
    )
    assert [(v.date.isoformat(), v.value) for v in sleeps.recovery] == [("2026-10-10", 180.0)]
    assert sleeps.skipped == 1


# --- notifications ----------------------------------------------------------------------------


def test_notifications_are_split_by_purpose() -> None:
    note = parse_notification(
        {
            "dailies": [
                {"userId": "u1", "calendarDate": "2026-10-11"},
                {"userId": "u2", "callbackURL": f"{API}/wellness-api/rest/dailies?token=a"},
                {"userId": "u3", "callbackURL": 5},
                {"calendarDate": "2026-10-11"},  # no user
                "junk",
            ],
            "deregistrations": [{"userId": "u4"}],
            "userPermissionsChange": [
                {"userId": "u5", "permissions": ["HEALTH_EXPORT", "bad perm", 3]},
                {"userId": "u6"},
            ],
            "stressDetails": [{"userId": "u1", "stress": 1}],
            "sleeps": "not a list",
        }
    )
    assert note is not None
    assert list(note.pushed) == ["u1"] and list(note.pushed["u1"]) == ["dailies"]
    assert note.pings == [("u2", "dailies", f"{API}/wellness-api/rest/dailies?token=a")]
    assert note.deregistrations == ["u4"]
    assert note.permission_changes == [("u5", frozenset({"HEALTH_EXPORT"}))]
    assert note.unreadable == 4  # u3, the user-less item, "junk", u6
    assert parse_notification([1]) is None and parse_notification("x") is None


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            f"{API}/wellness-api/rest/dailies?uploadStartTimeInSeconds=1&uploadEndTimeInSeconds=2"
            "&token=abc-123",
            f"{API}/wellness-api/rest/dailies?uploadStartTimeInSeconds=1&uploadEndTimeInSeconds=2"
            "&token=abc-123",
        ),
        (
            "https://APIS.garmin.com:443/wellness-api/rest/dailies",
            f"{API}/wellness-api/rest/dailies",
        ),
        ("https://apis.garmin.com/wellness-api/rest/dailies/../user/registration", None),
        ("https://apis.garmin.com/wellness-api/rest/dailies%2F..%2Fuser", None),
        ("https://apis.garmin.com:0/wellness-api/rest/dailies", None),
        ("https://apis.garmin.com:abc/wellness-api/rest/dailies", None),
        ("https://[::1]/wellness-api/rest/dailies", None),
        ("ftp://apis.garmin.com/wellness-api/rest/dailies", None),
        ("https://apis.garmin.com/wellness-api/rest/dailies?" + "a" * 2100, None),
    ],
)
def test_callback_url_guard(url: str, expected: str | None) -> None:
    assert safe_callback_url(url, API, "dailies") == expected


def test_path_secret_comparison() -> None:
    secret = SecretStr("s" * 40)
    assert path_secret_matches(secret, "s" * 40)
    assert not path_secret_matches(secret, "s" * 39)
    assert not path_secret_matches(None, "")
    assert not path_secret_matches(secret, "s" * 39 + "é")


# --- settings ---------------------------------------------------------------------------------

GARMIN = {
    "garmin_client_id": "id",
    "garmin_client_secret": "secret",
    "garmin_webhook_path_secret": "w" * 40,
    "provider_token_key": Fernet.generate_key().decode(),
    "public_base_url": "https://zamor.example",
}


def _problems(**values: Any) -> str:
    with pytest.raises(ValidationError) as caught:
        Settings(**values)
    return str(caught.value)


def test_garmin_is_enabled_only_with_all_three_secrets() -> None:
    assert Settings(**{**PROD, **GARMIN}).garmin_enabled
    assert not Settings().garmin_enabled
    assert not Settings(garmin_client_id="id", garmin_client_secret="secret").garmin_enabled
    assert Settings(app_env="test", integrations_fake=True).garmin_enabled
    assert Settings(**{**PROD, **GARMIN}).any_provider_enabled


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"garmin_webhook_path_secret": None}, "GARMIN_WEBHOOK_PATH_SECRET must be set"),
        ({"garmin_webhook_path_secret": "short"}, "GARMIN_WEBHOOK_PATH_SECRET must be at least"),
        ({"garmin_webhook_path_secret": "REPLACE_ME" + "a" * 40}, "GARMIN_WEBHOOK_PATH_SECRET"),
        ({"garmin_webhook_path_secret": "a/b" + "c" * 40}, "GARMIN_WEBHOOK_PATH_SECRET"),
        ({"garmin_client_secret": "REPLACE_ME"}, "GARMIN_CLIENT_SECRET must not be a placeholder"),
        ({"garmin_client_id": "REPLACE_ME"}, "GARMIN_CLIENT_ID must not be a placeholder"),
        ({"garmin_token_url": "http://diauth.garmin.com/x"}, "GARMIN_TOKEN_URL must be an https"),
        ({"provider_token_key": None}, "PROVIDER_TOKEN_KEY must be set"),
        ({"public_base_url": "http://zamor.example"}, "PUBLIC_BASE_URL must be the public https"),
    ],
)
def test_unsafe_garmin_settings_are_refused(values: dict[str, Any], message: str) -> None:
    problems = _problems(**{**PROD, **GARMIN, **values})
    assert message in problems


# --- fake mode end to end ---------------------------------------------------------------------


@pytest.fixture()
def fake_mode_client(
    monkeypatch: pytest.MonkeyPatch, session_factory: sessionmaker[Session]
) -> Iterator[TestClient]:
    monkeypatch.setenv("INTEGRATIONS_FAKE", "true")
    get_settings.cache_clear()
    from app.main import create_app

    application = create_app()

    def override_get_db() -> Iterator[Session]:
        with session_factory() as db:
            yield db

    application.dependency_overrides[get_db] = override_get_db
    application.dependency_overrides[get_now] = lambda: NOW
    try:
        with make_client(application) as client:
            yield client
    finally:
        monkeypatch.delenv("INTEGRATIONS_FAKE")
        get_settings.cache_clear()


def test_fake_mode_runs_the_whole_garmin_flow(
    fake_mode_client: TestClient, db_session: Session
) -> None:
    client = fake_mode_client
    assert signup(client, email="fake@example.com").status_code == 201
    url = client.post("/api/v1/connections/garmin/start").json()["authorize_url"]
    assert url.startswith("/api/v1/fake-providers/garmin/authorize?")
    assert "code_challenge_method=S256" in url
    page = client.get(url)
    assert page.status_code == 200 and "Allow" in page.text
    allow = page.text.split("id=allow href='")[1].split("'")[0].replace("&amp;", "&")
    res = client.get(allow, follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?connected=garmin"
    rows = list(db_session.scalars(select(WearableWorkout)))
    assert {w.workout_type for w in rows} == {"tennis", "running", "strength_training"}
    metrics = {r.metric for r in db_session.scalars(select(RecoveryMetricRow))}
    assert metrics == {"resting_hr", "sleep_min", "hrv_rmssd"}  # dailies arrived by ping
    conn = db_session.scalar(select(ProviderConnection))
    assert conn is not None and conn.last_sync_at is not None
    assert client.post("/api/v1/connections/garmin/sync").status_code == 200
    assert client.delete("/api/v1/connections/garmin?delete_data=true").status_code == 204
    db_session.expire_all()
    assert list(db_session.scalars(select(WearableWorkout))) == []


def test_fake_garmin_consent_page_checks_its_inputs(fake_mode_client: TestClient) -> None:
    params = {
        "redirect_uri": "http://localhost:3000/api/v1/connections/garmin/callback",
        "state": "s" * 43,
        "client_id": "fake-garmin-client",
        "code_challenge": "c" * 43,
        "code_challenge_method": "S256",
        "response_type": "code",
    }
    path = "/api/v1/fake-providers/garmin/authorize"
    assert fake_mode_client.get(path, params=params).status_code == 200
    evil = {**params, "redirect_uri": "https://evil.example/cb"}
    assert fake_mode_client.get(path, params=evil).status_code == 404
    plain = {**params, "code_challenge_method": "plain"}
    assert fake_mode_client.get(path, params=plain).status_code == 400
    assert fake_mode_client.get(path, params={**params, "code_challenge": ""}).status_code == 422


def test_fake_garmin_routes_do_not_exist_outside_fake_mode(client: TestClient) -> None:
    assert client.get("/api/v1/fake-providers/garmin/authorize").status_code == 404
    assert GARMIN_USER  # (the fixture user id is only used by the API suite)


def test_connection_error_codes_are_the_contract() -> None:
    """Decision (d): `permissions_missing` (Garmin) is a contract code next to the J2 ones."""
    from typing import get_args

    from app.schemas.connections import ConnectionErrorCode
    from app.services.connections import _ERROR_CODES

    assert (
        set(get_args(ConnectionErrorCode))
        == set(_ERROR_CODES)
        == {
            "provider_unavailable",
            "auth_failed",
            "reauthorize",
            "token_unreadable",
            "invalid_response",
            "permissions_missing",
        }
    )
