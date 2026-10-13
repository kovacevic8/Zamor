"""Integrations J2 unit tests: the WHOOP mapping (pure), webhook signatures, the HTTP client's
retries, the token cipher, settings validation and the fake development mode
(docs/INTEGRATIONS.md)."""

import base64
import datetime as dt
import hashlib
import hmac
from collections.abc import Iterator
from typing import Any
from zoneinfo import ZoneInfo

import httpx2
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core.config import Settings, get_settings
from app.db.models import ProviderConnection, WearableWorkout
from app.db.session import get_db
from app.integrations.base import TokenSet
from app.integrations.crypto import TokenCipher, TokenUnreadableError, build_token_cipher
from app.integrations.http import ProviderHttpClient, ProviderUnavailableError
from app.integrations.whoop import (
    WebhookSignatureError,
    map_workout,
    parse_offset,
    recovery_values,
    sleep_minutes,
    sleep_values,
    sleep_wake_date,
    verify_webhook,
    webhook_signature,
)
from tests.conftest import make_client, signup
from tests.whoop_helpers import NOW, load

UTC = ZoneInfo("UTC")
WINDOW = {"not_before": NOW - dt.timedelta(days=180), "not_after": NOW + dt.timedelta(days=1)}


# --- mapping ----------------------------------------------------------------------------------


def test_workout_mapping_copies_only_the_kept_fields() -> None:
    record = load("workouts.json")["records"][0]
    workout = map_workout(record, **WINDOW)
    assert workout is not None
    assert workout.source_key == "ecfc6a15-4661-442f-a9a4-f160dd7afae8"
    assert workout.workout_type == "tennis"
    assert workout.start == dt.datetime(2026, 10, 9, 15, 0, tzinfo=dt.UTC)
    assert workout.end == dt.datetime(2026, 10, 9, 16, 30, tzinfo=dt.UTC)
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
        ({"score_state": "PENDING_SCORE"}, False),
        ({"score_state": "UNSCORABLE"}, False),
        ({"end": "2026-10-09T15:00:00.000Z"}, False),  # zero length
        ({"end": "2026-10-10T16:00:00.000Z"}, False),  # longer than 24 h
        ({"start": "2025-01-01T00:00:00.000Z"}, False),  # outside the import window
        ({"start": "not a date"}, False),
        ({"id": "../../etc"}, False),
        ({"sport_name": "underwater basket weaving"}, True),  # unknown: stored as `other`
    ],
)
def test_workout_mapping_skips_what_it_cannot_keep(change: dict[str, Any], kept: bool) -> None:
    record = {**load("workouts.json")["records"][0], **change}
    workout = map_workout(record, **WINDOW)
    assert (workout is not None) is kept
    if workout is not None:
        assert workout.workout_type == "other"


def test_implausible_heart_rate_and_distance_are_dropped_not_the_workout() -> None:
    record = load("workouts.json")["records"][1]
    record["score"] = {**record["score"], "average_heart_rate": 400, "distance_meter": -5}
    workout = map_workout(record, **WINDOW)
    assert workout is not None
    assert (workout.avg_hr, workout.max_hr, workout.distance_m) == (None, 183.0, None)


def test_whoop_sport_names_use_the_engines_mapping() -> None:
    record = {**load("workouts.json")["records"][0], "sport_name": "functional fitness"}
    workout = map_workout(record, **WINDOW)
    assert workout is not None and workout.workout_type == "functional_fitness"


def test_sleep_is_dated_by_the_local_wake_up_date() -> None:
    sleeps = load("sleeps.json")["records"]
    crossing = next(s for s in sleeps if s["id"].startswith("dd44"))
    assert sleep_wake_date(crossing, UTC) == dt.date(2026, 10, 9)  # 01:30 at +02:00
    no_offset = {**crossing, "timezone_offset": None}
    assert sleep_wake_date(no_offset, UTC) == dt.date(2026, 10, 8)  # profile timezone fallback
    assert sleep_wake_date(no_offset, ZoneInfo("Europe/Berlin")) == dt.date(2026, 10, 9)


@pytest.mark.parametrize(
    ("value", "minutes"),
    [("+02:00", 120), ("-05:00", -300), ("+0530", 330), ("Z", None), ("+15:00", None), (3, None)],
)
def test_timezone_offsets(value: object, minutes: int | None) -> None:
    parsed = parse_offset(value)
    if minutes is None:
        assert parsed is None
    else:
        assert parsed is not None
        assert parsed.utcoffset(None) == dt.timedelta(minutes=minutes)


def test_sleep_minutes_exclude_awake_and_no_data_time() -> None:
    main = load("sleeps.json")["records"][0]
    assert sleep_minutes(main) == 400.0  # 27 000 000 ms in bed, 400 min asleep
    assert sleep_minutes({**main, "score_state": "PENDING_SCORE"}) is None


def test_naps_add_to_their_wake_up_date() -> None:
    values, dropped = sleep_values(
        load("sleeps.json")["records"],
        fallback=UTC,
        first=dt.date(2026, 10, 1),
        last=dt.date(2026, 10, 12),
    )
    assert {(v.date.isoformat(), v.value) for v in values} == {
        ("2026-10-11", 400.0),
        ("2026-10-10", 390.0),
        ("2026-10-09", 300.0),
    }
    assert dropped == 1  # the UNSCORABLE sleep
    assert {v.metric for v in values} == {"sleep_min"}


def test_recovery_keeps_resting_hr_and_hrv_rmssd_only() -> None:
    record = load("recoveries.json")["records"][1]
    values, dropped = recovery_values(record, dt.date(2026, 10, 10))
    assert [(v.metric, v.value, v.confidence) for v in values] == [
        ("resting_hr", 52.0, 0.9),
        ("hrv_rmssd", 61.2, 0.85),
    ]
    assert dropped == 0
    assert recovery_values({**record, "score_state": "PENDING_SCORE"}, dt.date(2026, 10, 10)) == (
        [],
        1,
    )
    record["score"] = {**record["score"], "hrv_rmssd_milli": 900.0}
    values, dropped = recovery_values(record, dt.date(2026, 10, 10))
    assert [v.metric for v in values] == ["resting_hr"] and dropped == 1


# --- webhook signature ------------------------------------------------------------------------


def _sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode(), timestamp.encode() + body, hashlib.sha256)
    return base64.b64encode(mac.digest()).decode()


def test_signature_is_base64_hmac_sha256_of_timestamp_and_body() -> None:
    body = b'{"user_id":10129,"id":"x","type":"workout.updated"}'
    timestamp = str(int(NOW.timestamp() * 1000))
    assert webhook_signature("secret", timestamp, body) == _sign("secret", timestamp, body)
    verify_webhook(
        secret="secret",
        body=body,
        signature=_sign("secret", timestamp, body),
        timestamp=timestamp,
        now=NOW,
    )


@pytest.mark.parametrize(
    ("signature", "timestamp"),
    [
        (None, "1"),
        ("x", None),
        ("x", "abc"),
        ("x", "9" * 20),
        ("bad", str(int(NOW.timestamp() * 1000))),
        ("ok", str(int((NOW - dt.timedelta(minutes=6)).timestamp() * 1000))),
        ("ok", str(int((NOW + dt.timedelta(minutes=6)).timestamp() * 1000))),
    ],
)
def test_bad_or_stale_signatures_are_refused(signature: str | None, timestamp: str | None) -> None:
    body = b"{}"
    if signature == "ok" and timestamp is not None:
        signature = _sign("secret", timestamp, body)
    with pytest.raises(WebhookSignatureError):
        verify_webhook(
            secret="secret", body=body, signature=signature, timestamp=timestamp, now=NOW
        )


# --- HTTP client ------------------------------------------------------------------------------


def _client(handler: Any, sleeps: list[float]) -> ProviderHttpClient:
    return ProviderHttpClient(
        timeout_seconds=1, transport=httpx2.MockTransport(handler), sleep=sleeps.append
    )


def test_429_and_5xx_are_retried_with_backoff() -> None:
    answers = iter([httpx2.Response(429, headers={"Retry-After": "7"}), httpx2.Response(502)])
    sleeps: list[float] = []

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return next(answers, httpx2.Response(200, json={}))

    assert _client(handler, sleeps).request("GET", "https://example.invalid/x").status_code == 200
    assert sleeps == [7.0, 1.0]


def test_retry_after_is_capped_and_retries_end() -> None:
    sleeps: list[float] = []

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, headers={"Retry-After": "3600"})

    with pytest.raises(ProviderUnavailableError):
        _client(handler, sleeps).request("GET", "https://example.invalid/x")
    assert sleeps == [30.0, 30.0]


def test_transport_errors_become_provider_unavailable() -> None:
    sleeps: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectTimeout("timeout", request=request)

    with pytest.raises(ProviderUnavailableError):
        _client(handler, sleeps).request("GET", "https://example.invalid/x")
    assert len(sleeps) == 2


def test_redirects_are_not_followed() -> None:
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(302, headers={"Location": "https://elsewhere.invalid/"})

    assert _client(handler, []).request("GET", "https://example.invalid/x").status_code == 302


# --- tokens -----------------------------------------------------------------------------------


def test_cipher_round_trip_rotation_and_wrong_key() -> None:
    old, new = Fernet.generate_key(), Fernet.generate_key()
    stored = TokenCipher([old]).encrypt("access-token-value")
    assert "access-token-value" not in stored
    rotated = TokenCipher([new, old])
    assert rotated.decrypt(stored) == "access-token-value"  # old ciphertext still readable
    assert TokenCipher([new]).decrypt(rotated.encrypt("x")) == "x"  # the first key encrypts
    with pytest.raises(TokenUnreadableError):
        TokenCipher([new]).decrypt(stored)
    with pytest.raises(TokenUnreadableError):
        TokenCipher([new]).decrypt("not-a-token")
    assert "access" not in repr(rotated) and repr(rotated) == "TokenCipher(<redacted>)"


def test_configured_key_is_used_and_dev_has_an_ephemeral_one() -> None:
    key = Fernet.generate_key().decode()
    configured = build_token_cipher(Settings(provider_token_key=key))
    assert TokenCipher([key.encode()]).decrypt(configured.encrypt("t")) == "t"
    dev = build_token_cipher(Settings())
    assert build_token_cipher(Settings()).decrypt(dev.encrypt("t")) == "t"  # one per process


def test_token_set_and_connection_reprs_hide_tokens() -> None:
    tokens = TokenSet("access-secret", "refresh-secret", None, "offline")
    assert "secret" not in repr(tokens)
    conn = ProviderConnection(
        provider="whoop", access_token_enc="cipher-a", refresh_token_enc="cipher-r", status="active"
    )
    assert "cipher" not in repr(conn)


# --- settings ---------------------------------------------------------------------------------

PROD: dict[str, Any] = {
    "app_env": "production",
    "jwt_secret": "j" * 40,
    "rate_limit_pepper": "p" * 40,
    "trusted_proxy_ips": "10.0.0.1",
    "database_url": "postgresql+psycopg://u:p@db/x",
    "anthropic_api_key": "sk-test",
    "llm_provider": "anthropic",
    # Launch final: production needs real email and an https public origin (email links).
    "email_backend": "smtp",
    "smtp_host": "smtp.mail.example",
    "email_from": "Zamor <no-reply@zamor.example>",
    "public_base_url": "https://zamor.example",
}


def _problems(**values: Any) -> str:
    with pytest.raises(ValidationError) as caught:
        Settings(**values)
    return str(caught.value)


def test_production_with_whoop_needs_a_token_key_and_https_origin() -> None:
    whoop = {"whoop_client_id": "id", "whoop_client_secret": "secret"}
    problems = _problems(**{**PROD, **whoop, "public_base_url": "http://localhost:3000"})
    assert "PROVIDER_TOKEN_KEY must be set" in problems
    assert "PUBLIC_BASE_URL must be the public https origin" in problems
    good = Settings(
        **{**PROD, "public_base_url": "https://zamor.example/"},
        **whoop,
        provider_token_key=Fernet.generate_key().decode(),
    )
    assert good.whoop_enabled and good.public_base_url == "https://zamor.example"
    # Without a provider no key is needed.
    assert not Settings(**PROD).any_provider_enabled


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"provider_token_key": "REPLACE_ME"}, "PROVIDER_TOKEN_KEY must not be a placeholder"),
        ({"provider_token_key": "too-short"}, "PROVIDER_TOKEN_KEY must be one or more"),
        ({"whoop_client_secret": "REPLACE_ME"}, "WHOOP_CLIENT_SECRET must not be a placeholder"),
        ({"whoop_client_id": "REPLACE_ME"}, "WHOOP_CLIENT_ID must not be a placeholder"),
        ({"integrations_fake": True}, "INTEGRATIONS_FAKE must be false"),
        ({"whoop_authorize_url": "http://whoop.example/a"}, "WHOOP_AUTHORIZE_URL must be an https"),
        ({"whoop_token_url": "http://whoop.example/t"}, "WHOOP_TOKEN_URL must be an https"),
        ({"whoop_api_base_url": "http://whoop.example"}, "WHOOP_API_BASE_URL must be an https"),
    ],
)
def test_unsafe_integration_settings_are_refused(values: dict[str, Any], message: str) -> None:
    base = {
        **PROD,
        "whoop_client_id": "id",
        "whoop_client_secret": "secret",
        "provider_token_key": Fernet.generate_key().decode(),
        "public_base_url": "https://zamor.example",
    }
    problems = _problems(**{**base, **values})
    assert message in problems
    assert base["provider_token_key"] not in problems  # names only, never values


def test_whoop_http_urls_are_allowed_outside_deployed_envs_and_when_disabled() -> None:
    http = {
        "whoop_authorize_url": "http://localhost:9000/a",
        "whoop_token_url": "http://localhost:9000/t",
        "whoop_api_base_url": "http://localhost:9000",
    }
    assert Settings(app_env="development", whoop_client_id="id", whoop_client_secret="s", **http)
    # Production without WHOOP credentials: the URLs are never used, so not checked.
    assert not Settings(**PROD, **http).whoop_enabled


def test_fake_mode_is_development_and_test_only() -> None:
    assert Settings(app_env="development", integrations_fake=True).whoop_enabled
    assert Settings(app_env="test", integrations_fake=True).whoop_enabled
    assert "INTEGRATIONS_FAKE must be false" in _problems(app_env="staging", integrations_fake=True)


def test_malformed_key_is_refused_in_every_environment() -> None:
    assert "PROVIDER_TOKEN_KEY" in _problems(app_env="development", provider_token_key="abc")
    key = Fernet.generate_key().decode()
    assert Settings(provider_token_key=f"{key}, {Fernet.generate_key().decode()}")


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


def test_fake_mode_runs_the_whole_connect_flow(
    fake_mode_client: TestClient, db_session: Session
) -> None:
    client = fake_mode_client
    assert signup(client, email="fake@example.com").status_code == 201
    url = client.post("/api/v1/connections/whoop/start").json()["authorize_url"]
    assert url.startswith("/api/v1/fake-providers/whoop/authorize?")
    page = client.get(url)
    assert page.status_code == 200 and "Allow" in page.text
    allow = page.text.split("id=allow href='")[1].split("'")[0].replace("&amp;", "&")
    res = client.get(allow, follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/you/connections?connected=whoop"
    rows = list(db_session.scalars(select(WearableWorkout)))
    assert {w.workout_type for w in rows} == {"tennis", "running", "functional_fitness"}
    assert client.delete("/api/v1/connections/whoop").status_code == 204


def test_fake_consent_page_only_returns_to_this_app(fake_mode_client: TestClient) -> None:
    res = fake_mode_client.get(
        "/api/v1/fake-providers/whoop/authorize",
        params={
            "redirect_uri": "https://evil.example/cb",
            "state": "s" * 43,
            "client_id": "fake-whoop-client",
        },
    )
    assert res.status_code == 404


def test_fake_routes_do_not_exist_outside_fake_mode(client: TestClient) -> None:
    res = client.get("/api/v1/fake-providers/whoop/authorize", params={"state": "x"})
    assert res.status_code == 404
