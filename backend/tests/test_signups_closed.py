"""The signup switch (`SIGNUPS_OPEN`; docs/API.md "`POST /auth/signup`", "`GET /legal`")."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_settings_dep
from app.core.config import Settings, get_settings
from app.db.models import Athlete, RateLimitEvent, User
from app.safety.language import find_violations
from tests.conftest import outbox, signup, signup_payload

SIGNUP = "/api/v1/auth/signup"
LEGAL = "/api/v1/legal"
CLOSED = {
    "code": "signups_closed",
    "message": "Zamor isn't open for new accounts yet. You can join the waitlist on the home page.",
}


@pytest.fixture()
def closed(fastapi_app: FastAPI) -> Iterator[None]:
    settings = get_settings().model_copy(update={"signups_open": False})
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    yield
    fastapi_app.dependency_overrides.pop(get_settings_dep, None)


def _count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def test_signups_are_open_by_default(client: TestClient) -> None:
    assert Settings.model_fields["signups_open"].default is True
    assert client.get(LEGAL).json()["signups_open"] is True
    assert signup(client).status_code == 201


@pytest.mark.usefixtures("closed")
def test_closed_signup_is_refused_and_stores_nothing(
    client: TestClient, fastapi_app: FastAPI, db_session: Session
) -> None:
    res = client.post(SIGNUP, json=signup_payload())
    assert res.status_code == 403
    assert res.json()["detail"] == CLOSED
    assert "set-cookie" not in res.headers
    assert _count(db_session, User) == 0
    assert _count(db_session, Athlete) == 0
    assert _count(db_session, RateLimitEvent) == 0  # not counted against the signup limits
    assert outbox(fastapi_app).outbox == []


@pytest.mark.usefixtures("closed")
def test_closed_signup_gives_the_same_answer_whatever_the_request(client: TestClient) -> None:
    """Under 13, an existing email and stale legal versions all get the same 403, so the closed
    door says nothing about the person or about which accounts exist."""
    for overrides in (
        {"date_of_birth": "2020-01-01"},
        {"accepted_terms_version": "000000000000"},
        {"display_name": "call 555 123 4567"},
    ):
        res = client.post(SIGNUP, json=signup_payload(**overrides))
        assert (res.status_code, res.json()["detail"]) == (403, CLOSED)


def test_closed_signup_does_not_reveal_an_existing_account(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    assert signup(client, email="ana@example.com").status_code == 201
    settings = get_settings().model_copy(update={"signups_open": False})
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    try:
        res = client.post(SIGNUP, json=signup_payload(email="ana@example.com"))
        assert (res.status_code, res.json()["detail"]) == (403, CLOSED)
    finally:
        fastapi_app.dependency_overrides.pop(get_settings_dep, None)


def test_closing_signups_keeps_login_and_existing_accounts_working(
    client: TestClient, fastapi_app: FastAPI
) -> None:
    assert signup(client, email="ana@example.com").status_code == 201
    payload = signup_payload(email="ana@example.com")
    settings = get_settings().model_copy(update={"signups_open": False})
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    try:
        client.cookies.clear()
        res = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        assert res.status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 200
    finally:
        fastapi_app.dependency_overrides.pop(get_settings_dep, None)


@pytest.mark.usefixtures("closed")
def test_closed_signups_leave_the_waitlist_open_and_are_reported_by_legal(
    client: TestClient,
) -> None:
    body = client.get(LEGAL).json()
    assert set(body) == {"terms_version", "privacy_version", "is_template", "signups_open"}
    assert body["signups_open"] is False
    res = client.post("/api/v1/waitlist", json={"email": "new@example.com", "age_confirmed": True})
    assert res.status_code == 202


def test_the_closed_message_passes_the_language_checker() -> None:
    assert find_violations(CLOSED["message"]) == []
