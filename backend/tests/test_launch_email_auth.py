"""Launch final F-1: email verification, password reset and email change (docs/API.md "Auth
endpoints"; launch-final defaults 1-3).

Every email goes to the app's in-memory backend (`EMAIL_BACKEND=memory` in tests); links are
followed by reading the token from the message, exactly as a person would.
"""

import logging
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
from app.services import account_email
from tests.conftest import (
    DEFAULT_PASSWORD,
    FakeClock,
    last_token,
    make_client,
    outbox,
    rate_limiters,
    signup,
)

ME = "/api/v1/auth/me"
LOGIN = "/api/v1/auth/login"
VERIFY = "/api/v1/auth/verify-email"
RESEND = "/api/v1/auth/resend-verification"
RESET_REQUEST = "/api/v1/auth/password-reset/request"
RESET_CONFIRM = "/api/v1/auth/password-reset/confirm"
CHANGE_EMAIL = "/api/v1/auth/change-email"
CONFIRM_CHANGE = "/api/v1/auth/confirm-email-change"
CHANGE_PASSWORD = "/api/v1/auth/change-password"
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


def _verified(client: TestClient) -> bool:
    return bool(client.get(ME).json()["user"]["email_verified"])


# --- verification ------------------------------------------------------------------------------


def test_signup_sends_one_verification_email_and_starts_unverified(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    res = signup(client, verify=False)
    assert res.status_code == 201
    assert res.json()["user"]["email_verified"] is False
    sent = outbox(fastapi_app).to("ana@example.com")
    assert [m.template for m in sent] == ["verify_email"]
    message = sent[0]
    assert message.link is not None
    assert message.link.startswith("http://localhost:3000/verify-email#token=")
    assert message.link in message.text and "<img" not in message.html
    assert _verified(client) is False


def test_verify_email_marks_verified_and_the_token_is_single_use(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    assert client.post(VERIFY, json={"token": token}).status_code == 204
    assert _verified(client) is True
    again = client.post(VERIFY, json={"token": token})
    assert again.status_code == 400
    assert again.json()["detail"] == INVALID


def test_verification_link_works_without_being_signed_in(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    with make_client(fastapi_app) as anonymous:
        assert anonymous.post(VERIFY, json={"token": token}).status_code == 204
    assert _verified(client) is True


@pytest.mark.parametrize("token", ["", "x", "not-a-real-token", "A" * 43, "a" * 512])
def test_unknown_tokens_are_one_400(client: TestClient, token: str) -> None:
    res = client.post(VERIFY, json={"token": token})
    if token == "":
        assert res.status_code == 422  # empty string fails the body schema
        return
    assert res.status_code == 400
    assert res.json()["detail"] == INVALID


def test_verification_token_expires_after_24_hours(
    client: TestClient, fastapi_app: FastAPI, clock: Clock
) -> None:
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    clock.now += timedelta(hours=24, seconds=1)
    res = client.post(VERIFY, json={"token": token})
    assert res.status_code == 400 and res.json()["detail"] == INVALID
    clock.now -= timedelta(seconds=2)
    assert client.post(VERIFY, json={"token": token}).status_code == 204


def test_token_of_one_purpose_is_not_accepted_for_another(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    res = client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    assert res.status_code == 400 and res.json()["detail"] == INVALID
    assert client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 400
    assert client.post(VERIFY, json={"token": token}).status_code == 204  # still unused


def test_only_the_token_hash_is_stored(
    client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    signup(client, verify=False)
    token = last_token(fastapi_app, "ana@example.com", "verify_email")
    rows = db_session.scalars(select(AuthToken)).all()
    assert len(rows) == 1
    assert rows[0].token_hash == account_email.hash_token(token)
    assert token not in repr(rows[0]) and rows[0].token_hash not in repr(rows[0])


def test_resend_verification_sends_a_new_link_and_both_work_until_one_is_used(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client, verify=False)
    first = last_token(fastapi_app, "ana@example.com", "verify_email")
    assert client.post(RESEND).status_code == 204
    second = last_token(fastapi_app, "ana@example.com", "verify_email")
    assert first != second
    assert client.post(VERIFY, json={"token": second}).status_code == 204
    # Verifying consumes every outstanding verification token.
    assert client.post(VERIFY, json={"token": first}).status_code == 400


def test_resend_verification_requires_sign_in(client: TestClient) -> None:
    res = client.post(RESEND)
    assert res.status_code == 401


def test_resend_when_already_verified_sends_nothing(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    before = len(outbox(fastapi_app).outbox)
    assert auth_client.post(RESEND).status_code == 204
    assert len(outbox(fastapi_app).outbox) == before


def test_resend_verification_is_rate_limited_per_user(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client, verify=False)
    for _ in range(3):
        assert client.post(RESEND).status_code == 204
    res = client.post(RESEND)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["Retry-After"]) >= 1


def test_resend_reports_a_mail_server_failure(client: TestClient, fastapi_app: FastAPI) -> None:
    signup(client, verify=False)
    outbox(fastapi_app).fail_with = ConnectionRefusedError
    res = client.post(RESEND)
    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "email_unavailable"


def test_signup_still_succeeds_when_the_mail_server_fails(
    client: TestClient, fastapi_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    outbox(fastapi_app).fail_with = TimeoutError
    with caplog.at_level(logging.WARNING):
        res = signup(client, verify=False)
    assert res.status_code == 201
    assert "email not sent template=verify_email error=TimeoutError" in caplog.text
    assert "ana@example.com" not in caplog.text


# --- password reset ----------------------------------------------------------------------------


def _request_reset(client: TestClient, email: str) -> Any:
    return client.post(RESET_REQUEST, json={"email": email})


def test_reset_request_is_the_same_for_known_and_unknown_emails(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client)
    known = _request_reset(client, "Ana@Example.com")
    unknown = _request_reset(client, "nobody@example.com")
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json() == {"status": "accepted"}
    assert set(known.headers) == set(unknown.headers)
    assert [m.template for m in outbox(fastapi_app).to("ana@example.com")][-1] == ("reset_password")
    assert outbox(fastapi_app).to("nobody@example.com") == []


def test_reset_request_for_an_inactive_account_sends_nothing(
    client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    signup(client)
    user = db_session.scalar(select(User).where(User.email == "ana@example.com"))
    assert user is not None
    user.is_active = False
    db_session.commit()
    res = _request_reset(client, "ana@example.com")
    assert res.status_code == 202 and res.json() == {"status": "accepted"}
    assert "reset_password" not in [m.template for m in outbox(fastapi_app).outbox]


def test_reset_request_takes_the_same_minimum_time_either_way(
    db_session: Session, fastapi_app: FastAPI
) -> None:
    """Both branches sleep up to `PASSWORD_RESET_MIN_RESPONSE_SECONDS`, measured on an injected
    clock (no wall-clock flakiness)."""
    settings = get_settings().model_copy(update={"password_reset_min_response_seconds": 0.4})
    limiters = rate_limiters(fastapi_app)
    db_session.add(User(email="real@example.com", password_hash="x", is_active=True))
    db_session.commit()
    for email in ("real@example.com", "ghost@example.com"):
        ticks = iter([10.0, 10.05])
        slept: list[float] = []
        messages = account_email.request_password_reset(
            db_session,
            email,
            limiters,
            None,
            settings,
            datetime.now(UTC),
            clock=lambda ticks=ticks: next(ticks),  # type: ignore[misc]
            sleep=slept.append,
        )
        assert slept == [pytest.approx(0.35)]
        assert len(messages) == (1 if email.startswith("real") else 0)


def test_reset_request_rate_limited_per_email_whether_or_not_it_exists(
    client: TestClient,
) -> None:
    signup(client)
    for email in ("ana@example.com", "ghost@example.com"):
        for _ in range(3):
            assert _request_reset(client, email).status_code == 202
        res = _request_reset(client, email)
        assert res.status_code == 429
        assert res.json()["detail"]["code"] == "rate_limited"


def test_reset_request_rate_limited_per_ip(client: TestClient) -> None:
    for index in range(10):
        assert _request_reset(client, f"p{index}@example.com").status_code == 202
    assert _request_reset(client, "p11@example.com").status_code == 429


def test_reset_confirm_changes_password_signs_out_everywhere_and_notifies(
    fastapi_app: FastAPI,
) -> None:
    with make_client(fastapi_app) as phone, make_client(fastapi_app) as laptop:
        signup(phone)
        assert (
            laptop.post(
                LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD}
            ).status_code
            == 200
        )
        _request_reset(laptop, "ana@example.com")
        token = last_token(fastapi_app, "ana@example.com", "reset_password")
        res = laptop.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
        assert res.status_code == 204
        assert phone.get(ME).status_code == 401
        assert laptop.get(ME).status_code == 401
        old = laptop.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
        assert old.status_code == 401
        new = laptop.post(LOGIN, json={"email": "ana@example.com", "password": NEW_PASSWORD})
        assert new.status_code == 200
        templates = [m.template for m in outbox(fastapi_app).to("ana@example.com")]
        assert templates[-1] == "password_changed"
        # Reuse fails.
        again = laptop.post(RESET_CONFIRM, json={"token": token, "new_password": "x" * 12})
        assert again.status_code == 400 and again.json()["detail"] == INVALID


def test_reset_consumes_every_outstanding_reset_token(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client)
    _request_reset(client, "ana@example.com")
    first = last_token(fastapi_app, "ana@example.com", "reset_password")
    _request_reset(client, "ana@example.com")
    second = last_token(fastapi_app, "ana@example.com", "reset_password")
    assert (
        client.post(RESET_CONFIRM, json={"token": second, "new_password": NEW_PASSWORD}).status_code
        == 204
    )
    res = client.post(RESET_CONFIRM, json={"token": first, "new_password": "another one 123"})
    assert res.status_code == 400


def test_reset_token_expires_after_30_minutes(
    client: TestClient, fastapi_app: FastAPI, clock: Clock
) -> None:
    signup(client)
    _request_reset(client, "ana@example.com")
    token = last_token(fastapi_app, "ana@example.com", "reset_password")
    clock.now += timedelta(minutes=30)
    res = client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    assert res.status_code == 400 and res.json()["detail"] == INVALID


def test_reset_verifies_an_unverified_email(client: TestClient, fastapi_app: FastAPI) -> None:
    signup(client, verify=False)
    _request_reset(client, "ana@example.com")
    token = last_token(fastapi_app, "ana@example.com", "reset_password")
    client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    client.post(LOGIN, json={"email": "ana@example.com", "password": NEW_PASSWORD})
    assert _verified(client) is True


def test_reset_rejects_a_short_password_without_consuming_the_token(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    signup(client)
    _request_reset(client, "ana@example.com")
    token = last_token(fastapi_app, "ana@example.com", "reset_password")
    assert (
        client.post(RESET_CONFIRM, json={"token": token, "new_password": "short"}).status_code
        == 422
    )
    assert (
        client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD}).status_code
        == 204
    )


def test_change_password_sends_a_notice(auth_client: TestClient, fastapi_app: FastAPI) -> None:
    res = auth_client.post(
        CHANGE_PASSWORD,
        json={"current_password": DEFAULT_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert res.status_code == 200
    assert outbox(fastapi_app).to("ana@example.com")[-1].template == "password_changed"


def test_reset_flow_never_logs_addresses_tokens_or_links(
    client: TestClient, fastapi_app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        signup(client)
        _request_reset(client, "ana@example.com")
        _request_reset(client, "ghost@example.com")
        token = last_token(fastapi_app, "ana@example.com", "reset_password")
        client.post(RESET_CONFIRM, json={"token": token, "new_password": NEW_PASSWORD})
    for secret in ("ana@example.com", "ghost@example.com", token, "#token=", NEW_PASSWORD):
        assert secret not in caplog.text


# --- email change ------------------------------------------------------------------------------


def _change(client: TestClient, new_email: str, password: str = DEFAULT_PASSWORD) -> Any:
    return client.post(CHANGE_EMAIL, json={"new_email": new_email, "password": password})


def test_email_change_confirms_to_the_new_address_and_notifies_the_old(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    res = _change(auth_client, "Ana.New@Example.com")
    assert res.status_code == 202 and res.json() == {"status": "accepted"}
    notice = outbox(fastapi_app).to("ana@example.com")[-1]
    assert notice.template == "change_email_notice"
    assert "ana.new" not in notice.text  # the new address is not revealed to the old inbox
    token = last_token(fastapi_app, "ana.new@example.com", "change_email_confirm")
    assert auth_client.get(ME).json()["user"]["email"] == "ana@example.com"  # not yet
    assert auth_client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 204
    me = auth_client.get(ME).json()["user"]
    assert me["email"] == "ana.new@example.com" and me["email_verified"] is True
    assert auth_client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 400
    login = auth_client.post(
        LOGIN, json={"email": "ana.new@example.com", "password": DEFAULT_PASSWORD}
    )
    assert login.status_code == 200


def test_email_change_wrong_password_sends_nothing(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    before = len(outbox(fastapi_app).outbox)
    res = _change(auth_client, "x@example.com", password="wrong password")
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "wrong_password"
    assert len(outbox(fastapi_app).outbox) == before


def test_email_change_to_the_same_address_is_422(auth_client: TestClient) -> None:
    res = _change(auth_client, "ANA@example.com")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "email_unchanged"


def test_email_change_to_a_taken_address_is_accepted_then_409_at_confirm(
    auth_client: TestClient, other_client: TestClient, fastapi_app: FastAPI
) -> None:
    res = _change(auth_client, "bo@example.com")
    assert res.status_code == 202  # the request does not reveal that bo@ has an account
    token = last_token(fastapi_app, "bo@example.com", "change_email_confirm")
    res = auth_client.post(CONFIRM_CHANGE, json={"token": token})
    assert res.status_code == 409
    assert res.json()["detail"] == {
        "code": "email_taken",
        "message": "That email address can't be used. Please choose a different one.",
    }
    assert auth_client.get(ME).json()["user"]["email"] == "ana@example.com"


def test_only_the_newest_email_change_link_works(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    _change(auth_client, "first@example.com")
    first = last_token(fastapi_app, "first@example.com", "change_email_confirm")
    _change(auth_client, "second@example.com")
    second = last_token(fastapi_app, "second@example.com", "change_email_confirm")
    assert auth_client.post(CONFIRM_CHANGE, json={"token": first}).status_code == 400
    assert auth_client.post(CONFIRM_CHANGE, json={"token": second}).status_code == 204


def test_password_change_cancels_a_pending_email_change(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    _change(auth_client, "attacker@example.com")
    token = last_token(fastapi_app, "attacker@example.com", "change_email_confirm")
    auth_client.post(
        CHANGE_PASSWORD,
        json={"current_password": DEFAULT_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert auth_client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 400


def test_email_change_link_expires_after_24_hours(
    auth_client: TestClient, fastapi_app: FastAPI, clock: Clock
) -> None:
    _change(auth_client, "later@example.com")
    token = last_token(fastapi_app, "later@example.com", "change_email_confirm")
    clock.now += timedelta(hours=24)
    assert auth_client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 400


def test_email_change_requires_sign_in(client: TestClient) -> None:
    assert _change(client, "x@example.com").status_code == 401


def test_email_change_is_rate_limited_per_user(auth_client: TestClient) -> None:
    for index in range(3):
        assert _change(auth_client, f"n{index}@example.com").status_code == 202
    res = _change(auth_client, "n9@example.com")
    assert res.status_code == 429


def test_email_change_password_attempts_count_like_logins(
    auth_client: TestClient, fastapi_app: FastAPI
) -> None:
    limiters = rate_limiters(fastapi_app)
    limiters.login = limiters.login.replace(max_attempts=2, clock=FakeClock())
    for _ in range(2):
        assert _change(auth_client, "x@example.com", password="nope nope").status_code == 400
    assert _change(auth_client, "x@example.com").status_code == 429


def test_change_email_after_verification_moves_the_verified_flag(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    """An unverified account that changes its email ends verified on the new address only via
    the link; an outstanding verification link for the old address stops working."""
    signup(client, verify=False)
    old_verify = last_token(fastapi_app, "ana@example.com", "verify_email")
    _change(client, "ana2@example.com")
    token = last_token(fastapi_app, "ana2@example.com", "change_email_confirm")
    assert client.post(CONFIRM_CHANGE, json={"token": token}).status_code == 204
    assert client.post(VERIFY, json={"token": old_verify}).status_code == 400
    assert _verified(client) is True


# --- AuthResponse ------------------------------------------------------------------------------


def test_auth_response_user_has_email_verified_and_nothing_secret(
    client: TestClient,
) -> None:
    body = signup(client, verify=False).json()
    assert set(body["user"]) == {"id", "email", "created_at", "email_verified", "primary_use"}


@pytest.fixture()
def settings_override(fastapi_app: FastAPI) -> Iterator[dict[str, Any]]:
    overrides: dict[str, Any] = {}

    def provide() -> Any:
        return get_settings().model_copy(update=overrides)

    fastapi_app.dependency_overrides[get_settings_dep] = provide
    yield overrides


def test_links_use_public_base_url(
    client: TestClient, fastapi_app: FastAPI, settings_override: dict[str, Any]
) -> None:
    settings_override["public_base_url"] = "https://zamor.example"
    signup(client, verify=False)
    link = outbox(fastapi_app).to("ana@example.com")[-1].link
    assert link is not None and link.startswith("https://zamor.example/verify-email#token=")


def test_auth_tokens_reference_their_owner_only() -> None:
    """`AuthToken` rows hold the owner's id, the hash and the request; nothing else."""
    assert set(AuthToken.__table__.c.keys()) == {
        "id",
        "user_id",
        "purpose",
        "token_hash",
        "new_email",
        "expires_at",
        "used_at",
        "created_at",
        "updated_at",
    }


# --- NFKC email normalisation (L6 decision e) --------------------------------------------------

FULLWIDTH_ANA = (
    "".join(chr(0xFF41 - 0x61 + ord(c)) for c in "ana") + "@example.com"
)  # full-width "ana" in the local part


@pytest.mark.parametrize(
    "schema_email",
    [
        ("app.schemas.auth", "SignupRequest", "email"),
        ("app.schemas.auth", "LoginRequest", "email"),
        ("app.schemas.auth", "PasswordResetRequest", "email"),
        ("app.schemas.auth", "ChangeEmailRequest", "new_email"),
        ("app.schemas.sharing", "GrantCreate", "grantee_email"),
        ("app.schemas.waitlist", "WaitlistRequest", "email"),
    ],
)
def test_every_email_field_uses_the_normalised_type(schema_email: tuple[str, str, str]) -> None:
    import importlib
    from typing import Annotated

    from pydantic import TypeAdapter

    module, model, field = schema_email
    info = getattr(importlib.import_module(module), model).model_fields[field]
    adapter: TypeAdapter[str] = TypeAdapter(Annotated[info.annotation, *info.metadata])
    assert adapter.validate_python(FULLWIDTH_ANA) == "ana@example.com", (model, field)
    assert adapter.validate_python("  Ana@Example.COM ") == "ana@example.com"


def test_a_full_width_local_part_is_the_same_account(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as client, make_client(fastapi_app) as other:
        res = signup(client, email=FULLWIDTH_ANA, display_name="Ana")
        assert res.status_code == 201, res.text
        assert res.json()["user"]["email"] == "ana@example.com"
        assert signup(other, email="ana@example.com", display_name="Ana 2").status_code == 409
        res = other.post(
            "/api/v1/auth/login",
            json={"email": FULLWIDTH_ANA.upper(), "password": DEFAULT_PASSWORD},
        )
        assert res.status_code == 200
