"""Pre-launch waitlist edge cases (docs/API.md "Waitlist", docs/DATA_MODEL.md "Pre-launch:
waitlist"): email normalisation (case, whitespace, plus-addressing, unicode, NFC), the length
boundary (email-validator's 254, so the 320-character column is never reached), newline and
header-like content, the `source` allowlist (`landing` | `instagram` | null), the age gate's
effect on the rate limit, per-email and per-IP buckets with `X-Forwarded-For` honoured only
from a trusted proxy, `Retry-After`, the lost-race (IntegrityError) path, no cookies in either
direction, OpenAPI, and logs that never carry the email or the source.

Self-contained on purpose (no imports from `test_waitlist.py`). Clocks are injected; nothing
depends on the wall clock.
"""

import logging
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.api.deps import get_settings_dep
from app.core.config import get_settings
from app.core.rate_limit import DatabaseRateLimiter
from app.db.models import WaitlistSignup
from tests.conftest import FakeClock, make_client, rate_limiters

URL = "/api/v1/waitlist"
PROXY = "testclient"  # the TestClient's peer host
EMAIL = "ana@example.com"
ALLOWED_SOURCES = ("landing", "instagram")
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

# email-validator caps an address at 254 characters (64 local + "@" + 189 domain here).
E254 = "A" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 57 + ".com"
E255 = "A" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 58 + ".com"
E320 = "a" * 64 + "@" + ".".join(["b" * 63] * 3) + "." + "d" * 59 + ".com"


def payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"email": EMAIL, "age_confirmed": True}
    base.update(overrides)
    return base


def join(client: TestClient, **overrides: Any) -> Any:
    return client.post(URL, json=payload(**overrides))


def join_from(client: TestClient, forwarded: str, **overrides: Any) -> Any:
    return client.post(URL, json=payload(**overrides), headers={"X-Forwarded-For": forwarded})


def rows(db: Session) -> list[WaitlistSignup]:
    db.expire_all()
    return list(db.scalars(select(WaitlistSignup).order_by(WaitlistSignup.email)))


def emails(db: Session) -> list[str]:
    return [row.email for row in rows(db)]


def validation_entries(res: Any, field: str) -> list[dict[str, Any]]:
    """The entries of a request-validation 422 for `field` (docs/API.md "Errors", shape 2)."""
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert isinstance(detail, list) and detail
    for entry in detail:
        assert set(entry) == {"loc", "msg", "type"}
    matching = [entry for entry in detail if entry["loc"] == ["body", field]]
    assert matching, detail
    return matching


@pytest.fixture()
def limited(
    fastapi_app: FastAPI,
) -> Iterator[tuple[TestClient, FakeClock, DatabaseRateLimiter]]:
    """A client against a 3-request, 60-second waitlist limiter with a frozen clock."""
    clock = FakeClock()
    limiters = rate_limiters(fastapi_app)
    limiter = limiters.waitlist.replace(max_attempts=3, window_seconds=60, clock=clock)
    limiters.waitlist = limiter
    with make_client(fastapi_app) as c:
        yield c, clock, limiter


@contextmanager
def trusting(app: FastAPI, *proxies: str) -> Iterator[None]:
    """Serve settings whose `trusted_proxy_ips` is exactly `proxies` inside the block."""
    app.dependency_overrides[get_settings_dep] = lambda: get_settings().model_copy(
        update={"trusted_proxy_ips": list(proxies)}
    )
    try:
        yield
    finally:
        del app.dependency_overrides[get_settings_dep]


# --- email normalisation ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("  Ana.K+Beta@Example.COM  ", "ana.k+beta@example.com"),
        ("\tANA@EXAMPLE.COM\t", "ana@example.com"),
        ("Ana+Tag@Example.com", "ana+tag@example.com"),
        ("ana.k+beta+gamma@example.com", "ana.k+beta+gamma@example.com"),
    ],
    ids=["mixed-case-and-spaces", "tabs", "plus-mixed-case", "double-plus"],
)
def test_email_is_lowercased_and_trimmed_and_plus_addressing_is_kept(
    client: TestClient, db_session: Session, raw: str, stored: str
) -> None:
    assert join(client, email=raw).status_code == 202
    assert emails(db_session) == [stored]
    assert stored == stored.strip().lower()


def test_plus_addressed_and_plain_addresses_are_different_rows(
    client: TestClient, db_session: Session
) -> None:
    assert join(client, email="ana@example.com").status_code == 202
    assert join(client, email="ana+beta@example.com").status_code == 202
    assert join(client, email="ANA+BETA@example.com").status_code == 202  # same as the second
    assert emails(db_session) == ["ana+beta@example.com", "ana@example.com"]


def test_email_length_boundary_is_the_validators_254_so_the_320_column_is_never_reached(
    client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """`EmailStr` (email-validator) accepts at most 254 characters: the longest valid address
    is stored lowercased; 255, 320 and 321 are `422` on `body.email`, nothing is stored, and
    neither the response nor the logs echo the address."""
    caplog.set_level(logging.DEBUG)
    assert (len(E254), len(E255), len(E320)) == (254, 255, 320)
    assert join(client, email=E254).status_code == 202
    (row,) = rows(db_session)
    assert row.email == E254.lower() and len(row.email) == 254
    assert len(row.email) <= 320  # the column's declared width

    for too_long in (E255, E320, E320 + "m"):
        (entry,) = validation_entries(join(client, email=too_long), "email")
        assert "too long" in entry["msg"]
        assert "aaaa" not in entry["msg"].lower() and "bbbb" not in entry["msg"]
    assert len(rows(db_session)) == 1
    assert "aaaa" not in caplog.text.lower()


@pytest.mark.parametrize(
    "email",
    [
        "ana@example.com\r\nBcc: x@y.com",
        "ana@example.com\nX-Injected: 1",
        "ana\n@example.com",
        "Bcc: x@y.com\nana@example.com",
        "ana@exam\nple.com",
    ],
    ids=["crlf-bcc", "lf-header", "lf-in-local", "header-before", "lf-in-domain"],
)
def test_email_with_a_newline_or_header_like_content_is_rejected(
    client: TestClient, db_session: Session, email: str
) -> None:
    res = join(client, email=email)
    validation_entries(res, "email")
    assert rows(db_session) == []
    assert "Bcc" not in res.text and "X-Injected" not in res.text
    assert "\\n" not in res.text and "\\r" not in res.text  # no raw control characters echoed


def test_unicode_local_part_is_lowercased_and_nfc_normalised_consistently(
    client: TestClient, db_session: Session
) -> None:
    nfc = unicodedata.normalize("NFC", "ána.k@example.com")
    nfd = unicodedata.normalize("NFD", "ána.k@example.com")
    assert nfc != nfd and len(nfd) == len(nfc) + 1
    spellings = [
        " ÁNA.K@Example.COM ",
        nfd,
        nfc,
        unicodedata.normalize("NFD", "ÁNA.K@EXAMPLE.COM"),
    ]
    assert [join(client, email=raw).status_code for raw in spellings] == [202, 202, 202, 202]
    (row,) = rows(db_session)
    assert row.email == nfc
    assert row.email == unicodedata.normalize("NFC", row.email) == row.email.lower()


def test_unicode_domain_is_normalised_consistently(client: TestClient, db_session: Session) -> None:
    assert join(client, email=" Ána@Exämple.COM ").status_code == 202
    assert join(client, email="ána@exämple.com").status_code == 202
    assert join(client, email=unicodedata.normalize("NFD", "ÁNA@EXÄMPLE.COM")).status_code == 202
    (row,) = rows(db_session)
    assert row.email == "ána@exämple.com"
    assert row.email == unicodedata.normalize("NFC", row.email)


# --- source allowlist ------------------------------------------------------------------------


@pytest.mark.parametrize("source", ALLOWED_SOURCES)
def test_each_allowed_source_is_stored_verbatim(
    client: TestClient, db_session: Session, source: str
) -> None:
    assert join(client, source=source).status_code == 202
    (row,) = rows(db_session)
    assert row.source == source
    assert row.age_confirmed is True


@pytest.mark.parametrize("value", ["yes", "true", "1", 1, 0, "no", None, [True]])
def test_age_confirmed_must_be_a_json_boolean(
    client: TestClient, db_session: Session, value: object
) -> None:
    """`age_confirmed` is strict: only JSON `true`/`false` parse (docs/API.md "Waitlist")."""
    response = client.post(URL, json={"email": EMAIL, "age_confirmed": value, "source": "landing"})
    assert response.status_code == 422
    assert [tuple(item["loc"]) for item in response.json()["detail"]] == [("body", "age_confirmed")]
    assert rows(db_session) == []


def test_null_and_omitted_source_store_null(client: TestClient, db_session: Session) -> None:
    assert join(client, email="one@example.com", source=None).status_code == 202
    assert (
        client.post(URL, json={"email": "two@example.com", "age_confirmed": True}).status_code
        == 202
    )
    assert [row.source for row in rows(db_session)] == [None, None]
    assert emails(db_session) == ["one@example.com", "two@example.com"]


@pytest.mark.parametrize(
    "source",
    ["landing_hero", "Landing", "x" * 64, "landing,instagram", "instagram\n", 1, True],
    ids=["free-text", "wrong-case", "64-chars", "two-values", "trailing-newline", "int", "bool"],
)
def test_unknown_source_values_are_rejected_and_nothing_is_stored(
    client: TestClient, db_session: Session, source: Any
) -> None:
    """`source` is an allowlist, not free text: a client cannot put arbitrary text into a PII
    table. Any value outside it, whatever its length, is a validation `422` on `body.source`."""
    res = join(client, source=source)
    (entry,) = validation_entries(res, "source")
    assert "x" * 8 not in entry["msg"] and "landing_hero" not in entry["msg"]  # no echo
    assert rows(db_session) == []


def test_empty_string_source_is_rejected(client: TestClient, db_session: Session) -> None:
    validation_entries(join(client, source=""), "source")
    assert rows(db_session) == []


def _enum_of(spec: dict[str, Any], prop: dict[str, Any]) -> set[str]:
    """The enum values of a nullable property, following a `$ref` when Pydantic emitted one."""
    for option in prop.get("anyOf", [prop]):
        if "$ref" in option:
            option = spec["components"]["schemas"][option["$ref"].rsplit("/", 1)[-1]]
        if "enum" in option:
            return set(option["enum"])
    raise AssertionError(f"no enum in {prop}")


def test_openapi_documents_the_source_allowlist_and_nullability(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    props = spec["components"]["schemas"]["WaitlistRequest"]["properties"]
    source = props["source"]
    assert _enum_of(spec, source) == set(ALLOWED_SOURCES)
    assert {"type": "null"} in source.get("anyOf", [])
    assert source.get("default") is None
    assert "maxLength" not in str(source)  # the free-text constraint is gone


# --- age gate and the rate limit --------------------------------------------------------------


def test_age_confirmed_false_stores_nothing_and_still_counts_toward_the_limit(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter], db_session: Session
) -> None:
    client, _clock, limiter = limited
    for _ in range(3):
        res = join(client, age_confirmed=False)
        assert res.status_code == 422 and res.json() == AGE_CONFIRMATION_REQUIRED
    blocked = join(client)  # the box ticked this time, but the budget is spent
    assert blocked.status_code == 429 and blocked.json() == RATE_LIMITED
    assert rows(db_session) == []
    assert limiter.check(db_session, f"email:{EMAIL}") is not None
    assert limiter.check(db_session, f"ip:{PROXY}") is not None


def test_per_email_bucket_applies_even_when_every_ip_bucket_is_fresh(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
    fastapi_app: FastAPI,
    db_session: Session,
) -> None:
    """Behind a trusted proxy, one email from three different addresses spends the email
    bucket: a fourth address is blocked for that email but free for another, and the blocked
    request is not counted anywhere."""
    client, _clock, limiter = limited
    with trusting(fastapi_app, PROXY):
        for i in range(3):
            assert join_from(client, f"10.0.0.{i + 1}", email="same@example.com").status_code == 202
        blocked = join_from(client, "10.0.0.9", email="same@example.com")
        assert blocked.status_code == 429 and blocked.json() == RATE_LIMITED
        assert join_from(client, "10.0.0.9", email="other@example.com").status_code == 202
    assert limiter.check(db_session, "email:same@example.com") is not None
    for i in (1, 2, 3, 9):
        assert limiter.check(db_session, f"ip:10.0.0.{i}") is None
    assert emails(db_session) == ["other@example.com", "same@example.com"]


def test_email_bucket_is_keyed_on_the_normalised_address(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
    fastapi_app: FastAPI,
    db_session: Session,
) -> None:
    client, _clock, limiter = limited
    with trusting(fastapi_app, PROXY):  # no header: the IP is unknown, only the email counts
        for raw in ("Same@Example.com", " same@example.com ", "SAME@EXAMPLE.COM"):
            assert join(client, email=raw).status_code == 202
        assert join(client, email="same@example.com").status_code == 429
        assert join(client, email="different@example.com").status_code == 202
    assert limiter.check(db_session, "email:same@example.com") is not None
    for key in ("email:Same@Example.com", "email: same@example.com ", "email:SAME@EXAMPLE.COM"):
        assert limiter.check(db_session, key) is None


def test_forwarded_header_from_an_untrusted_peer_cannot_split_the_bucket(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
    fastapi_app: FastAPI,
    db_session: Session,
) -> None:
    client, _clock, limiter = limited
    with trusting(fastapi_app):  # explicitly no trusted proxies, whatever the environment says
        for i in range(3):
            assert join_from(client, f"10.0.0.{i}", email=f"u{i}@example.com").status_code == 202
        assert join_from(client, "10.0.0.99", email="u9@example.com").status_code == 429
    assert limiter.check(db_session, f"ip:{PROXY}") is not None
    for i in (0, 1, 2, 99):
        assert limiter.check(db_session, f"ip:10.0.0.{i}") is None


def test_rightmost_forwarded_entry_is_the_bucket_behind_a_trusted_proxy(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
    fastapi_app: FastAPI,
    db_session: Session,
) -> None:
    client, _clock, limiter = limited
    with trusting(fastapi_app, PROXY):
        for i in range(3):
            assert (
                join_from(client, "1.1.1.1, 2.2.2.2", email=f"u{i}@example.com").status_code == 202
            )
        assert limiter.check(db_session, "ip:2.2.2.2") is not None
        assert limiter.check(db_session, "ip:1.1.1.1") is None
        # a client-supplied entry on the left buys nothing: the proxy's own entry decides
        assert join_from(client, "9.9.9.9, 2.2.2.2", email="u9@example.com").status_code == 429
        assert join_from(client, "2.2.2.2, 1.1.1.1", email="u9@example.com").status_code == 202
    assert limiter.check(db_session, "ip:1.1.1.1") is None
    assert limiter.check(db_session, "ip:9.9.9.9") is None
    # the proxy's own address is never a bucket
    assert limiter.check(db_session, f"ip:{PROXY}") is None


def test_retry_after_is_a_positive_whole_number_of_seconds(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
) -> None:
    client, clock, _limiter = limited
    for i in range(3):
        assert join(client, email=f"u{i}@example.com").status_code == 202
    first = join(client, email="u9@example.com")
    assert first.status_code == 429
    assert first.headers["retry-after"] == "60"  # the whole window at the moment of blocking
    clock.advance(59.5)
    second = join(client, email="u9@example.com")
    assert second.status_code == 429
    assert second.headers["retry-after"] == "1"  # rounded up, never 0
    for res in (first, second):
        value = res.headers["retry-after"]
        assert re.fullmatch(r"[1-9][0-9]*", value), value
        assert int(value) >= 1
    clock.advance(0.5)
    assert join(client, email="u9@example.com").status_code == 202


def test_retry_after_is_at_least_one_second_even_for_a_sub_second_window(
    db_session: Session,
) -> None:
    clock = FakeClock()
    limiter = DatabaseRateLimiter.single("unit", 1, 0.25, pepper=b"unit-pepper", clock=clock)
    limiter.hit(db_session, "k")
    assert limiter.check(db_session, "k") == 1
    clock.advance(0.2)
    assert limiter.check(db_session, "k") == 1
    clock.advance(0.06)
    assert limiter.check(db_session, "k") is None
    assert errors.waitlist_rate_limited(0).headers == {"Retry-After": "1"}
    assert errors.waitlist_rate_limited(2).headers == {"Retry-After": "2"}


# --- lost race, cookies, auth ------------------------------------------------------------------


def test_integrity_error_on_commit_is_a_duplicate_response_and_leaks_nothing(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A concurrent insert wins the unique index just before this commit: the request still
    gets the one 202, the session is rolled back and reusable, and the driver's error (which
    names the email) never reaches a log line."""
    caplog.set_level(logging.DEBUG)
    real_commit = Session.commit
    state = {"raised": False}

    def commit_failing_once(self: Session) -> None:
        if not state["raised"]:
            state["raised"] = True
            raise IntegrityError(
                "INSERT INTO waitlist_signups (email) VALUES (?)",
                ("ana.secret@example.com",),
                Exception("UNIQUE constraint failed: waitlist_signups.email"),
            )
        real_commit(self)

    monkeypatch.setattr(Session, "commit", commit_failing_once)
    res = join(client, email="Ana.Secret@Example.com", source="landing")
    assert state["raised"]
    assert res.status_code == 202 and res.json() == ACCEPTED
    assert "set-cookie" not in res.headers
    assert rows(db_session) == []  # the losing insert was rolled back

    again = join(client, email="ana.secret@example.com", source="landing")
    assert again.status_code == 202
    assert emails(db_session) == ["ana.secret@example.com"]
    assert any("concurrent insert" in r.getMessage() for r in caplog.records)
    for forbidden in ("ana.secret", "Ana.Secret", "landing", "UNIQUE constraint", "INSERT INTO"):
        assert forbidden not in caplog.text, forbidden


def test_no_response_sets_a_cookie(
    limited: tuple[TestClient, FakeClock, DatabaseRateLimiter],
) -> None:
    client, _clock, _limiter = limited
    responses = [
        join(client, email="not-an-email"),  # 422 validation (never reaches the limiter)
        join(client),  # 202 new
        join(client),  # 202 duplicate
        join(client, age_confirmed=False),  # 422 business
        join(client),  # 429
    ]
    assert [r.status_code for r in responses] == [422, 202, 202, 422, 429]
    for res in responses:
        assert "set-cookie" not in res.headers, res.status_code
    assert len(client.cookies) == 0


def test_waitlist_ignores_auth_cookies_valid_or_garbage(
    auth_client: TestClient, client: TestClient, db_session: Session
) -> None:
    """Reachable without auth means the cookie is neither required nor read: a logged-in
    athlete and a caller with a garbage cookie both get the same 202 and keep their cookies."""
    name = get_settings().cookie_name
    before = auth_client.cookies.get(name)
    assert before
    res = join(auth_client, email="athlete@example.com")
    assert res.status_code == 202 and "set-cookie" not in res.headers
    assert auth_client.cookies.get(name) == before

    res = client.post(
        URL, json=payload(email="garbage@example.com"), headers={"Cookie": f"{name}=not-a-jwt"}
    )
    assert res.status_code == 202, res.text
    assert "set-cookie" not in res.headers
    assert emails(db_session) == ["athlete@example.com", "garbage@example.com"]


def test_openapi_lists_the_endpoint_without_security_and_with_422_and_429(
    client: TestClient,
) -> None:
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"][URL]) == {"post"}
    operation = spec["paths"][URL]["post"]
    assert "security" not in operation
    assert {"422", "429"} <= set(operation["responses"])
    for status in ("422", "429"):
        ref = operation["responses"][status]["content"]["application/json"]["schema"]["$ref"]
        assert ref.endswith("/ErrorResponse")
    assert operation["responses"]["202"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/WaitlistResponse"
    )
    props = spec["components"]["schemas"]["WaitlistRequest"]["properties"]
    assert props["email"]["type"] == "string" and props["email"]["format"] == "email"
    assert props["age_confirmed"]["type"] == "boolean"


# --- logging -----------------------------------------------------------------------------------


def test_logs_never_contain_the_email_or_the_source_on_any_path(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    responses = [
        join(client, email="Secret.Person@@example.com"),  # 422 validation
        join(client, email="secret.person@example.com\r\nBcc: x@y.com"),  # 422 validation
        join(client, email="secret.person@example.com", source="landing_hero"),  # 422 source
        join(client, email="Ána.Secret@Example.com", source="instagram"),  # 202 stored
        join(client, email="ána.secret@example.com", source="landing"),  # 202 duplicate
        join(client, email="ána.secret@example.com", age_confirmed=False),  # 422 age gate
    ]
    assert [r.status_code for r in responses] == [422, 422, 422, 202, 202, 422]
    (row,) = rows(db_session)
    assert row.email == "ána.secret@example.com" and row.source == "instagram"
    assert str(row.id) in caplog.text  # ids only
    address_fragments = ("secret", "Secret", "ána", "Ána", "example.com", "Bcc")
    for forbidden in (*address_fragments, "instagram", "landing"):
        assert forbidden not in caplog.text, forbidden
    # The responses never echo the address either. The allowed `source` values are not
    # secret: the 422 for an unknown value legitimately lists them.
    for res in responses:
        for forbidden in address_fragments:
            assert forbidden not in res.text, (res.status_code, forbidden)
