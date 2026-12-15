"""Phase 7b review fixes (code-reviewer and safety-reviewer, CHANGES REQUESTED).

One test (or a few) per item; item A is in `tests/test_phase7b_grant_overlap.py`, items C and D
changed the tests that asserted the old behaviour (see their docstrings), and B also runs for
every persona in `tests/test_phase7b_record_matrix.py`.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.api import errors
from app.api.deps import get_now
from app.core.config import get_settings
from app.core.permissions import Actor
from app.core.rate_limit import build_rate_limiters
from app.db.models import Athlete, AuditEvent, Grant, Membership, Record, Team, User
from app.schemas.records import SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS
from app.schemas.teams import MembershipInvitationCreate
from app.services import audit
from app.services import records as records_service
from app.services import teams as teams_service
from tests.phase7b_helpers import revision_body, store_grant
from tests.test_permissions import NOT_FOUND, NOW, Clock, Person, World
from tests.test_phase7b_records import (
    EXPORT,
    REC,
    RECEIVED,
    TODAY,
    approve,
    approved,
    create,
    created,
    get,
    grant,
    make_team,
    member,
    note_body,
    revoke,
    summary_body,
    versions,
)
from tests.test_phase7b_teams import (
    GRANTS,
    MEMBERSHIPS,
    MY_INVITES,
    REPORTS,
    _shared_world,
    invite,
    make_org,
    team_of,
)

PASSWORD = "correct horse battery"


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> Clock:
    instance = Clock(NOW)
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


@pytest.fixture()
def world(
    fastapi_app: FastAPI, session_factory: sessionmaker[Session], clock: Clock
) -> Iterator[World]:
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


def unverify(world: World, person: Person) -> None:
    with world.factory() as db:
        user = db.get(User, person.user_id)
        assert user is not None
        user.email_verified_at = None
        db.commit()


# --- B: versions of an id the caller cannot read ---------------------------------------------


def test_versions_of_an_unreadable_id_is_the_unknown_id_404_and_is_audited(world: World) -> None:
    ana, coach = world.person("Ana"), world.person("Coach")
    grant(world, ana, coach, "coach", ["training"])
    other = world.person("Other")
    grant(world, ana, other, "coach", ["training"])
    v1 = approved(coach, note_body(athlete=ana))
    res = coach.client.post(
        f"{REC}/{v1['id']}/revisions", json=revision_body("practice_note", 1, "Pending")
    )
    v2 = res.json()
    unknown = versions(other, str(uuid.uuid4())).json()
    for person in (ana, other):  # the athlete and a grantee: a pending draft id
        assert versions(person, v2["id"]).json() == unknown == NOT_FOUND
    with world.factory() as db:
        rows = db.scalars(
            select(AuditEvent).where(
                AuditEvent.endpoint == records_service.ENDPOINT_VERSIONS,
                AuditEvent.object_id == uuid.UUID(v2["id"]),
            )
        ).all()
    assert {(r.actor_user_id, r.outcome) for r in rows} == {
        (ana.user_id, "denied"),
        (other.user_id, "denied"),
    }
    assert [v["version"] for v in versions(other, v1["id"]).json()["items"]] == [1]
    assert [v["version"] for v in versions(coach, v2["id"]).json()["items"]] == [2, 1]


# --- G: ending and declining need no verified email ------------------------------------------


def test_an_unverified_member_may_leave_and_decline_and_an_unverified_manager_may_remove(
    world: World,
) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    leaver, decliner, removed = world.person("Leaver"), world.person("Decliner"), world.person("R")
    manager = world.person("Manager")
    memberships: dict[str, str] = {}
    for person, role in ((leaver, "athlete"), (removed, "athlete"), (manager, "team_manager")):
        sent = invite(admin, team_id, person.email, role).json()["id"]
        accepted = person.client.post(f"{MY_INVITES}/{sent}/accept")
        memberships[person.name] = accepted.json()["id"]
    waiting = invite(admin, team_id, decliner.email, "athlete").json()["id"]
    for person in (leaver, decliner, manager):
        unverify(world, person)
    res = leaver.client.post(f"{MEMBERSHIPS}/{memberships['Leaver']}/end")
    assert res.status_code == 200, res.text
    assert res.json()["membership"]["ended_reason"] == "left"
    res = decliner.client.post(f"{MY_INVITES}/{waiting}/decline")
    assert res.status_code == 200, res.text
    res = manager.client.post(f"{MEMBERSHIPS}/{memberships['R']}/end")
    assert res.status_code == 200, res.text
    assert res.json()["membership"]["ended_reason"] == "removed"
    # Widening still needs it: an unverified person cannot accept an invitation.
    again = invite(admin, team_id, decliner.email, "athlete").json()["id"]
    res = decliner.client.post(f"{MY_INVITES}/{again}/accept")
    assert res.status_code == 403 and res.json()["detail"]["code"] == "email_not_verified"


# --- H: what a recipient receives is exactly `fields_shown` -----------------------------------


def _received_fields(item: dict[str, Any]) -> set[str]:
    assert item["payload"]["recipients"] is None  # always null for a recipient: not listed
    top = {key for key in item if key != "payload"}
    return top | {key for key in item["payload"] if key != "recipients"}


def test_a_recipient_receives_exactly_the_fields_shown_and_no_event_time(world: World) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    grant(world, ana, coach, "coach", ["restriction_summary"])
    body = summary_body(ana, [coach])
    entered = NOW - timedelta(hours=5, minutes=17)
    body["event_at"] = entered.isoformat()
    draft = created(physio, body)
    preview = physio.client.get(f"{REC}/{draft['id']}/share-preview").json()
    assert preview["fields_shown"] == list(SUMMARY_FIELDS_SHOWN_TO_RECIPIENTS)
    assert approve(physio, draft).status_code == 200
    start = datetime(TODAY.year, TODAY.month, TODAY.day, tzinfo=UTC)
    seen = get(coach, draft["id"]).json()
    (received,) = coach.client.get(RECEIVED).json()["items"]
    for item in (seen, received):
        assert _received_fields(item) == set(preview["fields_shown"])
        assert datetime.fromisoformat(item["event_at"]) == start  # effective_from, 00:00 UTC
    # The author and the athlete still see the time that was entered.
    for person in (physio, ana):
        assert datetime.fromisoformat(get(person, draft["id"]).json()["event_at"]) == entered


# --- J: the inviter's wording of `membership_exists` -----------------------------------------


def test_a_repeated_invitation_is_worded_for_the_inviter_and_answers_alike(world: World) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    known = world.person("Known")
    answers = []
    for email in (known.email, "nobody-here@example.com"):
        assert invite(admin, team_id, email, "athlete").status_code == 201
        res = invite(admin, team_id, email, "athlete")
        answers.append((res.status_code, res.json()))
    expected = {
        "detail": {
            "code": "membership_exists",
            "message": "This address already has an invitation or membership on this team.",
        }
    }
    assert answers == [(409, expected), (409, expected)]
    assert errors.membership_exists().message == "You're already part of this team."


# --- K: audit order ---------------------------------------------------------------------------


def test_audit_rows_written_together_keep_their_insertion_order(world: World) -> None:
    ana = world.person("Ana")
    reasons = [f"r{i:02d}" for i in range(12)]
    with world.factory() as db:
        for reason in reasons:  # one flush, one shared `created_at`
            audit.record_event(
                db, actor_user_id=ana.user_id, action="probe", outcome="done",
                object_type="export", subject_athlete_id=ana.athlete_id, reason=reason, now=NOW,
            )  # fmt: skip
        db.commit()
        rows = db.scalars(
            select(AuditEvent)
            .where(AuditEvent.action == "probe")
            .order_by(AuditEvent.created_at, AuditEvent.seq)
        ).all()
    assert [r.reason for r in rows] == reasons
    assert len({r.seq for r in rows}) == len(rows)
    exported = json.loads(ana.client.get(EXPORT, params={"format": "json"}).text)
    audit_rows = exported["tables"]["audit_events"]
    probes = [row["reason"] for row in audit_rows if row["action"] == "probe"]
    assert probes == reasons
    assert all("seq" not in row for row in audit_rows)


# --- L: the athlete's export never reveals a staff draft -------------------------------------


def test_the_athletes_export_has_no_audit_trace_of_a_staff_draft(world: World) -> None:
    ana, coach = world.person("Ana"), world.person("Coach")
    grant(world, ana, coach, "coach", ["training"])
    never = created(coach, note_body(athlete=ana, text="Draft only"))
    gone = created(coach, note_body(athlete=ana, text="Deleted draft"))
    assert get(coach, never["id"]).status_code == 200  # an author read of a draft
    assert coach.client.delete(f"{REC}/{gone['id']}").status_code == 204
    shown = approved(coach, note_body(athlete=ana, text="Shared"))
    pending = coach.client.post(
        f"{REC}/{shown['id']}/revisions", json=revision_body("practice_note", 1, "Pending")
    ).json()
    deleted = approved(coach, note_body(athlete=ana, text="Deleted by Ana"))
    assert ana.client.delete(f"{REC}/{deleted['id']}/lineage").status_code == 204

    exported = json.loads(ana.client.get(EXPORT, params={"format": "json"}).text)
    rows = [r for r in exported["tables"]["audit_events"] if r["object_type"] == "record"]
    objects = {r["object_id"] for r in rows}
    for hidden in (never["id"], gone["id"], pending["id"]):
        assert hidden not in objects
    assert {r["action"] for r in rows if r["object_id"] == shown["id"]} == {
        "record_create",
        "record_approve",
    }
    assert [r["action"] for r in rows if r["object_id"] == deleted["lineage_id"]] == [
        "record_delete_all_versions"
    ]
    # The rows are stored all the same (P7-D16); the author's own export lists their drafts.
    with world.factory() as db:
        stored = set(db.scalars(select(AuditEvent.object_id)).all())
    assert {uuid.UUID(never["id"]), uuid.UUID(gone["id"]), uuid.UUID(pending["id"])} <= stored


# --- M: deleting an ended member's account keeps the athlete's report ------------------------


def test_an_ended_members_account_deletion_keeps_the_report_and_the_team_label(
    world: World,
) -> None:
    c = _shared_world(world)
    coach, ana = c["coach"], c["ana"]
    assert c["manager"].client.post(f"{MEMBERSHIPS}/{c['ids']['coach']}/end").status_code == 200
    res = coach.client.post(
        "/api/v1/account/delete", json={"password": PASSWORD, "confirm": "DELETE"}
    )
    assert res.status_code == 204, res.text
    (report,) = ana.client.get(REPORTS).json()["items"]
    assert report["member_display_name"] is None  # "a deleted account"
    assert report["you_left"] is False
    (item,) = report["grants_ended"]
    assert item["grant_id"] == c["coach_team_grant"]
    assert item["grantee_display_name"] is None and item["role"] == "coach"
    assert ana.client.get(f"{REPORTS}/{report['membership_id']}").status_code == 200
    grants = {g["id"]: g for g in ana.client.get(GRANTS).json()["items"]}
    assert grants[c["coach_team_grant"]]["revoked_by"] == "team"
    assert c["coach_personal_grant"] not in grants  # a live grant still goes with the grantee
    with world.factory() as db:
        row = db.get(Membership, uuid.UUID(c["ids"]["coach"]))
        assert row is not None and row.status == "ended"
        assert (row.user_id, row.invite_email_hash, row.invite_email_hint) == (None, None, None)
        stored = db.get(Grant, uuid.UUID(c["coach_team_grant"]))
        assert stored is not None and stored.grantee_user_id is None
        assert stored.grantee_email_hash is None
        assert db.get(User, coach.user_id) is None


def test_deleting_an_account_removes_its_open_memberships_and_waiting_invitations(
    world: World,
) -> None:
    admin = world.person("Admin")
    team_id = team_of(make_org(admin))
    person = world.person("Leaving")
    sent = invite(admin, team_id, person.email, "athlete").json()["id"]
    assert person.client.post(f"{MY_INVITES}/{sent}/accept").status_code == 200
    second_team = admin.client.post(
        f"/api/v1/organizations/{make_org(admin, 'Other club')['id']}/teams", json={"name": "B"}
    ).json()["id"]
    waiting = invite(admin, second_team, person.email, "athlete").json()["id"]
    res = person.client.post(
        "/api/v1/account/delete", json={"password": PASSWORD, "confirm": "DELETE"}
    )
    assert res.status_code == 204, res.text
    with world.factory() as db:
        assert db.get(Membership, uuid.UUID(sent)) is None
        assert db.get(Membership, uuid.UUID(waiting)) is None


# --- N: the lineage changes between the first read and the lock ------------------------------


@pytest.mark.parametrize("action", ["revise", "approve", "archive", "delete draft", "lineage"])
def test_a_lineage_deleted_before_the_lock_is_a_404_not_a_500(
    world: World, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    ana, coach = world.person("Ana"), world.person("Coach")
    grant(world, ana, coach, "coach", ["training"])
    shown = approved(coach, note_body(athlete=ana))
    draft = created(coach, note_body(athlete=ana))
    original = records_service._lineage

    def racing(db: Session, lineage_id: uuid.UUID, *, lock: bool = False) -> list[Record]:
        if lock:  # another request deleted the lineage just before this one took the lock
            db.execute(
                delete(Record)
                .where(Record.lineage_id == lineage_id)
                .execution_options(synchronize_session=False)
            )
        return original(db, lineage_id, lock=lock)

    monkeypatch.setattr(records_service, "_lineage", racing)
    calls = {
        "revise": lambda: coach.client.post(
            f"{REC}/{shown['id']}/revisions", json=revision_body("practice_note", 1, "x")
        ),
        "approve": lambda: approve(coach, draft),
        "archive": lambda: coach.client.post(f"{REC}/{shown['id']}/archive"),
        "delete draft": lambda: coach.client.delete(f"{REC}/{draft['id']}"),
        "lineage": lambda: ana.client.delete(f"{REC}/{shown['id']}/lineage"),
    }
    res = calls[action]()
    assert res.status_code == 404 and res.json() == NOT_FOUND
    monkeypatch.setattr(records_service, "_lineage", original)
    with world.factory() as db:  # the failed request rolled back: nothing changed
        assert db.get(Record, uuid.UUID(shown["id"])) is not None
        assert db.get(Record, uuid.UUID(draft["id"])) is not None


# --- O: a recipient's role comes from a live grant only --------------------------------------


@pytest.mark.parametrize("how", ["revoked", "expired"])
def test_a_recipient_without_a_live_grant_shows_no_role(world: World, how: str) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    coach_grant = grant(world, ana, coach, "coach", ["restriction_summary"])
    summary = approved(physio, summary_body(ana, [coach]))
    for person in (physio, ana):
        (named,) = get(person, summary["id"]).json()["payload"]["recipients"]
        assert named["role"] == "coach"
    if how == "revoked":
        revoke(world, coach_grant)
    else:
        with world.factory() as db:
            row = db.get(Grant, coach_grant)
            assert row is not None
            row.ends_at = NOW - timedelta(minutes=1)
            db.commit()
    for person in (physio, ana):
        (named,) = get(person, summary["id"]).json()["payload"]["recipients"]
        assert named == {"user_id": str(coach.user_id), "display_name": "Coach", "role": None}


# --- P: no record on an archived team --------------------------------------------------------


def test_creating_a_record_on_an_archived_team_is_409_for_a_writer_only(world: World) -> None:
    ana, coach, stranger = world.person("Ana"), world.person("Coach"), world.person("Stranger")
    team = make_team(world)
    member(world, team, ana, "athlete")
    member(world, team, coach, "coach")
    store_grant(world, ana, coach, "coach", ["training"], team)
    with world.factory() as db:
        row = db.get(Team, team)
        assert row is not None
        row.archived_at = NOW - timedelta(days=1)
        db.commit()
    res = create(coach, note_body(athlete=ana, team_id=team))
    assert res.status_code == 409
    assert res.json()["detail"] == {
        "code": "team_archived",
        "message": "This team is archived, so records can't be added to it.",
    }
    assert create(stranger, note_body(athlete=ana, team_id=team)).json() == NOT_FOUND
    with world.factory() as db:
        assert db.scalars(select(Record)).all() == []


# --- Q: the invitation timing floor covers the 409 --------------------------------------------


def test_the_invitation_timing_floor_also_covers_a_repeated_invitation(world: World) -> None:
    admin = world.person("Admin")
    team_id = uuid.UUID(team_of(make_org(admin)))
    assert invite(admin, str(team_id), "twice@example.com", "athlete").status_code == 201
    slept: list[float] = []
    ticks = iter([10.0, 10.05])
    settings = get_settings().model_copy(update={"grant_create_min_response_seconds": 0.3})
    with world.factory() as db:
        user = db.get(User, admin.user_id)
        athlete = db.scalar(select(Athlete).where(Athlete.user_id == admin.user_id))
        assert user is not None and athlete is not None
        with pytest.raises(errors.ApiError) as raised:
            teams_service.invite(
                db,
                Actor(user, athlete),
                team_id,
                MembershipInvitationCreate(email="twice@example.com", role="athlete"),  # type: ignore[arg-type]
                settings,
                build_rate_limiters(settings).membership_invite,
                NOW,
                clock=lambda: next(ticks),
                sleep=slept.append,
            )
    assert raised.value.status_code == 409
    assert slept == [pytest.approx(0.25)]


# --- R: the share preview is a plain read ----------------------------------------------------


def test_the_share_preview_takes_no_row_lock(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    grant(world, ana, physio, "physio", ["clinical"])
    grant(world, ana, coach, "coach", ["restriction_summary"])
    draft = created(physio, summary_body(ana, [coach]))
    original = records_service._lineage
    locks: list[bool] = []

    def spy(db: Session, lineage_id: uuid.UUID, *, lock: bool = False) -> list[Record]:
        locks.append(lock)
        return original(db, lineage_id, lock=lock)

    monkeypatch.setattr(records_service, "_lineage", spy)
    res = physio.client.get(f"{REC}/{draft['id']}/share-preview")
    assert res.status_code == 200, res.text
    assert locks and not any(locks)
