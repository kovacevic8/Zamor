"""AC1.1 / AC1.2 and the token-version / rate-limit decisions (docs/API.md "Auth endpoints")."""

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import DatabaseRateLimiter, Window
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.models import Athlete, User
from app.services.auth import compute_age, today_in_timezone
from tests.conftest import DEFAULT_PASSWORD, FakeClock, make_client, rate_limiters, signup

SIGNUP = "/api/v1/auth/signup"
LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
LOGOUT_ALL = "/api/v1/auth/logout-all"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
ME = "/api/v1/auth/me"

FIXED_NOW = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)


@pytest.fixture()
def settings() -> Settings:
    return get_settings()


@pytest.fixture()
def frozen_now(monkeypatch: pytest.MonkeyPatch) -> datetime:
    monkeypatch.setattr("app.services.auth.utcnow", lambda: FIXED_NOW)
    return FIXED_NOW


def _cookie_header(res: Any) -> str:
    header: str = res.headers["set-cookie"]
    return header.lower()


# --- AC1.1: sign up, log in, log out ---------------------------------------------------------


def test_signup_returns_profile_and_sets_secure_httponly_cookie(
    client: TestClient, settings: Settings
) -> None:
    res = signup(client, email="Ana.K@Example.com", handedness="right", timezone="Europe/Zagreb")
    assert res.status_code == 201, res.text
    body = res.json()
    assert set(body) == {"user", "athlete"}
    assert body["user"]["email"] == "ana.k@example.com"
    assert uuid.UUID(body["user"]["id"])
    assert body["user"]["created_at"].endswith("Z")
    assert body["athlete"]["is_minor"] is False
    assert body["athlete"]["display_name"] == "Ana"
    assert body["athlete"]["handedness"] == "right"
    assert body["athlete"]["timezone"] == "Europe/Zagreb"
    assert body["athlete"]["units"] == "metric"
    assert body["athlete"]["primary_sport"] == "tennis"

    cookie = _cookie_header(res)
    assert cookie.startswith(f"{settings.cookie_name}=")
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    assert f"max-age={settings.jwt_expire_minutes * 60}" in cookie
    assert client.cookies.get(settings.cookie_name)


def test_me_returns_current_user_after_signup(client: TestClient) -> None:
    # verify=False: following the verification link would (rightly) flip `email_verified`.
    signup_body = signup(client, verify=False).json()
    res = client.get(ME)
    assert res.status_code == 200
    assert res.json() == signup_body


def test_user_out_never_contains_secrets(client: TestClient) -> None:
    body = signup(client).json()
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]
    assert "token_version" not in body["user"]


def test_logout_clears_cookie_and_me_returns_401(client: TestClient, settings: Settings) -> None:
    signup(client)
    res = client.post(LOGOUT)
    assert res.status_code == 204
    assert res.content == b""
    cookie = _cookie_header(res)
    assert cookie.startswith(f"{settings.cookie_name}=")
    assert "max-age=0" in cookie
    assert client.cookies.get(settings.cookie_name) is None

    res = client.get(ME)
    assert res.status_code == 401
    assert res.json() == {
        "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
    }


def test_logout_is_idempotent_without_cookie(client: TestClient) -> None:
    assert client.post(LOGOUT).status_code == 204


def test_login_works_and_sets_cookie(fastapi_app: FastAPI, settings: Settings) -> None:
    with make_client(fastapi_app) as first:
        signup_body = signup(first, verify=False).json()
    with make_client(fastapi_app) as second:
        assert second.get(ME).status_code == 401
        res = second.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
        assert res.status_code == 200, res.text
        assert res.json() == signup_body
        assert "httponly" in _cookie_header(res)
        assert second.get(ME).status_code == 200


def test_email_is_lowercased_on_signup_and_login(client: TestClient) -> None:
    res = signup(client, email="Ana.K@Example.COM")
    assert res.json()["user"]["email"] == "ana.k@example.com"
    res = client.post(LOGIN, json={"email": "ANA.K@EXAMPLE.COM", "password": DEFAULT_PASSWORD})
    assert res.status_code == 200
    assert res.json()["user"]["email"] == "ana.k@example.com"


def test_wrong_password_and_unknown_email_are_indistinguishable(client: TestClient) -> None:
    signup(client)
    wrong = client.post(LOGIN, json={"email": "ana@example.com", "password": "not the password"})
    unknown = client.post(LOGIN, json={"email": "nobody@example.com", "password": DEFAULT_PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["detail"]["code"] == "invalid_credentials"
    assert wrong.json()["detail"]["message"] == "Email or password is incorrect."
    assert "set-cookie" not in wrong.headers


def test_duplicate_email_is_409_case_insensitively(client: TestClient) -> None:
    assert signup(client, email="ana@example.com").status_code == 201
    res = signup(client, email="ANA@example.com")
    assert res.status_code == 409
    assert res.json()["detail"] == {
        "code": "email_taken",
        "message": "An account with this email already exists.",
    }


def test_password_is_never_stored_returned_or_logged(
    client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    responses = [
        signup(client),
        client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD}),
        client.post(LOGIN, json={"email": "ana@example.com", "password": "wrong-password-1"}),
        client.get(ME),
    ]
    for res in responses:
        assert DEFAULT_PASSWORD not in res.text
        assert "wrong-password-1" not in res.text

    user = db_session.scalar(select(User))
    assert user is not None
    assert user.password_hash.startswith("$argon2id$")
    assert DEFAULT_PASSWORD not in user.password_hash
    assert verify_password(user.password_hash, DEFAULT_PASSWORD)

    assert DEFAULT_PASSWORD not in caplog.text
    assert "wrong-password-1" not in caplog.text
    assert user.password_hash not in caplog.text
    assert "ana@example.com" not in caplog.text


def test_signup_validation_errors_are_fastapi_422(client: TestClient) -> None:
    assert signup(client, password="short").status_code == 422
    assert signup(client, email="not-an-email").status_code == 422
    assert signup(client, timezone="Mars/Olympus").status_code == 422
    res = client.post(SIGNUP, json={"email": "x@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 422  # date_of_birth and display_name are required
    assert isinstance(res.json()["detail"], list)


# --- AC1.2: date of birth ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("date_of_birth", "expected_status", "expected_is_minor"),
    [
        ("2013-09-28", 201, True),  # 13th birthday is today -> allowed, minor
        ("2013-09-29", 403, None),  # turns 13 tomorrow -> rejected
        ("2013-10-01", 403, None),
        ("2020-01-01", 403, None),
        ("2009-03-15", 201, True),  # 17
        ("2008-09-29", 201, True),  # 18th birthday is tomorrow -> still a minor
        ("2008-09-28", 201, False),  # 18th birthday is today -> adult
        ("1996-05-05", 201, False),  # 30
    ],
)
def test_signup_age_rules(
    client: TestClient,
    db_session: Session,
    frozen_now: datetime,
    date_of_birth: str,
    expected_status: int,
    expected_is_minor: bool | None,
) -> None:
    res = signup(client, date_of_birth=date_of_birth, timezone="UTC")
    assert res.status_code == expected_status, res.text
    if expected_status == 201:
        assert res.json()["athlete"]["is_minor"] is expected_is_minor
        assert res.json()["athlete"]["date_of_birth"] == date_of_birth
    else:
        assert res.json()["detail"]["code"] == "signup_under_13"
        assert res.json()["detail"]["message"] == (
            "AthleteOS isn't available for athletes under 13 yet. "
            "We're building a guardian-approved way to join."
        )
        assert "set-cookie" not in res.headers
        assert db_session.scalar(select(User)) is None
        assert db_session.scalar(select(Athlete)) is None
        assert client.get(ME).status_code == 401


@pytest.mark.parametrize(
    ("timezone", "expected_status"),
    [
        ("Pacific/Auckland", 201),  # 23:30Z on the 28th is already the 29th in Auckland
        ("UTC", 403),
        ("America/Los_Angeles", 403),
    ],
)
def test_signup_age_uses_today_in_the_given_timezone(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, timezone: str, expected_status: int
) -> None:
    late_evening_utc = datetime(2026, 9, 28, 23, 30, tzinfo=UTC)
    monkeypatch.setattr("app.services.auth.utcnow", lambda: late_evening_utc)
    res = signup(client, date_of_birth="2013-09-29", timezone=timezone)
    assert res.status_code == expected_status, res.text


@pytest.mark.parametrize(
    ("dob", "today", "expected"),
    [
        (date(2013, 9, 28), date(2026, 9, 28), 13),
        (date(2013, 9, 29), date(2026, 9, 28), 12),
        (date(2012, 2, 29), date(2025, 2, 28), 12),  # leap-day birthday, day before
        (date(2012, 2, 29), date(2025, 3, 1), 13),
        (date(2008, 9, 28), date(2026, 9, 28), 18),
        (date(2008, 9, 29), date(2026, 9, 28), 17),
    ],
)
def test_compute_age(dob: date, today: date, expected: int) -> None:
    assert compute_age(dob, today) == expected


def test_today_in_timezone() -> None:
    instant = datetime(2026, 9, 28, 23, 30, tzinfo=UTC)
    assert today_in_timezone("UTC", instant) == date(2026, 9, 28)
    assert today_in_timezone("Pacific/Auckland", instant) == date(2026, 9, 29)
    assert today_in_timezone("America/Los_Angeles", instant) == date(2026, 9, 28)


# --- token_version: logout-all and change-password --------------------------------------------


def test_logout_all_invalidates_previously_issued_cookie(
    client: TestClient, settings: Settings
) -> None:
    signup(client)
    old_token = client.cookies.get(settings.cookie_name)
    assert old_token

    res = client.post(LOGOUT_ALL)
    assert res.status_code == 204
    assert "max-age=0" in _cookie_header(res)
    assert client.get(ME).status_code == 401

    client.cookies.set(settings.cookie_name, old_token)
    res = client.get(ME)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_logout_all_requires_auth(client: TestClient) -> None:
    res = client.post(LOGOUT_ALL)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_change_password_with_wrong_current_password_is_400(client: TestClient) -> None:
    signup(client)
    res = client.post(
        CHANGE_PASSWORD,
        json={"current_password": "nope nope nope", "new_password": "a brand new one"},
    )
    assert res.status_code == 400
    assert res.json()["detail"] == {
        "code": "wrong_password",
        "message": "Current password is incorrect.",
    }
    assert client.get(ME).status_code == 200  # still logged in


def test_change_password_rotates_token_and_keeps_current_device_logged_in(
    fastapi_app: FastAPI, settings: Settings, db_session: Session
) -> None:
    with make_client(fastapi_app) as phone, make_client(fastapi_app) as laptop:
        signup(phone)
        laptop.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
        assert laptop.get(ME).status_code == 200
        old_token = phone.cookies.get(settings.cookie_name)

        res = phone.post(
            CHANGE_PASSWORD,
            json={"current_password": DEFAULT_PASSWORD, "new_password": "a brand new one"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["user"]["email"] == "ana@example.com"
        new_token = phone.cookies.get(settings.cookie_name)
        assert new_token and new_token != old_token

        assert phone.get(ME).status_code == 200  # fresh cookie works
        assert laptop.get(ME).status_code == 401  # other device is logged out

        phone.cookies.set(settings.cookie_name, old_token)
        assert phone.get(ME).status_code == 401  # captured old token is dead
        phone.cookies.set(settings.cookie_name, new_token)
        assert phone.get(ME).status_code == 200

        old = laptop.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
        assert old.status_code == 401
        new = laptop.post(LOGIN, json={"email": "ana@example.com", "password": "a brand new one"})
        assert new.status_code == 200

    user = db_session.scalar(select(User))
    assert user is not None
    assert user.token_version == 1
    assert "a brand new one" not in user.password_hash


def test_change_password_requires_auth(client: TestClient) -> None:
    res = client.post(
        CHANGE_PASSWORD,
        json={"current_password": DEFAULT_PASSWORD, "new_password": "whatever it is"},
    )
    assert res.status_code == 401


# --- cookie / token edge cases ---------------------------------------------------------------


def test_tampered_expired_and_foreign_tokens_are_401(
    client: TestClient, settings: Settings, db_session: Session
) -> None:
    signup(client)
    user = db_session.scalar(select(User))
    assert user is not None

    client.cookies.set(settings.cookie_name, "not-a-jwt")
    assert client.get(ME).status_code == 401

    expired = create_access_token(
        user.id, user.token_version, settings, now=FIXED_NOW - timedelta(days=365)
    )
    client.cookies.set(settings.cookie_name, expired)
    assert client.get(ME).status_code == 401

    unknown_user = create_access_token(uuid.uuid4(), 0, settings)
    client.cookies.set(settings.cookie_name, unknown_user)
    assert client.get(ME).status_code == 401

    other_secret = settings.model_copy(
        update={"jwt_secret": SecretStr("a-different-secret-of-at-least-32-bytes!")}
    )
    foreign = create_access_token(user.id, user.token_version, other_secret)
    client.cookies.set(settings.cookie_name, foreign)
    assert client.get(ME).status_code == 401

    future_version = create_access_token(user.id, user.token_version + 1, settings)
    client.cookies.set(settings.cookie_name, future_version)
    assert client.get(ME).status_code == 401


def test_inactive_user_is_401_even_with_valid_cookie(
    client: TestClient, db_session: Session
) -> None:
    signup(client)
    assert client.get(ME).status_code == 200
    user = db_session.scalar(select(User))
    assert user is not None
    user.is_active = False
    db_session.commit()
    assert client.get(ME).status_code == 401
    res = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "invalid_credentials"


def test_decode_access_token_round_trip_and_rejections(settings: Settings) -> None:
    # PyJWT checks `exp` against the real clock, so the round-trip token is minted "now"
    # (second precision, like the claim) rather than at FIXED_NOW, which would expire as the
    # calendar moves past FIXED_NOW + jwt_expire_minutes.
    issued = datetime.now(UTC).replace(microsecond=0)
    user_id = uuid.uuid4()
    token = create_access_token(user_id, 3, settings, now=issued)
    payload = decode_access_token(token, settings)
    assert payload is not None
    assert payload.user_id == user_id
    assert payload.token_version == 3
    assert payload.issued_at == issued
    assert payload.expires_at == issued + timedelta(minutes=settings.jwt_expire_minutes)

    assert decode_access_token("", settings) is None
    assert decode_access_token(token[:-2] + "zz", settings) is None
    assert (
        decode_access_token(token, settings.model_copy(update={"jwt_expire_minutes": 1}))
        is not None
    )
    long_ago = create_access_token(user_id, 3, settings, now=issued - timedelta(days=30))
    assert decode_access_token(long_ago, settings) is None


def test_hash_password_is_argon2id_and_salted() -> None:
    first = hash_password(DEFAULT_PASSWORD)
    second = hash_password(DEFAULT_PASSWORD)
    assert first.startswith("$argon2id$") and second.startswith("$argon2id$")
    assert first != second
    assert verify_password(first, DEFAULT_PASSWORD)
    assert not verify_password(first, DEFAULT_PASSWORD + "x")
    assert not verify_password("garbage", DEFAULT_PASSWORD)


# --- login rate limiting ---------------------------------------------------------------------


@pytest.fixture()
def limited(fastapi_app: FastAPI) -> Iterator[tuple[TestClient, FakeClock]]:
    clock = FakeClock()
    limiters = rate_limiters(fastapi_app)
    limiters.login = limiters.login.replace(max_attempts=3, window_seconds=60, clock=clock)
    with make_client(fastapi_app) as c:
        signup(c)
        c.post(LOGOUT)
        yield c, clock


def _login(client: TestClient, email: str = "ana@example.com", password: str = "wrong") -> Any:
    return client.post(LOGIN, json={"email": email, "password": password})


def test_login_is_rate_limited_after_max_failures_then_recovers(
    limited: tuple[TestClient, FakeClock],
) -> None:
    client, clock = limited
    for _ in range(3):
        assert _login(client).status_code == 401

    blocked = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == {
        "code": "rate_limited",
        "message": "Too many login attempts. Please try again in a few minutes.",
    }
    retry_after = int(blocked.headers["retry-after"])
    assert 1 <= retry_after <= 60
    assert client.get(ME).status_code == 401  # the correct password was not accepted

    clock.advance(retry_after - 1)
    assert (
        client.post(
            LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD}
        ).status_code
        == 429
    )

    clock.advance(1)
    ok = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert ok.status_code == 200
    assert client.get(ME).status_code == 200


def test_successful_login_resets_the_email_counter(
    limited: tuple[TestClient, FakeClock], fastapi_app: FastAPI, db_session: Session
) -> None:
    client, _clock = limited
    limiter = rate_limiters(fastapi_app).login
    for _ in range(2):
        assert _login(client).status_code == 401  # email=2, ip=2
    ok = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert ok.status_code == 200  # email counter cleared, ip counter untouched
    assert limiter.count(db_session, "email:ana@example.com") == 0
    assert limiter.count(db_session, "ip:testclient") == 2  # the success gave its slot back
    assert limiter.check(db_session, "ip:testclient") is None  # two failures: not yet blocked

    # Isolate the email counter from the IP counter for the rest of the test.
    limiter.reset(db_session, "ip:testclient")
    # Without the reset on success this third failure would already be blocked (2 + 1 >= 3).
    assert _login(client).status_code == 401
    assert _login(client).status_code == 401
    assert _login(client).status_code == 401
    assert _login(client).status_code == 429


def test_successful_login_does_not_reset_the_ip_counter(
    limited: tuple[TestClient, FakeClock],
) -> None:
    client, clock = limited
    for _ in range(2):
        assert _login(client).status_code == 401  # ip=2
    assert (
        client.post(
            LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD}
        ).status_code
        == 200
    )
    assert _login(client, email="someone-else@example.com").status_code == 401  # ip=3
    assert _login(client, email="third@example.com").status_code == 429
    clock.advance(61)
    assert _login(client, email="third@example.com").status_code == 401


def test_rate_limit_applies_per_email_and_per_client_ip(
    limited: tuple[TestClient, FakeClock],
) -> None:
    client, clock = limited
    # Different (unknown) emails from the same client IP share the IP bucket.
    for i in range(3):
        assert _login(client, email=f"user{i}@example.com").status_code == 401
    res = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert res.status_code == 429
    clock.advance(61)
    assert (
        client.post(
            LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD}
        ).status_code
        == 200
    )


def test_database_rate_limiter_sliding_window_unit(db_session: Session) -> None:
    clock = FakeClock()
    limiter = DatabaseRateLimiter.single("unit", 2, 10, pepper=b"unit-test-pepper", clock=clock)
    assert limiter.check(db_session, "k") is None
    limiter.hit(db_session, "k")
    assert limiter.check(db_session, "k") is None
    clock.advance(4)
    limiter.hit(db_session, "k")
    assert limiter.check(db_session, "k") == 6  # oldest at t=0 expires at t=10; now t=4
    assert limiter.check(db_session, "other") is None
    clock.advance(6)
    assert limiter.check(db_session, "k") is None  # first event aged out of the window
    limiter.hit(db_session, "k")
    assert limiter.check(db_session, "k") == 4
    limiter.reset(db_session, "k")
    assert limiter.check(db_session, "k") is None
    with pytest.raises(ValueError, match="max_attempts"):
        DatabaseRateLimiter.single("unit", 0, 10, pepper=b"p")
    with pytest.raises(ValueError, match="window"):
        DatabaseRateLimiter("unit", [Window(1, 0)], pepper=b"p")
