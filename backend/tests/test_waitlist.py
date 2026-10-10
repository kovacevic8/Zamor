"""Pre-launch waitlist: `POST /api/v1/waitlist` (docs/API.md "Waitlist", docs/DATA_MODEL.md
"Pre-launch: waitlist").

Unauthenticated; stores an email and a 13-or-older self-declaration, nothing else. The same
202 comes back for a new email and for one already on the list, every request counts against
the rate limit, and the email never reaches a log line. Clocks are injected; no test depends
on the wall clock.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_settings_dep
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import WaitlistSignup
from app.schemas.waitlist import WAITLIST_SOURCES, WaitlistRequest, WaitlistResponse
from app.services import waitlist as waitlist_service
from tests.conftest import make_client

URL = "/api/v1/waitlist"
PROXY = "testclient"  # the TestClient's peer host
EMAIL = "ana@example.com"
ACCEPTED = {"status": "accepted"}
AGE_CONFIRMATION_REQUIRED = {
    "detail": {
        "code": "age_confirmation_required",
        "message": "You need to be 13 or older to join the waitlist.",
    }
}
RATE_LIMITED = {
    "detail": {"code": "rate_limited", "message": "Too many requests. Please try again later."}
}


def payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"email": EMAIL, "age_confirmed": True}
    base.update(overrides)
    return base


def join(client: TestClient, **overrides: Any) -> Any:
    return client.post(URL, json=payload(**overrides))


def rows(db: Session) -> list[WaitlistSignup]:
    return list(db.scalars(select(WaitlistSignup).order_by(WaitlistSignup.created_at)))


def _validation_entries(res: Any) -> list[dict[str, Any]]:
    """The entries of a request-validation 422 (docs/API.md "Errors", shape 2)."""
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert isinstance(detail, list) and detail
    for entry in detail:
        assert set(entry) == {"loc", "msg", "type"}
    entries: list[dict[str, Any]] = detail
    return entries


# --- happy path ------------------------------------------------------------------------------


def test_new_email_is_accepted_and_stored_once_without_auth(
    client: TestClient, db_session: Session
) -> None:
    res = join(client)  # the `client` fixture carries no cookie
    assert res.status_code == 202, res.text
    assert res.json() == ACCEPTED
    assert "set-cookie" not in res.headers

    (row,) = rows(db_session)
    assert row.email == EMAIL
    assert row.age_confirmed is True
    assert row.source is None
    assert isinstance(row.id, uuid.UUID)
    assert row.created_at.tzinfo is not None
    assert row.updated_at.tzinfo is not None


@pytest.mark.parametrize("source", WAITLIST_SOURCES)
def test_allowlisted_source_is_stored(client: TestClient, db_session: Session, source: str) -> None:
    assert join(client, source=source).status_code == 202
    (row,) = rows(db_session)
    assert row.source == source


def test_duplicate_email_is_accepted_and_does_not_create_a_second_row(
    client: TestClient, db_session: Session
) -> None:
    first = join(client, source="landing")
    second = join(client, source="instagram")
    third = join(client, email="  ANA@Example.com ")  # same address, different spelling
    assert first.status_code == second.status_code == third.status_code == 202
    assert first.json() == second.json() == third.json() == ACCEPTED  # no enumeration
    (row,) = rows(db_session)
    assert row.email == EMAIL
    assert row.source == "landing"  # the first signup wins; nothing is updated


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("  Ana.K@Example.COM ", "ana.k@example.com"),
        ("ANA@EXAMPLE.COM", "ana@example.com"),
        ("ana@example.com\n", "ana@example.com"),
    ],
)
def test_email_is_trimmed_and_lowercased_before_storage(
    client: TestClient, db_session: Session, raw: str, stored: str
) -> None:
    assert join(client, email=raw).status_code == 202
    (row,) = rows(db_session)
    assert row.email == stored


# --- validation --------------------------------------------------------------------------------


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "", "ana@", "@example.com", 42])
def test_invalid_email_is_422_in_the_validation_shape(
    client: TestClient, db_session: Session, email: Any
) -> None:
    entries = _validation_entries(join(client, email=email))
    assert any(entry["loc"] == ["body", "email"] for entry in entries)
    assert rows(db_session) == []


def test_age_not_confirmed_is_422_with_the_business_code_and_stores_nothing(
    client: TestClient, db_session: Session
) -> None:
    res = join(client, age_confirmed=False)
    assert res.status_code == 422, res.text
    assert res.json() == AGE_CONFIRMATION_REQUIRED
    assert rows(db_session) == []


def test_missing_age_confirmation_is_a_validation_error(
    client: TestClient, db_session: Session
) -> None:
    entries = _validation_entries(client.post(URL, json={"email": EMAIL}))
    assert any(entry["loc"] == ["body", "age_confirmed"] for entry in entries)
    assert rows(db_session) == []


@pytest.mark.parametrize(
    "source",
    ["", "   ", "landing_hero", "LANDING", " landing", "x" * 65, "twitter", 42, True, ["landing"]],
)
def test_source_outside_the_allowlist_is_rejected(
    client: TestClient, db_session: Session, source: Any
) -> None:
    """`source` is a fixed list, never free text: blank, differently cased, padded, unknown or
    non-string values are all 422 (validation shape) and nothing is stored."""
    entries = _validation_entries(join(client, source=source))
    assert any(entry["loc"] == ["body", "source"] for entry in entries)
    assert rows(db_session) == []


def test_null_and_omitted_source_store_null(client: TestClient, db_session: Session) -> None:
    assert join(client, source=None).status_code == 202
    assert join(client, email="bo@example.com").status_code == 202  # omitted
    assert [row.source for row in rows(db_session)] == [None, None]


def test_unknown_fields_are_rejected(client: TestClient, db_session: Session) -> None:
    entries = _validation_entries(join(client, display_name="Ana"))
    assert any(entry["loc"] == ["body", "display_name"] for entry in entries)
    assert rows(db_session) == []


def test_request_and_response_models_are_closed() -> None:
    assert WaitlistResponse().model_dump() == ACCEPTED
    with pytest.raises(ValidationError):
        WaitlistRequest.model_validate(payload(extra=1))
    request = WaitlistRequest.model_validate(payload(email=" Ana@Example.COM ", source="landing"))
    assert request.email == EMAIL
    assert request.source == "landing"
    assert WAITLIST_SOURCES == ("landing", "instagram")
    with pytest.raises(ValidationError):
        WaitlistRequest.model_validate(payload(source=""))


# --- rate limiting ----------------------------------------------------------------------------


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture()
def limited(fastapi_app: FastAPI) -> Iterator[tuple[TestClient, FakeClock]]:
    """A client against a 3-request, 60-second waitlist limiter with a frozen clock."""
    clock = FakeClock()
    fastapi_app.state.waitlist_rate_limiter = SlidingWindowRateLimiter(
        max_attempts=3, window_seconds=60, clock=clock
    )
    with make_client(fastapi_app) as c:
        yield c, clock


@contextmanager
def _trusting(app: FastAPI, *proxies: str) -> Iterator[None]:
    """Serve settings whose `trusted_proxy_ips` is exactly `proxies` inside the block."""
    app.dependency_overrides[get_settings_dep] = lambda: get_settings().model_copy(
        update={"trusted_proxy_ips": list(proxies)}
    )
    try:
        yield
    finally:
        del app.dependency_overrides[get_settings_dep]


def test_rate_limit_counts_every_request_and_returns_429_with_retry_after(
    limited: tuple[TestClient, FakeClock], db_session: Session
) -> None:
    client, clock = limited
    assert join(client, email="one@example.com").status_code == 202  # stored
    assert join(client, email="one@example.com").status_code == 202  # duplicate: counts too
    assert join(client, email="two@example.com", age_confirmed=False).status_code == 422  # counts

    blocked = join(client, email="three@example.com")
    assert blocked.status_code == 429, blocked.text
    assert blocked.json() == RATE_LIMITED
    retry_after = int(blocked.headers["retry-after"])
    assert 1 <= retry_after <= 60
    assert [row.email for row in rows(db_session)] == ["one@example.com"]  # nothing stored

    clock.advance(retry_after - 1)
    assert join(client, email="three@example.com").status_code == 429
    clock.advance(1)
    assert join(client, email="three@example.com").status_code == 202
    assert [row.email for row in rows(db_session)] == ["one@example.com", "three@example.com"]


def test_rate_limit_is_keyed_on_the_client_ip(
    limited: tuple[TestClient, FakeClock], fastapi_app: FastAPI
) -> None:
    client, _clock = limited
    limiter: SlidingWindowRateLimiter = fastapi_app.state.waitlist_rate_limiter
    for i in range(3):
        assert join(client, email=f"user{i}@example.com").status_code == 202
    assert join(client, email="another@example.com").status_code == 429
    assert limiter.check(f"ip:{PROXY}") is not None
    assert limiter.check("email:another@example.com") is None  # the blocked request was not counted


def test_forwarded_addresses_get_independent_buckets_behind_a_trusted_proxy(
    limited: tuple[TestClient, FakeClock], fastapi_app: FastAPI
) -> None:
    client, _clock = limited
    limiter: SlidingWindowRateLimiter = fastapi_app.state.waitlist_rate_limiter
    with _trusting(fastapi_app, PROXY):
        for i in range(3):
            res = client.post(
                URL,
                json=payload(email=f"a{i}@example.com"),
                headers={"X-Forwarded-For": "10.0.0.1"},
            )
            assert res.status_code == 202
        blocked = client.post(
            URL, json=payload(email="a9@example.com"), headers={"X-Forwarded-For": "10.0.0.1"}
        )
        assert blocked.status_code == 429
        ok = client.post(
            URL, json=payload(email="b0@example.com"), headers={"X-Forwarded-For": "10.0.0.2"}
        )
        assert ok.status_code == 202
    assert limiter.check("ip:10.0.0.1") is not None
    assert limiter.check("ip:10.0.0.2") is None
    assert limiter.check(f"ip:{PROXY}") is None  # the proxy's own address is never a bucket


def test_unknown_client_ip_applies_only_the_per_email_bucket(
    limited: tuple[TestClient, FakeClock], fastapi_app: FastAPI, db_session: Session
) -> None:
    """A trusted proxy that forwards no address leaves the IP unknown: there is no shared
    "unknown" bucket (four different emails pass a 3-request limit), but the same email is
    still limited."""
    client, _clock = limited
    limiter: SlidingWindowRateLimiter = fastapi_app.state.waitlist_rate_limiter
    with _trusting(fastapi_app, PROXY):
        for i in range(4):
            assert join(client, email=f"user{i}@example.com").status_code == 202
        for _ in range(3):
            assert join(client, email="same@example.com").status_code == 202
        blocked = join(client, email="same@example.com")
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"].isdigit()
    assert limiter.check("email:same@example.com") is not None
    for key in (f"ip:{PROXY}", "ip:None", "ip:unknown", "ip:"):
        assert limiter.check(key) is None
    assert len(rows(db_session)) == 5


def test_settings_defaults_and_app_wiring(
    monkeypatch: pytest.MonkeyPatch, fastapi_app: FastAPI
) -> None:
    for name in ("WAITLIST_RATE_LIMIT_ATTEMPTS", "WAITLIST_RATE_LIMIT_WINDOW_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.waitlist_rate_limit_attempts == 5
    assert settings.waitlist_rate_limit_window_seconds == 3600
    limiter: SlidingWindowRateLimiter = fastapi_app.state.waitlist_rate_limiter
    assert limiter is not fastapi_app.state.login_rate_limiter
    assert limiter.max_attempts == get_settings().waitlist_rate_limit_attempts
    assert limiter.window_seconds == float(get_settings().waitlist_rate_limit_window_seconds)


# --- races and logging ------------------------------------------------------------------------


def test_losing_a_race_on_the_unique_index_is_treated_as_a_duplicate(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two requests for the same email can both pass the lookup; the second insert then hits
    the unique index and is a no-op, not a 500."""
    assert join(client).status_code == 202
    monkeypatch.setattr(waitlist_service, "_existing_id", lambda _db, _email: None)
    res = join(client)
    assert res.status_code == 202, res.text
    assert res.json() == ACCEPTED
    assert len(rows(db_session)) == 1
    assert join(client, email="next@example.com").status_code == 202  # the session is usable
    assert len(rows(db_session)) == 2


def test_email_and_source_never_appear_in_logs_or_responses(
    limited: tuple[TestClient, FakeClock],
    db_session: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _clock = limited
    source = "instagram"
    caplog.set_level(logging.DEBUG)
    responses = [
        join(client, email="Ana.Secret@Example.com", source=source),  # stored
        join(client, email="ana.secret@example.com", source=source),  # duplicate
        join(client, email="ana.secret@example.com", age_confirmed=False),  # age gate
        join(client, email="ana.secret@example.com"),  # rate limited (4th request)
    ]
    assert [res.status_code for res in responses] == [202, 202, 422, 429]
    assert [record.name for record in caplog.records if "waitlist" in record.getMessage()]
    (row,) = rows(db_session)
    for forbidden in ("ana.secret", "Ana.Secret", "example.com", source):
        assert forbidden not in caplog.text, forbidden
        for res in responses:
            assert forbidden not in res.text, forbidden
    assert str(row.id) in caplog.text  # ids only


# --- OpenAPI -------------------------------------------------------------------------------------


def test_openapi_documents_the_waitlist_endpoint(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operation = spec["paths"][URL]["post"]
    assert operation["tags"] == ["waitlist"]
    assert "security" not in operation
    assert set(operation["responses"]) == {"202", "422", "429"}
    assert operation["responses"]["202"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/WaitlistResponse"
    )
    for status in ("422", "429"):
        assert operation["responses"][status]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith("/ErrorResponse")
    body_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    assert body_ref.endswith("/WaitlistRequest")
    request = spec["components"]["schemas"]["WaitlistRequest"]
    assert set(request["properties"]) == {"email", "age_confirmed", "source"}
    assert set(request["required"]) == {"email", "age_confirmed"}
    assert request["additionalProperties"] is False
    source_variants = request["properties"]["source"]["anyOf"]
    assert {"type": "string", "enum": list(WAITLIST_SOURCES)} in source_variants
    assert {"type": "null"} in source_variants
    response = spec["components"]["schemas"]["WaitlistResponse"]
    assert set(response["properties"]) == {"status"}
