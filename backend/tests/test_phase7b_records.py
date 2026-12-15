"""Phase 7b T3: the shared record, restriction summaries, audit events and the D32 role match
(docs/API.md "Records (Phase 7b)", docs/DATA_MODEL.md "Phase 7b"; docs/PROGRESS.md P7-D1..D6,
D10, D12..D16, D27, D28, D32, D33).

AC7b.2 (team scope), AC7b.3 (admins and managers read nothing), AC7b.4 (coaches never see a
clinical note; a summary stops showing on supersede, archive, revoke and expiry), AC7b.5
(versions, forbidden client fields), AC7b.7 (minor actor 403, minor subject 404), AC7b.8 (the
setting off), AC7b.11 (new roles), D13, D15, D32, psych-note isolation and the append-only audit.
Teams, memberships and grants are inserted directly (the team API is covered by
`test_phase7b_teams.py`); records go through the API with an injected clock.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import delete, func, select, update

from app.api.deps import get_settings_dep
from app.core.config import get_settings
from app.db.models import (
    AccessLogEntry,
    AuditEvent,
    Grant,
    Membership,
    Organization,
    Record,
    RestrictionSummaryRecipient,
    Team,
    anonymise_audit_actor,
)
from tests.test_permissions import MINOR_DOB, NOW, Clock, Person, World
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world

REC = "/api/v1/records"
RECEIVED = f"{REC}/restriction-summaries/received"
OPTIONS = f"{REC}/restriction-summaries/recipient-options"
EXPORT = "/api/v1/account/export"
NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
ADULTS_ONLY = {
    "detail": {
        "code": "adults_only",
        "message": "This part of Zamor is for people aged 18 or over.",
    }
}
EVENT_AT = (NOW - timedelta(days=1)).isoformat()
TODAY = NOW.date()
SECRET = "SENTINEL-CLINICAL-TEXT"


# --- fixtures and helpers -------------------------------------------------------------------


@pytest.fixture()
def clinical_on(fastapi_app: FastAPI) -> Iterator[None]:
    settings = get_settings().model_copy(update={"clinical_notes_enabled": True})
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings
    yield
    fastapi_app.dependency_overrides.pop(get_settings_dep, None)


def set_clinical(fastapi_app: FastAPI, enabled: bool) -> None:
    settings = get_settings().model_copy(update={"clinical_notes_enabled": enabled})
    fastapi_app.dependency_overrides[get_settings_dep] = lambda: settings


def make_team(world: World, name: str = "Team A") -> uuid.UUID:
    with world.factory() as db:
        org = Organization(name=f"{name} club")
        db.add(org)
        db.flush()
        team = Team(organization_id=org.id, name=name)
        db.add(team)
        db.commit()
        return team.id


def member(world: World, team_id: uuid.UUID, person: Person, role: str) -> uuid.UUID:
    with world.factory() as db:
        team = db.get(Team, team_id)
        assert team is not None
        row = Membership(
            organization_id=team.organization_id,
            team_id=team_id,
            user_id=person.user_id,
            role=role,
            status="active",
            accepted_at=NOW - timedelta(days=20),
            valid_from=NOW - timedelta(days=20),
        )
        db.add(row)
        db.commit()
        return row.id


def grant(
    world: World,
    owner: Person,
    grantee: Person,
    role: str,
    categories: list[str],
    team_id: uuid.UUID | None = None,
    ends_at: datetime | None = None,
) -> uuid.UUID:
    with world.factory() as db:
        row = Grant(
            owner_athlete_id=owner.athlete_id,
            grantee_user_id=grantee.user_id,
            role=role,
            categories=categories,
            purpose="Season block",
            starts_at=NOW - timedelta(days=10),
            ends_at=ends_at or NOW + timedelta(days=60),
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


def revoke(world: World, grant_id: uuid.UUID) -> None:
    with world.factory() as db:
        row = db.get(Grant, grant_id)
        assert row is not None
        row.status = "revoked"
        row.revoked_at = NOW
        db.commit()


def create(person: Person, body: dict[str, Any]) -> Any:
    return person.client.post(REC, json=body)


def note_body(
    record_type: str = "practice_note",
    athlete: Person | None = None,
    team_id: uuid.UUID | None = None,
    text: str = "Footwork block went well.",
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "record_type": record_type,
        "event_at": EVENT_AT,
        "payload": {"text": text},
    }
    if athlete is not None:
        body["athlete_id"] = str(athlete.athlete_id)
    if team_id is not None:
        body["team_id"] = str(team_id)
    return body


def summary_body(
    athlete: Person,
    recipients: list[Person],
    team_id: uuid.UUID | None = None,
    lines: list[str] | None = None,
    ends: date | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "record_type": "restriction_summary",
        "athlete_id": str(athlete.athlete_id),
        "event_at": EVENT_AT,
        "payload": {
            "lines": lines or ["No overhead serving", "Max 45 minutes on court"],
            "effective_from": TODAY.isoformat(),
            "ends_at": (ends or TODAY + timedelta(days=14)).isoformat(),
            "recipient_user_ids": [str(p.user_id) for p in recipients],
        },
    }
    if team_id is not None:
        body["team_id"] = str(team_id)
    return body


def created(person: Person, body: dict[str, Any]) -> dict[str, Any]:
    res = create(person, body)
    assert res.status_code == 201, res.text
    return dict(res.json())


def approve(person: Person, record: dict[str, Any]) -> Any:
    body: dict[str, Any] = {"version": record["version"]}
    if record["record_type"] == "restriction_summary":
        payload = record["payload"]
        body["share"] = {
            "recipient_user_ids": [r["user_id"] for r in payload["recipients"]],
            "effective_from": payload["effective_from"],
            "ends_at": payload["ends_at"],
        }
    return person.client.post(f"{REC}/{record['id']}/approve", json=body)


def approved(person: Person, body: dict[str, Any]) -> dict[str, Any]:
    record = created(person, body)
    res = approve(person, record)
    assert res.status_code == 200, res.text
    return dict(res.json())


def get(person: Person, record_id: str) -> Any:
    return person.client.get(f"{REC}/{record_id}")


def listing(person: Person, **params: Any) -> Any:
    return person.client.get(REC, params={k: str(v) for k, v in params.items()})


def versions(person: Person, record_id: str) -> Any:
    return person.client.get(f"{REC}/{record_id}/versions")


def ids(res: Any) -> set[str]:
    assert res.status_code == 200, res.text
    return {item["id"] for item in res.json()["items"]}


def export_text(person: Person) -> str:
    res = person.client.get(EXPORT, params={"format": "json"})
    assert res.status_code == 200, res.text
    return str(res.text)


def exported_record_ids(person: Person) -> set[str]:
    return {row["id"] for row in json.loads(export_text(person))["tables"]["records"]}


def audit_rows(world: World) -> list[AuditEvent]:
    with world.factory() as db:
        return list(db.scalars(select(AuditEvent).order_by(AuditEvent.created_at)).all())


def personal_coach(world: World) -> tuple[Person, Person, uuid.UUID]:
    athlete, coach = world.person("Ana"), world.person("Coach")
    grant_id = grant(world, athlete, coach, "coach", ["training", "restriction_summary"])
    return athlete, coach, grant_id


# --- capabilities ---------------------------------------------------------------------------


def test_capabilities_follow_the_setting(world: World, fastapi_app: FastAPI) -> None:
    person = world.person("Ana")
    assert person.client.get(f"{REC}/capabilities").json() == {"clinical_notes_enabled": False}
    set_clinical(fastapi_app, True)
    assert person.client.get(f"{REC}/capabilities").json() == {"clinical_notes_enabled": True}


# --- write rights, server stamps, forbidden fields (AC7b.5) ---------------------------------


def test_the_athlete_writes_their_own_practice_note_stamped_by_the_server(world: World) -> None:
    ana = world.person("Ana")
    record = created(ana, note_body())
    assert record["version"] == 1 and record["status"] == "draft"
    assert record["lineage_id"] == record["id"]
    assert record["source"] == "reported" and record["confidence"] == 1.0
    assert record["category"] == "training" and record["is_author"] is True
    assert record["athlete_id"] == str(ana.athlete_id)
    assert record["author_display_name"] == "Ana"
    done = approve(ana, record).json()
    assert done["status"] == "approved" and done["approved_by_display_name"] == "Ana"


@pytest.mark.parametrize(
    "field",
    ["author_user_id", "created_by", "approved_by", "approved_by_user_id", "status", "version",
     "lineage_id", "category", "sensitivity", "source", "confidence", "approved_at"],
)  # fmt: skip
def test_the_client_cannot_set_server_fields(world: World, field: str) -> None:
    ana = world.person("Ana")
    res = create(ana, {**note_body(), field: "x"})
    assert res.status_code == 422
    revision = {"record_type": "practice_note", "base_version": 1, "event_at": EVENT_AT,
                "payload": {"text": "x"}, field: "x"}  # fmt: skip
    record = created(ana, note_body())
    assert ana.client.post(f"{REC}/{record['id']}/revisions", json=revision).status_code == 422
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 1


def test_the_athlete_never_writes_other_types_and_no_one_writes_without_a_grant(
    world: World, clinical_on: None
) -> None:
    ana, coach = world.person("Ana"), world.person("Coach")
    for record_type in ("clinical_note", "nutrition_note", "psych_note"):
        assert create(ana, note_body(record_type, ana)).json() == NOT_FOUND
    assert create(ana, summary_body(ana, [coach])).json() == NOT_FOUND
    # No grant, a grant without the category, a role that may not write: 404.
    assert create(coach, note_body(athlete=ana)).json() == NOT_FOUND
    grant(world, ana, coach, "coach", ["load"])
    assert create(coach, note_body(athlete=ana)).json() == NOT_FOUND
    nutri = world.person("Nutri")
    grant(world, ana, nutri, "nutritionist", ["training", "nutrition"])
    assert create(nutri, note_body(athlete=ana)).json() == NOT_FOUND
    assert create(world.person("X"), note_body(athlete=ana)).json() == NOT_FOUND
    assert create(coach, {**note_body(), "athlete_id": str(uuid.uuid4())}).json() == NOT_FOUND
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 0


def test_event_time_and_related_session_are_checked(world: World) -> None:
    ana = world.person("Ana")
    future = {**note_body(), "event_at": (NOW + timedelta(hours=25)).isoformat()}
    assert create(ana, future).json()["detail"]["code"] == "invalid_event_time"
    body = note_body()
    body["payload"]["related_session_id"] = str(uuid.uuid4())  # not one of Ana's sessions
    assert create(ana, body).json() == NOT_FOUND


def test_writes_need_a_verified_email(world: World) -> None:
    fresh = world.person("Fresh", verified=False)
    res = create(fresh, note_body())
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"
    assert fresh.client.get(REC).status_code == 200


# --- versions (AC7b.5) ----------------------------------------------------------------------


def test_revising_creates_version_n_plus_one_and_keeps_version_n(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    other = world.person("Other coach")
    grant(world, ana, other, "coach", ["training"])
    v1 = approved(coach, note_body(athlete=ana, text="Version one"))
    revision = {"record_type": "practice_note", "base_version": 1, "event_at": EVENT_AT,
                "payload": {"text": "Version two"}}  # fmt: skip
    res = coach.client.post(f"{REC}/{v1['id']}/revisions", json=revision)
    assert res.status_code == 201, res.text
    v2 = res.json()
    assert (v2["version"], v2["status"], v2["lineage_id"]) == (2, "draft", v1["lineage_id"])
    # v1 is unchanged and still the version everyone else sees; the draft is the author's only.
    with world.factory() as db:
        row = db.get(Record, uuid.UUID(v1["id"]))
        assert row is not None and row.payload == {
            "text": "Version one",
            "related_session_id": None,
        }
        assert row.status == "approved"
    for reader in (ana, other):
        assert get(reader, v2["id"]).json() == NOT_FOUND
        assert get(reader, v1["id"]).json()["payload"]["text"] == "Version one"
        assert get(reader, v1["id"]).json()["is_latest"] is True
    assert [v["version"] for v in versions(coach, v1["id"]).json()["items"]] == [2, 1]
    assert [v["version"] for v in versions(ana, v1["id"]).json()["items"]] == [1]
    # A second revision supersedes the first draft; a stale base version is a conflict.
    stale = coach.client.post(f"{REC}/{v1['id']}/revisions", json=revision)
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "record_version_conflict"
    v3 = coach.client.post(
        f"{REC}/{v1['id']}/revisions", json={**revision, "base_version": 2}
    ).json()
    assert approve(coach, v2).json()["detail"]["code"] == "invalid_record_state"
    assert (
        approve(coach, {**v3, "version": 2}).json()["detail"]["code"] == "record_version_conflict"
    )
    done = approve(coach, v3).json()
    assert done["status"] == "approved" and done["version"] == 3
    states = {v["version"]: v["status"] for v in versions(coach, v1["id"]).json()["items"]}
    assert states == {1: "superseded", 2: "superseded", 3: "approved"}
    # The athlete sees every version that was ever approved, never the replaced draft.
    assert [v["version"] for v in versions(ana, v1["id"]).json()["items"]] == [3, 1]
    # Review fix B: a grantee asks through an id they may read (the current approved one);
    # the superseded v1 id is the same 404 as an unknown id (it used to answer with v3).
    assert [v["version"] for v in versions(other, done["id"]).json()["items"]] == [3]
    assert versions(other, v1["id"]).json() == NOT_FOUND
    assert get(other, v1["id"]).json() == NOT_FOUND  # superseded: not the current version
    # Only the author revises or approves.
    for person in (ana, other):
        res = person.client.post(
            f"{REC}/{v1['id']}/revisions", json={**revision, "base_version": 3}
        )
        assert res.json() == NOT_FOUND
    mismatch = {**revision, "record_type": "nutrition_note", "base_version": 3}
    assert (
        coach.client.post(f"{REC}/{v1['id']}/revisions", json=mismatch).json()["detail"]["code"]
        == "record_type_mismatch"
    )
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 3


def test_archive_ends_the_lineage_and_drafts_delete_only_by_their_author(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    reader = world.person("Reader")
    grant(world, ana, reader, "s_and_c", ["training"])
    record = approved(coach, note_body(athlete=ana))
    assert get(reader, record["id"]).status_code == 200
    assert coach.client.post(f"{REC}/{record['id']}/archive").json()["status"] == "archived"
    assert get(reader, record["id"]).json() == NOT_FOUND
    assert get(ana, record["id"]).json()["status"] == "archived"
    revision = {"record_type": "practice_note", "base_version": 1, "event_at": EVENT_AT,
                "payload": {"text": "x"}}  # fmt: skip
    assert (
        coach.client.post(f"{REC}/{record['id']}/revisions", json=revision).json()["detail"]["code"]
        == "invalid_record_state"
    )
    assert coach.client.post(f"{REC}/{record['id']}/archive").status_code == 409
    assert coach.client.delete(f"{REC}/{record['id']}").status_code == 409
    draft = created(coach, note_body(athlete=ana))
    assert ana.client.delete(f"{REC}/{draft['id']}").json() == NOT_FOUND
    assert coach.client.delete(f"{REC}/{draft['id']}").status_code == 204
    assert get(coach, draft["id"]).json() == NOT_FOUND


# --- D13: the athlete's own notes are theirs alone ------------------------------------------


def test_an_athletes_own_practice_note_is_never_shared(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    own = approved(ana, note_body(text="My private reflection"))
    assert get(coach, own["id"]).json() == NOT_FOUND
    assert versions(coach, own["id"]).json() == NOT_FOUND
    res = listing(coach, athlete_id=ana.athlete_id)
    assert res.status_code == 200 and res.json()["total"] == 0
    assert "My private reflection" not in export_text(coach)


# --- AC7b.2: team scope ---------------------------------------------------------------------


def test_a_team_b_coach_never_reads_a_team_a_record_without_a_team_a_grant(world: World) -> None:
    ana = world.person("Ana")
    coach_a, coach_b = world.person("Coach A"), world.person("Coach B")
    team_a, team_b = make_team(world, "Team A"), make_team(world, "Team B")
    for team in (team_a, team_b):
        member(world, team, ana, "athlete")
    member(world, team_a, coach_a, "coach")
    member(world, team_b, coach_b, "coach")
    grant(world, ana, coach_a, "coach", ["training"], team_id=team_a)
    grant(world, ana, coach_b, "coach", ["training"], team_id=team_b)
    grant(world, ana, coach_b, "coach", ["training"])  # personal: still not Team A's scope
    record = approved(coach_a, note_body(athlete=ana, team_id=team_a, text="Team A only"))
    assert record["team_name"] == "Team A"

    rid = record["id"]
    assert get(coach_b, rid).json() == NOT_FOUND
    assert versions(coach_b, rid).json() == NOT_FOUND
    for params in ({}, {"from": "2026-10-01", "to": "2026-10-31"}, {"q": "Team A"},
                   {"team_id": team_a}):  # fmt: skip
        res = listing(coach_b, athlete_id=ana.athlete_id, **params)
        assert rid not in ids(res) and res.json()["total"] == 0
    assert "Team A only" not in export_text(coach_b)
    assert rid not in exported_record_ids(coach_b)
    # Coach B cannot write into Team A's scope either.
    assert create(coach_b, note_body(athlete=ana, team_id=team_a)).json() == NOT_FOUND
    # An explicit grant in Team A's scope (Coach B on Team A's staff) opens it.
    member(world, team_a, coach_b, "coach")
    grant(world, ana, coach_b, "coach", ["training"], team_id=team_a)
    assert get(coach_b, rid).status_code == 200
    assert rid in ids(listing(coach_b, athlete_id=ana.athlete_id, q="team a"))
    assert rid in ids(
        listing(coach_b, athlete_id=ana.athlete_id, **{"from": "2026-10-10", "to": "2026-10-10"})
    )


def test_a_personal_record_is_read_only_through_a_personal_grant(world: World) -> None:
    ana, coach = world.person("Ana"), world.person("Coach")
    team = make_team(world)
    member(world, team, ana, "athlete")
    member(world, team, coach, "coach")
    author = world.person("Author")
    grant(world, ana, author, "coach", ["training"])
    grant(world, ana, coach, "coach", ["training"], team_id=team)
    record = approved(author, note_body(athlete=ana))
    assert get(coach, record["id"]).json() == NOT_FOUND
    grant(world, ana, coach, "coach", ["training"])
    assert get(coach, record["id"]).status_code == 200


EMPTY_LIST = {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_an_unreadable_athlete_list_is_an_empty_200_and_counts_never_leak(world: World) -> None:
    """Review fix C (supersedes P7-D38, which answered 404 to a caller without any reader
    grant): the list never answers 404 because of `athlete_id`, so a stranger, an unknown id
    and a granted coach with nothing to read all get the identical empty answer."""
    ana, coach, _ = personal_coach(world)
    for _ in range(3):
        approved(ana, note_body())
    stranger = world.person("Stranger")
    for person, athlete_id in (
        (stranger, ana.athlete_id),
        (coach, uuid.uuid4()),
        (coach, ana.athlete_id),
    ):
        res = listing(person, athlete_id=athlete_id)
        assert res.status_code == 200 and res.json() == EMPTY_LIST
    assert listing(ana).json()["total"] == 3
    page = listing(ana, limit=2, offset=2).json()
    assert page["total"] == 3 and len(page["items"]) == 1
    bad = listing(ana, **{"from": "2026-10-10", "to": "2026-10-01"})
    assert bad.status_code == 422


# --- AC7b.3: admins and managers read nothing by role ---------------------------------------


def test_org_admin_and_team_manager_read_no_clinical_or_summary_record(
    world: World, clinical_on: None
) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    admin, manager = world.person("Admin"), world.person("Manager")
    team = make_team(world)
    for person, role in ((ana, "athlete"), (physio, "physio"), (coach, "coach"),
                         (manager, "team_manager")):  # fmt: skip
        member(world, team, person, role)
    with world.factory() as db:
        team_row = db.get(Team, team)
        assert team_row is not None
        db.add(Membership(organization_id=team_row.organization_id, team_id=None,
                          user_id=admin.user_id, role="org_admin", status="active"))  # fmt: skip
        db.commit()
    grant(world, ana, physio, "physio", ["clinical"], team_id=team)
    grant(world, ana, coach, "coach", ["restriction_summary"], team_id=team)
    note = approved(physio, note_body("clinical_note", ana, team, text=SECRET))
    summary = approved(physio, summary_body(ana, [coach], team))
    for person in (admin, manager):
        for record in (note, summary):
            assert get(person, record["id"]).json() == NOT_FOUND
            assert versions(person, record["id"]).json() == NOT_FOUND
        assert listing(person, athlete_id=ana.athlete_id).json() == EMPTY_LIST
        assert person.client.get(RECEIVED).json() == {"items": []}
        assert SECRET not in export_text(person)
    assert get(coach, summary["id"]).status_code == 200


# --- AC7b.4: clinical notes and restriction summaries ---------------------------------------


def test_a_coach_never_gets_a_clinical_note_and_sees_only_a_summary_addressed_to_them(
    world: World, clinical_on: None
) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    other_coach = world.person("Other")
    grant(world, ana, physio, "physio", ["clinical", "training"])
    for person in (coach, other_coach):
        grant(world, ana, person, "coach", ["training", "restriction_summary", "wellness"])
    note = approved(physio, note_body("clinical_note", ana, text=SECRET))
    summary = approved(physio, summary_body(ana, [coach]))
    for person in (coach, other_coach):
        assert get(person, note["id"]).json() == NOT_FOUND
        assert versions(person, note["id"]).json() == NOT_FOUND
        body = listing(person, athlete_id=ana.athlete_id).text
        assert SECRET not in body and note["id"] not in body
    seen = get(coach, summary["id"]).json()
    assert seen["payload"]["recipients"] is None
    assert seen["payload"]["lines"] == ["No overhead serving", "Max 45 minutes on court"]
    assert [i["id"] for i in coach.client.get(RECEIVED).json()["items"]] == [summary["id"]]
    assert get(other_coach, summary["id"]).json() == NOT_FOUND
    assert other_coach.client.get(RECEIVED).json() == {"items": []}
    mine = get(ana, summary["id"]).json()["payload"]["recipients"]
    assert [(r["display_name"], r["role"]) for r in mine] == [("Coach", "coach")]
    assert get(ana, note["id"]).json()["payload"]["text"] == SECRET
    # Each recipient read is in the athlete's access log under `restriction_summary`.
    with world.factory() as db:
        categories = set(
            db.scalars(
                select(AccessLogEntry.category).where(
                    AccessLogEntry.viewer_user_id == coach.user_id
                )
            ).all()
        )
    assert categories == {"restriction_summary"}


def _summary_seen_by(coach: Person, summary_id: str) -> bool:
    found = get(coach, summary_id).status_code == 200
    received = summary_id in {i["id"] for i in coach.client.get(RECEIVED).json()["items"]}
    assert found == received
    return found


def test_a_summary_stops_showing_when_superseded(world: World) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    grant(world, ana, coach, "coach", ["restriction_summary"])
    first = approved(physio, summary_body(ana, [coach]))
    assert _summary_seen_by(coach, first["id"])
    revision = {
        "record_type": "restriction_summary",
        "base_version": 1,
        "event_at": EVENT_AT,
        "payload": summary_body(ana, [coach], lines=["Back to full serving"])["payload"],
    }
    second = physio.client.post(f"{REC}/{first['id']}/revisions", json=revision).json()
    assert _summary_seen_by(coach, first["id"])  # still current until the new one is approved
    assert approve(physio, second).status_code == 200
    assert not _summary_seen_by(coach, first["id"])
    assert _summary_seen_by(coach, second["id"])


def test_a_summary_stops_showing_when_archived_revoked_or_past_its_end(
    world: World, clock: Clock
) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    coach_grant = grant(world, ana, coach, "coach", ["restriction_summary"])
    archived = approved(physio, summary_body(ana, [coach]))
    revoked = approved(physio, summary_body(ana, [coach]))
    expiring = approved(physio, summary_body(ana, [coach], ends=TODAY + timedelta(days=2)))
    assert all(_summary_seen_by(coach, r["id"]) for r in (archived, revoked, expiring))
    physio.client.post(f"{REC}/{archived['id']}/archive")
    assert not _summary_seen_by(coach, archived["id"])
    clock.now = NOW + timedelta(days=2)  # the end date itself is still shown (inclusive)
    assert _summary_seen_by(coach, expiring["id"])
    clock.now = NOW + timedelta(days=3)
    assert not _summary_seen_by(coach, expiring["id"])
    assert _summary_seen_by(coach, revoked["id"])
    revoke(world, coach_grant)
    assert not _summary_seen_by(coach, revoked["id"])
    assert get(ana, expiring["id"]).status_code == 200  # the athlete keeps every version


def test_summary_recipients_need_a_live_summary_grant_in_scope(world: World) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    stranger, family = world.person("Stranger"), world.person("Family")
    grant(world, ana, physio, "physio", ["clinical"])
    grant(world, ana, family, "family", ["training"])
    res = create(physio, summary_body(ana, [stranger]))
    assert res.json()["detail"]["code"] == "invalid_recipients"
    res = create(physio, summary_body(ana, [family]))
    assert res.json()["detail"]["code"] == "invalid_recipients"
    assert physio.client.get(OPTIONS, params={"athlete_id": str(ana.athlete_id)}).json() == {
        "items": []
    }
    grant(world, ana, coach, "coach", ["restriction_summary"])
    options = physio.client.get(OPTIONS, params={"athlete_id": str(ana.athlete_id)}).json()
    assert options == {"items": [{"user_id": str(coach.user_id), "display_name": "Coach",
                                  "role": "coach"}]}  # fmt: skip
    assert coach.client.get(OPTIONS, params={"athlete_id": str(ana.athlete_id)}).json() == (
        NOT_FOUND
    )
    late = summary_body(ana, [coach])
    late["payload"]["effective_from"] = (TODAY - timedelta(days=31)).isoformat()
    assert create(physio, late).json()["detail"]["code"] == "invalid_summary_period"
    ended = summary_body(ana, [coach])
    ended["payload"]["effective_from"] = (TODAY - timedelta(days=10)).isoformat()
    ended["payload"]["ends_at"] = (TODAY - timedelta(days=1)).isoformat()
    assert create(physio, ended).json()["detail"]["code"] == "invalid_summary_period"


def test_approving_a_summary_needs_the_share_confirmation_as_previewed(world: World) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    coach_grant = grant(world, ana, coach, "coach", ["restriction_summary"])
    draft = created(physio, summary_body(ana, [coach]))
    preview = physio.client.get(f"{REC}/{draft['id']}/share-preview").json()
    assert preview["all_recipients_eligible"] is True
    assert [r["display_name"] for r in preview["recipients"]] == ["Coach"]
    assert "text" not in preview["fields_shown"]
    assert coach.client.get(f"{REC}/{draft['id']}/share-preview").json() == NOT_FOUND
    res = physio.client.post(f"{REC}/{draft['id']}/approve", json={"version": 1})
    assert res.json()["detail"]["code"] == "share_confirmation_required"
    wrong = {"version": 1, "share": {"recipient_user_ids": [str(coach.user_id)],
             "effective_from": TODAY.isoformat(), "ends_at": TODAY.isoformat()}}  # fmt: skip
    res = physio.client.post(f"{REC}/{draft['id']}/approve", json=wrong)
    assert res.json()["detail"]["code"] == "summary_changed"
    revoke(world, coach_grant)
    assert (
        physio.client.get(f"{REC}/{draft['id']}/share-preview").json()["all_recipients_eligible"]
        is False
    )
    assert approve(physio, draft).json()["detail"]["code"] == "summary_changed"


def test_share_on_a_non_summary_is_refused(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    draft = created(coach, note_body(athlete=ana))
    body = {"version": 1, "share": {"recipient_user_ids": [str(coach.user_id)],
            "effective_from": TODAY.isoformat(), "ends_at": TODAY.isoformat()}}  # fmt: skip
    res = coach.client.post(f"{REC}/{draft['id']}/approve", json=body)
    assert res.json()["detail"]["code"] == "share_confirmation_required"


# --- AC7b.7: minor actor 403, minor subject 404 ---------------------------------------------

SOME = str(uuid.uuid4())
RECORD_ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("get", f"{REC}/capabilities", None),
    ("post", REC, note_body()),
    ("get", REC, None),
    ("get", f"{REC}/{SOME}", None),
    ("get", f"{REC}/{SOME}/versions", None),
    ("post", f"{REC}/{SOME}/revisions", {"record_type": "practice_note", "base_version": 1,
                                         "event_at": EVENT_AT, "payload": {"text": "x"}}),
    ("get", f"{REC}/{SOME}/share-preview", None),
    ("post", f"{REC}/{SOME}/approve", {"version": 1}),
    ("post", f"{REC}/{SOME}/archive", None),
    ("delete", f"{REC}/{SOME}", None),
    ("delete", f"{REC}/{SOME}/lineage", None),
    ("get", RECEIVED, None),
    ("get", f"{OPTIONS}?athlete_id={SOME}", None),
]  # fmt: skip


def test_the_endpoint_list_covers_every_records_route(fastapi_app: FastAPI) -> None:
    spec = fastapi_app.openapi()
    routes = {
        (method, "/".join("x" if p.startswith("{") else p for p in path.split("/")))
        for path, operations in spec["paths"].items()
        for method in operations
        if path.startswith(REC)
    }
    listed = {(m, p.split("?")[0].replace(SOME, "x")) for m, p, _ in RECORD_ENDPOINTS}
    assert routes == listed


@pytest.mark.parametrize(("method", "path", "body"), RECORD_ENDPOINTS)
@pytest.mark.parametrize("verified", [True, False])
def test_a_minor_actor_gets_adults_only_on_every_records_endpoint(
    world: World, method: str, path: str, body: dict[str, Any] | None, verified: bool
) -> None:
    teen = world.person("Teen", MINOR_DOB, verified=verified)
    kwargs: dict[str, Any] = {"json": body} if body is not None else {}
    res = teen.client.request(method.upper(), path, **kwargs)
    assert res.status_code == 403
    assert res.json() == ADULTS_ONLY
    if body is not None:
        assert teen.client.request(method.upper(), path, json={"x": 1}).json() == ADULTS_ONLY


def test_a_record_about_a_minor_is_a_404_to_every_adult(world: World) -> None:
    teen, coach = world.person("Teen", MINOR_DOB), world.person("Coach")
    guardian = world.person("Guardian")
    world.link(guardian, teen)
    grant_id = grant(world, teen, coach, "coach", ["training"])
    with world.factory() as db:
        row = db.get(Grant, grant_id)
        assert row is not None
        row.guardian_approved_by_user_id = guardian.user_id
        row.guardian_approved_at = NOW - timedelta(days=1)
        stored = Record(lineage_id=uuid.uuid4(), version=1, athlete_id=teen.athlete_id,
                        record_type="practice_note", status="approved", event_at=NOW,
                        author_user_id=coach.user_id, approved_at=NOW, source="reported",
                        confidence=1.0, payload={"text": "About a minor"})  # fmt: skip
        db.add(stored)
        db.commit()
        record_id = str(stored.id)
    # Review fix C: the list answers a minor's id exactly as it answers an adult the caller may
    # read nothing of (an empty 200, never a 404 that would set minors apart, P7-D12).
    adult = world.person("Adult")
    for person in (coach, guardian, world.person("Stranger")):
        minor_list = listing(person, athlete_id=teen.athlete_id)
        adult_list = listing(person, athlete_id=adult.athlete_id)
        assert (minor_list.status_code, minor_list.json()) == (
            adult_list.status_code,
            adult_list.json(),
        )
        assert minor_list.status_code == 200 and minor_list.json() == EMPTY_LIST
    for person in (coach, guardian, world.person("Stranger")):
        assert get(person, record_id).json() == NOT_FOUND
        assert versions(person, record_id).json() == NOT_FOUND
        assert create(person, note_body(athlete=teen)).json() == NOT_FOUND
        assert person.client.get(OPTIONS, params={"athlete_id": str(teen.athlete_id)}).json() == (
            NOT_FOUND
        )
        assert person.client.post(f"{REC}/{record_id}/archive").json() == NOT_FOUND


# --- AC7b.8: CLINICAL_NOTES_ENABLED=false ---------------------------------------------------


def test_with_the_setting_off_clinical_and_psych_notes_cannot_be_written(
    world: World, fastapi_app: FastAPI
) -> None:
    ana, physio, psych = world.person("Ana"), world.person("Physio"), world.person("Psych")
    grant(world, ana, physio, "physio", ["clinical"])
    grant(world, ana, psych, "sport_psychologist", ["wellness"])
    assert create(physio, note_body("clinical_note", ana)).json() == NOT_FOUND
    assert create(psych, note_body("psych_note", ana)).json() == NOT_FOUND
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 0
    # Written while on; with the setting off again they can be neither revised nor approved,
    # and stay readable to their athlete and author.
    set_clinical(fastapi_app, True)
    clinical = approved(physio, note_body("clinical_note", ana, text="Clinical v1"))
    psych_draft = created(psych, note_body("psych_note", ana))
    set_clinical(fastapi_app, False)
    revision = {"record_type": "clinical_note", "base_version": 1, "event_at": EVENT_AT,
                "payload": {"text": "Clinical v2"}}  # fmt: skip
    assert physio.client.post(f"{REC}/{clinical['id']}/revisions", json=revision).json() == (
        NOT_FOUND
    )
    assert approve(psych, psych_draft).json() == NOT_FOUND
    assert get(ana, clinical["id"]).json()["payload"]["text"] == "Clinical v1"
    assert get(physio, clinical["id"]).status_code == 200
    assert ana.client.get(f"{REC}/capabilities").json() == {"clinical_notes_enabled": False}
    # A restriction summary is not behind the setting.
    coach = world.person("Coach")
    grant(world, ana, coach, "coach", ["restriction_summary"])
    assert create(physio, summary_body(ana, [coach])).status_code == 201


# --- AC7b.11 and P7-D27: the new roles, psych-note isolation --------------------------------


def test_a_nutritionist_writes_nutrition_notes_and_reads_no_other_discipline(
    world: World, clinical_on: None
) -> None:
    ana = world.person("Ana")
    nutri, physio, trainer = world.person("Nutri"), world.person("Physio"), world.person("AT")
    psych, coach = world.person("Psych"), world.person("Coach")
    grant(
        world, ana, nutri, "nutritionist", ["training", "load", "wellness", "matches", "nutrition"]
    )
    grant(world, ana, physio, "physio", ["clinical", "nutrition", "training"])
    grant(world, ana, trainer, "athletic_trainer", ["clinical", "nutrition", "training"])
    grant(world, ana, psych, "sport_psychologist", ["wellness"])
    grant(world, ana, coach, "coach", ["training", "restriction_summary"])
    nutrition = approved(nutri, note_body("nutrition_note", ana, text="Carb plan"))
    assert nutrition["category"] == "nutrition"
    clinical = approved(physio, note_body("clinical_note", ana, text=SECRET))
    practice = approved(coach, note_body(athlete=ana))
    psych_note = approved(psych, note_body("psych_note", ana, text="SENTINEL-PSYCH"))
    summary = approved(physio, summary_body(ana, [coach]))
    for record in (clinical, practice, psych_note, summary):
        assert get(nutri, record["id"]).json() == NOT_FOUND
    assert ids(listing(nutri, athlete_id=ana.athlete_id)) == {nutrition["id"]}
    # Athletic trainer behaves like physio: writes clinical notes and summaries, reads them.
    for health in (physio, trainer):
        assert get(health, nutrition["id"]).status_code == 200
        assert get(health, clinical["id"]).status_code == 200
        assert get(health, practice["id"]).status_code == 200
    trainer_note = approved(trainer, note_body("clinical_note", ana, text="AT note"))
    assert get(physio, trainer_note["id"]).status_code == 200
    assert approved(trainer, summary_body(ana, [coach]))["status"] == "approved"
    # Coach and psych never read nutrition or clinical notes.
    for person in (coach, psych):
        for record in (nutrition, clinical):
            assert get(person, record["id"]).json() == NOT_FOUND
    # Nutrition notes: written only by a nutritionist.
    assert create(physio, note_body("nutrition_note", ana)).json() == NOT_FOUND


def test_a_psych_note_is_read_only_by_its_author_and_the_athlete(
    world: World, clinical_on: None
) -> None:
    ana, psych = world.person("Ana"), world.person("Psych")
    everyone = {
        "coach": world.person("Coach"),
        "physio": world.person("Physio"),
        "clinician": world.person("Clinician"),
        "athletic_trainer": world.person("AT"),
        "nutritionist": world.person("Nutri"),
        "s_and_c": world.person("SandC"),
    }
    grant(world, ana, psych, "sport_psychologist", ["wellness"])
    other_psych = world.person("Other psych")
    grant(world, ana, other_psych, "sport_psychologist", ["wellness"])
    for role, person in everyone.items():
        categories = ["training", "wellness"]
        if role in {"physio", "clinician", "athletic_trainer"}:
            categories += ["clinical", "nutrition", "restriction_summary"]
        grant(world, ana, person, role, categories)
    note = approved(psych, note_body("psych_note", ana, text="SENTINEL-PSYCH"))
    assert note["category"] == "mental_health"
    assert get(ana, note["id"]).json()["payload"]["text"] == "SENTINEL-PSYCH"
    assert get(psych, note["id"]).status_code == 200
    log_before = world.log_count(ana)
    for person in (*everyone.values(), other_psych):
        assert get(person, note["id"]).json() == NOT_FOUND
        assert versions(person, note["id"]).json() == NOT_FOUND
        for params in ({}, {"q": "SENTINEL"}):
            res = listing(person, athlete_id=ana.athlete_id, **params)
            assert "SENTINEL-PSYCH" not in res.text and note["id"] not in res.text
            # Nothing readable at all (the other psychologist) is the plain 404.
            assert res.json() == NOT_FOUND or res.json()["total"] == 0
        assert person.client.get(RECEIVED).json() == {"items": []}
        assert "SENTINEL-PSYCH" not in export_text(person)
        assert person.client.get(
            OPTIONS, params={"athlete_id": str(ana.athlete_id)}
        ).status_code in {200, 404}
    assert world.log_count(ana) == log_before  # a psych note never passes through `authorize`
    assert "SENTINEL-PSYCH" in export_text(ana)
    assert "SENTINEL-PSYCH" in export_text(psych)
    assert listing(ana, q="sentinel-psych").json()["total"] == 1


def test_no_ai_path_reads_records() -> None:
    """Psych notes (and every record) never reach an AI path: neither the parser, Ask Zamor,
    the weekly narrative nor the insights read the `records` table."""
    import inspect

    from app.db.models import Record as RecordModel
    from app.parser import narrative, prompt, service
    from app.services import coach_facts, coach_qa, insights, reports

    for module in (narrative, prompt, service, coach_facts, coach_qa, insights, reports):
        source = inspect.getsource(module)
        assert RecordModel not in vars(module).values(), module.__name__
        assert "app.services.records" not in source, module.__name__
        assert '"records"' not in source, module.__name__


# --- D32: team role must equal the membership role ------------------------------------------


def _neutral(grant_out: dict[str, Any]) -> dict[str, Any]:
    """A `GrantOut` without what always differs between two grants (ids, the masked hint)."""
    return {k: v for k, v in grant_out.items() if k not in {"id", "grantee_email_hint"}}


def test_a_team_grant_must_carry_the_grantees_team_role(world: World) -> None:
    """Review fix D (supersedes P7-D37's `422 team_role_mismatch`, which told the owner that
    the address belongs to a teammate in another role): create answers exactly as for an
    address that is not on the team; the mismatched grant cannot be accepted
    (`409 team_membership_required`) and allows nothing."""
    ana, nutri, outsider = world.person("Ana"), world.person("Nutri"), world.person("Outsider")
    team = make_team(world)
    member(world, team, ana, "athlete")
    member(world, team, nutri, "nutritionist")
    body = {"grantee_email": nutri.email, "role": "physio", "categories": ["training"],
            "purpose": "Season", "ends_at": (NOW + timedelta(days=30)).isoformat(),
            "team_id": str(team)}  # fmt: skip
    res = ana.client.post("/api/v1/sharing/grants", json=body)
    other = ana.client.post(
        "/api/v1/sharing/grants", json={**body, "grantee_email": outsider.email}
    )
    assert res.status_code == other.status_code == 201, (res.text, other.text)
    assert _neutral(res.json()) == _neutral(other.json())
    grant_id = res.json()["id"]
    accepted = nutri.client.post(f"/api/v1/sharing/invitations/{grant_id}/accept",
                                 json=world.invitation_seen(grant_id))  # fmt: skip
    assert accepted.status_code == 409
    assert accepted.json()["detail"]["code"] == "team_membership_required"
    assert nutri.client.get(f"/api/v1/shared/athletes/{ana.athlete_id}/sessions").json() == (
        NOT_FOUND
    )
    assert nutri.client.get("/api/v1/shared/athletes").json()["items"] == []
    # The matching role works once the mismatched invitation is revoked.
    revoke(world, uuid.UUID(grant_id))
    ok = ana.client.post("/api/v1/sharing/grants", json={**body, "role": "nutritionist"})
    assert ok.status_code == 201, ok.text
    # A stored mismatched pending grant cannot be accepted either.
    with world.factory() as db:
        stored = Grant(owner_athlete_id=ana.athlete_id, grantee_user_id=nutri.user_id,
                       role="physio", categories=["training"], purpose="x",
                       starts_at=NOW - timedelta(days=1), ends_at=NOW + timedelta(days=30),
                       status="pending_acceptance", digest=False,
                       created_by_user_id=ana.user_id, team_id=team)  # fmt: skip
        db.add(stored)
        db.commit()
        stored_id = stored.id
    res = nutri.client.post(f"/api/v1/sharing/invitations/{stored_id}/accept",
                            json=world.invitation_seen(stored_id))  # fmt: skip
    assert res.status_code == 409 and res.json()["detail"]["code"] == "team_membership_required"


def test_a_stored_team_grant_whose_role_differs_reads_and_writes_nothing(world: World) -> None:
    ana, coach, writer = world.person("Ana"), world.person("Coach"), world.person("Writer")
    team = make_team(world)
    member(world, team, ana, "athlete")
    member(world, team, coach, "s_and_c")  # on the team as S&C ...
    member(world, team, writer, "coach")
    grant(world, ana, writer, "coach", ["training"], team_id=team)
    record = approved(writer, note_body(athlete=ana, team_id=team))
    grant(world, ana, coach, "coach", ["training"], team_id=team)  # ... but a `coach` grant
    assert get(coach, record["id"]).json() == NOT_FOUND
    assert create(coach, note_body(athlete=ana, team_id=team)).json() == NOT_FOUND
    shared = coach.client.get("/api/v1/shared/athletes").json()["items"]
    assert shared == []
    grant(world, ana, coach, "s_and_c", ["training"], team_id=team)
    assert get(coach, record["id"]).status_code == 200


# --- D15: the athlete deletes a record about them -------------------------------------------


def test_the_athlete_deletes_every_version_of_a_record_for_everyone(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    reader = world.person("Reader")
    grant(world, ana, reader, "coach", ["training"])
    v1 = approved(coach, note_body(athlete=ana, text="SENTINEL-DELETED"))
    revision = {"record_type": "practice_note", "base_version": 1, "event_at": EVENT_AT,
                "payload": {"text": "SENTINEL-DELETED v2"}}  # fmt: skip
    v2 = coach.client.post(f"{REC}/{v1['id']}/revisions", json=revision).json()
    for person in (coach, reader, world.person("Other")):
        assert person.client.delete(f"{REC}/{v1['id']}/lineage").json() == NOT_FOUND
    assert ana.client.delete(f"{REC}/{v2['id']}/lineage").json() == NOT_FOUND  # a draft only
    assert ana.client.delete(f"{REC}/{v1['id']}/lineage").status_code == 204
    for person in (ana, coach, reader):
        assert get(person, v1["id"]).json() == NOT_FOUND
        assert get(person, v2["id"]).json() == NOT_FOUND
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 0
        rows = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "record_delete_all_versions")
        ).all()
    assert [(r.actor_user_id, r.reason, r.object_id, r.outcome) for r in rows] == [
        (ana.user_id, "practice_note", uuid.UUID(v1["lineage_id"]), "done")
    ]
    assert all("SENTINEL" not in repr(vars(r)) for r in audit_rows(world))


# --- audit ----------------------------------------------------------------------------------


def test_reads_and_writes_are_audited_with_ids_only(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    reader, stranger = world.person("Reader"), world.person("Stranger")
    grant(world, ana, reader, "coach", ["training"])
    record = approved(coach, note_body(athlete=ana, text="SENTINEL-AUDIT"))
    get(reader, record["id"])
    get(stranger, record["id"])
    get(ana, record["id"])  # the athlete's own read is not audited
    get(stranger, str(uuid.uuid4()))  # an unknown id writes nothing
    rows = [(r.actor_user_id, r.action, r.outcome, r.reason) for r in audit_rows(world)]
    assert rows == [
        (coach.user_id, "record_create", "done", "practice_note"),
        (coach.user_id, "record_approve", "done", "practice_note"),
        (reader.user_id, "record_read", "allowed", "grant"),
        (stranger.user_id, "record_read", "denied", "no_grant"),
    ]
    for row in audit_rows(world):
        assert row.subject_athlete_id == ana.athlete_id
        assert "SENTINEL" not in repr(vars(row))


def test_audit_events_are_append_only(world: World) -> None:
    ana = world.person("Ana")
    created(ana, note_body())
    with world.factory() as db:
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(update(AuditEvent).values(action="x"))
        db.rollback()
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(update(AuditEvent).values(actor_user_id=None))
        db.rollback()
        with pytest.raises(RuntimeError, match="append-only"):
            db.execute(delete(AuditEvent))
        db.rollback()
        row = db.scalars(select(AuditEvent)).first()
        assert row is not None
        row.reason = "changed"
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()
        db.rollback()
        row = db.scalars(select(AuditEvent)).first()
        assert row is not None
        db.delete(row)
        with pytest.raises(RuntimeError, match="append-only"):
            db.commit()
        db.rollback()
        assert anonymise_audit_actor(db, ana.user_id) == 1
        db.commit()
        row = db.scalars(select(AuditEvent)).first()
        assert row is not None and row.actor_user_id is None and row.action == "record_create"


def test_membership_changes_and_transition_reports_are_audited(world: World) -> None:
    from tests.test_phase7b_teams import join, make_org, team_of

    admin, ana = world.person("Admin"), world.person("Ana")
    team = team_of(make_org(admin))
    membership = join(admin, team, ana, "athlete")
    ana.client.post(f"/api/v1/memberships/{membership}/end")
    ana.client.get("/api/v1/memberships/transition-reports")
    actions = [(r.action, r.object_type, r.outcome) for r in audit_rows(world)]
    assert ("org_admin_created", "membership", "done") in actions
    assert ("invite", "membership", "done") in actions
    assert ("accept", "membership", "done") in actions
    assert ("end", "membership", "done") in actions
    assert ("transition_report_read", "transition_report", "done") in actions
    report_rows = [r for r in audit_rows(world) if r.action == "transition_report_read"]
    assert {r.subject_athlete_id for r in report_rows} == {ana.athlete_id}


# --- transition report (P7-D8) --------------------------------------------------------------


def test_the_transition_report_lists_summaries_that_stopped_being_visible(
    world: World, clinical_on: None
) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    psych = world.person("Psych")
    team = make_team(world)
    ana_membership = member(world, team, ana, "athlete")
    member(world, team, physio, "physio")
    member(world, team, coach, "coach")
    member(world, team, psych, "sport_psychologist")
    grant(world, ana, physio, "physio", ["clinical"], team_id=team)
    grant(world, ana, coach, "coach", ["restriction_summary"], team_id=team)
    grant(world, ana, psych, "sport_psychologist", ["wellness"], team_id=team)
    summary = approved(physio, summary_body(ana, [coach], team))
    approved(psych, note_body("psych_note", ana, team, text="SENTINEL-PSYCH"))
    assert get(coach, summary["id"]).status_code == 200
    res = ana.client.post(f"/api/v1/memberships/{ana_membership}/end")
    assert res.status_code == 200, res.text
    report = res.json()["transition_report"]
    assert report["summaries_no_longer_visible"] == [
        {"record_id": summary["id"], "recipient_display_name": "Coach",
         "ends_at": (TODAY + timedelta(days=14)).isoformat()}
    ]  # fmt: skip
    assert "SENTINEL-PSYCH" not in res.text
    assert get(coach, summary["id"]).json() == NOT_FOUND
    assert get(ana, summary["id"]).status_code == 200  # the athlete keeps it
    listed = ana.client.get("/api/v1/memberships/transition-reports").json()["items"]
    assert listed[0]["summaries_no_longer_visible"] == report["summaries_no_longer_visible"]


# --- export and deletion --------------------------------------------------------------------


def test_exports_include_records_about_the_athlete_and_by_the_author(
    world: World, clinical_on: None
) -> None:
    ana, coach, _ = personal_coach(world)
    psych, physio = world.person("Psych"), world.person("Physio")
    grant(world, ana, psych, "sport_psychologist", ["wellness"])
    grant(world, ana, physio, "physio", ["clinical"])
    shown = approved(coach, note_body(athlete=ana, text="SENTINEL-APPROVED"))
    draft = created(coach, note_body(athlete=ana, text="SENTINEL-DRAFT"))
    psych_note = approved(psych, note_body("psych_note", ana, text="SENTINEL-PSYCH"))
    summary = approved(physio, summary_body(ana, [coach]))
    athlete_export = json.loads(export_text(ana))
    assert {r["id"] for r in athlete_export["tables"]["records"]} == {
        shown["id"],
        psych_note["id"],
        summary["id"],
    }
    assert "SENTINEL-DRAFT" not in json.dumps(athlete_export)
    recipients = athlete_export["tables"]["restriction_summary_recipients"]
    assert [r["recipient_display_name"] for r in recipients] == ["Coach"]
    assert any(r["action"] == "record_create" for r in athlete_export["tables"]["audit_events"])
    coach_export = json.loads(export_text(coach))
    assert {r["id"] for r in coach_export["tables"]["records"]} == {shown["id"], draft["id"]}
    assert coach_export["tables"]["records"][0]["athlete_display_name"] == "Ana"
    assert str(ana.athlete_id) not in json.dumps(coach_export)
    assert "SENTINEL-PSYCH" in export_text(psych)
    assert "SENTINEL-PSYCH" not in export_text(physio)
    with world.factory() as db:
        exports = db.scalars(select(AuditEvent).where(AuditEvent.action == "account_export")).all()
        assert {e.actor_user_id for e in exports} >= {ana.user_id, coach.user_id}


def test_deleting_an_author_keeps_approved_records_anonymised_and_drops_their_drafts(
    world: World,
) -> None:
    ana, coach, _ = personal_coach(world)
    kept = approved(coach, note_body(athlete=ana, text="Kept"))
    draft = created(coach, note_body(athlete=ana, text="Dropped"))
    res = coach.client.post(
        "/api/v1/account/delete", json={"password": "correct horse battery", "confirm": "DELETE"}
    )
    assert res.status_code == 204, res.text
    with world.factory() as db:
        assert db.get(Record, uuid.UUID(draft["id"])) is None
        row = db.get(Record, uuid.UUID(kept["id"]))
        assert row is not None and row.author_user_id is None and row.approved_by_user_id is None
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.actor_user_id == coach.user_id)
            )
            == 0
        )
    out = get(ana, kept["id"]).json()
    assert out["author_display_name"] is None and out["payload"]["text"] == "Kept"


def test_deleting_the_athlete_removes_every_record_about_them(world: World) -> None:
    ana, coach, _ = personal_coach(world)
    record = approved(coach, note_body(athlete=ana))
    res = ana.client.post(
        "/api/v1/account/delete", json={"password": "correct horse battery", "confirm": "DELETE"}
    )
    assert res.status_code == 204, res.text
    with world.factory() as db:
        assert db.get(Record, uuid.UUID(record["id"])) is None
        assert db.scalar(select(func.count()).select_from(RestrictionSummaryRecipient)) == 0
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.subject_athlete_id == ana.athlete_id)
            )
            == 0
        )
    assert get(coach, record["id"]).json() == NOT_FOUND
