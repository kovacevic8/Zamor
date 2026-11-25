"""Shared builders for the Phase 7b record matrix and edge tests (T4).

The expectations here are written out by hand from docs/API.md "Records (Phase 7b)" and
docs/PROGRESS.md P7-D3..D6, D13, D25..D28 (they are the test oracle), not imported from
`app.core.sharing`, so a wrong registry in the application fails the matrix instead of
silently agreeing with it. Rows the API never creates (memberships, grants, stored oddities)
are inserted directly; records go through the API with the injected clock.
"""

import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.db.models import AccessLogEntry, AuditEvent, Grant, Membership, Team
from tests.test_permissions import NOW, Person, World
from tests.test_phase7b_records import (
    EVENT_AT,
    REC,
    TODAY,
    approve,
    created,
    make_team,
    member,
)

# --- the oracle (hand-written from the docs) ------------------------------------------------

RECORD_TYPES = (
    "practice_note",
    "clinical_note",
    "restriction_summary",
    "nutrition_note",
    "psych_note",
)

CATEGORY = {
    "practice_note": "training",
    "clinical_note": "clinical",
    "restriction_summary": "restriction_summary",
    "nutrition_note": "nutrition",
    "psych_note": "mental_health",
}

ROLES = (
    "coach",
    "s_and_c",
    "physio",
    "athletic_trainer",
    "clinician",
    "nutritionist",
    "sport_psychologist",
    "team_manager",
    "org_admin",
    "guardian",
    "family",
    "athlete",
    "stranger",
)

GRANTEE_ROLES = (
    "coach",
    "s_and_c",
    "physio",
    "athletic_trainer",
    "clinician",
    "nutritionist",
    "sport_psychologist",
    "guardian",
    "family",
)
"""Roles a grant can carry (docs/API.md "Sharing (Phase 5)" and T2b)."""

TEAM_STAFF_ROLES = frozenset(
    {
        "coach",
        "s_and_c",
        "physio",
        "athletic_trainer",
        "clinician",
        "nutritionist",
        "sport_psychologist",
    }
)
"""Membership roles a team-scoped grant can carry (P7-D18, T2b)."""

_SPORT = ["training", "load", "wellness", "soreness", "matches"]
HEALTH = ("physio", "athletic_trainer", "clinician")

FULL_CATEGORIES: dict[str, list[str]] = {
    "coach": [*_SPORT, "restriction_summary"],
    "s_and_c": [*_SPORT, "restriction_summary"],
    "physio": [*_SPORT, "clinical", "restriction_summary", "nutrition"],
    "athletic_trainer": [*_SPORT, "clinical", "restriction_summary", "nutrition"],
    "clinician": [*_SPORT, "clinical", "restriction_summary", "nutrition"],
    "nutritionist": ["training", "load", "wellness", "matches", "nutrition"],
    "sport_psychologist": ["wellness"],
    "guardian": list(_SPORT),
    "family": list(_SPORT),
    # Not grant roles: a stored row naming them is fail-closed (unknown role).
    "team_manager": [*_SPORT, "clinical", "restriction_summary", "nutrition"],
    "org_admin": [*_SPORT, "clinical", "restriction_summary", "nutrition"],
}
"""The most a grant in that role may name (`ROLES_FOR_CATEGORY` as documented, P7-D25)."""

READERS: dict[str, frozenset[str]] = {
    "practice_note": frozenset({"coach", "s_and_c", *HEALTH}),
    "clinical_note": frozenset(HEALTH),
    "restriction_summary": frozenset({"coach", "s_and_c", *HEALTH}),  # named recipients only
    "nutrition_note": frozenset({"nutritionist", *HEALTH}),
    "psych_note": frozenset(),
}
"""Grant roles that read someone else's approved record of the type (docs table, P7-D27)."""

WRITERS: dict[str, frozenset[str]] = {
    "practice_note": frozenset({"coach", "s_and_c"}),
    "clinical_note": frozenset(HEALTH),
    "restriction_summary": frozenset(HEALTH),
    "nutrition_note": frozenset({"nutritionist"}),
    "psych_note": frozenset({"sport_psychologist"}),
}
"""Grant roles that write the type about another athlete (P7-D6, D28)."""

SUMMARY_RECIPIENT_ROLES = READERS["restriction_summary"]

LIST_ROLES = frozenset({"coach", "s_and_c", *HEALTH, "nutritionist"})
"""Grant roles that are a reader role for some record type: with an effective grant, their
list of an athlete's records is `200` even when empty (P7-D38); every other caller who wrote
nothing gets `404`."""

AUTHOR_ROLE = {
    "practice_note": "coach",
    "clinical_note": "physio",
    "restriction_summary": "clinician",
    "nutrition_note": "nutritionist",
    "psych_note": "sport_psychologist",
}

STATES = ("none", "matching", "other_scope", "expired", "revoked")
"""Grant state of one reader persona: no grant; a live grant in the record's scope; a live
grant only in another scope; the record-scope grant past its end; the record-scope grant
revoked."""


# --- rows -----------------------------------------------------------------------------------


def store_grant(
    world: World,
    owner: Person,
    grantee: Person,
    role: str,
    categories: list[str],
    team_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """An accepted, active grant inserted directly (any role string, any categories)."""
    with world.factory() as db:
        row = Grant(
            owner_athlete_id=owner.athlete_id,
            grantee_user_id=grantee.user_id,
            role=role,
            categories=categories,
            purpose="Season block",
            starts_at=NOW - timedelta(days=10),
            ends_at=NOW + timedelta(days=60),
            status="active",
            digest=False,
            created_by_user_id=owner.user_id,
            accepted_at=NOW - timedelta(days=10),
            team_id=team_id,
            created_at=NOW - timedelta(days=10),
            updated_at=NOW - timedelta(days=10),
        )
        db.add(row)
        db.commit()
        return row.id


def set_grant(world: World, grant_id: uuid.UUID, **values: Any) -> None:
    with world.factory() as db:
        row = db.get(Grant, grant_id)
        assert row is not None
        for key, value in values.items():
            setattr(row, key, value)
        db.commit()


def expire(world: World, grant_id: uuid.UUID) -> None:
    set_grant(world, grant_id, ends_at=NOW - timedelta(minutes=1))


def revoke_now(world: World, grant_id: uuid.UUID) -> None:
    set_grant(world, grant_id, status="revoked", revoked_at=NOW - timedelta(minutes=1))


def org_admin_of(world: World, team_id: uuid.UUID, person: Person) -> uuid.UUID:
    """An active `org_admin` membership (organization level, no team) of `team_id`'s org."""
    with world.factory() as db:
        team = db.get(Team, team_id)
        assert team is not None
        row = Membership(
            organization_id=team.organization_id,
            team_id=None,
            user_id=person.user_id,
            role="org_admin",
            status="active",
            accepted_at=NOW - timedelta(days=20),
            valid_from=NOW - timedelta(days=20),
        )
        db.add(row)
        db.commit()
        return row.id


def set_membership(world: World, membership_id: uuid.UUID, status: str) -> None:
    with world.factory() as db:
        row = db.get(Membership, membership_id)
        assert row is not None
        row.status = status
        db.commit()


def join_team(world: World, team_id: uuid.UUID, person: Person, role: str) -> uuid.UUID | None:
    """Membership of `person` in `team_id` for a role that has one (staff, manager, athlete);
    `org_admin` is organization-level; guardian, family and strangers have none."""
    if role in TEAM_STAFF_ROLES or role in {"team_manager", "athlete"}:
        return member(world, team_id, person, role)
    if role == "org_admin":
        return org_admin_of(world, team_id, person)
    return None


def audit_for(world: World, actor: Person, action: str = "record_read") -> list[AuditEvent]:
    with world.factory() as db:
        return list(
            db.scalars(
                select(AuditEvent)
                .where(AuditEvent.actor_user_id == actor.user_id, AuditEvent.action == action)
                .order_by(AuditEvent.created_at, AuditEvent.id)
            ).all()
        )


def access_categories(world: World, viewer: Person) -> list[str]:
    with world.factory() as db:
        return list(
            db.scalars(
                select(AccessLogEntry.category).where(
                    AccessLogEntry.viewer_user_id == viewer.user_id
                )
            ).all()
        )


def all_audit_text(world: World) -> str:
    with world.factory() as db:
        return repr([vars(r) for r in db.scalars(select(AuditEvent)).all()])


# --- bodies ---------------------------------------------------------------------------------


def payload_for(
    record_type: str, text: str, recipients: list[Person] | None = None
) -> dict[str, Any]:
    if record_type == "restriction_summary":
        return {
            "lines": [text, "Max 45 minutes on court"],
            "effective_from": TODAY.isoformat(),
            "ends_at": (TODAY + timedelta(days=14)).isoformat(),
            "recipient_user_ids": [str(p.user_id) for p in recipients or []],
        }
    return {"text": text}


def create_body(
    record_type: str,
    athlete: Person,
    text: str,
    team_id: uuid.UUID | None = None,
    recipients: list[Person] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "record_type": record_type,
        "athlete_id": str(athlete.athlete_id),
        "event_at": EVENT_AT,
        "payload": payload_for(record_type, text, recipients),
    }
    if team_id is not None:
        body["team_id"] = str(team_id)
    return body


def revision_body(
    record_type: str, base_version: int, text: str, recipients: list[Person] | None = None
) -> dict[str, Any]:
    return {
        "record_type": record_type,
        "base_version": base_version,
        "event_at": EVENT_AT,
        "payload": payload_for(record_type, text, recipients),
    }


def approve_body(record: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {"version": record["version"]}
    if record["record_type"] == "restriction_summary":
        payload = record["payload"]
        body["share"] = {
            "recipient_user_ids": [r["user_id"] for r in payload["recipients"]],
            "effective_from": payload["effective_from"],
            "ends_at": payload["ends_at"],
        }
    return body


def revised(person: Person, record_id: str, body: dict[str, Any]) -> dict[str, Any]:
    res = person.client.post(f"{REC}/{record_id}/revisions", json=body)
    assert res.status_code == 201, res.text
    return dict(res.json())


def approved_ok(person: Person, record: dict[str, Any]) -> dict[str, Any]:
    res = approve(person, record)
    assert res.status_code == 200, res.text
    return dict(res.json())


# --- the read scene -------------------------------------------------------------------------


@dataclass
class ReadScene:
    """One athlete, two teams in different organizations, an author of `record_type`, one
    reader persona per grant state, and one lineage with three versions (v1 approved then
    superseded, v2 approved and current, v3 a pending draft) plus a draft-only lineage."""

    record_type: str
    scoped: bool
    role: str
    ana: Person
    author: Person
    team_a: uuid.UUID
    team_b: uuid.UUID
    readers: dict[str, Person]
    v1: dict[str, Any] = field(default_factory=dict)
    v2: dict[str, Any] = field(default_factory=dict)
    v3: dict[str, Any] = field(default_factory=dict)
    draft: dict[str, Any] = field(default_factory=dict)
    tag: str = ""

    @property
    def scope(self) -> uuid.UUID | None:
        return self.team_a if self.scoped else None

    def text(self, which: str) -> str:
        return f"SENTINEL-{which}-{self.tag}"


def build_read_scene(world: World, record_type: str, scoped: bool, role: str) -> ReadScene:
    ana = world.person("Ana")
    team_a, team_b = make_team(world, "Team A"), make_team(world, "Team B")
    for team in (team_a, team_b):
        member(world, team, ana, "athlete")
    scope = team_a if scoped else None
    author_role = AUTHOR_ROLE[record_type]
    author = world.person("Author")
    member(world, team_a, author, author_role)
    store_grant(world, ana, author, author_role, FULL_CATEGORIES[author_role], scope)

    readers: dict[str, Person] = {}
    pending: list[tuple[str, uuid.UUID]] = []  # state changes applied after the records exist
    if role == "athlete":
        readers["none"] = ana
    elif role == "stranger":
        readers["none"] = world.person("Stranger")
    else:
        for state in STATES:
            person = world.person(f"{role}-{state}")
            readers[state] = person
            join_team(world, team_a, person, role)
            cats = FULL_CATEGORIES[role]
            needs_naming = record_type == "restriction_summary" and state != "none"
            if state in {"matching", "expired", "revoked"} or (
                state == "other_scope" and needs_naming
            ):
                gid = store_grant(world, ana, person, role, cats, scope)
                if state != "matching":
                    pending.append((state, gid))
            if state == "other_scope":
                if scoped:
                    join_team(world, team_b, person, role)
                    store_grant(world, ana, person, role, cats, team_b)
                    store_grant(world, ana, person, role, cats, None)
                else:
                    store_grant(world, ana, person, role, cats, team_a)

    tag = uuid.uuid4().hex[:8]
    scene = ReadScene(record_type, scoped, role, ana, author, team_a, team_b, readers, tag=tag)
    recipients: list[Person] = []
    if record_type == "restriction_summary":
        # Every eligible persona (and one fixed coach) is named while their grant is live.
        anchor = world.person("Anchor coach")
        member(world, team_a, anchor, "coach")
        store_grant(world, ana, anchor, "coach", ["restriction_summary"], scope)
        recipients = [anchor]
        if role in SUMMARY_RECIPIENT_ROLES:
            recipients += [p for s, p in readers.items() if s != "none"]

    v1 = created(author, create_body(record_type, ana, scene.text("V1"), scope, recipients))
    scene.v1 = approved_ok(author, v1)
    v2 = revised(author, v1["id"], revision_body(record_type, 1, scene.text("V2"), recipients))
    scene.v2 = approved_ok(author, v2)
    scene.v3 = revised(
        author, v1["id"], revision_body(record_type, 2, scene.text("V3"), recipients)
    )
    scene.draft = created(
        author, create_body(record_type, ana, scene.text("DRAFT"), scope, recipients)
    )
    for state, gid in pending:
        if state == "expired":
            expire(world, gid)
        else:  # revoked, and the naming grant of the other-scope persona
            revoke_now(world, gid)
    return scene


def audit_since(world: World, actor: Person, seen: set[uuid.UUID]) -> list[AuditEvent]:
    """The actor's `record_read` rows not in `seen` (the clock is frozen, so rows written in
    one test share `created_at` and cannot be ordered by it)."""
    return [row for row in audit_for(world, actor) if row.id not in seen]


def audit_ids(world: World, actor: Person) -> set[uuid.UUID]:
    return {row.id for row in audit_for(world, actor)}
