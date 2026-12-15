"""Phase 7b T2: organizations, teams, seasons, memberships, team invitations, team-scoped grants,
membership end and the transition report (docs/API.md "Organizations and teams (Phase 7b)",
"Team-scoped grants"; docs/PROGRESS.md P7-D4, D7, D8, D9, D12, D16).

AC7b.1 (one athlete, two teams of different organizations, one athlete row), AC7b.6 (backend:
membership end revokes team-linked grants in the same transaction; the athlete keeps personal
data; the transition report lists what was shared, with whom, until when) and AC7b.7 (every new
endpoint: minor actor 403 `adults_only`, minor subject 404). People are inserted directly and
signed in with a minted cookie (`tests.test_permissions.World`); the clock is injected.
"""

import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.permissions import Actor, grant_allows
from app.core.sharing import DataCategory
from app.db.models import Athlete, Grant, Membership, Organization, Team, TrainingSession, User
from app.services import teams as teams_service
from app.services.teams import team_invite_email_hash
from tests.conftest import make_create_payload, outbox
from tests.test_permissions import MINOR_DOB, NOW, Clock, Person, World
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world

ORGS = "/api/v1/organizations"
TEAMS = "/api/v1/teams"
MEMBERSHIPS = "/api/v1/memberships"
MY_INVITES = "/api/v1/memberships/invitations"
REPORTS = "/api/v1/memberships/transition-reports"
GRANTS = "/api/v1/sharing/grants"
SHARING_INVITES = "/api/v1/sharing/invitations"
SHARED = "/api/v1/shared/athletes"
ADULTS_ONLY = {
    "detail": {
        "code": "adults_only",
        "message": "This part of Zamor is for people aged 18 or over.",
    }
}
NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}


# --- helpers --------------------------------------------------------------------------------


def make_org(admin: Person, name: str = "Riverside Club", team: str = "First team") -> Any:
    res = admin.client.post(ORGS, json={"name": name, "first_team_name": team})
    assert res.status_code == 201, res.text
    return res.json()


def team_of(org: Any) -> str:
    return str(org["teams"][0]["id"])


def invite(inviter: Person, team_id: str, email: str, role: str) -> Any:
    return inviter.client.post(
        f"{TEAMS}/{team_id}/invitations", json={"email": email, "role": role}
    )


def join(inviter: Person, team_id: str, person: Person, role: str) -> str:
    """`inviter` invites `person`; `person` accepts. Returns the membership id."""
    sent = invite(inviter, team_id, person.email, role)
    assert sent.status_code == 201, sent.text
    accepted = person.client.post(f"{MY_INVITES}/{sent.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "active"
    return str(accepted.json()["id"])


def team_grant(
    world: World,
    owner: Person,
    grantee: Person,
    team_id: str | None,
    role: str = "coach",
    categories: list[str] | None = None,
) -> str:
    body: dict[str, Any] = {
        "grantee_email": grantee.email,
        "role": role,
        "categories": categories or ["training"],
        "purpose": "Season block",
        "ends_at": (NOW + timedelta(days=60)).isoformat(),
    }
    if team_id is not None:
        body["team_id"] = team_id
    res = owner.client.post(GRANTS, json=body)
    assert res.status_code == 201, res.text
    assert res.json()["team_id"] == team_id
    return str(res.json()["id"])


def accept_grant(world: World, grantee: Person, grant_id: str) -> Any:
    return grantee.client.post(
        f"{SHARING_INVITES}/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )


def club(world: World) -> dict[str, Any]:
    """An organization with one team: admin, manager, coach, physio and two athletes."""
    admin = world.person("Admin")
    org = make_org(admin)
    team_id = team_of(org)
    manager, coach, physio = world.person("Manager"), world.person("Coach"), world.person("Physio")
    ana, ben = world.person("Ana"), world.person("Ben")
    ids = {
        "manager": join(admin, team_id, manager, "team_manager"),
        "coach": join(admin, team_id, coach, "coach"),
        "physio": join(admin, team_id, physio, "physio"),
        "ana": join(admin, team_id, ana, "athlete"),
        "ben": join(coach, team_id, ben, "athlete"),
    }
    return {
        "admin": admin,
        "org": org,
        "team_id": team_id,
        "manager": manager,
        "coach": coach,
        "physio": physio,
        "ana": ana,
        "ben": ben,
        "ids": ids,
    }


# --- AC7b.1 ---------------------------------------------------------------------------------


def test_one_athlete_joins_two_teams_of_different_organizations(world: World) -> None:
    first_admin, second_admin = world.person("First"), world.person("Second")
    first = make_org(first_admin, "North Club", "Seniors")
    second = make_org(second_admin, "South Academy", "Performance")
    athlete = world.person("Mila")
    join(first_admin, team_of(first), athlete, "athlete")
    join(second_admin, team_of(second), athlete, "athlete")

    with world.factory() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(Athlete).where(Athlete.user_id == athlete.user_id)
            )
            == 1
        )
        assert db.scalar(select(func.count()).select_from(Athlete)) == 3
    teams = athlete.client.get(TEAMS).json()["items"]
    assert {(t["organization_name"], t["name"], t["my_role"]) for t in teams} == {
        ("North Club", "Seniors", "athlete"),
        ("South Academy", "Performance", "athlete"),
    }
    memberships = athlete.client.get(MEMBERSHIPS).json()["items"]
    assert {m["team_id"] for m in memberships} == {team_of(first), team_of(second)}
    assert {m["status"] for m in memberships} == {"active"}
    orgs = athlete.client.get(ORGS).json()["items"]
    assert [o["name"] for o in orgs] == ["North Club", "South Academy"]
    assert all(o["is_admin"] is False for o in orgs)


# --- organizations, teams, seasons ----------------------------------------------------------


def test_creator_is_the_only_org_admin_and_sees_every_team(world: World) -> None:
    admin = world.person("Admin")
    org = make_org(admin)
    assert org["is_admin"] is True
    assert org["teams"][0]["my_role"] == "org_admin"
    second = admin.client.post(f"{ORGS}/{org['id']}/teams", json={"name": "Juniors"})
    assert second.status_code == 201, second.text
    assert {t["name"] for t in admin.client.get(TEAMS).json()["items"]} == {
        "First team",
        "Juniors",
    }
    memberships = admin.client.get(MEMBERSHIPS).json()["items"]
    assert [(m["role"], m["team_id"]) for m in memberships] == [("org_admin", None)]
    with world.factory() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(Membership).where(Membership.role == "org_admin")
            )
            == 1
        )


def test_names_with_contact_details_are_refused_without_echo(world: World) -> None:
    admin = world.person("Admin")
    for body in (
        {"name": "Call 0612345678"},
        {"name": "Club", "first_team_name": "dm me @clubhandle on instagram"},
    ):
        res = admin.client.post(ORGS, json=body)
        assert res.status_code == 422
        assert res.json()["detail"]["code"] == "name_not_allowed"
        assert "0612345678" not in res.text and "clubhandle" not in res.text
    org = make_org(admin)
    res = admin.client.post(f"{ORGS}/{org['id']}/teams", json={"name": "mail kim@club.example"})
    assert res.json()["detail"]["code"] == "name_not_allowed"
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Organization)) == 1


def test_only_the_org_admin_adds_teams(world: World) -> None:
    c = club(world)
    for person in (c["manager"], c["coach"], c["ana"], world.person("Stranger")):
        res = person.client.post(f"{ORGS}/{c['org']['id']}/teams", json={"name": "B team"})
        assert res.status_code == 404
        assert res.json() == NOT_FOUND
    assert c["admin"].client.post(f"{ORGS}/{uuid.uuid4()}/teams", json={"name": "x"}).json() == (
        NOT_FOUND
    )


def test_seasons_by_admin_or_manager_listed_to_active_members(world: World) -> None:
    c = club(world)
    path = f"{TEAMS}/{c['team_id']}/seasons"
    body = {"name": "Autumn", "starts_on": "2026-09-01", "ends_on": "2026-12-20"}
    assert c["manager"].client.post(path, json=body).status_code == 201
    assert c["admin"].client.post(path, json={**body, "name": "Spring"}).status_code == 201
    for person in (c["coach"], c["ana"]):
        assert person.client.post(path, json=body).status_code == 404
    names = [s["name"] for s in c["ana"].client.get(path).json()["items"]]
    assert sorted(names) == ["Autumn", "Spring"]
    assert world.person("Stranger").client.get(path).status_code == 404
    bad = c["admin"].client.post(path, json={**body, "ends_on": "2027-12-20"})
    assert bad.status_code == 422


def test_unverified_adults_can_read_but_not_write(world: World) -> None:
    person = world.person("Fresh", verified=False)
    assert person.client.get(TEAMS).json() == {"items": []}
    res = person.client.post(ORGS, json={"name": "Club"})
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "email_not_verified"


# --- AC7b.7: minor actor 403, minor subject 404 ---------------------------------------------

SOME_ID = str(uuid.uuid4())
ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("post", ORGS, {"name": "Club"}),
    ("get", ORGS, None),
    ("post", f"{ORGS}/{SOME_ID}/teams", {"name": "Team"}),
    ("get", TEAMS, None),
    ("get", f"{TEAMS}/{SOME_ID}", None),
    ("post", f"{TEAMS}/{SOME_ID}/seasons", {"name": "S", "starts_on": "2026-01-01",
                                             "ends_on": "2026-02-01"}),
    ("get", f"{TEAMS}/{SOME_ID}/seasons", None),
    ("get", f"{TEAMS}/{SOME_ID}/members", None),
    ("post", f"{TEAMS}/{SOME_ID}/invitations", {"email": "a@b.example", "role": "athlete"}),
    ("get", f"{TEAMS}/{SOME_ID}/invitations", None),
    ("post", f"{TEAMS}/{SOME_ID}/invitations/{SOME_ID}/withdraw", None),
    ("get", MY_INVITES, None),
    ("post", f"{MY_INVITES}/{SOME_ID}/accept", None),
    ("post", f"{MY_INVITES}/{SOME_ID}/decline", None),
    ("get", MEMBERSHIPS, None),
    ("post", f"{MEMBERSHIPS}/{SOME_ID}/suspend", None),
    ("post", f"{MEMBERSHIPS}/{SOME_ID}/reinstate", None),
    ("post", f"{MEMBERSHIPS}/{SOME_ID}/end", None),
    ("get", REPORTS, None),
    ("get", f"{REPORTS}/{SOME_ID}", None),
]  # fmt: skip


def test_the_endpoint_list_covers_every_phase7b_team_route(fastapi_app: FastAPI) -> None:
    spec = fastapi_app.openapi()
    routes = {
        (method, path)
        for path, operations in spec["paths"].items()
        for method in operations
        if path.startswith(("/api/v1/organizations", "/api/v1/teams", "/api/v1/memberships"))
    }
    listed = {(method, path.replace(SOME_ID, "x")) for method, path, _ in ENDPOINTS}
    normalised = {
        (method, "/".join("x" if part.startswith("{") else part for part in path.split("/")))
        for method, path in routes
    }
    assert normalised == listed


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
@pytest.mark.parametrize("verified", [True, False])
def test_minor_actor_gets_adults_only_on_every_endpoint(
    world: World, method: str, path: str, body: dict[str, Any] | None, verified: bool
) -> None:
    """Before the body is read and before the verified-email check."""
    teen = world.person("Teen", MINOR_DOB, verified=verified)
    res = getattr(teen.client, method)(path, **({"json": body} if body is not None else {}))
    assert res.status_code == 403
    assert res.json() == ADULTS_ONLY
    if method == "post" and body is not None:
        bad = teen.client.post(path, json={"unexpected": True})
        assert bad.json() == ADULTS_ONLY


def test_minor_turns_18_on_the_day_in_their_timezone(world: World, clock: Clock) -> None:
    teen = world.person("Teen", date(2008, 10, 12), timezone="Pacific/Auckland")
    clock.now = NOW  # 2026-10-11 12:00 UTC = 2026-10-12 01:00 in Auckland: 18 today
    assert teen.client.get(TEAMS).status_code == 200
    clock.now = NOW - timedelta(hours=12)  # still 2026-10-11 in Auckland
    assert teen.client.get(TEAMS).json() == ADULTS_ONLY


def _minor_membership(world: World, team_id: str, minor: Person, status: str = "active") -> str:
    """A minor's membership written around the API (invitations never attach to minors)."""
    with world.factory() as db:
        team = db.get(Team, uuid.UUID(team_id))
        assert team is not None
        row = Membership(
            organization_id=team.organization_id,
            team_id=team.id,
            user_id=minor.user_id,
            role="athlete",
            status=status,
            accepted_at=NOW - timedelta(days=1),
            valid_from=NOW - timedelta(days=1),
        )
        db.add(row)
        db.commit()
        return str(row.id)


def test_minor_subject_is_a_404_to_every_adult(world: World) -> None:
    c = club(world)
    teen = world.person("Teen", MINOR_DOB)
    minor_id = _minor_membership(world, c["team_id"], teen)
    for staff in (c["admin"], c["manager"]):
        for action in ("suspend", "reinstate", "end"):
            res = staff.client.post(f"{MEMBERSHIPS}/{minor_id}/{action}")
            assert res.status_code == 404, action
            assert res.json() == NOT_FOUND
        roster = staff.client.get(f"{TEAMS}/{c['team_id']}/members").json()["items"]
        assert minor_id not in {row["membership_id"] for row in roster}
        assert "Teen" not in {row["display_name"] for row in roster}
    with world.factory() as db:
        stored = db.get(Membership, uuid.UUID(minor_id))
        assert stored is not None and stored.status == "active"


def test_a_stored_team_grant_from_a_minor_is_a_404_to_its_grantee(world: World) -> None:
    """P7-D9 + P7-D12: such a grant can only exist around the API. The adult grantee learns
    nothing (404, not 403), and it never allows a read."""
    c = club(world)
    teen = world.person("Teen", MINOR_DOB)
    with world.factory() as db:
        grant = Grant(
            owner_athlete_id=teen.athlete_id,
            grantee_user_id=c["coach"].user_id,
            role="coach",
            categories=["training"],
            purpose="x",
            starts_at=NOW - timedelta(days=1),
            ends_at=NOW + timedelta(days=30),
            status="pending_acceptance",
            digest=False,
            created_by_user_id=teen.user_id,
            team_id=uuid.UUID(c["team_id"]),
        )
        db.add(grant)
        db.commit()
        grant_id = str(grant.id)
    res = accept_grant(world, c["coach"], grant_id)
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    with world.factory() as db:
        stored = db.get(Grant, uuid.UUID(grant_id))
        owner = db.get(Athlete, teen.athlete_id)
        assert stored is not None and owner is not None
        assert stored.status == "pending_acceptance"
        stored.status = "active"
        assert not grant_allows(stored, owner, DataCategory.TRAINING, NOW, set())


# --- invitations: enumeration neutrality ----------------------------------------------------


def _invitation_shape(body: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in body.items() if k not in {"id", "email_hint", "created_at"}}


def test_invitation_answers_the_same_for_every_kind_of_email(
    world: World, fastapi_app: FastAPI
) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    adult = world.person("Adult")
    unverified = world.person("Unverified", verified=False)
    teen = world.person("Teen", MINOR_DOB)
    gone = world.person("Gone")
    with world.factory() as db:
        user = db.get(User, gone.user_id)
        assert user is not None
        user.is_active = False
        db.commit()
    emails = {
        "unknown": "nobody-here@example.com",
        "adult": adult.email,
        "unverified": unverified.email,
        "minor": teen.email,
        "deactivated": gone.email,
    }
    answers = {}
    for kind, email in emails.items():
        res = invite(admin, team_id, email, "athlete")
        assert res.status_code == 201, (kind, res.text)
        answers[kind] = res.json()
        assert email not in res.text
        assert res.json()["email_hint"] == f"{email[0]}***@example.com"
    shapes = {kind: _invitation_shape(body) for kind, body in answers.items()}
    assert len({repr(sorted(shape.items())) for shape in shapes.values()}) == 1
    assert shapes["unknown"]["status"] == "invited"

    with world.factory() as db:
        rows = {str(row.id): row for row in db.scalars(select(Membership).where(
            Membership.status == "invited"))}  # fmt: skip
        attached = {kind for kind, body in answers.items() if rows[body["id"]].user_id is not None}
        assert attached == {"adult"}
        for row in rows.values():
            assert row.invite_email_hash is not None and "@" not in row.invite_email_hash
    # Only the verified adult is emailed; the email names nobody and carries no data.
    sent = [m for m in outbox(fastapi_app).outbox if m.template == "team_invitation"]
    assert [m.to for m in sent] == [adult.email]
    assert "Admin" not in sent[0].text and "First team" not in sent[0].text

    # The same email again: 409 for known and unknown alike.
    for kind in ("unknown", "adult", "minor"):
        again = invite(admin, team_id, emails[kind], "coach")
        assert again.status_code == 409, kind
        assert again.json()["detail"]["code"] == "membership_exists"

    # The minor never sees it: their own calls are adults_only and nothing ever attaches.
    assert teen.client.get(MY_INVITES).json() == ADULTS_ONLY
    with world.factory() as db:
        minor_row = db.get(Membership, uuid.UUID(answers["minor"]["id"]))
        assert minor_row is not None and minor_row.user_id is None
    # The unverified person sees it once verified.
    with world.factory() as db:
        user = db.get(User, unverified.user_id)
        assert user is not None
        user.email_verified_at = NOW
        db.commit()
    items = unverified.client.get(MY_INVITES).json()["items"]
    assert [i["id"] for i in items] == [answers["unverified"]["id"]]
    assert items[0]["invited_by_display_name"] == "Admin"
    assert items[0]["organization_name"] == "Riverside Club"


def test_invitation_attach_does_not_change_updated_at(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    later = world.person("Later", verified=False)
    sent = invite(admin, team_id, later.email, "coach").json()
    with world.factory() as db:
        before = db.get(Membership, uuid.UUID(sent["id"]))
        assert before is not None and before.user_id is None
        stamp = before.updated_at
        user = db.get(User, later.user_id)
        assert user is not None
        user.email_verified_at = NOW
        db.commit()
    later.client.get(MY_INVITES)
    with world.factory() as db:
        after = db.get(Membership, uuid.UUID(sent["id"]))
        assert after is not None and after.user_id == later.user_id
        assert after.updated_at == stamp


def test_invitation_has_a_response_time_floor(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    slept: list[float] = []
    ticks = iter([10.0, 10.05])
    settings = get_settings().model_copy(update={"grant_create_min_response_seconds": 0.3})
    with world.factory() as db:
        user = db.get(User, admin.user_id)
        athlete = db.scalar(select(Athlete).where(Athlete.user_id == admin.user_id))
        assert user is not None and athlete is not None
        from app.core.rate_limit import build_rate_limiters
        from app.schemas.teams import MembershipInvitationCreate

        teams_service.invite(
            db,
            Actor(user, athlete),
            uuid.UUID(team_id),
            MembershipInvitationCreate(email="floor@example.com", role="athlete"),  # type: ignore[arg-type]
            settings,
            build_rate_limiters(settings).membership_invite,
            NOW,
            clock=lambda: next(ticks),
            sleep=slept.append,
        )
    assert slept == [pytest.approx(0.25)]


def test_invitations_are_rate_limited_per_inviter(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    attempts = get_settings().membership_invite_rate_limit_attempts
    for index in range(attempts):
        res = invite(admin, team_id, f"p{index}@example.com", "athlete")
        assert res.status_code == 201, index
    res = invite(admin, team_id, "one-more@example.com", "athlete")
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert "Retry-After" in res.headers


def test_hashes_use_their_own_label() -> None:
    from app.services.sharing import grantee_email_hash

    settings = get_settings()
    assert team_invite_email_hash("a@b.example", settings) != grantee_email_hash(
        "a@b.example", settings
    )
    assert team_invite_email_hash(" A@B.example ", settings) == team_invite_email_hash(
        "a@b.example", settings
    )


# --- invitations: who, accept, decline, withdraw, expiry -----------------------------------


def test_who_may_invite_which_roles(world: World) -> None:
    c = club(world)
    t = c["team_id"]
    assert invite(c["coach"], t, "new-athlete@example.com", "athlete").status_code == 201
    assert invite(c["coach"], t, "new-coach@example.com", "coach").status_code == 404
    assert invite(c["manager"], t, "new-physio@example.com", "physio").status_code == 201
    for person in (c["physio"], c["ana"], world.person("Stranger")):
        res = invite(person, t, "x@example.com", "athlete")
        assert res.status_code == 404
        assert res.json() == NOT_FOUND
    org_admin = invite(c["admin"], t, "admin2@example.com", "org_admin")
    assert org_admin.status_code == 422


def test_accept_decline_withdraw_and_expiry(world: World, clock: Clock) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    kim, lee, max_ = world.person("Kim"), world.person("Lee"), world.person("Max")
    kim_inv = invite(admin, team_id, kim.email, "coach").json()["id"]
    lee_inv = invite(admin, team_id, lee.email, "athlete").json()["id"]
    max_inv = invite(admin, team_id, max_.email, "athlete").json()["id"]

    # Not the caller's invitation: 404.
    assert kim.client.post(f"{MY_INVITES}/{lee_inv}/accept").json() == NOT_FOUND
    declined = lee.client.post(f"{MY_INVITES}/{lee_inv}/decline")
    assert declined.json() == {"id": lee_inv, "decision": "declined"}
    assert lee.client.post(f"{MY_INVITES}/{lee_inv}/accept").json()["detail"]["code"] == (
        "invalid_membership_state"
    )
    withdrawn = admin.client.post(f"{TEAMS}/{team_id}/invitations/{max_inv}/withdraw")
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "ended"
    again = admin.client.post(f"{TEAMS}/{team_id}/invitations/{max_inv}/withdraw")
    assert again.json()["detail"]["code"] == "invalid_membership_state"
    assert max_.client.get(MY_INVITES).json() == {"items": []}
    pending = admin.client.get(f"{TEAMS}/{team_id}/invitations").json()["items"]
    assert [i["id"] for i in pending] == [kim_inv]

    # 14 days later Kim's invitation has expired: nothing to accept, and it can be sent again.
    clock.now = NOW + timedelta(days=14, minutes=1)
    assert kim.client.get(MY_INVITES).json() == {"items": []}
    assert kim.client.post(f"{MY_INVITES}/{kim_inv}/accept").json()["detail"]["code"] == (
        "invalid_membership_state"
    )
    fresh = invite(admin, team_id, kim.email, "coach")
    assert fresh.status_code == 201, fresh.text
    accepted = kim.client.post(f"{MY_INVITES}/{fresh.json()['id']}/accept")
    assert accepted.status_code == 200
    body = accepted.json()
    assert (body["role"], body["status"], body["team_name"]) == ("coach", "active", "First team")
    assert body["valid_from"] is not None
    statuses = {m["id"]: (m["status"], m["ended_reason"]) for m in kim.client.get(
        MEMBERSHIPS).json()["items"]}  # fmt: skip
    assert statuses[kim_inv] == ("ended", "expired")


def test_accept_takes_no_body_and_the_role_is_the_invitations(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    kim = world.person("Kim")
    inv = invite(admin, team_id, kim.email, "athlete").json()["id"]
    res = kim.client.post(f"{MY_INVITES}/{inv}/accept", json={"role": "team_manager"})
    assert res.status_code == 200
    assert res.json()["role"] == "athlete"


# --- roster visibility (T1 decision 4.8) ----------------------------------------------------


def test_roster_visibility(world: World) -> None:
    c = club(world)
    path = f"{TEAMS}/{c['team_id']}/members"
    waiting = invite(c["coach"], c["team_id"], "waiting@example.com", "athlete").json()

    def rows(person: Person) -> list[dict[str, Any]]:
        res = person.client.get(path)
        assert res.status_code == 200, res.text
        return list(res.json()["items"])

    staff_view = rows(c["physio"])
    assert {r["display_name"] for r in staff_view} == {
        "Manager", "Coach", "Physio", "Ana", "Ben", None,
    }  # fmt: skip
    invitation = next(r for r in staff_view if r["display_name"] is None)
    assert invitation["status"] == "invited" and invitation["email_hint"] is None
    assert invitation["membership_id"] == waiting["id"]
    # The hint only for an admin, a manager or the sender.
    for person in (c["admin"], c["manager"], c["coach"]):
        hints = {r["email_hint"] for r in rows(person) if r["display_name"] is None}
        assert hints == {"w***@example.com"}
    # An athlete sees staff and themselves only: never another athlete or an invitation.
    ana_view = rows(c["ana"])
    assert {r["display_name"] for r in ana_view} == {"Manager", "Coach", "Physio", "Ana"}
    assert [r["is_you"] for r in ana_view if r["display_name"] == "Ana"] == [True]
    # Ended members are listed with valid_to; roster never carries athlete data.
    c["ben"].client.post(f"{MEMBERSHIPS}/{c['ids']['ben']}/end")
    ben = next(r for r in rows(c["coach"]) if r["display_name"] == "Ben")
    assert ben["status"] == "ended" and ben["valid_to"] is not None
    assert set(ben) == {
        "membership_id", "display_name", "email_hint", "role", "status", "valid_from",
        "valid_to", "is_you",
    }  # fmt: skip


def test_invitee_sees_nothing_of_the_team_before_accepting(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    kim = world.person("Kim")
    invite(admin, team_id, kim.email, "coach")
    assert kim.client.get(MY_INVITES).json()["items"]
    for path in (f"{TEAMS}/{team_id}", f"{TEAMS}/{team_id}/members"):
        assert kim.client.get(path).json() == NOT_FOUND
    assert kim.client.get(TEAMS).json() == {"items": []}


# --- cross-team isolation -------------------------------------------------------------------


def test_team_b_staff_cannot_see_team_a(world: World) -> None:
    a = club(world)
    b_admin = world.person("Badmin")
    b_team = team_of(make_org(b_admin, "Other Club", "B team"))
    b_coach = world.person("Bcoach")
    join(b_admin, b_team, b_coach, "coach")
    team_a = a["team_id"]
    for person in (b_admin, b_coach):
        for path in (
            f"{TEAMS}/{team_a}",
            f"{TEAMS}/{team_a}/members",
            f"{TEAMS}/{team_a}/seasons",
            f"{TEAMS}/{team_a}/invitations",
        ):
            res = person.client.get(path)
            assert res.status_code == 404, path
            assert res.json() == NOT_FOUND
        for action in ("suspend", "reinstate", "end"):
            res = person.client.post(f"{MEMBERSHIPS}/{a['ids']['ana']}/{action}")
            assert res.json() == NOT_FOUND
        assert invite(person, team_a, "x@example.com", "athlete").json() == NOT_FOUND
        assert person.client.get(f"{REPORTS}/{a['ids']['ana']}").json() == NOT_FOUND
        assert {t["id"] for t in person.client.get(TEAMS).json()["items"]} == {b_team}
    # And the reverse.
    assert a["admin"].client.get(f"{TEAMS}/{b_team}/members").json() == NOT_FOUND


def test_membership_grants_no_data_access(world: World) -> None:
    c = club(world)
    c["ana"].client.post("/api/v1/sessions", json=make_create_payload())
    for staff in (c["admin"], c["manager"], c["coach"], c["physio"]):
        assert staff.client.get(SHARED).json() == {"items": []}
        res = staff.client.get(f"{SHARED}/{c['ana'].athlete_id}/sessions")
        assert res.status_code == 404
        assert res.json() == NOT_FOUND
    assert world.log_count() == 0


# --- team-scoped grants ---------------------------------------------------------------------


def test_team_scoped_grant_lifecycle(world: World) -> None:
    c = club(world)
    ana, coach = c["ana"], c["coach"]
    # Not a member of that team: 404 (also for an unknown team id).
    outsider = world.person("Outsider")
    for owner, team_id in ((outsider, c["team_id"]), (ana, str(uuid.uuid4()))):
        res = owner.client.post(GRANTS, json={
            "grantee_email": coach.email, "role": "coach", "categories": ["training"],
            "purpose": "x", "ends_at": (NOW + timedelta(days=10)).isoformat(),
            "team_id": team_id,
        })  # fmt: skip
        assert res.json() == NOT_FOUND
    grant_id = team_grant(world, ana, coach, c["team_id"])
    invitations = coach.client.get(SHARING_INVITES).json()["items"]
    assert [(i["id"], i["team_id"]) for i in invitations] == [(grant_id, c["team_id"])]
    assert accept_grant(world, coach, grant_id).status_code == 200
    shared = coach.client.get(SHARED).json()["items"]
    assert [(s["grant_id"], s["team_id"]) for s in shared] == [(grant_id, c["team_id"])]
    assert coach.client.get(f"{SHARED}/{ana.athlete_id}/sessions").status_code == 200

    # Suspended (either side): stored as it is, allows nothing; reinstated: works again.
    manager = c["manager"]
    for membership in (c["ids"]["coach"], c["ids"]["ana"]):
        assert manager.client.post(f"{MEMBERSHIPS}/{membership}/suspend").status_code == 200
        assert coach.client.get(f"{SHARED}/{ana.athlete_id}/sessions").json() == NOT_FOUND
        assert coach.client.get(SHARED).json() == {"items": []}
        owner_view = {g["id"]: g for g in ana.client.get(GRANTS).json()["items"]}
        assert owner_view[grant_id]["status"] == "active"
        assert manager.client.post(f"{MEMBERSHIPS}/{membership}/reinstate").status_code == 200
        assert coach.client.get(f"{SHARED}/{ana.athlete_id}/sessions").status_code == 200


def test_team_grant_needs_an_active_staff_member_to_accept(world: World) -> None:
    c = club(world)
    ana = c["ana"]
    friend = world.person("Friend")  # not on the team
    grant_id = team_grant(world, ana, friend, c["team_id"])
    res = accept_grant(world, friend, grant_id)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "team_membership_required"
    # A fellow athlete member is not staff either. Review fix D (supersedes P7-D37): create
    # answers as for anyone (201, neutral; it used to be `422 team_role_mismatch`, which told
    # the owner Ben is on the team in another role); the accept check refuses it below, on the
    # API-created row and on a row stored around the API.
    res = ana.client.post(GRANTS, json={
        "grantee_email": c["ben"].email, "role": "coach", "categories": ["training"],
        "purpose": "x", "ends_at": (NOW + timedelta(days=10)).isoformat(),
        "team_id": c["team_id"],
    })  # fmt: skip
    assert res.status_code == 201, res.text
    created_for_ben = res.json()["id"]
    assert accept_grant(world, c["ben"], created_for_ben).json()["detail"]["code"] == (
        "team_membership_required"
    )
    with world.factory() as db:
        api_row = db.get(Grant, uuid.UUID(created_for_ben))
        assert api_row is not None
        api_row.status = "revoked"
        api_row.revoked_at = NOW
        db.commit()
    with world.factory() as db:
        stored_grant = Grant(
            owner_athlete_id=ana.athlete_id, grantee_user_id=c["ben"].user_id, role="coach",
            categories=["training"], purpose="x", starts_at=NOW - timedelta(days=1),
            ends_at=NOW + timedelta(days=10), status="pending_acceptance", digest=False,
            created_by_user_id=ana.user_id, team_id=uuid.UUID(c["team_id"]),
        )  # fmt: skip
        db.add(stored_grant)
        db.commit()
        to_ben = str(stored_grant.id)
    assert accept_grant(world, c["ben"], to_ben).json()["detail"]["code"] == (
        "team_membership_required"
    )
    with world.factory() as db:
        for gid in (grant_id, to_ben):
            stored = db.get(Grant, uuid.UUID(gid))
            assert stored is not None and stored.status == "pending_acceptance"
    # Once the friend joins as coach they can accept.
    join(c["admin"], c["team_id"], friend, "coach")
    assert accept_grant(world, friend, grant_id).status_code == 200


def test_team_grant_roles_and_personal_grant_coexist(world: World) -> None:
    c = club(world)
    ana, coach = c["ana"], c["coach"]
    for role in ("family",):
        res = ana.client.post(GRANTS, json={
            "grantee_email": coach.email, "role": role, "categories": ["training"],
            "purpose": "x", "ends_at": (NOW + timedelta(days=10)).isoformat(),
            "team_id": c["team_id"],
        })  # fmt: skip
        assert res.status_code == 422
    personal = team_grant(world, ana, coach, None)
    team = team_grant(world, ana, coach, c["team_id"])
    assert accept_grant(world, coach, personal).status_code == 200
    assert accept_grant(world, coach, team).status_code == 200
    # A second grant in the same scope is still one too many.
    res = ana.client.post(GRANTS, json={
        "grantee_email": coach.email, "role": "coach", "categories": ["load"], "purpose": "x",
        "ends_at": (NOW + timedelta(days=10)).isoformat(), "team_id": c["team_id"],
    })  # fmt: skip
    assert res.json()["detail"]["code"] == "grant_exists"


# --- T1 known gap: minors and restricted grants ---------------------------------------------


@pytest.mark.parametrize(
    ("role", "categories", "with_team"),
    [
        ("coach", ["training"], True),
        ("clinician", ["training"], False),
        ("physio", ["clinical"], False),
        ("coach", ["restriction_summary"], False),
        ("physio", ["training", "restriction_summary"], False),
    ],
)
def test_minor_cannot_create_restricted_grants(
    world: World, role: str, categories: list[str], with_team: bool
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    body: dict[str, Any] = {
        "grantee_email": "pro@example.com",
        "role": role,
        "categories": categories,
        "purpose": "Rehab",
        "ends_at": (NOW + timedelta(days=10)).isoformat(),
    }
    if with_team:
        body["team_id"] = str(uuid.uuid4())
    res = teen.client.post(GRANTS, json=body)
    assert res.status_code == 403
    assert res.json() == ADULTS_ONLY
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0


def test_minor_keeps_ordinary_grants_and_cannot_widen_into_restricted_ones(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    res = teen.client.post(GRANTS, json={
        "grantee_email": "coach@example.com", "role": "coach",
        "categories": ["training", "load"], "purpose": "Block",
        "ends_at": (NOW + timedelta(days=10)).isoformat(),
    })  # fmt: skip
    assert res.status_code == 201, res.text
    grant_id = res.json()["id"]
    widen = teen.client.patch(
        f"{GRANTS}/{grant_id}", json={"categories": ["training", "restriction_summary"]}
    )
    assert widen.status_code == 403
    assert widen.json() == ADULTS_ONLY
    narrow = teen.client.patch(f"{GRANTS}/{grant_id}", json={"categories": ["training"]})
    assert narrow.status_code == 200
    with world.factory() as db:
        stored = db.get(Grant, uuid.UUID(grant_id))
        assert stored is not None and stored.categories == ["training"]


def test_stored_restricted_grant_of_a_minor_never_allows() -> None:
    owner = Athlete(
        id=uuid.uuid4(), user_id=uuid.uuid4(), display_name="Teen", date_of_birth=MINOR_DOB,
        is_minor=True, primary_sport="tennis", timezone="UTC", units="metric",
    )  # fmt: skip
    cases = (
        ("clinician", ["training"], None, DataCategory.TRAINING),
        ("physio", ["clinical", "training"], None, DataCategory.CLINICAL),
        ("coach", ["restriction_summary", "training"], None, DataCategory.RESTRICTION_SUMMARY),
        ("coach", ["training"], uuid.uuid4(), DataCategory.TRAINING),
    )
    for role, categories, team_id, category in cases:
        grant = Grant(
            id=uuid.uuid4(), owner_athlete_id=owner.id, grantee_user_id=uuid.uuid4(), role=role,
            categories=categories, purpose="x", starts_at=NOW - timedelta(days=1),
            ends_at=NOW + timedelta(days=30), status="active", digest=False,
            guardian_approved_by_user_id=None, created_at=NOW - timedelta(days=1),
        )  # fmt: skip
        grant.team_id = team_id
        assert not grant_allows(grant, owner, category, NOW, set()), (role, category)
    # A minor's ordinary grant naming a restricted category (written around the API) still
    # allows its ordinary categories, exactly as before Phase 7b; never the restricted one.
    mixed = Grant(
        id=uuid.uuid4(), owner_athlete_id=owner.id, grantee_user_id=uuid.uuid4(), role="guardian",
        categories=["training", "clinical", "restriction_summary"], purpose="x",
        starts_at=NOW - timedelta(days=1), ends_at=NOW + timedelta(days=30), status="active",
        digest=False, created_at=NOW - timedelta(days=1),
    )  # fmt: skip
    guardians = {mixed.grantee_user_id}
    assert grant_allows(mixed, owner, DataCategory.TRAINING, NOW, guardians)
    assert not grant_allows(mixed, owner, DataCategory.RESTRICTION_SUMMARY, NOW, guardians)


def test_patch_enforces_the_role_category_rule(world: World) -> None:
    owner = world.person("Owner")
    coach_grant = team_grant(world, owner, world.person("Coach"), None)
    res = owner.client.patch(
        f"{GRANTS}/{coach_grant}", json={"categories": ["training", "clinical"]}
    )
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "category_not_allowed_for_role"
    ok = owner.client.patch(
        f"{GRANTS}/{coach_grant}", json={"categories": ["training", "restriction_summary"]}
    )
    assert ok.status_code == 200
    physio_grant = team_grant(world, owner, world.person("Physio"), None, role="physio")
    assert (
        owner.client.patch(
            f"{GRANTS}/{physio_grant}", json={"categories": ["clinical"]}
        ).status_code
        == 200
    )
    with world.factory() as db:
        stored = db.get(Grant, uuid.UUID(coach_grant))
        assert stored is not None and "clinical" not in stored.categories


# --- AC7b.6: membership end, revocation, transition report ----------------------------------


def _shared_world(world: World) -> dict[str, Any]:
    """Ana shares with the coach and the physio through the team, and personally with the
    coach; the coach accepted every grant."""
    c = club(world)
    ana = c["ana"]
    ana.client.post("/api/v1/sessions", json=make_create_payload())
    c["coach_team_grant"] = team_grant(world, ana, c["coach"], c["team_id"], categories=[
        "training", "load"])  # fmt: skip
    c["physio_team_grant"] = team_grant(
        world, ana, c["physio"], c["team_id"], role="physio", categories=["soreness"]
    )
    c["coach_personal_grant"] = team_grant(world, ana, c["coach"], None)
    for grantee, key in (
        (c["coach"], "coach_team_grant"),
        (c["physio"], "physio_team_grant"),
        (c["coach"], "coach_personal_grant"),
    ):
        assert accept_grant(world, grantee, c[key]).status_code == 200
    # Ben's team grant to the coach must survive Ana leaving.
    c["ben_team_grant"] = team_grant(world, c["ben"], c["coach"], c["team_id"])
    assert accept_grant(world, c["coach"], c["ben_team_grant"]).status_code == 200
    return c


def test_athlete_leaving_revokes_team_grants_and_gets_a_report(world: World) -> None:
    c = _shared_world(world)
    ana = c["ana"]
    res = ana.client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/end")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["membership"]["status"] == "ended"
    assert body["membership"]["ended_reason"] == "left"
    assert body["grants_ended_count"] == 2
    report = body["transition_report"]
    assert report["you_left"] is True
    assert report["team_name"] == "First team" and report["organization_name"] == "Riverside Club"
    assert report["records_note"] == teams_service.TRANSITION_RECORDS_NOTE
    assert report["summaries_no_longer_visible"] == []
    ended = {item["grant_id"]: item for item in report["grants_ended"]}
    assert set(ended) == {c["coach_team_grant"], c["physio_team_grant"]}
    coach_item = ended[c["coach_team_grant"]]
    assert coach_item["grantee_display_name"] == "Coach"
    assert coach_item["role"] == "coach"
    assert coach_item["categories"] == ["training", "load"]
    assert coach_item["was_until"].startswith((NOW + timedelta(days=60)).date().isoformat())
    assert datetime.fromisoformat(coach_item["ended_at"]) == NOW
    assert datetime.fromisoformat(report["ended_at"]) == NOW

    grants = {g["id"]: g for g in ana.client.get(GRANTS).json()["items"]}
    for gid in (c["coach_team_grant"], c["physio_team_grant"]):
        assert grants[gid]["status"] == "revoked"
        assert grants[gid]["revoked_by"] == "team"
    assert grants[c["coach_personal_grant"]]["status"] == "active"
    # Personal sharing and personal data are untouched; Ben's team grant is untouched.
    assert c["coach"].client.get(f"{SHARED}/{ana.athlete_id}/sessions").status_code == 200
    with world.factory() as db:
        assert db.scalar(
            select(func.count()).select_from(TrainingSession).where(
                TrainingSession.athlete_id == ana.athlete_id)
        ) == 1  # fmt: skip
        ben_grant = db.get(Grant, uuid.UUID(c["ben_team_grant"]))
        assert ben_grant is not None and ben_grant.status == "active"
    assert ana.client.get("/api/v1/sessions").json()["total"] == 1

    # The report stays readable.
    listed = ana.client.get(REPORTS).json()["items"]
    assert [r["membership_id"] for r in listed] == [c["ids"]["ana"]]
    one = ana.client.get(f"{REPORTS}/{c['ids']['ana']}")
    assert one.status_code == 200
    assert one.json()["grants_ended"] == report["grants_ended"]
    # Somebody else's report: 404.
    for person in (c["coach"], c["ben"], c["admin"]):
        assert person.client.get(f"{REPORTS}/{c['ids']['ana']}").json() == NOT_FOUND
    # Already ended.
    assert ana.client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/end").json()["detail"]["code"] == (
        "invalid_membership_state"
    )


def test_removing_a_coach_revokes_grants_to_them_and_reports_to_each_athlete(
    world: World,
) -> None:
    c = _shared_world(world)
    res = c["manager"].client.post(f"{MEMBERSHIPS}/{c['ids']['coach']}/end")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["membership"]["ended_reason"] == "removed"
    assert body["grants_ended_count"] == 2  # Ana's and Ben's team grants to the coach
    assert body["transition_report"] is None
    for athlete, gid in ((c["ana"], c["coach_team_grant"]), (c["ben"], c["ben_team_grant"])):
        reports = athlete.client.get(REPORTS).json()["items"]
        assert len(reports) == 1
        report = reports[0]
        assert report["you_left"] is False
        assert report["member_display_name"] == "Coach"
        assert [g["grant_id"] for g in report["grants_ended"]] == [gid]
    # The physio grant and the personal grant are untouched; the coach still reads personally.
    grants = {g["id"]: g for g in c["ana"].client.get(GRANTS).json()["items"]}
    assert grants[c["physio_team_grant"]]["status"] == "active"
    assert grants[c["coach_personal_grant"]]["status"] == "active"
    assert grants[c["coach_team_grant"]]["revoked_by"] == "team"
    assert c["coach"].client.get(f"{SHARED}/{c['ana'].athlete_id}/sessions").status_code == 200
    shared = c["coach"].client.get(SHARED).json()["items"]
    assert {s["team_id"] for s in shared} == {None}


def test_membership_end_and_grant_revocation_share_one_transaction(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = _shared_world(world)

    def failing_revoke(*_args: object) -> None:
        raise RuntimeError("revocation failed")

    monkeypatch.setattr(teams_service, "revoke", failing_revoke)
    with pytest.raises(RuntimeError):
        c["ana"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/end")
    with world.factory() as db:
        membership = db.get(Membership, uuid.UUID(c["ids"]["ana"]))
        assert membership is not None and membership.status == "active"
        grant = db.get(Grant, uuid.UUID(c["coach_team_grant"]))
        assert grant is not None and grant.status == "active"
        assert grant.ended_by_membership_id is None


def test_unaccepted_team_grant_is_ended_without_naming_the_person(world: World) -> None:
    c = club(world)
    pending = team_grant(world, c["ana"], world.person("Newcoach"), c["team_id"])
    res = c["ana"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/end")
    (item,) = res.json()["transition_report"]["grants_ended"]
    assert item["grant_id"] == pending
    assert item["grantee_display_name"] is None


def test_last_org_admin_and_suspension_rules(world: World) -> None:
    c = club(world)
    admin_membership = next(
        m["id"] for m in c["admin"].client.get(MEMBERSHIPS).json()["items"]
        if m["role"] == "org_admin"
    )  # fmt: skip
    res = c["admin"].client.post(f"{MEMBERSHIPS}/{admin_membership}/end")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "last_org_admin"
    assert c["manager"].client.post(f"{MEMBERSHIPS}/{admin_membership}/end").json() == NOT_FOUND
    # Suspension: managers and admins only, never their own, right status only.
    manager_self = c["manager"].client.post(f"{MEMBERSHIPS}/{c['ids']['manager']}/suspend")
    assert manager_self.json()["detail"]["code"] == "invalid_membership_state"
    assert c["coach"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/suspend").json() == NOT_FOUND
    assert c["ana"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/suspend").json() == NOT_FOUND
    assert (
        c["admin"]
        .client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/reinstate")
        .json()["detail"]["code"]
        == "invalid_membership_state"
    )
    suspended = c["admin"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/suspend")
    assert suspended.json()["status"] == "suspended"
    # A suspended member still sees the team (not seasons) and can leave.
    assert c["ana"].client.get(f"{TEAMS}/{c['team_id']}").json()["my_status"] == "suspended"
    assert c["ana"].client.get(f"{TEAMS}/{c['team_id']}/seasons").json() == NOT_FOUND
    assert c["ana"].client.post(f"{MEMBERSHIPS}/{c['ids']['ana']}/end").status_code == 200


# --- account deletion: an admin-less organization -------------------------------------------


def test_deleting_the_only_admin_leaves_the_org_working_without_an_admin(world: World) -> None:
    c = club(world)
    res = c["admin"].client.post(
        "/api/v1/account/delete", json={"password": "correct horse battery", "confirm": "DELETE"}
    )
    assert res.status_code == 204, res.text
    with world.factory() as db:
        org = db.get(Organization, uuid.UUID(c["org"]["id"]))
        assert org is not None and org.created_by_user_id is None
        assert (
            db.scalar(
                select(func.count()).select_from(Membership).where(Membership.role == "org_admin")
            )
            == 0
        )
    teams = c["coach"].client.get(TEAMS).json()["items"]
    assert [t["id"] for t in teams] == [c["team_id"]]
    orgs = c["manager"].client.get(ORGS).json()["items"]
    assert [o["is_admin"] for o in orgs] == [False]
    roster = c["manager"].client.get(f"{TEAMS}/{c['team_id']}/members")
    assert roster.status_code == 200
    # The manager keeps managing the team; nobody can add teams.
    assert invite(c["manager"], c["team_id"], "later@example.com", "athlete").status_code == 201
    assert (
        c["manager"].client.post(f"{ORGS}/{c['org']['id']}/teams", json={"name": "New"}).json()
        == NOT_FOUND
    )
    invitations = c["manager"].client.get(f"{TEAMS}/{c['team_id']}/invitations").json()["items"]
    assert len(invitations) == 1


def test_my_invitations_are_attached_on_email_verification(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    later = world.person("Later", verified=False)
    sent = invite(admin, team_id, later.email, "athlete").json()
    with world.factory() as db:
        user = db.get(User, later.user_id)
        assert user is not None
        from app.services.teams import attach_membership_invitations

        assert attach_membership_invitations(db, user, get_settings(), NOW) == 0  # unverified
        user.email_verified_at = NOW
        assert attach_membership_invitations(db, user, get_settings(), NOW) == 1
        db.commit()
        stored = db.get(Membership, uuid.UUID(sent["id"]))
        assert stored is not None and stored.user_id == later.user_id


# --- migration file (Postgres up/down/up lives in tests/test_migrations.py) -----------------


def test_migration_0021_follows_0020_is_head_and_revokes_before_dropping() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from tests.conftest import BACKEND_DIR

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    revision = scripts.get_revision("0021")
    assert revision is not None and revision.down_revision == "0020"
    assert len(scripts.get_heads()) == 1
    assert "0021" in {r.revision for r in scripts.walk_revisions()}
    source = Path(revision.path).read_text()
    downgrade = source[source.index("def downgrade") :]
    revoke_at = downgrade.index("UPDATE grants SET status = 'revoked'")
    assert revoke_at < downgrade.index('drop_column("team_id")')
    assert "team_id IS NOT NULL" in downgrade


# --- account export -------------------------------------------------------------------------


def test_export_covers_teams_and_never_names_an_unaccepted_invitee(world: World) -> None:
    admin = world.person("Admin")
    org = make_org(admin)
    team_id = team_of(org)
    admin.client.post(
        f"{TEAMS}/{team_id}/seasons",
        json={"name": "Autumn", "starts_on": "2026-09-01", "ends_on": "2026-12-01"},
    )
    later = world.person("Later")
    sent = invite(admin, team_id, later.email, "coach").json()
    later.client.get(MY_INVITES)  # attached to Later's account
    assert later.client.post(f"{MY_INVITES}/{sent['id']}/decline").status_code == 200
    joined = world.person("Joined")
    join(admin, team_id, joined, "athlete")

    doc = admin.client.get("/api/v1/account/export", params={"format": "json"}).json()
    tables = doc["tables"]
    assert [o["name"] for o in tables["organizations"]] == ["Riverside Club"]
    assert [t["name"] for t in tables["teams"]] == ["First team"]
    assert [s["name"] for s in tables["seasons"]] == ["Autumn"]
    rows = {row["id"]: row for row in tables["memberships"]}
    assert all("invite_email_hash" not in row for row in rows.values())
    declined = rows[sent["id"]]
    assert declined["user_display_name"] is None
    assert declined["ended_by_display_name"] is None
    assert declined["invite_email_hint"] == sent["email_hint"]
    assert declined["team_name"] == "First team"
    assert declined["organization_name"] == "Riverside Club"
    assert "Later" not in repr(tables["memberships"])
    assert "Joined" in {row["user_display_name"] for row in rows.values()}
    admin_row = next(row for row in rows.values() if row["role"] == "org_admin")
    assert admin_row["team_name"] is None
    # The invited person's own export lists their invitation (they are its subject).
    own = later.client.get("/api/v1/account/export", params={"format": "json"}).json()
    (mine,) = own["tables"]["memberships"]
    assert mine["id"] == sent["id"] and mine["user_display_name"] == "Later"
    assert own["tables"]["organizations"] == []
