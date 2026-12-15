"""Auth edge cases not covered by `test_auth.py` (docs/API.md "Authentication" / "Auth
endpoints", AC1.1, AC1.2, "no PII in logs", "UserOut never contains secrets").

Every clock is injected; no test depends on the wall-clock date.
"""

import logging
import traceback
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.rate_limit import DatabaseRateLimiter
from app.core.security import JWT_ALGORITHM, create_access_token, hash_password
from app.db.models import User
from tests.conftest import (
    DEFAULT_PASSWORD,
    FakeClock,
    make_client,
    rate_limiters,
    signup,
    signup_payload,
)

SIGNUP = "/api/v1/auth/signup"
LOGIN = "/api/v1/auth/login"
LOGOUT_ALL = "/api/v1/auth/logout-all"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
ME = "/api/v1/auth/me"

NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}


@pytest.fixture()
def settings() -> Settings:
    return get_settings()


def _login(client: TestClient, email: str = "ana@example.com", password: str = "wrong") -> Any:
    return client.post(LOGIN, json={"email": email, "password": password})


def _only_user(db: Session) -> User:
    user = db.scalar(select(User))
    assert user is not None
    return user


# --- cookies ---------------------------------------------------------------------------------


def test_login_sets_cookie_with_the_documented_attributes(
    fastapi_app: FastAPI, settings: Settings
) -> None:
    """docs/API.md lists the cookie attributes once; login must set the same ones as signup."""
    with make_client(fastapi_app) as first:
        assert signup(first).status_code == 201
    with make_client(fastapi_app) as second:
        res = _login(second, password=DEFAULT_PASSWORD)
        assert res.status_code == 200, res.text
        cookie = res.headers["set-cookie"].lower()
        assert cookie.startswith(f"{settings.cookie_name}=")
        assert "httponly" in cookie
        assert "secure" in cookie
        assert "samesite=lax" in cookie
        assert "path=/" in cookie
        assert f"max-age={settings.jwt_expire_minutes * 60}" in cookie
        assert "expires=" not in cookie or "max-age=" in cookie
        assert second.get(ME).status_code == 200


def test_duplicate_signup_sets_no_cookie_and_keeps_the_first_login(client: TestClient) -> None:
    first = signup(client, verify=False).json()
    res = signup(client, display_name="Impostor")
    assert res.status_code == 409
    assert "set-cookie" not in res.headers
    assert client.get(ME).json() == first  # still the original account


# --- signup validation boundaries ------------------------------------------------------------


def test_signup_email_with_surrounding_whitespace_and_uppercase(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as first:
        res = signup(first, email="  Zed.Q@Example.COM  ")
        assert res.status_code == 201, res.text
        assert res.json()["user"]["email"] == "zed.q@example.com"
    with make_client(fastapi_app) as second:
        assert (
            _login(second, email="ZED.Q@EXAMPLE.COM", password=DEFAULT_PASSWORD).status_code == 200
        )
        assert (
            _login(second, email=" zed.q@example.com ", password=DEFAULT_PASSWORD).status_code
            == 200
        )
    with make_client(fastapi_app) as third:
        assert signup(third, email="zed.q@example.com").status_code == 409


@pytest.mark.parametrize(
    ("length", "expected_status"),
    [(7, 422), (8, 201), (128, 201), (129, 422)],
)
def test_password_length_boundaries(
    fastapi_app: FastAPI, length: int, expected_status: int
) -> None:
    password = "p" * length
    with make_client(fastapi_app) as client:
        res = signup(client, email=f"len{length}@example.com", password=password)
        assert res.status_code == expected_status, res.text
        if expected_status == 201:
            assert client.get(ME).status_code == 200
            with make_client(fastapi_app) as again:
                ok = _login(again, email=f"len{length}@example.com", password=password)
                assert ok.status_code == 200
        else:
            assert isinstance(res.json()["detail"], list)
            assert "set-cookie" not in res.headers


@pytest.mark.parametrize("display_name", ["", "   ", "\t\n", "x" * 81])
def test_display_name_blank_or_too_long_is_422(client: TestClient, display_name: str) -> None:
    res = signup(client, display_name=display_name)
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    assert client.get(ME).status_code == 401


def test_display_name_is_stripped_and_80_chars_is_accepted(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as client:
        res = signup(client, display_name="  Ana  ")
        assert res.status_code == 201
        assert res.json()["athlete"]["display_name"] == "Ana"
    with make_client(fastapi_app) as client:
        res = signup(client, email="long@example.com", display_name="n" * 80)
        assert res.status_code == 201
        assert res.json()["athlete"]["display_name"] == "n" * 80


@pytest.mark.parametrize(
    ("timezone", "expected_status"),
    [
        ("Europe/Zagreb", 201),
        ("America/Argentina/Buenos_Aires", 201),
        ("UTC", 201),
        ("Mars/Olympus", 422),
        ("", 422),
        ("Europe/Zagreb ", 422),
    ],
)
def test_timezone_must_be_an_iana_name(
    client: TestClient, timezone: str, expected_status: int
) -> None:
    res = signup(client, timezone=timezone)
    assert res.status_code == expected_status, res.text
    if expected_status == 201:
        assert res.json()["athlete"]["timezone"] == timezone
    else:
        assert isinstance(res.json()["detail"], list)


def test_timezone_defaults_to_utc(client: TestClient) -> None:
    payload = signup_payload()
    del payload["timezone"]
    res = client.post(SIGNUP, json=payload)
    assert res.status_code == 201, res.text
    assert res.json()["athlete"]["timezone"] == "UTC"


# --- AC1.2: leap-day birthday through the API ------------------------------------------------


@pytest.mark.parametrize(
    ("now_utc", "expected_status", "expected_is_minor"),
    [
        (datetime(2025, 2, 28, 12, 0, tzinfo=UTC), 403, None),  # day before the 13th "birthday"
        (datetime(2025, 3, 1, 12, 0, tzinfo=UTC), 201, True),  # 13 (non-leap year rolls to Mar 1)
        (datetime(2028, 2, 29, 12, 0, tzinfo=UTC), 201, True),  # 16th birthday on a real Feb 29
        (datetime(2030, 2, 28, 12, 0, tzinfo=UTC), 201, True),  # still 17
        (datetime(2030, 3, 1, 12, 0, tzinfo=UTC), 201, False),  # 18
    ],
)
def test_leap_day_date_of_birth_age_boundaries(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    now_utc: datetime,
    expected_status: int,
    expected_is_minor: bool | None,
) -> None:
    monkeypatch.setattr("app.services.auth.utcnow", lambda: now_utc)
    res = signup(client, date_of_birth="2012-02-29", timezone="UTC")
    assert res.status_code == expected_status, res.text
    if expected_status == 201:
        assert res.json()["athlete"]["is_minor"] is expected_is_minor
        assert res.json()["athlete"]["date_of_birth"] == "2012-02-29"
    else:
        assert res.json()["detail"]["code"] == "signup_under_13"


def test_future_date_of_birth_is_a_validation_error(
    client: TestClient, db_session: Session
) -> None:
    """docs/API.md: a future `date_of_birth` is a `422` validation error, not `signup_under_13`
    (a negative age is not "under 13", and that message would mislead). It is rejected by the
    DTO, so the service clock is irrelevant; the far-future date never becomes "today". Nothing
    is stored and the entry is `{loc, msg, type}` only."""
    res = signup(client, date_of_birth="2999-01-01")
    assert res.status_code == 422, res.text
    entries = res.json()["detail"]
    assert isinstance(entries, list) and len(entries) == 1
    (entry,) = entries
    assert set(entry) == {"loc", "msg", "type"}
    assert entry["loc"] == ["body", "date_of_birth"]
    assert "date_of_birth cannot be in the future" in entry["msg"]
    assert "set-cookie" not in res.headers
    assert client.get(ME).status_code == 401
    assert db_session.scalar(select(User)) is None


# --- token_version -------------------------------------------------------------------------


def test_logout_all_twice_then_login_again_and_token_version_counts_each(
    fastapi_app: FastAPI, settings: Settings, db_session: Session
) -> None:
    with make_client(fastapi_app) as phone, make_client(fastapi_app) as laptop:
        signup(phone)
        assert _login(laptop, password=DEFAULT_PASSWORD).status_code == 200
        first_laptop_token = laptop.cookies.get(settings.cookie_name)

        assert phone.post(LOGOUT_ALL).status_code == 204
        assert phone.get(ME).status_code == 401
        assert laptop.get(ME).status_code == 401  # every device
        db_session.expire_all()
        assert _only_user(db_session).token_version == 1

        # Logging in again works and issues a token carrying the new version.
        assert _login(laptop, password=DEFAULT_PASSWORD).status_code == 200
        assert laptop.get(ME).status_code == 200
        assert laptop.cookies.get(settings.cookie_name) != first_laptop_token

        assert laptop.post(LOGOUT_ALL).status_code == 204
        assert laptop.get(ME).status_code == 401
        db_session.expire_all()
        assert _only_user(db_session).token_version == 2

        # Tokens from both earlier generations are dead.
        assert first_laptop_token is not None
        laptop.cookies.set(settings.cookie_name, first_laptop_token)
        assert laptop.get(ME).status_code == 401
        laptop.cookies.clear()  # drop the hand-set cookie before the next login sets its own
        assert _login(laptop, password=DEFAULT_PASSWORD).status_code == 200
        assert laptop.get(ME).status_code == 200


# --- JWT claim edge cases ------------------------------------------------------------------


def _claims(user: User, **overrides: Any) -> dict[str, Any]:
    issued = datetime.now(UTC)
    base: dict[str, Any] = {
        "sub": str(user.id),
        "tv": user.token_version,
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(minutes=5)).timestamp()),
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not ...}


def _encode(claims: dict[str, Any], settings: Settings) -> str:
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


@pytest.mark.parametrize(
    "mutation",
    [
        {"sub": "not-a-uuid"},
        {"sub": 12345},
        {"sub": ...},  # missing
        {"tv": ...},  # missing
        {"tv": "0"},
        {"tv": True},
        {"tv": None},
        {"iat": ...},  # missing
        {"exp": ...},  # missing
    ],
    ids=[
        "sub-not-uuid",
        "sub-int",
        "sub-missing",
        "tv-missing",
        "tv-string",
        "tv-bool",
        "tv-null",
        "iat-missing",
        "exp-missing",
    ],
)
def test_tokens_with_malformed_claims_are_401(
    client: TestClient, settings: Settings, db_session: Session, mutation: dict[str, Any]
) -> None:
    signup(client)
    user = _only_user(db_session)
    # Sanity: a hand-built token with correct claims is accepted, so a 401 below is the claim.
    client.cookies.set(settings.cookie_name, _encode(_claims(user), settings))
    assert client.get(ME).status_code == 200

    client.cookies.set(settings.cookie_name, _encode(_claims(user, **mutation), settings))
    res = client.get(ME)
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED


def test_unsigned_none_algorithm_token_is_401(
    client: TestClient, settings: Settings, db_session: Session
) -> None:
    signup(client)
    user = _only_user(db_session)
    unsigned = jwt.encode(_claims(user), None, algorithm="none")
    client.cookies.set(settings.cookie_name, unsigned)
    res = client.get(ME)
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED


def test_expiry_boundary_via_injected_issue_time(
    client: TestClient, settings: Settings, db_session: Session
) -> None:
    """`exp` = issue time + JWT_EXPIRE_MINUTES. Issue times are injected so that the token is
    about to expire (valid), expired one second ago (401) or expires exactly now (401: PyJWT
    treats `exp <= now` as expired, and time only moves forward)."""
    signup(client)
    user = _only_user(db_session)
    lifetime = timedelta(minutes=settings.jwt_expire_minutes)
    real_now = datetime.now(UTC)

    about_to_expire = create_access_token(
        user.id, user.token_version, settings, now=real_now - lifetime + timedelta(seconds=30)
    )
    client.cookies.set(settings.cookie_name, about_to_expire)
    assert client.get(ME).status_code == 200

    expired_a_second_ago = create_access_token(
        user.id, user.token_version, settings, now=real_now - lifetime - timedelta(seconds=1)
    )
    client.cookies.set(settings.cookie_name, expired_a_second_ago)
    assert client.get(ME).status_code == 401

    expires_now = create_access_token(
        user.id, user.token_version, settings, now=real_now - lifetime
    )
    client.cookies.set(settings.cookie_name, expires_now)
    assert client.get(ME).status_code == 401


# --- rate limiting ----------------------------------------------------------------------------


@pytest.fixture()
def limited_client(fastapi_app: FastAPI) -> Iterator[tuple[TestClient, DatabaseRateLimiter]]:
    limiters = rate_limiters(fastapi_app)
    limiter = limiters.login.replace(max_attempts=3, window_seconds=60, clock=FakeClock())
    limiters.login = limiter
    with make_client(fastapi_app) as c:
        signup(c)
        signup(c, email="bo@example.com", display_name="Bo")
        c.post("/api/v1/auth/logout")
        yield c, limiter


def test_email_rate_limit_keys_are_independent(
    limited_client: tuple[TestClient, DatabaseRateLimiter], db_session: Session
) -> None:
    """Blocking email A must not block email B; only the shared IP bucket can do that."""
    client, limiter = limited_client
    for _ in range(3):
        assert _login(client, email="ana@example.com").status_code == 401
    blocked = _login(client, email="ana@example.com", password=DEFAULT_PASSWORD)
    assert blocked.status_code == 429
    retry_after = blocked.headers["retry-after"]
    assert retry_after.isdigit() and int(retry_after) >= 1

    # The IP bucket filled up at the same time (same limit); isolate the per-email question.
    limiter.reset(db_session, "ip:testclient")
    assert _login(client, email="ana@example.com", password=DEFAULT_PASSWORD).status_code == 429
    assert _login(client, email="bo@example.com").status_code == 401  # B is not blocked
    assert _login(client, email="bo@example.com", password=DEFAULT_PASSWORD).status_code == 200
    assert client.get(ME).json()["user"]["email"] == "bo@example.com"
    assert limiter.check(db_session, "email:ana@example.com") is not None
    assert limiter.check(db_session, "email:bo@example.com") is None


def test_rate_limited_response_has_no_cookie_and_records_nothing_new(
    limited_client: tuple[TestClient, DatabaseRateLimiter], db_session: Session
) -> None:
    client, limiter = limited_client
    for _ in range(3):
        _login(client)
    before = limiter.count(db_session, "email:ana@example.com")
    assert before == 3
    res = _login(client, password=DEFAULT_PASSWORD)
    assert res.status_code == 429
    assert "set-cookie" not in res.headers
    assert res.json()["detail"]["code"] == "rate_limited"
    assert limiter.count(db_session, "email:ana@example.com") == before  # a 429 counts nothing
    assert limiter.count(db_session, "ip:testclient") == 3


# --- no surface exposes other athletes ---------------------------------------------------------


PHASE_1_ROUTES: set[tuple[str, str]] = {
    ("GET", "/health"),
    ("GET", "/api/v1/health"),  # LR3: the same liveness check under the API base path
    ("POST", "/api/v1/load/preview"),
    ("POST", "/api/v1/auth/signup"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/logout-all"),
    ("POST", "/api/v1/auth/change-password"),
    ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/sessions/parse"),
    ("POST", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions/{session_id}"),
    ("PATCH", "/api/v1/sessions/{session_id}/activities/{position}"),
    # Phase 2 T1: session-level corrections (docs/API.md "PATCH /sessions/{id}"). Still no
    # route lists or exposes users or athletes.
    ("PATCH", "/api/v1/sessions/{session_id}"),
    ("DELETE", "/api/v1/sessions/{session_id}"),
    # Phase 2 T3: load estimates and the KB picker (docs/API.md "Load endpoints (Phase 2)").
    # All four require auth and operate on the calling athlete's own rows only; the KB list is
    # static per deployment and contains no athlete data.
    ("GET", "/api/v1/load/weekly"),
    ("GET", "/api/v1/load/sessions/{session_id}"),
    ("POST", "/api/v1/load/recompute"),
    ("GET", "/api/v1/kb/activities"),
    ("GET", "/api/v1/kb/structures"),  # KB 0.6.0: the structure catalogue
    # Pre-launch: the landing page's early-access waitlist (docs/API.md "Waitlist").
    # Unauthenticated by design; it stores an email and an age self-declaration only, has no
    # foreign keys and is never joined to users or athletes.
    ("POST", "/api/v1/waitlist"),
    # Phase 3 T1: personal vocabulary, daily wellness check-ins and soreness/pain entries
    # (docs/API.md "Vocabulary", "Wellness", "Soreness and pain"). All nine require auth and
    # read or write the calling athlete's own rows only (another athlete's row is a 404).
    # Wellness and soreness are `SENSITIVE_CATEGORIES` in `app/core/sharing.py`: no route
    # exposes them to anyone but the owner, and Phase 5 must require an explicit grant.
    ("GET", "/api/v1/vocabulary"),
    ("POST", "/api/v1/vocabulary"),
    ("DELETE", "/api/v1/vocabulary/{entry_id}"),
    ("PUT", "/api/v1/wellness/{date}"),
    ("GET", "/api/v1/wellness"),
    ("DELETE", "/api/v1/wellness/{date}"),
    # 2026-12-02: rest days (the caller's own rows only; no list of people)
    ("PUT", "/api/v1/rest-days/{date}"),
    ("GET", "/api/v1/rest-days"),
    ("DELETE", "/api/v1/rest-days/{date}"),
    ("POST", "/api/v1/soreness"),
    ("GET", "/api/v1/soreness"),
    ("DELETE", "/api/v1/soreness/{entry_id}"),
    # Health log (medical and biomechanics review 2026-12-04, migration 0028; docs/API.md
    # "Soreness and pain", "Illness notes", "Health problems", "Measurements", "Safety notes").
    # All require auth. The option lists and the two safety notes are static and hold no athlete
    # data; every other route reads or writes the calling athlete's own rows only (another
    # athlete's row is a 404). Illness notes, health problems and measurements are owner-only
    # (`OWNER_ONLY_TABLES`): none has a shared counterpart.
    ("GET", "/api/v1/soreness/areas"),
    ("GET", "/api/v1/safety-info"),
    ("GET", "/api/v1/illness-log/options"),
    ("POST", "/api/v1/illness-log"),
    ("GET", "/api/v1/illness-log"),
    ("PUT", "/api/v1/illness-log/{entry_id}"),
    ("DELETE", "/api/v1/illness-log/{entry_id}"),
    ("POST", "/api/v1/health-problems"),
    ("GET", "/api/v1/health-problems"),
    ("GET", "/api/v1/health-problems/{problem_id}"),
    ("PUT", "/api/v1/health-problems/{problem_id}"),
    ("DELETE", "/api/v1/health-problems/{problem_id}"),
    ("GET", "/api/v1/measurements/kinds"),
    ("POST", "/api/v1/measurements"),
    ("GET", "/api/v1/measurements"),
    ("PUT", "/api/v1/measurements/{measurement_id}"),
    ("DELETE", "/api/v1/measurements/{measurement_id}"),
    # Phase 3 T4: the weekly narrative (docs/API.md "Weekly report (Phase 3)"). Both require
    # auth and cite only the calling athlete's own sessions of that week.
    ("GET", "/api/v1/reports/weekly"),
    ("POST", "/api/v1/reports/weekly/regenerate"),
    # Phase 4 T3: matches, tournaments with the deterministic brief, equipment (docs/API.md
    # "Matches", "Tournaments and brief", "Equipment"). All require auth and read or write the
    # calling athlete's own rows only (another athlete's row is a 404). Matches and
    # tournaments are the `matches` category, equipment is `training` (`app/core/sharing.py`).
    ("POST", "/api/v1/sessions/{session_id}/matches"),
    ("PATCH", "/api/v1/matches/{match_id}"),
    ("DELETE", "/api/v1/matches/{match_id}"),
    ("POST", "/api/v1/tournaments"),
    ("GET", "/api/v1/tournaments"),
    ("GET", "/api/v1/tournaments/{tournament_id}"),
    ("PATCH", "/api/v1/tournaments/{tournament_id}"),
    ("DELETE", "/api/v1/tournaments/{tournament_id}"),
    ("POST", "/api/v1/equipment"),
    ("GET", "/api/v1/equipment"),
    ("GET", "/api/v1/equipment/{equipment_id}"),
    ("PATCH", "/api/v1/equipment/{equipment_id}"),
    ("DELETE", "/api/v1/equipment/{equipment_id}"),
    ("POST", "/api/v1/equipment/{equipment_id}/events"),
    ("DELETE", "/api/v1/equipment/events/{event_id}"),
    # Phase 4 T3b: the caller sets or clears their own handedness (docs/API.md
    # "PATCH /auth/profile"). Returns the caller's own AuthResponse only; no other athlete.
    ("PATCH", "/api/v1/auth/profile"),
    # Phase 5 T1: sharing (docs/API.md "Sharing (Phase 5)", "Guardian links", "Access log").
    # The owner manages only their own grants, invites, links and access log.
    ("GET", "/api/v1/sharing/grants"),
    ("POST", "/api/v1/sharing/grants"),
    ("PATCH", "/api/v1/sharing/grants/{grant_id}"),
    ("POST", "/api/v1/sharing/grants/{grant_id}/revoke"),
    ("GET", "/api/v1/sharing/summary"),
    ("GET", "/api/v1/sharing/access-log"),
    ("POST", "/api/v1/sharing/guardian-invites"),
    ("GET", "/api/v1/sharing/guardian-links"),
    ("POST", "/api/v1/sharing/guardian-links/{link_id}/accept"),
    ("POST", "/api/v1/sharing/guardian-links/{link_id}/cancel"),
    # Launch final L3: the grantee's side of a grant. Lists only invitations addressed to the
    # caller (verified email), with the inviting athlete's display name and nothing else.
    ("GET", "/api/v1/sharing/invitations"),
    ("POST", "/api/v1/sharing/invitations/{grant_id}/accept"),
    ("POST", "/api/v1/sharing/invitations/{grant_id}/decline"),
    # Guardian side: act only on minors linked through an ACTIVE link; no grant creation.
    ("POST", "/api/v1/guardian/redeem"),
    ("GET", "/api/v1/guardian/minors"),
    ("GET", "/api/v1/guardian/minors/{minor_id}/proposals"),
    ("POST", "/api/v1/guardian/grants/{grant_id}/approve"),
    ("POST", "/api/v1/guardian/grants/{grant_id}/revoke"),
    ("POST", "/api/v1/guardian/links/{link_id}/cancel"),
    # Shared reads: every one goes through `app.core.permissions.authorize` (404 on denial,
    # access-log row on every allowed read). These are the only paths naming "athletes".
    ("GET", "/api/v1/shared/athletes"),
    ("GET", "/api/v1/shared/athletes/{athlete_id}/sessions"),
    ("GET", "/api/v1/shared/athletes/{athlete_id}/load/weekly"),
    ("GET", "/api/v1/shared/athletes/{athlete_id}/wellness"),
    ("GET", "/api/v1/shared/athletes/{athlete_id}/soreness"),
    ("GET", "/api/v1/shared/athletes/{athlete_id}/matches"),
    # Phase 5 T3: planning and the coach digest (docs/API.md "Planning (Phase 5)", "Coach
    # digest"). Coach-side routes act only through `authorize_proposal` / `authorize` (404 on
    # denial, logged); athlete-side routes act on the caller's own planned sessions only. No
    # route lists athletes; a coach names athletes only by the ids that granted them access.
    ("POST", "/api/v1/planning/groups"),
    ("GET", "/api/v1/planning/groups"),
    ("POST", "/api/v1/planning/groups/{group_id}/withdraw"),
    ("POST", "/api/v1/planning/plans"),
    ("GET", "/api/v1/planning/plans"),
    ("GET", "/api/v1/planning/proposals"),
    ("POST", "/api/v1/planning/proposals/{plan_id}/accept"),
    ("POST", "/api/v1/planning/proposals/{plan_id}/decline"),
    ("GET", "/api/v1/planning/proposals/{plan_id}/comparison"),
    ("GET", "/api/v1/coach/digest"),
    # Phase 6 T1: the caller's own export and the caller's own account deletion (docs/API.md
    # "Account"). Neither takes a user or athlete id: no route exports or deletes another
    # person's account.
    ("GET", "/api/v1/account/export"),
    ("POST", "/api/v1/account/delete"),
    # Phase 6 T4: the caller's own imports, reconciliation, recovery, analyses and Ask Zamor
    # (docs/API.md "Imports", "Reconciliation", "Recovery", "Insights", "Ask Zamor"). None takes
    # a user or athlete id; none has a shared counterpart.
    ("POST", "/api/v1/imports/apple-health"),
    # Launch final L4: the status of the caller's own background import (another's is a 404).
    ("GET", "/api/v1/imports/jobs/{job_id}"),
    ("POST", "/api/v1/imports/batch"),
    ("GET", "/api/v1/imports/workouts"),
    ("POST", "/api/v1/imports/workouts/{workout_id}/link"),
    ("POST", "/api/v1/imports/workouts/{workout_id}/unlink"),
    ("POST", "/api/v1/imports/workouts/{workout_id}/add"),
    ("POST", "/api/v1/imports/workouts/{workout_id}/ignore"),
    ("POST", "/api/v1/imports/workouts/{workout_id}/restore"),
    ("DELETE", "/api/v1/imports/workouts/{workout_id}"),
    ("GET", "/api/v1/recovery"),
    ("DELETE", "/api/v1/recovery"),
    ("GET", "/api/v1/insights/associations"),
    ("GET", "/api/v1/coach-qa/status"),
    ("PUT", "/api/v1/coach-qa/opt-in"),
    ("POST", "/api/v1/coach-qa/ask"),
    # Integrations J2 (docs/API.md "Connections", docs/INTEGRATIONS.md): the caller's own
    # provider connections, keyed by provider name only. The WHOOP webhook takes no cookie and
    # no id from the path: it is authenticated by its signature and routed by the provider's
    # user id to an active connection.
    ("GET", "/api/v1/connections"),
    ("POST", "/api/v1/connections/{provider}/start"),
    ("GET", "/api/v1/connections/{provider}/callback"),
    ("POST", "/api/v1/connections/{provider}/sync"),
    ("DELETE", "/api/v1/connections/{provider}"),
    ("POST", "/api/v1/webhooks/whoop"),
    # Integrations J3: Garmin push / ping notifications. Unauthenticated by design (no cookie;
    # Garmin does not sign): the path secret (GARMIN_WEBHOOK_PATH_SECRET, constant-time, 404
    # otherwise) authenticates Garmin, and every item's userId must map to a connection.
    # It lists nothing and returns an empty 200 (test_connections_garmin_api.py).
    ("POST", "/api/v1/webhooks/garmin/{secret}"),
    # Launch final L1: email verification, password reset and email change act on the caller's
    # own account (or the account a single-use emailed token names); none lists or returns
    # another person. The legal documents are public and person-free.
    ("POST", "/api/v1/auth/verify-email"),
    ("POST", "/api/v1/auth/resend-verification"),
    ("POST", "/api/v1/auth/password-reset/request"),
    ("POST", "/api/v1/auth/password-reset/confirm"),
    ("POST", "/api/v1/auth/change-email"),
    ("POST", "/api/v1/auth/confirm-email-change"),
    ("GET", "/api/v1/legal"),
    ("GET", "/api/v1/legal/{kind}"),
    # Phase 7b T2 (docs/API.md "Organizations and teams (Phase 7b)"): team structure only, no
    # path names a user or an athlete and none lists athletes.
    ("POST", "/api/v1/organizations"),
    ("GET", "/api/v1/organizations"),
    ("POST", "/api/v1/organizations/{org_id}/teams"),
    ("GET", "/api/v1/teams"),
    ("GET", "/api/v1/teams/{team_id}"),
    ("POST", "/api/v1/teams/{team_id}/seasons"),
    ("GET", "/api/v1/teams/{team_id}/seasons"),
    ("GET", "/api/v1/teams/{team_id}/members"),
    ("POST", "/api/v1/teams/{team_id}/invitations"),
    ("GET", "/api/v1/teams/{team_id}/invitations"),
    ("POST", "/api/v1/teams/{team_id}/invitations/{invitation_id}/withdraw"),
    ("GET", "/api/v1/memberships/invitations"),
    ("POST", "/api/v1/memberships/invitations/{invitation_id}/accept"),
    ("POST", "/api/v1/memberships/invitations/{invitation_id}/decline"),
    ("GET", "/api/v1/memberships"),
    ("POST", "/api/v1/memberships/{membership_id}/suspend"),
    ("POST", "/api/v1/memberships/{membership_id}/reinstate"),
    ("POST", "/api/v1/memberships/{membership_id}/end"),
    ("GET", "/api/v1/memberships/transition-reports"),
    ("GET", "/api/v1/memberships/transition-reports/{membership_id}"),
    # Phase 7b T3 (docs/API.md "Records (Phase 7b)"): the athlete is a query parameter, never a
    # path segment; every read is gated by `app.services.records`.
    ("GET", "/api/v1/records/capabilities"),
    ("GET", "/api/v1/records/restriction-summaries/received"),
    ("GET", "/api/v1/records/restriction-summaries/recipient-options"),
    ("POST", "/api/v1/records"),
    ("GET", "/api/v1/records"),
    ("GET", "/api/v1/records/{record_id}"),
    ("GET", "/api/v1/records/{record_id}/versions"),
    ("POST", "/api/v1/records/{record_id}/revisions"),
    ("GET", "/api/v1/records/{record_id}/share-preview"),
    ("POST", "/api/v1/records/{record_id}/approve"),
    ("POST", "/api/v1/records/{record_id}/archive"),
    ("DELETE", "/api/v1/records/{record_id}"),
    ("DELETE", "/api/v1/records/{record_id}/lineage"),
}

SHARED_PREFIX = "/api/v1/shared/athletes"


def _collect_refs(node: Any, refs: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                refs.add(value.rsplit("/", 1)[-1])
            _collect_refs(value, refs)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, refs)


def test_no_route_lists_users_or_athletes(client: TestClient) -> None:
    """No route lists users, and the only route that lists athletes is the Phase 5
    `GET /shared/athletes` (docs/API.md "Shared reads").

    Before Phase 5 the assertion was "no path names an athlete at all". Phase 5 adds sharing, so
    it is revisited precisely rather than dropped: the only paths naming athletes are under
    `/api/v1/shared/athletes`, and the listing there returns only athletes who currently grant
    the caller something (behaviour proven in `test_permissions.py`, e.g.
    `test_shared_athletes_lists_exactly_the_athletes_who_granted_me`). Its item schema carries
    a display name and the grant, never a date of birth, email or the `AthleteOut` profile;
    only `/auth/*` routes return a profile (the caller's own)."""
    spec = client.get("/openapi.json").json()
    routes = {
        (method.upper(), path)
        for path, operations in spec["paths"].items()
        for method in operations
    }
    assert routes == PHASE_1_ROUTES
    for _, path in routes:
        assert "user" not in path
        if "athlete" in path:
            assert path.startswith(SHARED_PREFIX), path
    listing = {path for _, path in routes if path.rstrip("/").endswith("athletes")}
    assert listing == {SHARED_PREFIX}

    schemas = spec["components"]["schemas"]
    referencing_athlete_out = {
        name for name, schema in schemas.items() if "AthleteOut" in _refs_of(schema)
    }
    assert referencing_athlete_out == {"AuthResponse"}
    for path, operations in spec["paths"].items():
        for method, operation in operations.items():
            refs: set[str] = set()
            _collect_refs(operation.get("responses", {}), refs)
            if "AuthResponse" in refs:
                assert path.startswith("/api/v1/auth/"), (method, path)
    shared_item = set(schemas["SharedAthleteOut"]["properties"])
    assert shared_item == {
        "athlete_id",
        "display_name",
        "grant_id",
        "role",
        "categories",
        "ends_at",
        "is_minor",
        "team_id",  # Phase 7b: the grant's team scope, null for a personal grant
    }


def _refs_of(schema: dict[str, Any]) -> set[str]:
    refs: set[str] = set()
    _collect_refs(schema, refs)
    return refs


# --- secrets never leave the server ----------------------------------------------------------


LINK_TOKEN_BODIES = {
    ("VerifyEmailRequest", "token"),
    ("PasswordResetConfirm", "token"),
    ("ConfirmEmailChangeRequest", "token"),
}


def _property_names(spec: dict[str, Any]) -> dict[str, set[str]]:
    return {
        name: set(schema.get("properties", {}))
        for name, schema in spec["components"]["schemas"].items()
    }


def test_openapi_schemas_never_expose_password_hash_or_token_version(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    properties = _property_names(spec)
    for schema_name, names in properties.items():
        for name in names:
            assert "password_hash" not in name and "token_version" not in name, (
                schema_name,
                name,
            )
            assert "hash" not in name.lower(), (schema_name, name)
            if "token" in name.lower():
                # Launch final: only the request bodies that carry an emailed link's token
                # (submitted by its holder) have one; no response model ever does.
                assert (schema_name, name) in LINK_TOKEN_BODIES, (schema_name, name)
    # Plain `password` fields exist only on the request bodies (Phase 6 adds the account
    # deletion's password re-entry), never on a response model.
    with_password = {
        schema for schema, names in properties.items() if any("password" in n for n in names)
    }
    assert with_password == {
        "SignupRequest",
        "LoginRequest",
        "ChangePasswordRequest",
        "AccountDeleteRequest",
        # Launch final: request bodies of password reset and email change.
        "PasswordResetConfirm",
        "ChangeEmailRequest",
    }
    # Phase 7b: `primary_use` (athlete / staff / guardian) is the only addition.
    assert properties["UserOut"] == {
        "id",
        "email",
        "created_at",
        "email_verified",
        "primary_use",
    }
    assert "is_active" not in properties["UserOut"]


@pytest.mark.parametrize(
    ("path", "body", "secret", "needs_auth"),
    [
        (SIGNUP, {"password": "Zq7!pXw-correct horse"}, "Zq7!pXw-correct horse", False),
        (SIGNUP, signup_payload(password="Zq7!pXw"), "Zq7!pXw", False),
        (SIGNUP, signup_payload(password="Q" * 129), "Q" * 129, False),
        (LOGIN, {"password": "Zq7!pXw-correct horse"}, "Zq7!pXw-correct horse", False),
        (LOGIN, {"email": "ana@example.com", "password": "Q" * 129}, "Q" * 129, False),
        (CHANGE_PASSWORD, {"new_password": "Zq7!pXw-brand new"}, "Zq7!pXw-brand new", True),
        (
            CHANGE_PASSWORD,
            {"current_password": DEFAULT_PASSWORD, "new_password": "Zq7!pXw"},
            "Zq7!pXw",
            True,
        ),
        # Launch final: password reset and email change bodies.
        (
            "/api/v1/auth/password-reset/confirm",
            {"token": "t" * 43, "new_password": "Zq7!pXw"},
            "Zq7!pXw",
            False,
        ),
        (
            "/api/v1/auth/change-email",
            {"new_email": "not-an-email", "password": "Zq7!pXw-secret"},
            "Zq7!pXw-secret",
            True,
        ),
    ],
    ids=[
        "signup-missing-email",
        "signup-password-too-short",
        "signup-password-too-long",
        "login-missing-email",
        "login-password-too-long",
        "change-password-missing-current",
        "change-password-new-too-short",
        "reset-confirm-new-too-short",
        "change-email-bad-address",
    ],
)
def test_validation_errors_never_echo_a_submitted_password(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
    path: str,
    body: dict[str, Any],
    secret: str,
    needs_auth: bool,
) -> None:
    """docs/API.md: the password "is never returned, stored in plain text, or written to any
    log", and 422 entries are `{loc, msg, type}`. A validation error must not bounce the
    submitted password back in the response body (FastAPI's default `input` echo does)."""
    if needs_auth:
        assert signup(client).status_code == 201
    with caplog.at_level(logging.DEBUG):
        res = client.post(path, json=body)
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)
    assert secret not in res.text
    assert secret not in caplog.text


def test_logs_never_contain_profile_fields_or_credentials(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """docs/API.md "Logging": ids, status codes, latencies and error codes only."""
    email = "zyxxlq.qwertyuiop@example.com"
    display_name = "Zyxxlq Qwertyuiop"
    dob = "1997-03-09"
    wrong_password = "wrong-password-Zq7"
    new_password = "a brand new one Zq7"
    with caplog.at_level(logging.DEBUG):
        assert (
            signup(client, email=email, display_name=display_name, date_of_birth=dob).status_code
            == 201
        )
        assert signup(client, email=email, display_name=display_name).status_code == 409
        assert _login(client, email=email, password=wrong_password).status_code == 401
        assert _login(client, email=email, password=DEFAULT_PASSWORD).status_code == 200
        assert (
            client.post(
                CHANGE_PASSWORD,
                json={"current_password": DEFAULT_PASSWORD, "new_password": new_password},
            ).status_code
            == 200
        )
        assert client.post(LOGOUT_ALL).status_code == 204
        assert client.get(ME).status_code == 401
        assert (
            signup(client, email="kid@example.com", date_of_birth="2020-01-01").status_code == 403
        )
    assert caplog.records, "expected at least the auth service's id-only log lines"
    for forbidden in (email, display_name, dob, DEFAULT_PASSWORD, wrong_password, new_password):
        assert forbidden not in caplog.text, forbidden
    assert "kid@example.com" not in caplog.text
    assert "2020-01-01" not in caplog.text


def test_signup_and_me_responses_carry_no_internal_user_fields(client: TestClient) -> None:
    body = signup(client, verify=False).json()
    assert set(body["user"]) == {"id", "email", "created_at", "email_verified", "primary_use"}
    assert set(body["athlete"]) == {
        "id", "display_name", "date_of_birth", "is_minor", "primary_sport", "secondary_sports",
        "handedness", "timezone", "units", "capabilities",
        # 2026-12-04 (migration 0030): the account's own profile fields, null until entered.
        "backhand", "max_heart_rate",
    }  # fmt: skip
    assert (body["athlete"]["backhand"], body["athlete"]["max_heart_rate"]) == (None, None)
    assert uuid.UUID(body["athlete"]["id"]) != uuid.UUID(body["user"]["id"])
    assert client.get(ME).json() == body


def test_database_errors_never_render_email_or_password_hash(
    session_factory: sessionmaker[Session],
) -> None:
    """A genuine unique-email `IntegrityError` from the users table (the signup race) carries the
    INSERT statement but, with `hide_parameters=True` on the engine, none of its bound values."""
    email = "zyxxlq.leak@example.com"
    hashed = hash_password("a-password-Zq7-never-logged")
    with session_factory() as db:
        db.add(User(email=email, password_hash=hashed))
        db.commit()
        db.add(User(email=email, password_hash=hashed))
        with pytest.raises(IntegrityError) as excinfo:
            db.commit()
    rendered = "".join(traceback.format_exception(excinfo.value))
    assert "INSERT INTO users" in rendered
    assert "hide_parameters=True" in rendered
    assert email not in rendered
    assert hashed not in rendered
