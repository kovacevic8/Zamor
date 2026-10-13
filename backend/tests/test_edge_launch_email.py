"""L6 adversarial tests: emailed link tokens, password reset, email change and email
normalisation (launch final F-1; docs/API.md "Auth endpoints", "Email links"; PROGRESS.md
decisions 2026-10-13 L1).

Complements `test_launch_email_auth.py`: the purpose x endpoint matrix, cross-account tokens,
boundaries, secrets in every response and log line, wall-clock timing of the reset request,
reset/email-change interplay, case and IDN normalisation, and tokens of deleted or deactivated
accounts.
"""

import logging
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_now, get_settings_dep
from app.core.config import get_settings
from app.db.models import AuthToken, User
from tests.conftest import DEFAULT_PASSWORD, last_token, make_client, outbox, signup

ME = "/api/v1/auth/me"
LOGIN = "/api/v1/auth/login"
SIGNUP = "/api/v1/auth/signup"
VERIFY = "/api/v1/auth/verify-email"
RESEND = "/api/v1/auth/resend-verification"
RESET_REQUEST = "/api/v1/auth/password-reset/request"
RESET_CONFIRM = "/api/v1/auth/password-reset/confirm"
CHANGE_EMAIL = "/api/v1/auth/change-email"
CONFIRM_CHANGE = "/api/v1/auth/confirm-email-change"
DELETE_ACCOUNT = "/api/v1/account/delete"
NEW_PASSWORD = "a brand new passphrase"
INVALID = {
    "code": "invalid_token",
    "message": "This link is invalid or has expired. Please ask for a new one.",
}


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> Clock:
    instance = Clock()
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


@pytest.fixture()
def settings_override(fastapi_app: FastAPI) -> Iterator[dict[str, Any]]:
    overrides: dict[str, Any] = {}

    def provide() -> Any:
        return get_settings().model_copy(update=overrides)

    fastapi_app.dependency_overrides[get_settings_dep] = provide
    yield overrides


def _login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> Any:
    return client.post(LOGIN, json={"email": email, "password": password})


def _reset(client: TestClient, email: str) -> Any:
    return client.post(RESET_REQUEST, json={"email": email})


def _change(client: TestClient, new_email: str, password: str = DEFAULT_PASSWORD) -> Any:
    return client.post(CHANGE_EMAIL, json={"new_email": new_email, "password": password})


def _me(client: TestClient) -> dict[str, Any]:
    res = client.get(ME)
    assert res.status_code == 200, res.text
    user: dict[str, Any] = res.json()["user"]
    return user


# --- purpose binding ---------------------------------------------------------------------------


def _use(client: TestClient, endpoint: str, token: str) -> Any:
    if endpoint == RESET_CONFIRM:
        return client.post(endpoint, json={"token": token, "new_password": NEW_PASSWORD})
    return client.post(endpoint, json={"token": token})


@pytest.mark.parametrize(
    ("template", "right"),
    [
        ("verify_email", VERIFY),
        ("reset_password", RESET_CONFIRM),
        ("change_email_confirm", CONFIRM_CHANGE),
    ],
)
def test_every_token_works_only_at_its_own_endpoint(
    fastapi_app: FastAPI, template: str, right: str
) -> None:
    """The full purpose x endpoint matrix: a token presented at either wrong endpoint is the one
    `400 invalid_token` and is not consumed by the attempt."""
    with make_client(fastapi_app) as client:
        signup(client, verify=False)
        if template == "reset_password":
            _reset(client, "ana@example.com")
        if template == "change_email_confirm":
            assert _change(client, "ana.next@example.com").status_code == 202
        to = "ana.next@example.com" if template == "change_email_confirm" else "ana@example.com"
        token = last_token(fastapi_app, to, template)
        for wrong in {VERIFY, RESET_CONFIRM, CONFIRM_CHANGE} - {right}:
            res = _use(client, wrong, token)
            assert res.status_code == 400, (wrong, res.text)
            assert res.json()["detail"] == INVALID
        assert _use(client, right, token).status_code == 204


def test_a_token_only_ever_acts_on_its_own_account(fastapi_app: FastAPI) -> None:
    """Ana's reset link changes Ana's password only: Bo keeps his password, his session and his
    unverified state."""
    with make_client(fastapi_app) as ana, make_client(fastapi_app) as bo:
        signup(ana, verify=False)
        signup(bo, verify=False, email="bo@example.com", display_name="Bo")
        _reset(ana, "ana@example.com")
        token = last_token(fastapi_app, "ana@example.com", "reset_password")
        # Bo presents Ana's token from his own (signed-in) browser.
        assert (
            bo.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code
            == 204
        )
        assert bo.get(ME).status_code == 401  # the confirm clears the presenting browser's cookie
        assert _login(bo, "bo@example.com").status_code == 200  # Bo's own password unchanged
        assert _me(bo)["email_verified"] is False
        assert _login(bo, "ana@example.com", NEW_PASSWORD).status_code == 200


def test_reset_link_still_works_one_second_before_it_expires(
    client: TestClient, fastapi_app: FastAPI, clock: Clock
) -> None:
    signup(client)
    _reset(client, "ana@example.com")
    token = last_token(fastapi_app, "ana@example.com", "reset_password")
    clock.now += timedelta(minutes=30) - timedelta(seconds=1)
    assert (
        client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code
        == 204
    )


def test_a_token_in_the_query_string_is_never_accepted(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    """Tokens travel in the JSON body only (the link carries them in the fragment)."""
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    assert client.post(VERIFY, params={"token": token}).status_code == 422
    assert _me(client)["email_verified"] is False
    assert client.post(VERIFY, json={"token": token}).status_code == 204


# --- secrets in responses and logs -------------------------------------------------------------


def test_no_flow_puts_a_token_link_password_or_new_address_in_a_response_or_log(
    fastapi_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    """Every response (status, body, headers) and every log line at DEBUG across signup,
    resend, verify, reset (known and unknown), a refused and a successful reset confirm, email
    change and its confirmation."""
    responses: list[Any] = []
    with caplog.at_level(logging.DEBUG), make_client(fastapi_app) as client:
        responses.append(signup(client, verify=False))
        responses.append(client.post(RESEND))
        verify = last_token(fastapi_app, "ana@example.com", "verify_email")
        responses.append(client.post(VERIFY, json={"token": verify}))
        responses.append(_reset(client, "ana@example.com"))
        responses.append(_reset(client, "ghost-person@example.com"))
        reset = last_token(fastapi_app, "ana@example.com", "reset_password")
        responses.append(client.post(RESET_CONFIRM, json={"token": reset, "new_password": "short"}))
        responses.append(
            client.post(RESET_CONFIRM, json={"token": reset, "new_password": NEW_PASSWORD, "x": 1})
        )
        responses.append(
            client.post(RESET_CONFIRM, json={"token": reset, "new_password": NEW_PASSWORD})
        )
        responses.append(_login(client, "ana@example.com", NEW_PASSWORD))
        responses.append(_change(client, "secret.new@example.com", NEW_PASSWORD))
        change = last_token(fastapi_app, "secret.new@example.com", "change_email_confirm")
        responses.append(client.post(CONFIRM_CHANGE, json={"token": change, "extra": True}))
        responses.append(client.post(CONFIRM_CHANGE, json={"token": change}))
        responses.append(client.post(CONFIRM_CHANGE, json={"token": change}))  # reused: 400
    secrets = [verify, reset, change, "#token=", NEW_PASSWORD, DEFAULT_PASSWORD]
    for res in responses:
        blob = res.text + repr(dict(res.headers))
        for secret in secrets:
            assert secret not in blob, (res.request.url, secret)
    for secret in [
        *secrets,
        "ana@example.com",
        "ghost-person@example.com",
        "secret.new@example.com",
    ]:
        assert secret not in caplog.text, secret


def test_validation_errors_on_link_endpoints_never_echo_the_input(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client)
    _reset(client, "ana@example.com")
    token = last_token(fastapi_app, "ana@example.com", "reset_password")
    for body in (
        {"token": token, "new_password": "short"},
        {"token": token, "new_password": "p" * 129},
        {"token": token},
        {"token": token + "x" * 600, "new_password": NEW_PASSWORD},
    ):
        res = client.post(RESET_CONFIRM, json=body)
        assert res.status_code == 422, res.text
        assert token not in res.text and "p" * 129 not in res.text
        for entry in res.json()["detail"]:
            assert "input" not in entry
    # None of the refusals consumed it.
    assert (
        client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code
        == 204
    )


# --- reset request: enumeration and timing -----------------------------------------------------


def test_reset_request_takes_the_floor_in_wall_clock_time_known_or_unknown(
    client: TestClient, settings_override: dict[str, Any]
) -> None:
    """Measured end to end (not with an injected clock): both answers wait for
    `PASSWORD_RESET_MIN_RESPONSE_SECONDS` and differ by much less than the floor itself."""
    signup(client)
    settings_override["password_reset_min_response_seconds"] = 0.3
    timings: dict[str, float] = {}
    bodies: dict[str, Any] = {}
    for kind, email in (("known", "ana@example.com"), ("unknown", "nobody-here@example.com")):
        started = time.perf_counter()
        res = _reset(client, email)
        timings[kind] = time.perf_counter() - started
        assert res.status_code == 202
        bodies[kind] = (res.json(), sorted(k for k in res.headers if k.lower() != "date"))
    assert bodies["known"] == bodies["unknown"]
    assert min(timings.values()) >= 0.3
    assert abs(timings["known"] - timings["unknown"]) < 0.15, timings


def test_reset_request_for_an_invalid_address_is_a_422_that_does_not_depend_on_accounts(
    client: TestClient,
) -> None:
    signup(client)
    for email in ("ana@example.com.", "ana\u200b@example.com", "ana@@example.com", "ana"):
        res = _reset(client, email)
        assert res.status_code == 422, email
        for entry in res.json()["detail"]:
            assert "input" not in entry


# --- reset and email change interplay ----------------------------------------------------------


def test_a_password_reset_cancels_a_pending_email_change(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client)
    assert _change(client, "hijack@example.com").status_code == 202
    change = last_token(fastapi_app, "hijack@example.com", "change_email_confirm")
    _reset(client, "ana@example.com")
    reset = last_token(fastapi_app, "ana@example.com", "reset_password")
    assert (
        client.post(RESET_CONFIRM, json={"token": reset, "new_password": NEW_PASSWORD}).status_code
        == 204
    )
    res = client.post(CONFIRM_CHANGE, json={"token": change})
    assert res.status_code == 400 and res.json()["detail"] == INVALID
    assert _login(client, "ana@example.com", NEW_PASSWORD).status_code == 200
    assert _me(client)["email"] == "ana@example.com"


def test_an_email_change_cancels_reset_links_sent_to_the_old_address(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    """Confirming an email change consumes every outstanding `reset_password` token too
    (fixed after L6): a reset link already delivered to the old mailbox (often the reason for
    moving: it is lost or compromised) stops working once the email has moved, so it can
    neither take over the account nor sign the real owner out."""
    signup(client)
    _reset(client, "ana@example.com")
    stale_reset = last_token(fastapi_app, "ana@example.com", "reset_password")
    assert _change(client, "ana.safe@example.com").status_code == 202
    change = last_token(fastapi_app, "ana.safe@example.com", "change_email_confirm")
    assert client.post(CONFIRM_CHANGE, json={"token": change}).status_code == 204
    with make_client(fastapi_app) as old_mailbox_holder:
        res = old_mailbox_holder.post(
            RESET_CONFIRM, json={"token": stale_reset, "new_password": "attacker passphrase"}
        )
        assert res.status_code == 400, "a reset link sent to the old address still works"
    assert client.get(ME).status_code == 200
    assert _login(client, "ana.safe@example.com").status_code == 200


def test_an_address_that_signs_up_after_the_change_request_wins(
    fastapi_app: FastAPI, db_session: Session
) -> None:
    """Ana asks to move to new@; before she opens the link, someone signs up as new@. Her
    confirmation is `409 email_taken` (and stays so: the token is not consumed), the new account
    is untouched, and Ana keeps her old address."""
    with make_client(fastapi_app) as ana, make_client(fastapi_app) as newcomer:
        signup(ana)
        assert _change(ana, "New.Person@Example.com").status_code == 202
        token = last_token(fastapi_app, "new.person@example.com", "change_email_confirm")
        assert (
            signup(newcomer, email="new.person@example.com", display_name="Nell").status_code == 201
        )
        for _ in range(2):
            res = ana.post(CONFIRM_CHANGE, json={"token": token})
            assert res.status_code == 409 and res.json()["detail"]["code"] == "email_taken"
        assert _me(ana)["email"] == "ana@example.com"
        nell = _me(newcomer)
        assert nell["email"] == "new.person@example.com" and nell["email_verified"] is True
        assert _login(newcomer, "new.person@example.com").status_code == 200
    stored = db_session.scalars(select(User.email).order_by(User.email)).all()
    assert stored == ["ana@example.com", "new.person@example.com"]


def test_the_old_address_is_free_for_a_new_account_after_a_change(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as ana, make_client(fastapi_app) as later:
        signup(ana)
        _change(ana, "ana.moved@example.com")
        token = last_token(fastapi_app, "ana.moved@example.com", "change_email_confirm")
        assert ana.post(CONFIRM_CHANGE, json={"token": token}).status_code == 204
        assert signup(later, email="ANA@example.com", display_name="Another Ana").status_code == 201
        # Ana's old verification and reset requests no longer reach her account.
        assert _login(later, "ana@example.com").json()["user"]["id"] != _me(ana)["id"]


# --- normalisation -----------------------------------------------------------------------------


def test_case_variants_reach_one_account_everywhere(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as client, make_client(fastapi_app) as other:
        res = signup(client, email="Bob.Smith@Example.COM", display_name="Bob")
        assert res.status_code == 201 and res.json()["user"]["email"] == "bob.smith@example.com"
        dup = signup(other, email="BOB.SMITH@example.com", display_name="Bob 2")
        assert dup.status_code == 409 and dup.json()["detail"]["code"] == "email_taken"
        assert _login(other, "bOb.SmItH@eXaMpLe.CoM").status_code == 200
        before = len(outbox(fastapi_app).to("bob.smith@example.com"))
        _reset(other, "BOB.SMITH@EXAMPLE.COM")
        assert len(outbox(fastapi_app).to("bob.smith@example.com")) == before + 1
        res = _change(client, "Bob.Smith@EXAMPLE.com")
        assert res.status_code == 422 and res.json()["detail"]["code"] == "email_unchanged"


def test_idn_and_punycode_forms_of_one_address_are_one_account(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as client, make_client(fastapi_app) as other:
        res = signup(client, email="ana@xn--exmple-cua.com", display_name="Ana")
        assert res.status_code == 201
        stored = res.json()["user"]["email"]
        assert stored == "ana@ex\u00e4mple.com"
        dup = signup(other, email="ANA@EX\u00c4MPLE.COM", display_name="Ana 2")
        assert dup.status_code == 409
        assert _login(other, "ana@ex\u00e4mple.com").status_code == 200
        before = len(outbox(fastapi_app).to(stored))
        _reset(other, "ana@xn--exmple-cua.com")
        assert len(outbox(fastapi_app).to(stored)) == before + 1
        res = _change(client, "ana@xn--exmple-cua.com")
        assert res.status_code == 422 and res.json()["detail"]["code"] == "email_unchanged"


def test_decomposed_and_composed_accents_in_the_local_part_are_one_account(
    fastapi_app: FastAPI,
) -> None:
    with make_client(fastapi_app) as client, make_client(fastapi_app) as other:
        assert signup(client, email="jos\u00e9@example.com", display_name="Jose").status_code == 201
        dup = signup(other, email="jose\u0301@example.com", display_name="Jose 2")
        assert dup.status_code == 409
        assert _login(other, "JOSE\u0301@example.com").status_code == 200


@pytest.mark.parametrize(
    "email",
    ["ana@example.com.", "ana\u200b@example.com", "ana\uff20example.com", "ana@exa mple.com"],
)
def test_malformed_addresses_are_refused_at_every_entry_point_without_echo(
    fastapi_app: FastAPI, email: str
) -> None:
    with make_client(fastapi_app) as client:
        res = client.post(SIGNUP, json={**_signup_body(), "email": email})
        assert res.status_code == 422
        signup(client)
        for res in (
            _login(client, email),
            _reset(client, email),
            _change(client, email),
        ):
            assert res.status_code == 422, (email, res.request.url)
            assert email not in res.text
            for entry in res.json()["detail"]:
                assert "input" not in entry


def _signup_body() -> dict[str, Any]:
    from tests.conftest import signup_payload

    return signup_payload(email="fresh@example.com")


# --- dead accounts -----------------------------------------------------------------------------


def test_links_of_a_deleted_account_are_dead(fastapi_app: FastAPI, db_session: Session) -> None:
    with make_client(fastapi_app) as client:
        signup(client, verify=False)
        verify = last_token(fastapi_app, "ana@example.com", "verify_email")
        _reset(client, "ana@example.com")
        reset = last_token(fastapi_app, "ana@example.com", "reset_password")
        res = client.post(DELETE_ACCOUNT, json={"password": DEFAULT_PASSWORD, "confirm": "DELETE"})
        assert res.status_code == 204, res.text
        assert client.post(VERIFY, json={"token": verify}).json()["detail"] == INVALID
        res = client.post(RESET_CONFIRM, json={"token": reset, "new_password": NEW_PASSWORD})
        assert res.json()["detail"] == INVALID
    assert db_session.scalars(select(AuthToken)).all() == []


def test_links_of_a_deactivated_account_are_invalid_and_change_nothing(
    client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    signup(client, verify=False)
    verify = last_token(fastapi_app, "ana@example.com", "verify_email")
    _reset(client, "ana@example.com")
    reset = last_token(fastapi_app, "ana@example.com", "reset_password")
    user = db_session.scalars(select(User)).one()
    user.is_active = False
    db_session.commit()
    assert client.post(VERIFY, json={"token": verify}).json()["detail"] == INVALID
    res = client.post(RESET_CONFIRM, json={"token": reset, "new_password": NEW_PASSWORD})
    assert res.json()["detail"] == INVALID
    db_session.expire_all()
    user = db_session.scalars(select(User)).one()
    assert user.email_verified_at is None and user.token_version == 0
    # A deactivated account requesting a reset gets the neutral answer and no email.
    before = len(outbox(fastapi_app).to("ana@example.com"))
    assert _reset(client, "ana@example.com").status_code == 202
    assert len(outbox(fastapi_app).to("ana@example.com")) == before
