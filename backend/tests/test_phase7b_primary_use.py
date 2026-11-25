"""Phase 7b T5 (AC7b.12, backend half): the account's `primary_use` (docs/API.md
"POST /auth/signup", "PATCH /auth/profile"; docs/DATA_MODEL.md "users").

Signup records it (default `athlete`), every `AuthResponse` carries it on `user`, a person
under 18 can only be `athlete` (`403 adults_only`, after the unchanged under-13 rule), it can be
changed later through `PATCH /auth/profile` under the same adult rule, and the account export
includes it in JSON, CSV and PDF.
"""

import contextlib
import csv
import io
import re
import zipfile
import zlib
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_now
from app.db.models import Athlete, User
from app.services.account_export import PROFILE_USER_COLUMNS
from tests.conftest import DEFAULT_PASSWORD, api_create_session, signup, signup_payload

SIGNUP = "/api/v1/auth/signup"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
PROFILE = "/api/v1/auth/profile"
EXPORT = "/api/v1/account/export"

FIXED_NOW = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)
ADULTS_ONLY_MESSAGE = "This part of Zamor is for people aged 18 or over."


@pytest.fixture()
def frozen_now(fastapi_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Signup's age check uses `app.services.auth.utcnow`; the profile route uses `get_now`."""
    monkeypatch.setattr("app.services.auth.utcnow", lambda: FIXED_NOW)
    fastapi_app.dependency_overrides[get_now] = lambda: FIXED_NOW
    return FIXED_NOW


def _count(db: Session, model: type[User] | type[Athlete]) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _assert_adults_only(res: Any) -> None:
    assert res.status_code == 403, res.text
    assert res.json() == {"detail": {"code": "adults_only", "message": ADULTS_ONLY_MESSAGE}}


# --- signup ---------------------------------------------------------------------------------


def test_signup_defaults_to_athlete_for_existing_clients(
    client: TestClient, db_session: Session
) -> None:
    res = signup(client)
    assert res.status_code == 201, res.text
    assert res.json()["user"]["primary_use"] == "athlete"
    stored = db_session.scalars(select(User)).one()
    assert stored.primary_use == "athlete"


@pytest.mark.parametrize("primary_use", ["athlete", "staff", "guardian"])
def test_adult_signup_records_primary_use_on_every_auth_response(
    client: TestClient, db_session: Session, primary_use: str
) -> None:
    res = signup(client, verify=False, primary_use=primary_use)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["user"]["primary_use"] == primary_use
    assert "primary_use" not in body["athlete"]
    assert db_session.scalars(select(User)).one().primary_use == primary_use

    assert client.get(ME).json() == body
    client.post("/api/v1/auth/logout")
    login = client.post(LOGIN, json={"email": "ana@example.com", "password": DEFAULT_PASSWORD})
    assert login.status_code == 200, login.text
    assert login.json()["user"]["primary_use"] == primary_use


def test_unknown_or_null_primary_use_is_422(client: TestClient, db_session: Session) -> None:
    for value in ("coach", "parent", "", None, 1):
        res = client.post(SIGNUP, json=signup_payload(primary_use=value))
        assert res.status_code == 422, (value, res.text)
    assert _count(db_session, User) == 0


@pytest.mark.parametrize("primary_use", ["staff", "guardian"])
@pytest.mark.parametrize(
    "date_of_birth",
    [
        "2013-09-28",  # 13 today
        "2009-03-15",  # 17
        "2008-09-29",  # 18 tomorrow: still a minor
    ],
)
def test_minor_supporter_signup_is_adults_only_and_stores_nothing(
    client: TestClient,
    db_session: Session,
    frozen_now: datetime,
    primary_use: str,
    date_of_birth: str,
) -> None:
    res = signup(client, date_of_birth=date_of_birth, primary_use=primary_use)
    _assert_adults_only(res)
    assert _count(db_session, User) == 0
    assert _count(db_session, Athlete) == 0
    assert client.get(ME).status_code == 401  # no cookie was set


def test_minor_can_still_sign_up_as_athlete(
    client: TestClient, db_session: Session, frozen_now: datetime
) -> None:
    res = signup(client, date_of_birth="2009-03-15", primary_use="athlete")
    assert res.status_code == 201, res.text
    assert res.json()["athlete"]["is_minor"] is True
    assert res.json()["user"]["primary_use"] == "athlete"


@pytest.mark.parametrize("primary_use", ["staff", "guardian"])
def test_adult_on_18th_birthday_may_sign_up_as_supporter(
    client: TestClient, frozen_now: datetime, primary_use: str
) -> None:
    res = signup(client, date_of_birth="2008-09-28", primary_use=primary_use)
    assert res.status_code == 201, res.text
    assert res.json()["athlete"]["is_minor"] is False
    assert res.json()["user"]["primary_use"] == primary_use


@pytest.mark.parametrize("primary_use", ["athlete", "staff", "guardian"])
def test_under_13_rule_runs_first_and_is_unchanged(
    client: TestClient, db_session: Session, frozen_now: datetime, primary_use: str
) -> None:
    res = signup(client, date_of_birth="2013-09-29", primary_use=primary_use)
    assert res.status_code == 403, res.text
    assert res.json()["detail"]["code"] == "signup_under_13"
    assert _count(db_session, User) == 0


def test_age_uses_the_signup_timezone(client: TestClient, frozen_now: datetime) -> None:
    """At 12:00 UTC on 2026-09-28 it is already 2026-09-29 in Kiritimati (UTC+14): someone born
    2008-09-29 is 18 there, still 17 in UTC."""
    minor = signup(client, date_of_birth="2008-09-29", timezone="UTC", primary_use="staff")
    _assert_adults_only(minor)
    adult = signup(
        client, date_of_birth="2008-09-29", timezone="Pacific/Kiritimati", primary_use="staff"
    )
    assert adult.status_code == 201, adult.text


# --- PATCH /auth/profile --------------------------------------------------------------------


@pytest.mark.parametrize("primary_use", ["staff", "guardian", "athlete"])
def test_adult_can_change_primary_use(
    client: TestClient, db_session: Session, frozen_now: datetime, primary_use: str
) -> None:
    signup(client, primary_use="guardian" if primary_use == "athlete" else "athlete")
    res = client.patch(PROFILE, json={"primary_use": primary_use})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["primary_use"] == primary_use
    assert client.get(ME).json()["user"]["primary_use"] == primary_use
    db_session.expire_all()
    assert db_session.scalars(select(User)).one().primary_use == primary_use


@pytest.mark.parametrize("primary_use", ["staff", "guardian"])
def test_minor_cannot_change_to_a_supporter_use(
    client: TestClient, db_session: Session, frozen_now: datetime, primary_use: str
) -> None:
    signup(client, date_of_birth="2009-03-15")
    res = client.patch(PROFILE, json={"primary_use": primary_use, "display_name": "Renamed"})
    _assert_adults_only(res)
    db_session.expire_all()
    assert db_session.scalars(select(User)).one().primary_use == "athlete"
    assert db_session.scalars(select(Athlete)).one().display_name == "Ana"  # nothing changed
    # Choosing `athlete` (a no-op here) is always allowed.
    ok = client.patch(PROFILE, json={"primary_use": "athlete"})
    assert ok.status_code == 200, ok.text


def test_minor_rule_uses_the_date_of_birth_not_the_stored_flag(
    fastapi_app: FastAPI, client: TestClient, db_session: Session, frozen_now: datetime
) -> None:
    """Signed up at 17 (`is_minor` stored true); after the 18th birthday the change is allowed."""
    signup(client, date_of_birth="2008-09-29")
    _assert_adults_only(client.patch(PROFILE, json={"primary_use": "staff"}))
    fastapi_app.dependency_overrides[get_now] = lambda: datetime(2026, 9, 29, 0, 0, tzinfo=UTC)
    res = client.patch(PROFILE, json={"primary_use": "staff"})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["primary_use"] == "staff"


def test_primary_use_cannot_be_null_or_unknown(client: TestClient, frozen_now: datetime) -> None:
    signup(client)
    for value in (None, "coach"):
        res = client.patch(PROFILE, json={"primary_use": value})
        assert res.status_code == 422, (value, res.text)


def test_profile_change_needs_login(client: TestClient) -> None:
    assert client.patch(PROFILE, json={"primary_use": "staff"}).status_code == 401


def test_supporter_account_still_logs_its_own_training(
    client: TestClient, frozen_now: datetime
) -> None:
    """`primary_use` picks a home screen only: a staff account keeps its own athlete profile
    and can log and list its own training."""
    signup(client, primary_use="staff")
    created = api_create_session(client)
    listed = client.get("/api/v1/sessions")
    assert listed.status_code == 200, listed.text
    assert [item["id"] for item in listed.json()["items"]] == [created["id"]]


@pytest.mark.parametrize("primary_use", ["staff", "guardian"])
def test_primary_use_grants_no_access_to_other_athletes(
    client: TestClient, other_client: TestClient, frozen_now: datetime, primary_use: str
) -> None:
    """Default-deny: a `staff` or `guardian` account sees nobody else's data without a grant."""
    athlete = signup(client, email="ath@example.com").json()["athlete"]["id"]
    api_create_session(client)
    signup(other_client, email="supporter@example.com", primary_use=primary_use)
    res = other_client.get(f"/api/v1/shared/athletes/{athlete}/sessions")
    assert res.status_code == 404, res.text
    assert other_client.get("/api/v1/shared/athletes").json()["items"] == []


# --- account export -------------------------------------------------------------------------


def test_profile_user_columns_cover_every_exportable_users_column() -> None:
    exportable = {c.name for c in User.__table__.c} - {"password_hash", "token_version"}
    assert set(PROFILE_USER_COLUMNS) == exportable


def _pdf_text(content: bytes) -> str:
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", content, re.DOTALL):
        data = match.group(1)
        with contextlib.suppress(zlib.error):
            data = zlib.decompress(data)
        chunks.append(data.decode("latin-1"))
    return "\n".join(chunks)


def test_export_includes_primary_use_in_json_csv_and_pdf(
    client: TestClient, frozen_now: datetime
) -> None:
    signup(client, primary_use="guardian")

    as_json = client.get(EXPORT, params={"format": "json"})
    assert as_json.status_code == 200, as_json.text
    assert as_json.json()["profile"]["primary_use"] == "guardian"

    as_csv = client.get(EXPORT, params={"format": "csv"})
    assert as_csv.status_code == 200, as_csv.text
    with zipfile.ZipFile(io.BytesIO(as_csv.content)) as zf:
        rows = list(csv.DictReader(io.StringIO(zf.read("profile.csv").decode("utf-8-sig"))))
    assert rows[0]["primary_use"] == "guardian"

    as_pdf = client.get(EXPORT, params={"format": "pdf"})
    assert as_pdf.status_code == 200, as_pdf.text
    text = _pdf_text(as_pdf.content)
    assert "Main use" in text
    assert "Parent or guardian" in text
