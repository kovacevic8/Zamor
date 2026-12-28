"""Launch final: the email-verification gates (default 2), the display-name contact filter
(F-3, default 5) and legal acceptance (F-4, default 6)."""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.contact_filter import contains_contact_details, normalise
from app.core.legal import (
    TEMPLATE_MARKER,
    LegalDocuments,
    check_legal_documents,
    document_version,
    load_legal_documents,
)
from app.db.models import User
from tests.conftest import legal_versions, make_client, signup, signup_payload, verify_email_of

ME = "/api/v1/auth/me"
PROFILE = "/api/v1/auth/profile"
SIGNUP = "/api/v1/auth/signup"
NOT_VERIFIED = {
    "code": "email_not_verified",
    "message": "Please confirm your email address first. You can ask for a new link in Settings.",
}
NAME_REFUSED = {
    "code": "display_name_not_allowed",
    "message": "Names can't include contact details like phone numbers, emails or social handles.",
}
MINOR_DOB = "2010-06-01"


# --- verification gates ------------------------------------------------------------------------


def _grant(client: TestClient, grantee_email: str) -> Any:
    return client.post(
        "/api/v1/sharing/grants",
        json={
            "grantee_email": grantee_email,
            "role": "coach",
            "categories": ["training"],
            "purpose": "Autumn block",
            "ends_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
        },
    )


def test_unverified_account_cannot_create_a_grant_until_verified(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as owner, make_client(fastapi_app) as coach:
        signup(coach, email="coach@example.com", display_name="Coach")
        signup(owner, verify=False)
        res = _grant(owner, "coach@example.com")
        assert res.status_code == 403
        assert res.json()["detail"] == NOT_VERIFIED
        assert owner.get("/api/v1/sharing/grants").json()["items"] == []
        verify_email_of(owner, "ana@example.com")
        assert _grant(owner, "coach@example.com").status_code == 201


def test_unverified_minor_cannot_create_a_guardian_invite(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as minor:
        signup(minor, verify=False, date_of_birth=MINOR_DOB)
        res = minor.post("/api/v1/sharing/guardian-invites")
        assert res.status_code == 403 and res.json()["detail"] == NOT_VERIFIED
        verify_email_of(minor, "ana@example.com")
        assert minor.post("/api/v1/sharing/guardian-invites").status_code == 201


def test_unverified_adult_cannot_redeem_a_guardian_invite(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as minor, make_client(fastapi_app) as parent:
        signup(minor, date_of_birth=MINOR_DOB)
        code = minor.post("/api/v1/sharing/guardian-invites").json()["code"]
        signup(parent, verify=False, email="parent@example.com", display_name="Parent")
        res = parent.post("/api/v1/guardian/redeem", json={"code": code})
        assert res.status_code == 403 and res.json()["detail"] == NOT_VERIFIED
        verify_email_of(parent, "parent@example.com")
        assert parent.post("/api/v1/guardian/redeem", json={"code": code}).status_code == 201


@pytest.mark.parametrize("provider", ["whoop", "garmin"])
def test_unverified_account_cannot_start_a_connection(client: TestClient, provider: str) -> None:
    signup(client, verify=False)
    res = client.post(f"/api/v1/connections/{provider}/start")
    assert res.status_code == 403 and res.json()["detail"] == NOT_VERIFIED
    verify_email_of(client, "ana@example.com")
    after = client.post(f"/api/v1/connections/{provider}/start")
    assert after.status_code != 403  # past the gate (provider disabled in tests: 409)


def test_gates_are_401_before_403_without_a_cookie(client: TestClient) -> None:
    for method, path in (
        ("POST", "/api/v1/sharing/grants"),
        ("POST", "/api/v1/sharing/guardian-invites"),
        ("POST", "/api/v1/guardian/redeem"),
        ("POST", "/api/v1/connections/whoop/start"),
    ):
        assert client.request(method, path, json={}).status_code in (401, 422)


def test_unverified_accounts_can_still_log_training(client: TestClient) -> None:
    from tests.conftest import api_create_session

    signup(client, verify=False)
    api_create_session(client)
    assert client.get("/api/v1/sessions").status_code == 200


def test_existing_accounts_without_verification_are_gated(
    fastapi_app: FastAPI, db_session: Session
) -> None:
    """Migration 0017 leaves `email_verified_at` NULL: an older account is unverified."""
    with make_client(fastapi_app) as owner:
        signup(owner)
        user = db_session.scalar(select(User).where(User.email == "ana@example.com"))
        assert user is not None
        user.email_verified_at = None
        db_session.commit()
        assert owner.get(ME).json()["user"]["email_verified"] is False
        assert owner.post("/api/v1/sharing/guardian-invites").status_code == 403


# --- display names -----------------------------------------------------------------------------

REFUSED_NAMES = [
    "Ana 0912345678",
    "Ana +385 91 234 5678",
    "Ana 0 9 1 2 3 4 5 6 7",
    "Ana 091-234-5678",
    "Ana (091) 234.5678",
    "Ana \uff10\uff19\uff11\uff12\uff13\uff14\uff15\uff16\uff17",  # full-width digits
    "Ana \u0660\u0669\u0661\u0662\u0663\u0664\u0665\u0666\u0667",  # Arabic-Indic digits
    "Ana \u0966\u096f\u0967\u0968\u0969\u096a\u096b\u096c\u096d",  # Devanagari digits
    "Ana 0\u200b9\u200b1\u200b2\u200b3\u200b4\u200b5\u200b6",  # zero-width spaces
    "nine one two three four five six",
    "ana@example.com",
    "ana at example dot com",
    "ana (at) example (dot) com",
    "ana [at] mail [dot] hr",
    "ana gmail",
    "Ana \uff20ana_22",  # full-width at sign
    "@ana_tennis",
    "Ana @ ana",
    "https://example.com",
    "Ana www.example.com",
    "Ana example.com",
    "Ana example . com",
    "Ana example dot io",
    "snap: ana_22",
    "Ana snapchat ana22",
    "Ana insta ana.tennis",
    "Ana IG: anatennis",
    "tiktok anatennis",
    "Ana whatsapp 0912",
    "Ana telegram ana_t",
    "Ana discord ana#1234",
    "Ana sc: ana22",
]

ALLOWED_NAMES = [
    "Ana",
    "Ana K.",
    "Ana-Marija Kova\u010d",
    "Zo\u00eb O'Brien",
    "Ana 2010",
    "Coach Mia",
    "Mateo 7",
    "Lea (U16)",
    "Ana at home",
    "Dot",
    "Snap",
    "\u674e\u5a1c",
    "Ana the 3rd",
    # L6 decision (d): social words used as names, abbreviations, year plus squad number.
    "Snap Dragon",
    "Ig Nobel",
    "Ma. De La Cruz",
    "Ana 2010 U14 Team 22",
    "Signal Hill",
]


@pytest.mark.parametrize("name", REFUSED_NAMES)
def test_contact_details_are_detected(name: str) -> None:
    assert contains_contact_details(name), name


@pytest.mark.parametrize("name", ALLOWED_NAMES)
def test_ordinary_names_are_allowed(name: str) -> None:
    assert not contains_contact_details(name), name


def test_normalise_maps_unicode_digits_and_drops_zero_width() -> None:
    assert normalise("\uff21\uff11\u200b\u0662") == "a12"


@pytest.mark.parametrize("name", ["Ana 0912345678", "ana at example dot com", "snap: ana_22"])
def test_signup_refuses_contact_details_without_echo_and_stores_nothing(
    client: TestClient, db_session: Session, name: str
) -> None:
    res = signup(client, verify=False, display_name=name)
    assert res.status_code == 422
    assert res.json()["detail"] == NAME_REFUSED
    assert name not in res.text
    assert db_session.scalar(select(User.id)) is None


def test_profile_patch_changes_the_display_name(auth_client: TestClient) -> None:
    res = auth_client.patch(PROFILE, json={"display_name": "  Ana K.  "})
    assert res.status_code == 200
    assert res.json()["athlete"]["display_name"] == "Ana K."
    assert auth_client.get(ME).json()["athlete"]["display_name"] == "Ana K."


def test_profile_patch_refuses_contact_details_and_changes_nothing(
    auth_client: TestClient,
) -> None:
    auth_client.patch(PROFILE, json={"handedness": "left"})
    before = auth_client.get(ME).json()
    res = auth_client.patch(
        PROFILE, json={"display_name": "Ana ana@example.com", "handedness": "right"}
    )
    assert res.status_code == 422 and res.json()["detail"] == NAME_REFUSED
    assert "ana@example.com" not in res.text
    assert auth_client.get(ME).json() == before


def test_profile_patch_display_name_leaves_handedness_alone(auth_client: TestClient) -> None:
    auth_client.patch(PROFILE, json={"handedness": "left"})
    res = auth_client.patch(PROFILE, json={"display_name": "Ana"})
    assert res.json()["athlete"]["handedness"] == "left"


@pytest.mark.parametrize("payload", [{"display_name": None}, {"display_name": ""}, {}])
def test_profile_patch_display_name_validation(auth_client: TestClient, payload: Any) -> None:
    assert auth_client.patch(PROFILE, json=payload).status_code == 422


# --- legal ---------------------------------------------------------------------------------------


def test_legal_documents_are_served_with_version_and_template_flag(client: TestClient) -> None:
    documents = load_legal_documents(get_settings())
    for kind in ("privacy", "terms"):
        res = client.get(f"/api/v1/legal/{kind}")
        assert res.status_code == 200
        body = res.json()
        assert set(body) == {"version", "content_markdown", "is_template"}
        document = documents.privacy if kind == "privacy" else documents.terms
        assert body["version"] == document.version
        assert len(body["version"]) == 12
        assert body["is_template"] is (TEMPLATE_MARKER in body["content_markdown"])
    versions = client.get("/api/v1/legal").json()
    assert versions["terms_version"] == documents.terms.version
    assert versions["privacy_version"] == documents.privacy.version


def test_repository_legal_files_are_marked_templates() -> None:
    root = Path(__file__).resolve().parents[2] / "legal"
    for name in ("privacy.md", "terms.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert text.splitlines()[0] == TEMPLATE_MARKER
    privacy = (root / "privacy.md").read_text(encoding="utf-8")
    # The drafts of 2026-12-27 are written in the first person: the operator is one person.
    for heading in (
        "## Data I collect",
        "## Ask Zamor",
        "## How long I keep data",
        "## People under 18",
        "## Contact",
    ):
        assert heading in privacy
    for fact in ("WHOOP", "Garmin", "Apple Health", "rate-limit", "14 days", "35 days"):
        assert fact in privacy


def test_unknown_legal_kind_is_422(client: TestClient) -> None:
    assert client.get("/api/v1/legal/cookies").status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"accepted_terms_version": "000000000000"},
        {"accepted_privacy_version": "000000000000"},
    ],
)
def test_signup_requires_the_current_legal_versions(
    client: TestClient, db_session: Session, overrides: dict[str, str]
) -> None:
    res = client.post(SIGNUP, json=signup_payload(**overrides))
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "legal_not_accepted"
    assert db_session.scalar(select(User.id)) is None


@pytest.mark.parametrize("missing", ["accepted_terms_version", "accepted_privacy_version"])
def test_signup_without_acceptance_is_422(client: TestClient, missing: str) -> None:
    payload = signup_payload()
    del payload[missing]
    assert client.post(SIGNUP, json=payload).status_code == 422


def test_signup_stores_the_accepted_versions_and_time(
    client: TestClient, db_session: Session
) -> None:
    signup(client, verify=False)
    user = db_session.scalar(select(User))
    assert user is not None
    versions = legal_versions()
    assert user.terms_version == versions["accepted_terms_version"]
    assert user.privacy_version == versions["accepted_privacy_version"]
    assert user.terms_accepted_at is not None


def _documents(tmp_path: Path, privacy: str, terms: str) -> LegalDocuments:
    (tmp_path / "privacy.md").write_text(privacy, encoding="utf-8")
    (tmp_path / "terms.md").write_text(terms, encoding="utf-8")
    settings = get_settings().model_copy(update={"legal_dir": str(tmp_path)})
    return load_legal_documents(settings)


def test_versions_follow_the_file_content(tmp_path: Path) -> None:
    documents = _documents(tmp_path, "# Privacy\nFinal.\n", "# Terms\nFinal.\n")
    assert documents.privacy.version == document_version(b"# Privacy\nFinal.\n")
    assert documents.privacy.is_template is False
    assert documents.terms.is_template is False
    changed = _documents(tmp_path, "# Privacy\nFinal, edited.\n", "# Terms\nFinal.\n")
    assert changed.privacy.version != documents.privacy.version
    assert changed.terms.version == documents.terms.version


def test_production_refuses_to_start_with_the_template_marker(tmp_path: Path) -> None:
    production = get_settings().model_copy(update={"app_env": "production"})
    with pytest.raises(RuntimeError, match=r"terms\.md still contains the legal template marker"):
        check_legal_documents(
            production, _documents(tmp_path, "# Privacy\nFinal.\n", f"{TEMPLATE_MARKER}\n# T\n")
        )
    with pytest.raises(RuntimeError, match=r"privacy\.md is missing"):
        (tmp_path / "privacy.md").unlink()
        check_legal_documents(
            production,
            load_legal_documents(get_settings().model_copy(update={"legal_dir": str(tmp_path)})),
        )
    check_legal_documents(production, _documents(tmp_path, "# P\n", "# T\n"))  # final: starts


def test_staging_warns_and_development_is_silent(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    documents = _documents(tmp_path, f"{TEMPLATE_MARKER}\n", f"{TEMPLATE_MARKER}\n")
    with caplog.at_level(logging.WARNING):
        check_legal_documents(get_settings().model_copy(update={"app_env": "staging"}), documents)
        assert "legal documents are templates" in caplog.text
        caplog.clear()
        check_legal_documents(get_settings(), documents)
        assert caplog.text == ""


def test_create_app_refuses_production_with_templates(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main_module

    production = get_settings().model_copy(update={"app_env": "production"})
    monkeypatch.setattr(main_module, "get_settings", lambda: production)
    with pytest.raises(RuntimeError, match="template marker"):
        main_module.create_app()


def test_signup_with_a_minor_still_needs_acceptance(client: TestClient) -> None:
    payload = signup_payload(date_of_birth=MINOR_DOB, accepted_terms_version="x")
    assert client.post(SIGNUP, json=payload).json()["detail"]["code"] == "legal_not_accepted"


# --- final review: linear-time filter, fewer false positives, profile rate limit ----------------

WORST_CASES = [
    "1at1" + "dot1" * 19,
    "1 at " + "1dot" * 18 + "1!",
    "a" * 80,
    "1." * 40,
    "snap " + "a" * 75,
    "ig " + "a_" * 38,
    " " * 79 + "x",
    "at " * 26,
    "dot " * 20,
    "(at)" * 20,
    "a-" * 40,
]


@pytest.mark.parametrize("name", WORST_CASES)
def test_the_filter_runs_in_bounded_time_on_adversarial_names(name: str) -> None:
    """The earlier email pattern backtracked catastrophically on "1at1dot1dot1..." (ReDoS on an
    unauthenticated signup field). Every 80-character worst case now takes well under 20 ms
    (best of three, so a busy machine does not make it flaky)."""
    import time

    timings = []
    for _ in range(3):
        started = time.perf_counter()
        contains_contact_details(name)
        timings.append(time.perf_counter() - started)
    assert min(timings) < 0.02, (name, min(timings))


@pytest.mark.parametrize(
    "name",
    ["Paola", "Paolo Rossi", "Kaolin", "Ana 12345", "Ana 123456", "Five 2010", "Nine Lives 7"],
)
def test_provider_fragments_and_short_digit_runs_are_allowed(name: str) -> None:
    """Provider names count only as whole words; bare digits only when more than 6 in a run;
    the spelled-digit rule needs at least two digit words."""
    assert not contains_contact_details(name), name


@pytest.mark.parametrize("name", ["ana aol", "Ana gmail", "ana at aol dot com", "Ana 1234567"])
def test_whole_word_providers_and_long_runs_are_still_refused(name: str) -> None:
    assert contains_contact_details(name), name


def test_profile_changes_are_rate_limited_per_user(
    auth_client: TestClient, other_client: TestClient
) -> None:
    for n in range(30):
        res = auth_client.patch(PROFILE, json={"display_name": f"Ana {n}"})
        assert res.status_code == 200, (n, res.text)
    res = auth_client.patch(PROFILE, json={"display_name": "Ana again"})
    assert res.status_code == 429 and res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["Retry-After"]) > 0
    assert auth_client.get(ME).json()["athlete"]["display_name"] == "Ana 29"
    assert other_client.patch(PROFILE, json={"display_name": "Bo 2"}).status_code == 200
