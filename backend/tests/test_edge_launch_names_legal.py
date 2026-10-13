"""L6 adversarial tests: display-name contact filter (F-3), legal acceptance (F-4) and the
email-verification gates (launch-final default 2).

Complements `test_launch_gates_names_legal.py`: filter evasions (invisible and combining
characters, compatibility forms, homoglyphs, link shorteners), false positives on ordinary
names in many scripts, legal version mismatches and a file edited between `GET /legal` and
signup, empty legal files in production, and a structural map of which sharing / connection
routes are gated.
"""

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_verified_user
from app.core.config import get_settings
from app.core.contact_filter import contains_contact_details
from app.core.legal import TEMPLATE_MARKER, document_version, legal_problems, load_legal_documents
from app.db.models import Athlete, Grant, User
from app.db.session import get_db
from tests.conftest import make_client, signup, signup_payload, verify_email_of
from tests.test_permissions import invitation_seen

ME = "/api/v1/auth/me"
PROFILE = "/api/v1/auth/profile"
SIGNUP = "/api/v1/auth/signup"
GRANTS = "/api/v1/sharing/grants"
NAME_REFUSED_CODE = "display_name_not_allowed"
NOT_VERIFIED_CODE = "email_not_verified"


# --- display names: evasions that are caught --------------------------------------------------

CAUGHT_EVASIONS = {
    "zero-width around @": "ana\u200b@\u200bmail",
    "zero-width inside provider": "ana g\u200bm\u200ba\u200bi\u200bl",
    "word joiners between digits": "Ana 0\u20609\u20601\u20602\u20603\u20604\u20605",
    "soft hyphen inside provider": "ana g\u00admail",
    "small commercial at": "ana\ufe6bmail",
    "full-width at": "ana\uff20mail",
    "full-width dot com": "ana\uff0e\uff43\uff4f\uff4d",
    "circled digits": "Ana \u2460\u2461\u2462\u2463\u2464\u2465\u2466",
    "dingbat digits": "Ana \u278a\u278b\u278c\u278d\u278e\u278f\u2790",
    "superscript digits": "Ana \u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077",
    "mathematical bold digits": "Ana " + "".join(chr(0x1D7CE + int(d)) for d in "1234567"),
    "keycap emoji digits": "Ana " + "".join(f"{d}\ufe0f\u20e3" for d in "0912345"),
    "Thai digits": "Ana \u0e50\u0e59\u0e51\u0e52\u0e53\u0e54\u0e55",
    "digits split by letters": "Ana 5a5b5c1d2e3f4",
    "digits split by pipes": "Ana|091|234|567|8",
    "spelled digits mixed with digits": "Ana nine 1 two 3 four",
    "spelled digits upper case": "NINE ONE TWO THREE FOUR",
    "spelled digits hyphenated": "nine-one-two-three-four",
    "spelled dot com": "anatennis dot com",
    "braced at and dot": "ana {at} mail {dot} com",
    "hangul filler as space": "ana\u3164at\u3164gmail",
    "handle after ig dot": "ig.anatennis",
    "insta then @handle": "insta @anatennis",
    "full-width IG label": "\uff29\uff27: ana",
    "wa.me link": "wa.me/385912345",
    "bit.ly link": "bit.ly/ana",
    "discord invite": "discord.gg/abc",
    "scheme without host": "https://ana",
    "www without scheme": "www . ana . hr",
    "phone with plus": "Ana +385912345",
    # Final review regression: one spelled digit inside a long run.
    "one spelled digit in a phone number": "091 two 345 678",
    "spelled digit between dashes": "091-234-five-678",
    "call then spelled digit": "call 091 234 five 678",
    "spelled digit after a group": "0912 three 45678",
    "spelled digit then single digits": "nine 1 2 3 4 5 6",
}


@pytest.mark.parametrize("name", list(CAUGHT_EVASIONS.values()), ids=list(CAUGHT_EVASIONS))
def test_evasions_are_refused(name: str) -> None:
    assert contains_contact_details(name), name


# --- display names: evasions fixed after L6 ---------------------------------------------------

SLIPPING_EVASIONS = {
    # Combining marks (category Mn) survive NFKC and break every word match.
    "strikethrough provider": "a\u0336n\u0336a\u0336 g\u0336m\u0336a\u0336i\u0336l\u0336",
    "combining mark inside TLD": "anatennis.c\u0336om",
    "underlined domain": "a\u0332n\u0332a\u0332.\u0332h\u0332r\u0332",
    # Cyrillic / Greek look-alikes are not folded to Latin.
    "Cyrillic o in .com": "anatennis.c\u043em",
    "Cyrillic m in gmail": "ana g\u043cail",
    "Greek omicron in .com": "anatennis.c\u03bfm",
    # One-letter link hosts and shorteners missing from the TLD list.
    "Telegram t.me link": "t.me/ana22",
    "X x.com link": "x.com/ana",
    "Linktree link": "linktr.ee/ana",
    # Two-character separators after an app name.
    "arrow after snap": "snap -> ana22",
}


@pytest.mark.parametrize("name", list(SLIPPING_EVASIONS.values()), ids=list(SLIPPING_EVASIONS))
def test_known_evasions_that_currently_slip_through(name: str) -> None:
    """Fixed after L6 (`app/core/contact_filter.py`): `normalise` decomposes (NFKD), drops
    combining marks (Mn/Me) before NFKC and folds a small table of Cyrillic/Greek letters that
    look Latin; link hosts and shorteners (`t.me`, `x.com`, `linktr.ee`, `wa.me`, `bit.ly`,
    `discord.gg`, ...) and any `<label>.<tld>/<path>` are matched explicitly; `->`, `=>`, `:-`
    are accepted as separators after an app name. Each of these names carries a usable contact
    handle and is refused (the filter errs towards refusing, decision 2026-10-13 L1)."""
    assert contains_contact_details(name), name


# --- display names: ordinary names stay allowed ------------------------------------------------

ORDINARY_NAMES = [
    "O'Brien",
    "Zo\u00eb O\u2019Brien",  # typographic apostrophe
    "Jean-Luc",
    "Jean-Luc Picard",
    "\u674e",
    "\u674e\u5a1c",
    "\u738b\u5c0f\u660e",
    "Jos\u00e9",
    "Jose\u0301 Mar\u00eda",  # decomposed accent
    "Ana 2",
    "Ana 2010",
    "Tom Brady 12",
    "Serena 23",
    "Mia (U14) 2",
    "Mary-Kate Olsen",
    "D'Angelo",
    "Ng",
    "Li Na",
    "Oh Ji-won",
    "Ana Oh",
    "Dot Smith",
    "St. Clair",
    "Dr. Kim",
    "Mr. Ed",
    "J.R.R. Tolkien",
    "A.J. Co",
    "Ana-Maria at Club",
    "Kim Signal",
    "Ana Live",
    "Saint-\u00c9tienne",
    "Mat\u011bj Nov\u00e1k",
    "Bj\u00f6rk",
    "\u00c6lfred",
    "Nguy\u1ec5n V\u0103n A",
    "Mohammed Al-Sayed",
    "\u0391\u03bd\u03bd\u03b1",  # Greek
    "\u0410\u043d\u043d\u0430",  # Cyrillic
    "\u0622\u0646\u0627",  # Arabic
    "\u05e0\u05d5\u05e2\u05d4",  # Hebrew
    "\u0905\u0928\u093e",  # Devanagari
    "\u3055\u304f\u3089",  # Hiragana
    "\ubbfc\uc900",  # Hangul
    "Ana \U0001f3be",
    "Ana \u2764\ufe0f",
    "Five",
    "Paola",
    "Ana 12345",
    "Mia 2010 22",
    "Team 22 Ana 2010",
    "Five 2010",
]


@pytest.mark.parametrize("name", ORDINARY_NAMES)
def test_ordinary_names_in_many_scripts_are_allowed(name: str) -> None:
    assert not contains_contact_details(name), name


@pytest.mark.parametrize("name", ["O'Brien", "Jean-Luc", "\u674e", "Jos\u00e9", "Ana 2"])
def test_ordinary_names_round_trip_through_signup_and_profile(
    fastapi_app: FastAPI, name: str
) -> None:
    with make_client(fastapi_app) as client:
        res = signup(client, verify=False, display_name=name)
        assert res.status_code == 201, res.text
        assert res.json()["athlete"]["display_name"] == name
        res = client.patch(PROFILE, json={"display_name": f"  {name}  "})
        assert res.status_code == 200
        assert res.json()["athlete"]["display_name"] == name


@pytest.mark.parametrize("name", list(CAUGHT_EVASIONS.values())[:8], ids=list(CAUGHT_EVASIONS)[:8])
def test_profile_refuses_an_evasion_without_echo_and_keeps_the_old_name(
    auth_client: TestClient, name: str
) -> None:
    res = auth_client.patch(PROFILE, json={"display_name": name, "handedness": "left"})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == NAME_REFUSED_CODE
    assert name not in res.text
    athlete = auth_client.get(ME).json()["athlete"]
    assert athlete["display_name"] == "Ana"
    assert athlete["handedness"] is None  # nothing of a refused PATCH is applied


def test_refused_signup_stores_nothing_and_counts_against_the_rate_limit(
    client: TestClient, db_session: Session
) -> None:
    """The signup limiter runs first (docs order: rate limits, legal, display name, ...): refused
    names still count, so the filter cannot be probed without limit."""
    for _ in range(3):
        res = client.post(SIGNUP, json=signup_payload(display_name="ana\uff20mail"))
        assert res.status_code == 422
    res = client.post(SIGNUP, json=signup_payload(display_name="Ana"))
    assert res.status_code == 429
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


# --- legal -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutate",
    [
        lambda v: {
            "accepted_terms_version": v["accepted_privacy_version"],
            "accepted_privacy_version": v["accepted_terms_version"],
        },
        lambda v: {"accepted_terms_version": v["accepted_terms_version"].upper()},
        lambda v: {"accepted_privacy_version": " " + v["accepted_privacy_version"]},
        lambda v: {"accepted_terms_version": v["accepted_terms_version"][:-1]},
        lambda v: {"accepted_terms_version": v["accepted_terms_version"] + "0"},
        lambda v: {"accepted_privacy_version": "true"},
    ],
    ids=["swapped", "upper-case", "leading-space", "truncated", "extended", "boolean-ish"],
)
def test_any_version_other_than_the_exact_current_one_is_refused(
    client: TestClient, db_session: Session, mutate: Callable[[dict[str, str]], dict[str, str]]
) -> None:
    current = client.get("/api/v1/legal").json()
    versions = {
        "accepted_terms_version": current["terms_version"],
        "accepted_privacy_version": current["privacy_version"],
    }
    if versions["accepted_terms_version"] == versions["accepted_privacy_version"]:
        pytest.fail("the two documents must have different versions for this test")
    res = client.post(SIGNUP, json=signup_payload(**{**versions, **mutate(versions)}))
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "legal_not_accepted"
    assert db_session.scalar(select(func.count()).select_from(User)) == 0


def _final_docs(directory: Path, privacy: str, terms: str) -> None:
    (directory / "privacy.md").write_text(privacy, encoding="utf-8")
    (directory / "terms.md").write_text(terms, encoding="utf-8")


def _app_with_legal_dir(
    directory: Path, factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> FastAPI:
    import app.main as main_module

    settings = get_settings().model_copy(update={"legal_dir": str(directory)})
    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    application = main_module.create_app()

    def override_get_db() -> Iterator[Session]:
        with factory() as db:
            yield db

    application.dependency_overrides[get_db] = override_get_db
    return application


def test_a_legal_file_edited_after_get_legal_changes_nothing_until_restart(
    tmp_path: Path,
    session_factory: sessionmaker[Session],
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The person reads `GET /legal`, the owner edits terms.md, the person signs up. The running
    app keeps serving (and requiring) what it read at startup, so the stored version is the one
    whose text was shown; after a restart the old version is refused and nothing is stored."""
    _final_docs(tmp_path, "# Privacy\nv1\n", "# Terms\nv1\n")
    first = _app_with_legal_dir(tmp_path, session_factory, monkeypatch)
    with make_client(first) as client:
        shown = client.get("/api/v1/legal").json()
        shown_terms = client.get("/api/v1/legal/terms").json()
        (tmp_path / "terms.md").write_text("# Terms\nv2: new obligations\n", encoding="utf-8")
        again = client.get("/api/v1/legal/terms").json()
        assert again == shown_terms  # content and version stay a matching pair
        assert again["version"] == document_version(again["content_markdown"].encode())
        res = client.post(
            SIGNUP,
            json=signup_payload(
                accepted_terms_version=shown["terms_version"],
                accepted_privacy_version=shown["privacy_version"],
            ),
        )
        assert res.status_code == 201, res.text
    user = db_session.scalars(select(User)).one()
    assert user.terms_version == shown["terms_version"] == document_version(b"# Terms\nv1\n")

    restarted = _app_with_legal_dir(tmp_path, session_factory, monkeypatch)
    with make_client(restarted) as client:
        current = client.get("/api/v1/legal").json()
        assert current["terms_version"] != shown["terms_version"]
        assert current["privacy_version"] == shown["privacy_version"]
        res = client.post(
            SIGNUP,
            json=signup_payload(
                email="late@example.com",
                accepted_terms_version=shown["terms_version"],
                accepted_privacy_version=shown["privacy_version"],
            ),
        )
        assert res.status_code == 422 and res.json()["detail"]["code"] == "legal_not_accepted"
    assert db_session.scalar(select(func.count()).select_from(User)) == 1


def test_the_marker_anywhere_in_a_file_counts_as_template(tmp_path: Path) -> None:
    _final_docs(tmp_path, f"# Privacy\nText.\n\n{TEMPLATE_MARKER}\n", "# Terms\n")
    documents = load_legal_documents(get_settings().model_copy(update={"legal_dir": str(tmp_path)}))
    assert documents.privacy.is_template is True
    assert legal_problems(documents) == ["privacy.md still contains the legal template marker"]


@pytest.mark.parametrize("content", ["", "\n", "   \n\t\n"], ids=["empty", "newline", "blank"])
def test_production_refuses_an_empty_legal_document(tmp_path: Path, content: str) -> None:
    """An empty or whitespace-only `privacy.md` is not a privacy notice: `legal_problems`
    reports `<name> is empty`, so production refuses to start (as for a missing file or the
    template marker) and signup can never record acceptance of a blank document (fixed
    after L6)."""
    _final_docs(tmp_path, content, "# Terms\nFinal.\n")
    documents = load_legal_documents(get_settings().model_copy(update={"legal_dir": str(tmp_path)}))
    assert legal_problems(documents) != []


# --- verification gates ----------------------------------------------------------------------


def _routes(application: FastAPI) -> Iterator[APIRoute]:
    def walk(routes: list[Any]) -> Iterator[APIRoute]:
        for route in routes:
            if isinstance(route, APIRoute):
                yield route
            elif hasattr(route, "original_router"):  # FastAPI 0.14x included routers
                yield from walk(route.original_router.routes)
            elif hasattr(route, "routes"):
                yield from walk(route.routes)

    yield from walk(list(application.routes))


def _depends_on(route: APIRoute, target: Callable[..., Any]) -> bool:
    def walk(dependant: Any) -> bool:
        return any(sub.call is target or walk(sub) for sub in dependant.dependencies)

    return walk(route.dependant)


SHARING_PREFIXES = (
    "/api/v1/sharing",
    "/api/v1/guardian",
    "/api/v1/connections",
    "/api/v1/planning/groups",
)
GATED = {
    ("POST", "/api/v1/sharing/grants"),
    ("POST", "/api/v1/sharing/invitations/{grant_id}/accept"),
    ("POST", "/api/v1/sharing/invitations/{grant_id}/decline"),
    ("GET", "/api/v1/sharing/invitations"),
    ("POST", "/api/v1/sharing/guardian-invites"),
    ("POST", "/api/v1/guardian/redeem"),
    ("POST", "/api/v1/connections/{provider}/start"),
    # L6 decision (a): these widen or activate sharing.
    ("POST", "/api/v1/guardian/grants/{grant_id}/approve"),
    ("POST", "/api/v1/sharing/guardian-links/{link_id}/accept"),
    ("POST", "/api/v1/planning/groups"),
}
"""Routes that create sharing or a connection and need a verified email (docs/API.md)."""

OPEN_BY_DESIGN = {
    # Stopping or narrowing sharing must always work, verified or not.
    ("POST", "/api/v1/sharing/grants/{grant_id}/revoke"),
    ("POST", "/api/v1/sharing/guardian-links/{link_id}/cancel"),
    ("POST", "/api/v1/guardian/grants/{grant_id}/revoke"),
    ("POST", "/api/v1/guardian/links/{link_id}/cancel"),
    ("DELETE", "/api/v1/connections/{provider}"),
    ("POST", "/api/v1/planning/groups/{group_id}/withdraw"),
    # Existing connection only (started behind the gate); the callback is bound to the state.
    ("POST", "/api/v1/connections/{provider}/sync"),
    ("GET", "/api/v1/connections/{provider}/callback"),
}
OPEN_PENDING_DECISION = {
    # Decided after L6 (decision a): open to every owner so narrowing and reviewing always work,
    # but a widening change (new category, digest on, later end date) is refused in the service
    # with `403 email_not_verified` (`test_an_unverified_owner_cannot_widen_a_grant`).
    ("PATCH", "/api/v1/sharing/grants/{grant_id}"),
}


def test_every_route_that_creates_sharing_or_connections_is_classified(
    fastapi_app: FastAPI,
) -> None:
    """A new sharing / guardian / connection / group-plan route must be put in one of the sets
    above; the gated set is exactly the documented one."""
    gated: set[tuple[str, str]] = set()
    other: set[tuple[str, str]] = set()
    for route in _routes(fastapi_app):
        if not route.path.startswith(SHARING_PREFIXES):
            continue
        for method in (route.methods or set()) - {"HEAD"}:
            key = (method, route.path)
            (gated if _depends_on(route, get_verified_user) else other).add(key)
    assert gated == GATED
    mutating = {key for key in other if key[0] != "GET"} | (
        other & {("GET", "/api/v1/connections/{provider}/callback")}
    )
    assert mutating == (OPEN_BY_DESIGN | OPEN_PENDING_DECISION)


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (GRANTS, {"grantee_email": "not an email", "role": "boss"}),
        (GRANTS, {"unexpected": True}),
        ("/api/v1/guardian/redeem", {"code": 12}),
        ("/api/v1/connections/whoop/start", {"return_to": 5, "x": 1}),
    ],
)
def test_the_gate_answers_before_body_validation(
    client: TestClient, path: str, body: dict[str, Any]
) -> None:
    """Order 401, 403, 422: an unverified caller learns nothing from a crafted body."""
    signup(client, verify=False)
    res = client.post(path, json=body)
    assert res.status_code == 403, res.text
    assert res.json()["detail"]["code"] == NOT_VERIFIED_CODE


def test_refused_unverified_attempts_do_not_use_up_the_grant_limit(fastapi_app: FastAPI) -> None:
    with make_client(fastapi_app) as owner:
        signup(owner, verify=False)
        for n in range(25):
            res = owner.post(GRANTS, json=_grant_body(f"p{n}@example.com"))
            assert res.status_code == 403
        verify_email_of(owner, "ana@example.com")
        for n in range(20):
            assert owner.post(GRANTS, json=_grant_body(f"p{n}@example.com")).status_code == 201


def _grant_body(email: str) -> dict[str, Any]:
    return {
        "grantee_email": email,
        "role": "coach",
        "categories": ["training"],
        "purpose": "Block",
        "ends_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
    }


def test_a_pending_email_change_keeps_the_verified_gate_open(auth_client: TestClient) -> None:
    res = auth_client.post(
        "/api/v1/auth/change-email",
        json={"new_email": "someone.else@example.com", "password": "correct horse battery"},
    )
    assert res.status_code == 202
    assert auth_client.get(ME).json()["user"]["email_verified"] is True
    assert auth_client.post(GRANTS, json=_grant_body("coach@example.com")).status_code == 201


def test_an_unverified_legacy_owner_can_still_stop_sharing(
    fastapi_app: FastAPI, session_factory: sessionmaker[Session]
) -> None:
    """Pre-launch accounts start unverified (migration 0017) but keep their grants: revoking and
    narrowing must never be blocked by the gate."""
    with make_client(fastapi_app) as owner, make_client(fastapi_app) as coach:
        signup(owner)
        signup(coach, email="coach@example.com", display_name="Coach")
        grant_id = owner.post(
            GRANTS, json={**_grant_body("coach@example.com"), "categories": ["training", "load"]}
        ).json()["id"]
        res = coach.post(
            f"/api/v1/sharing/invitations/{grant_id}/accept",
            json=invitation_seen(session_factory, grant_id),
        )
        assert res.status_code == 200
        with session_factory() as db:
            user = db.scalars(select(User).where(User.email == "ana@example.com")).one()
            user.email_verified_at = None
            db.commit()
        res = owner.patch(f"{GRANTS}/{grant_id}", json={"categories": ["training"]})
        assert res.status_code == 200 and res.json()["categories"] == ["training"]
        res = owner.post(f"{GRANTS}/{grant_id}/revoke")
        assert res.status_code == 200 and res.json()["status"] == "revoked"
        assert owner.post(GRANTS, json=_grant_body("coach@example.com")).status_code == 403
    with session_factory() as db:
        assert db.get(Grant, uuid.UUID(grant_id)) is not None
        assert db.scalar(select(func.count()).select_from(Athlete)) == 2
