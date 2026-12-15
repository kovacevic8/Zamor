"""Phase 7b T4: edge cases of the shared record (docs/API.md "Records (Phase 7b)";
docs/PROGRESS.md P7-D4, D5, D8, D12, D27, D32, D34..D41).

AC7b.2 one test per endpoint (a Team B coach and every Team A record type), AC7b.3 a manager
holding a stored grant in a staff role, AC7b.4 stored grants naming categories the role may
not hold, summary end in the athlete's timezone, AC7b.6 membership end / removal / suspension
and records, AC7b.7 every record endpoint for the author of a record about a minor, AC7b.8 the
setting off for every eligible writer, AC7b.11 athletic trainer observed equal to physio, and
the audit reason codes (denied reads audited with no content; unknown types fail closed).
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select

from app.db.models import AuditEvent, Grant, Record, RestrictionSummaryRecipient
from tests.phase7b_helpers import (
    FULL_CATEGORIES,
    access_categories,
    all_audit_text,
    approve_body,
    approved_ok,
    audit_for,
    audit_ids,
    audit_since,
    create_body,
    revision_body,
    set_grant,
    set_membership,
    store_grant,
)
from tests.test_permissions import MINOR_DOB, NOW, Clock, Person, World
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world
from tests.test_phase7b_records import (
    EVENT_AT,
    NOT_FOUND,
    OPTIONS,
    REC,
    RECEIVED,
    TODAY,
    created,
    export_text,
    get,
    ids,
    listing,
    make_team,
    member,
    note_body,
    set_clinical,
    summary_body,
    versions,
)
from tests.test_phase7b_records import clinical_on as clinical_on

MEMBERSHIPS = "/api/v1/memberships"


def _record_count(world: World) -> int:
    with world.factory() as db:
        return db.scalar(select(func.count()).select_from(Record)) or 0


def _received(person: Person) -> set[str]:
    return ids(person.client.get(RECEIVED))


# --- AC7b.2: a Team B coach, one test per endpoint ------------------------------------------


def _two_teams(world: World) -> dict[str, Any]:
    """Ana is in Team A and Team B. Team A staff wrote one approved record of every type (and
    a summary draft); Coach B is Team B staff with a full Team B grant and a full personal
    grant, and no Team A grant."""
    ana = world.person("Ana")
    team_a, team_b = make_team(world, "Team A"), make_team(world, "Team B")
    for team in (team_a, team_b):
        member(world, team, ana, "athlete")
    staff = {}
    for role in ("coach", "physio", "nutritionist", "sport_psychologist"):
        person = world.person(f"A {role}")
        member(world, team_a, person, role)
        store_grant(world, ana, person, role, FULL_CATEGORIES[role], team_a)
        staff[role] = person
    coach_b = world.person("Coach B")
    member(world, team_b, coach_b, "coach")
    store_grant(world, ana, coach_b, "coach", FULL_CATEGORIES["coach"], team_b)
    store_grant(world, ana, coach_b, "coach", FULL_CATEGORIES["coach"])
    tag = uuid.uuid4().hex[:8]
    records = {
        "practice_note": approved_ok(staff["coach"], created(staff["coach"], create_body(
            "practice_note", ana, f"TEAMA-{tag}", team_a))),
        "clinical_note": approved_ok(staff["physio"], created(staff["physio"], create_body(
            "clinical_note", ana, f"TEAMA-{tag}", team_a))),
        "restriction_summary": approved_ok(staff["physio"], created(staff["physio"], create_body(
            "restriction_summary", ana, f"TEAMA-{tag}", team_a, [staff["coach"]]))),
        "nutrition_note": approved_ok(staff["nutritionist"], created(staff["nutritionist"],
            create_body("nutrition_note", ana, f"TEAMA-{tag}", team_a))),
        "psych_note": approved_ok(staff["sport_psychologist"], created(
            staff["sport_psychologist"], create_body("psych_note", ana, f"TEAMA-{tag}", team_a))),
    }  # fmt: skip
    summary_draft = created(staff["physio"], create_body(
        "restriction_summary", ana, f"TEAMA-{tag}", team_a, [staff["coach"]]))  # fmt: skip
    return {"ana": ana, "team_a": team_a, "team_b": team_b, "staff": staff, "coach_b": coach_b,
            "records": records, "summary_draft": summary_draft, "tag": f"TEAMA-{tag}"}  # fmt: skip


def _per_record(c: dict[str, Any], fn: Any) -> list[str]:
    problems = []
    for rtype, record in c["records"].items():
        res = fn(c["coach_b"], record)
        if res.json() != NOT_FOUND:
            problems.append(f"{rtype}: {res.status_code} {res.text[:100]}")
    return problems


def _list_check(params: dict[str, Any]) -> Any:
    def check(c: dict[str, Any]) -> list[str]:
        query = {"athlete_id": str(c["ana"].athlete_id), **params}
        res = c["coach_b"].client.get(REC, params={k: str(v) for k, v in query.items()})
        if res.status_code != 200 or res.json()["items"] or res.json()["total"] != 0:
            return [f"list {params}: {res.status_code} {res.text[:100]}"]
        return []

    return check


TEAM_B_ENDPOINTS: dict[str, Any] = {
    "direct url": lambda c: _per_record(c, lambda p, r: get(p, r["id"])),
    "versions": lambda c: _per_record(c, lambda p, r: versions(p, r["id"])),
    "list": _list_check({}),
    "timeline": _list_check({"from": EVENT_AT[:10], "to": EVENT_AT[:10]}),
    "search": _list_check({"q": "teama"}),
    "type filter": _list_check({"record_type": "restriction_summary"}),
    "team filter": lambda c: _list_check({"team_id": c["team_a"]})(c),
    "received": lambda c: [] if _received(c["coach_b"]) == set() else ["received not empty"],
    "export": lambda c: ["export"] if c["tag"] in export_text(c["coach_b"]) else [],
    "revise": lambda c: _per_record(c, lambda p, r: p.client.post(
        f"{REC}/{r['id']}/revisions", json=revision_body(r["record_type"], 1, "x",
                                                          [c["staff"]["coach"]]))),
    "approve": lambda c: _per_record(c, lambda p, r: p.client.post(
        f"{REC}/{c['summary_draft']['id']}/approve", json=approve_body(c["summary_draft"]))),
    "archive": lambda c: _per_record(c, lambda p, r: p.client.post(f"{REC}/{r['id']}/archive")),
    "delete draft": lambda c: _per_record(
        c, lambda p, r: p.client.delete(f"{REC}/{c['summary_draft']['id']}")),
    "share preview": lambda c: _per_record(
        c, lambda p, r: p.client.get(f"{REC}/{c['summary_draft']['id']}/share-preview")),
    "delete lineage": lambda c: _per_record(
        c, lambda p, r: p.client.delete(f"{REC}/{r['id']}/lineage")),
    "recipient options": lambda c: [] if c["coach_b"].client.get(OPTIONS, params={
        "athlete_id": str(c["ana"].athlete_id), "team_id": str(c["team_a"])}).json() == NOT_FOUND
        else ["options"],
    "create in team A": lambda c: [] if c["coach_b"].client.post(REC, json=create_body(
        "practice_note", c["ana"], "x", c["team_a"])).json() == NOT_FOUND else ["create"],
}  # fmt: skip


@pytest.mark.parametrize("endpoint", list(TEAM_B_ENDPOINTS))
def test_a_team_b_coach_gets_nothing_of_team_a_per_endpoint(
    world: World, clinical_on: None, endpoint: str
) -> None:
    c = _two_teams(world)
    count = _record_count(world)
    problems = TEAM_B_ENDPOINTS[endpoint](c)
    assert problems == [], "\n".join(problems)
    assert _record_count(world) == count
    assert c["tag"] not in all_audit_text(world)
    assert access_categories(world, c["coach_b"]) == []


def test_an_explicit_team_a_grant_opens_only_what_a_coach_may_read(
    world: World, clinical_on: None
) -> None:
    c = _two_teams(world)
    coach_b, ana, recs = c["coach_b"], c["ana"], c["records"]
    member(world, c["team_a"], coach_b, "coach")
    store_grant(world, ana, coach_b, "coach", FULL_CATEGORIES["coach"], c["team_a"])
    addressed = approved_ok(c["staff"]["physio"], created(c["staff"]["physio"], create_body(
        "restriction_summary", ana, "For coach B", c["team_a"], [coach_b])))  # fmt: skip
    assert get(coach_b, recs["practice_note"]["id"]).status_code == 200
    for rtype in ("clinical_note", "nutrition_note", "psych_note", "restriction_summary"):
        assert get(coach_b, recs[rtype]["id"]).json() == NOT_FOUND, rtype  # not named / role
    assert _received(coach_b) == {addressed["id"]}
    listed = ids(listing(coach_b, athlete_id=ana.athlete_id))
    assert listed == {recs["practice_note"]["id"], addressed["id"]}
    assert ids(listing(coach_b, athlete_id=ana.athlete_id, q="teama")) == {
        recs["practice_note"]["id"]
    }


# --- AC7b.3 / AC7b.4: stored grants a role may not hold -------------------------------------


@pytest.mark.parametrize(
    ("role", "record_type", "categories"),
    [
        ("coach", "clinical_note", ["clinical", "training"]),
        ("s_and_c", "clinical_note", ["clinical"]),
        ("coach", "nutrition_note", ["nutrition"]),
        ("nutritionist", "clinical_note", ["clinical", "nutrition"]),
        ("nutritionist", "restriction_summary", ["restriction_summary"]),
        ("sport_psychologist", "psych_note", ["mental_health", "wellness"]),
        ("physio", "psych_note", ["mental_health", "clinical"]),
        ("guardian", "practice_note", ["training"]),
        ("family", "clinical_note", ["clinical"]),
    ],
)
def test_a_stored_grant_naming_a_category_the_role_may_not_hold_reads_nothing(
    world: World, clinical_on: None, role: str, record_type: str, categories: list[str]
) -> None:
    """Defence in depth (`grant_allows` / P7-D3, D25, D27): a row written around the API."""
    ana = world.person("Ana")
    author_role = {"practice_note": "coach", "clinical_note": "physio",
                   "restriction_summary": "physio", "nutrition_note": "nutritionist",
                   "psych_note": "sport_psychologist"}[record_type]  # fmt: skip
    author = world.person("Author")
    store_grant(world, ana, author, author_role, FULL_CATEGORIES[author_role])
    reader = world.person("Reader")
    store_grant(world, ana, reader, role, categories)
    anchor = world.person("Anchor")
    store_grant(world, ana, anchor, "coach", ["restriction_summary"])
    record = approved_ok(author, created(author, create_body(
        record_type, ana, "SENTINEL-STORED", None, [anchor])))  # fmt: skip
    if record_type == "restriction_summary":
        # Name the reader around the API too (the picker would never offer them).
        with world.factory() as db:
            db.add(RestrictionSummaryRecipient(record_id=uuid.UUID(record["id"]),
                   athlete_id=ana.athlete_id, recipient_user_id=reader.user_id,
                   created_at=NOW, updated_at=NOW))  # fmt: skip
            db.commit()
    assert get(reader, record["id"]).json() == NOT_FOUND
    assert versions(reader, record["id"]).json() == NOT_FOUND
    res = listing(reader, athlete_id=ana.athlete_id)
    assert "SENTINEL-STORED" not in res.text
    assert _received(reader) == set()


def test_a_team_manager_with_a_stored_coach_grant_reads_nothing(world: World) -> None:
    """AC7b.3 + P7-D32: the manager's membership role is not the grant's staff role."""
    ana, coach, manager = world.person("Ana"), world.person("Coach"), world.person("Manager")
    physio = world.person("Physio")
    team = make_team(world)
    member(world, team, ana, "athlete")
    member(world, team, coach, "coach")
    member(world, team, physio, "physio")
    member(world, team, manager, "team_manager")
    store_grant(world, ana, coach, "coach", ["training", "restriction_summary"], team)
    store_grant(world, ana, physio, "physio", ["clinical"], team)
    store_grant(world, ana, manager, "coach", FULL_CATEGORIES["coach"], team)
    store_grant(world, ana, manager, "physio", FULL_CATEGORIES["physio"], team)
    note = approved_ok(coach, created(coach, create_body("practice_note", ana, "x", team)))
    summary = approved_ok(physio, created(physio, create_body(
        "restriction_summary", ana, "x", team, [coach])))  # fmt: skip
    for record in (note, summary):
        assert get(manager, record["id"]).json() == NOT_FOUND
    # Review fix C: never a 404 because of `athlete_id`; nothing readable is an empty list.
    assert listing(manager, athlete_id=ana.athlete_id).json()["items"] == []
    assert manager.client.post(REC, json=create_body("practice_note", ana, "x", team)).json() == (
        NOT_FOUND
    )


# --- AC7b.4: summary end in the athlete's timezone, approval after the end ------------------


def test_summary_end_date_is_the_athletes_calendar_day(world: World, clock: Clock) -> None:
    ana = world.person("Ana", timezone="Pacific/Auckland")  # UTC+13 in October
    physio, coach = world.person("Physio"), world.person("Coach")
    store_grant(world, ana, physio, "physio", ["clinical"])
    store_grant(world, ana, coach, "coach", ["restriction_summary"])
    auckland_today = date(2026, 10, 12)  # NOW is 01:00 on 12 October in Auckland
    summary = approved_ok(physio, created(physio, summary_body(ana, [coach], ends=auckland_today)))
    assert get(coach, summary["id"]).status_code == 200
    clock.now = datetime.fromisoformat("2026-10-12T10:59:00+00:00")  # 23:59 in Auckland
    assert get(coach, summary["id"]).status_code == 200
    clock.now = datetime.fromisoformat("2026-10-12T11:30:00+00:00")  # 13 Oct in Auckland
    assert get(coach, summary["id"]).json() == NOT_FOUND  # still 12 Oct in UTC
    assert _received(coach) == set()
    seen = audit_ids(world, coach)
    assert get(coach, summary["id"]).json() == NOT_FOUND
    assert [r.reason for r in audit_since(world, coach, seen)] == ["summary_ended"]
    assert get(ana, summary["id"]).status_code == 200


def test_approving_a_summary_after_its_end_is_refused(world: World, clock: Clock) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    store_grant(world, ana, physio, "physio", ["clinical"])
    store_grant(world, ana, coach, "coach", ["restriction_summary"])
    draft = created(physio, summary_body(ana, [coach], ends=TODAY))
    clock.now = NOW + timedelta(days=1)
    res = physio.client.post(f"{REC}/{draft['id']}/approve", json=approve_body(draft))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "invalid_summary_period"
    with world.factory() as db:
        row = db.get(Record, uuid.UUID(draft["id"]))
        assert row is not None and row.status == "draft" and row.approved_at is None
    assert get(coach, draft["id"]).json() == NOT_FOUND


def test_a_recipient_of_a_superseded_summary_sees_only_the_new_version_and_no_older_id(
    world: World,
) -> None:
    ana, physio, coach = world.person("Ana"), world.person("Physio"), world.person("Coach")
    dropped = world.person("Dropped coach")
    store_grant(world, ana, physio, "physio", ["clinical"])
    store_grant(world, ana, coach, "coach", ["restriction_summary"])
    store_grant(world, ana, dropped, "coach", ["restriction_summary"])
    v1 = approved_ok(physio, created(physio, summary_body(ana, [coach, dropped])))
    res = physio.client.post(
        f"{REC}/{v1['id']}/revisions",
        json=revision_body("restriction_summary", 1, "Back to serving", [coach]),
    )
    assert res.status_code == 201, res.text
    new = approved_ok(physio, res.json())
    assert _received(coach) == {new["id"]}
    assert [v["id"] for v in versions(coach, new["id"]).json()["items"]] == [new["id"]]
    # Review fix B: the superseded id is the unknown-id 404 (it used to answer with the new
    # version, which pointed a recipient from an old id to the current one).
    assert versions(coach, v1["id"]).json() == NOT_FOUND
    # Removed from the new version: the old one is superseded, so nothing at all.
    assert _received(dropped) == set()
    assert get(dropped, v1["id"]).json() == NOT_FOUND
    assert get(dropped, new["id"]).json() == NOT_FOUND


# --- AC7b.6: membership end, removal and suspension -----------------------------------------


def _team_records(world: World) -> dict[str, Any]:
    ana = world.person("Ana")
    writer, reader, physio = world.person("Writer"), world.person("Reader"), world.person("Physio")
    team = make_team(world)
    ids_ = {"ana": member(world, team, ana, "athlete")}
    ids_["writer"] = member(world, team, writer, "coach")
    ids_["reader"] = member(world, team, reader, "coach")
    ids_["physio"] = member(world, team, physio, "physio")
    grants = {
        "writer": store_grant(world, ana, writer, "coach", ["training"], team),
        "reader": store_grant(
            world, ana, reader, "coach", ["training", "restriction_summary"], team
        ),
        "physio": store_grant(world, ana, physio, "physio", ["clinical", "training"], team),
    }
    store_grant(world, ana, writer, "coach", ["training"])  # personal
    store_grant(world, ana, reader, "coach", ["training"])  # personal
    recs = {
        "team_note": approved_ok(writer, created(writer, create_body(
            "practice_note", ana, "Team note", team))),
        "clinical": approved_ok(physio, created(physio, create_body(
            "clinical_note", ana, "Clinical", team))),
        "summary": approved_ok(physio, created(physio, create_body(
            "restriction_summary", ana, "Summary", team, [reader]))),
        "personal_note": approved_ok(writer, created(writer, create_body(
            "practice_note", ana, "Personal note"))),
        "own_note": approved_ok(ana, created(ana, note_body(text="Own note"))),
    }  # fmt: skip
    manager = world.person("Manager")
    ids_["manager"] = member(world, team, manager, "team_manager")
    return {"ana": ana, "writer": writer, "reader": reader, "physio": physio, "team": team,
            "memberships": ids_, "grants": grants, "records": recs, "manager": manager}  # fmt: skip


def test_the_athlete_leaving_ends_team_reads_and_keeps_every_record(
    world: World, clinical_on: None
) -> None:
    c = _team_records(world)
    ana, reader, writer, recs = c["ana"], c["reader"], c["writer"], c["records"]
    count = _record_count(world)
    assert get(reader, recs["team_note"]["id"]).status_code == 200
    assert _received(reader) == {recs["summary"]["id"]}
    res = ana.client.post(f"{MEMBERSHIPS}/{c['memberships']['ana']}/end")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["grants_ended_count"] == 3
    # Same transaction: every team-scoped grant is revoked by this membership.
    with world.factory() as db:
        for gid in c["grants"].values():
            row = db.get(Grant, gid)
            assert row is not None and row.status == "revoked"
            assert row.ended_by_membership_id == c["memberships"]["ana"]
    # Team staff stop reading team records at once; personal sharing is untouched.
    assert get(reader, recs["team_note"]["id"]).json() == NOT_FOUND
    assert _received(reader) == set()
    assert get(reader, recs["personal_note"]["id"]).status_code == 200
    # The athlete keeps every record, team-scoped included; nothing was deleted.
    assert _record_count(world) == count
    for record in recs.values():
        assert get(ana, record["id"]).status_code == 200
    assert ids(listing(ana)) == {r["id"] for r in recs.values()}
    # Authors keep their own versions (P7-D2) but can no longer write in that scope.
    assert get(writer, recs["team_note"]["id"]).status_code == 200
    res = writer.client.post(f"{REC}/{recs['team_note']['id']}/revisions",
                             json=revision_body("practice_note", 1, "x"))  # fmt: skip
    assert res.json() == NOT_FOUND
    # The report: what was shared, with whom, until when.
    report = body["transition_report"]
    ended = {g["grant_id"]: g for g in report["grants_ended"]}
    assert set(ended) == {str(g) for g in c["grants"].values()}
    reader_item = ended[str(c["grants"]["reader"])]
    assert reader_item["grantee_display_name"] == "Reader"
    assert reader_item["role"] == "coach"
    assert reader_item["categories"] == ["training", "restriction_summary"]
    assert reader_item["was_until"].startswith((NOW + timedelta(days=60)).date().isoformat())
    assert report["summaries_no_longer_visible"] == [
        {"record_id": recs["summary"]["id"], "recipient_display_name": "Reader",
         "ends_at": (TODAY + timedelta(days=14)).isoformat()}
    ]  # fmt: skip
    assert "Clinical" not in res.text and "Clinical" not in str(report)


def test_removing_a_staff_author_keeps_their_versions_and_lets_them_archive(
    world: World, clinical_on: None
) -> None:
    c = _team_records(world)
    physio, reader, ana, recs = c["physio"], c["reader"], c["ana"], c["records"]
    res = c["manager"].client.post(f"{MEMBERSHIPS}/{c['memberships']['physio']}/end")
    assert res.status_code == 200, res.text
    assert res.json()["grants_ended_count"] == 1
    for key in ("clinical", "summary"):
        assert get(physio, recs[key]["id"]).status_code == 200  # author, P7-D2
    res = physio.client.post(f"{REC}/{recs['clinical']['id']}/revisions",
                             json=revision_body("clinical_note", 1, "x"))  # fmt: skip
    assert res.json() == NOT_FOUND  # P7-D39
    assert (
        physio.client.get(
            OPTIONS, params={"athlete_id": str(ana.athlete_id), "team_id": str(c["team"])}
        ).json()
        == NOT_FOUND
    )
    archived = physio.client.post(f"{REC}/{recs['summary']['id']}/archive")
    assert archived.status_code == 200, archived.text
    assert _received(reader) == set()
    assert get(ana, recs["clinical"]["id"]).status_code == 200


def test_removing_a_summary_recipient_reports_the_summary_to_the_athlete(
    world: World, clinical_on: None
) -> None:
    c = _team_records(world)
    reader, ana, recs = c["reader"], c["ana"], c["records"]
    res = c["manager"].client.post(f"{MEMBERSHIPS}/{c['memberships']['reader']}/end")
    assert res.status_code == 200, res.text
    assert res.json()["transition_report"] is None  # the athlete gets it, not the manager
    assert _received(reader) == set()
    assert get(reader, recs["team_note"]["id"]).json() == NOT_FOUND
    assert get(reader, recs["personal_note"]["id"]).status_code == 200
    (report,) = ana.client.get(f"{MEMBERSHIPS}/transition-reports").json()["items"]
    assert report["you_left"] is False and report["member_display_name"] == "Reader"
    assert [g["grant_id"] for g in report["grants_ended"]] == [str(c["grants"]["reader"])]
    assert report["summaries_no_longer_visible"] == [
        {"record_id": recs["summary"]["id"], "recipient_display_name": "Reader",
         "ends_at": (TODAY + timedelta(days=14)).isoformat()}
    ]  # fmt: skip
    assert "Clinical" not in str(report)


@pytest.mark.parametrize("who", ["ana", "reader"])
def test_a_suspended_membership_reads_nothing_until_reinstated(
    world: World, clinical_on: None, who: str
) -> None:
    c = _team_records(world)
    reader, recs = c["reader"], c["records"]
    set_membership(world, c["memberships"][who], "suspended")
    assert get(reader, recs["team_note"]["id"]).json() == NOT_FOUND
    assert _received(reader) == set()
    assert get(reader, recs["personal_note"]["id"]).status_code == 200
    set_membership(world, c["memberships"][who], "active")
    assert get(reader, recs["team_note"]["id"]).status_code == 200
    assert _received(reader) == {recs["summary"]["id"]}


# --- AC7b.7: a minor subject, every endpoint, for the author and a recipient ----------------


def _minor_records(world: World) -> dict[str, Any]:
    teen = world.person("Teen", MINOR_DOB)
    author, recipient = world.person("Author"), world.person("Recipient")
    guardian = world.person("Guardian")
    world.link(guardian, teen)
    for person, role, cats in (
        (author, "physio", ["clinical", "training"]),
        (recipient, "coach", ["training", "restriction_summary"]),
    ):
        gid = store_grant(world, teen, person, role, cats)
        set_grant(world, gid, guardian_approved_by_user_id=guardian.user_id,
                  guardian_approved_at=NOW - timedelta(days=1))  # fmt: skip
    summary_payload = {"lines": ["SENTINEL-MINOR"], "effective_from": TODAY.isoformat(),
                       "ends_at": (TODAY + timedelta(days=7)).isoformat()}  # fmt: skip
    out: dict[str, Any] = {"teen": teen, "author": author, "recipient": recipient}
    with world.factory() as db:

        def add(record_type: str, status: str, payload: dict[str, Any]) -> str:
            lid = uuid.uuid4()
            row = Record(id=lid, lineage_id=lid, version=1, athlete_id=teen.athlete_id,
                         record_type=record_type, status=status, event_at=NOW,
                         author_user_id=author.user_id,
                         approved_at=NOW if status == "approved" else None,
                         approved_by_user_id=author.user_id if status == "approved" else None,
                         source="reported", confidence=1.0, payload=payload)  # fmt: skip
            db.add(row)
            db.flush()
            if record_type == "restriction_summary":
                db.add(
                    RestrictionSummaryRecipient(
                        record_id=lid,
                        athlete_id=teen.athlete_id,
                        recipient_user_id=recipient.user_id,
                        created_at=NOW,
                        updated_at=NOW,
                    )
                )
            return str(lid)  # fmt: skip

        out["approved"] = add(
            "practice_note", "approved", {"text": "SENTINEL-MINOR", "related_session_id": None}
        )
        out["draft"] = add(
            "practice_note", "draft", {"text": "SENTINEL-MINOR", "related_session_id": None}
        )
        out["summary"] = add("restriction_summary", "approved", summary_payload)
        out["summary_draft"] = add("restriction_summary", "draft", summary_payload)
        db.commit()
    return out


def _minor_call(c: dict[str, Any], endpoint: str, unknown: bool) -> Any:
    a = c["author"]
    pick = (lambda key: str(uuid.uuid4())) if unknown else (lambda key: c[key])
    athlete = str(uuid.uuid4()) if unknown else str(c["teen"].athlete_id)
    calls = {
        "get": lambda: a.client.get(f"{REC}/{pick('approved')}"),
        "versions": lambda: a.client.get(f"{REC}/{pick('approved')}/versions"),
        "revise": lambda: a.client.post(f"{REC}/{pick('approved')}/revisions",
                                        json=revision_body("practice_note", 1, "x")),
        "approve": lambda: a.client.post(f"{REC}/{pick('draft')}/approve", json={"version": 1}),
        "archive": lambda: a.client.post(f"{REC}/{pick('approved')}/archive"),
        "delete draft": lambda: a.client.delete(f"{REC}/{pick('draft')}"),
        "share preview": lambda: a.client.get(f"{REC}/{pick('summary_draft')}/share-preview"),
        "delete lineage": lambda: a.client.delete(f"{REC}/{pick('approved')}/lineage"),
        "list": lambda: a.client.get(REC, params={"athlete_id": athlete}),
        "recipient options": lambda: a.client.get(OPTIONS, params={"athlete_id": athlete}),
        "create": lambda: a.client.post(REC, json={**note_body("clinical_note"),
                                                   "athlete_id": athlete}),
        "recipient get": lambda: c["recipient"].client.get(f"{REC}/{pick('summary')}"),
    }  # fmt: skip
    return calls[endpoint]()


MINOR_ENDPOINTS = ("get", "versions", "revise", "approve", "archive", "delete draft",
                   "share preview", "delete lineage", "list", "recipient options", "create",
                   "recipient get")  # fmt: skip


@pytest.mark.parametrize("endpoint", MINOR_ENDPOINTS)
def test_a_record_about_a_minor_is_the_unknown_id_404_to_its_author_on_every_endpoint(
    world: World, clinical_on: None, endpoint: str
) -> None:
    """P7-D12: the author too, never 403, the same body as an unknown id; nothing changes.
    The list answers a minor exactly as an unknown athlete too, but that answer is now an empty
    `200` (review fix C: the list never answers 404 because of `athlete_id`)."""
    c = _minor_records(world)
    before = _record_count(world)
    res = _minor_call(c, endpoint, unknown=False)
    unknown = _minor_call(c, endpoint, unknown=True)
    expected = (
        {"items": [], "total": 0, "limit": 20, "offset": 0} if endpoint == "list" else NOT_FOUND
    )
    assert res.status_code == (200 if endpoint == "list" else 404), res.text
    assert res.json() == unknown.json() == expected
    assert "SENTINEL-MINOR" not in res.text
    assert _record_count(world) == before
    with world.factory() as db:
        statuses = {str(r.id): r.status for r in db.scalars(select(Record)).all()}
    assert statuses[c["draft"]] == "draft" and statuses[c["approved"]] == "approved"
    assert "SENTINEL-MINOR" not in all_audit_text(world)


def test_a_summary_about_a_minor_is_never_received_and_its_read_is_audited(
    world: World,
) -> None:
    c = _minor_records(world)
    assert c["recipient"].client.get(RECEIVED).json() == {"items": []}
    get(c["author"], c["approved"])
    rows = audit_for(world, c["author"])
    assert [(r.outcome, r.reason) for r in rows] == [("denied", "minor_subject")]
    assert access_categories(world, c["recipient"]) == []
    assert "SENTINEL-MINOR" not in export_text(c["recipient"])


# --- AC7b.8: the setting off ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "record_type"),
    [("physio", "clinical_note"), ("athletic_trainer", "clinical_note"),
     ("clinician", "clinical_note"), ("sport_psychologist", "psych_note")],
)  # fmt: skip
def test_setting_off_refuses_every_eligible_writer_like_an_unknown_athlete(
    world: World, fastapi_app: FastAPI, role: str, record_type: str
) -> None:
    ana, writer = world.person("Ana"), world.person("Writer")
    store_grant(world, ana, writer, role, FULL_CATEGORIES[role])
    set_clinical(fastapi_app, False)
    res = writer.client.post(REC, json=create_body(record_type, ana, "x"))
    unknown = writer.client.post(REC, json={**create_body(record_type, ana, "x"),
                                            "athlete_id": str(uuid.uuid4())})  # fmt: skip
    assert res.status_code == 404 and res.json() == unknown.json() == NOT_FOUND
    # Body validation still runs first (422), and nothing is stored or audited.
    bad = writer.client.post(REC, json={**create_body(record_type, ana, "x"), "payload": {}})
    assert bad.status_code == 422
    assert _record_count(world) == 0
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent)) == 0
    assert writer.client.get(f"{REC}/capabilities").json() == {"clinical_notes_enabled": False}


def test_setting_off_blocks_revise_and_approve_of_both_types_only(
    world: World, fastapi_app: FastAPI
) -> None:
    ana = world.person("Ana")
    physio, psych = world.person("Physio"), world.person("Psych")
    nutri, coach = world.person("Nutri"), world.person("Coach")
    for person, role in ((physio, "physio"), (psych, "sport_psychologist"),
                         (nutri, "nutritionist"), (coach, "coach")):  # fmt: skip
        store_grant(world, ana, person, role, FULL_CATEGORIES[role])
    set_clinical(fastapi_app, True)
    clinical_draft = created(physio, create_body("clinical_note", ana, "c"))
    psych_ok = approved_ok(psych, created(psych, create_body("psych_note", ana, "p")))
    set_clinical(fastapi_app, False)
    count = _record_count(world)
    assert physio.client.post(f"{REC}/{clinical_draft['id']}/approve",
                              json={"version": 1}).json() == NOT_FOUND  # fmt: skip
    assert (
        psych.client.post(
            f"{REC}/{psych_ok['id']}/revisions", json=revision_body("psych_note", 1, "p2")
        ).json()
        == NOT_FOUND
    )
    # A practice lineage revised as a clinical note: the setting's 404 comes before the 422.
    note = approved_ok(coach, created(coach, create_body("practice_note", ana, "n")))
    res = coach.client.post(f"{REC}/{note['id']}/revisions",
                            json=revision_body("clinical_note", 1, "x"))  # fmt: skip
    assert res.json() == NOT_FOUND
    assert _record_count(world) == count + 1
    # Other types are not behind the setting.
    assert approved_ok(nutri, created(nutri, create_body("nutrition_note", ana, "n")))
    assert created(physio, create_body("restriction_summary", ana, "s", None, [coach]))
    # Stored ones stay readable to athlete and author.
    assert get(ana, psych_ok["id"]).status_code == 200
    assert get(psych, psych_ok["id"]).status_code == 200
    assert get(physio, clinical_draft["id"]).status_code == 200


# --- AC7b.11: athletic trainer observed equal to physio -------------------------------------


def test_an_athletic_trainer_sees_and_writes_exactly_what_a_physio_does(
    world: World, clinical_on: None
) -> None:
    ana = world.person("Ana")
    physio, trainer = world.person("Physio"), world.person("Trainer")
    authors = {
        "practice_note": ("coach", world.person("Coach")),
        "clinical_note": ("clinician", world.person("Clinician")),
        "restriction_summary": ("clinician", None),
        "nutrition_note": ("nutritionist", world.person("Nutri")),
        "psych_note": ("sport_psychologist", world.person("Psych")),
    }
    for person, role in ((physio, "physio"), (trainer, "athletic_trainer")):
        store_grant(world, ana, person, role, FULL_CATEGORIES[role])
    for role, maybe in authors.values():
        if maybe is not None:
            store_grant(world, ana, maybe, role, FULL_CATEGORIES[role])
    clinician = authors["clinical_note"][1]
    assert clinician is not None
    recs = {}
    for rtype, (_, maybe) in authors.items():
        author = maybe or clinician
        recs[rtype] = approved_ok(author, created(author, create_body(
            rtype, ana, f"SEEN-{rtype}", None, [physio, trainer])))  # fmt: skip

    def observe(person: Person) -> dict[str, Any]:
        seen: dict[str, Any] = {}
        for rtype, record in recs.items():
            seen[f"get {rtype}"] = get(person, record["id"]).status_code
            seen[f"versions {rtype}"] = versions(person, record["id"]).status_code
        seen["list"] = sorted(ids(listing(person, athlete_id=ana.athlete_id)))
        seen["received"] = sorted(_received(person))
        seen["options"] = person.client.get(
            OPTIONS, params={"athlete_id": str(ana.athlete_id)}
        ).status_code
        return seen

    p, t = observe(physio), observe(trainer)
    assert p == t
    assert {k: v for k, v in p.items() if k.startswith("get ")} == {
        "get practice_note": 200, "get clinical_note": 200, "get restriction_summary": 200,
        "get nutrition_note": 200, "get psych_note": 404,
    }  # fmt: skip
    # Writes: both write clinical notes and summaries, neither practice, nutrition or psych.
    coach = authors["practice_note"][1]
    assert coach is not None
    store_grant(world, ana, coach, "coach", ["restriction_summary"])
    for person in (physio, trainer):
        got = {rtype: person.client.post(REC, json=create_body(rtype, ana, "w", None, [coach]))
               .status_code for rtype in recs}  # fmt: skip
        assert got == {"practice_note": 404, "clinical_note": 201, "restriction_summary": 201,
                       "nutrition_note": 404, "psych_note": 404}, person.name  # fmt: skip


# --- audit reason codes and fail-closed types -----------------------------------------------


def test_every_read_reason_code_is_audited_without_content(
    world: World, clinical_on: None, clock: Clock
) -> None:
    ana, coach, physio = world.person("Ana"), world.person("Coach"), world.person("Physio")
    psych, other = world.person("Psych"), world.person("Other coach")
    stranger = world.person("Stranger")
    store_grant(world, ana, coach, "coach", FULL_CATEGORIES["coach"])
    store_grant(world, ana, other, "coach", FULL_CATEGORIES["coach"])
    store_grant(world, ana, physio, "physio", FULL_CATEGORIES["physio"])
    store_grant(world, ana, psych, "sport_psychologist", ["wellness"])
    note = approved_ok(coach, created(coach, create_body("practice_note", ana, "SENT-1")))
    newer = coach.client.post(
        f"{REC}/{note['id']}/revisions", json=revision_body("practice_note", 1, "SENT-2")
    ).json()
    newer = approved_ok(coach, newer)  # fmt: skip
    draft = created(coach, create_body("practice_note", ana, "SENT-3"))
    own = approved_ok(ana, created(ana, note_body(text="SENT-4")))
    psych_note = approved_ok(psych, created(psych, create_body("psych_note", ana, "SENT-5")))
    summary = approved_ok(physio, created(physio, summary_body(
        ana, [coach], lines=["SENT-6"], ends=TODAY)))  # fmt: skip

    cases = [
        (other, note["id"], "denied", "not_current"),
        (coach, newer["id"], "allowed", "author"),
        (other, newer["id"], "allowed", "grant"),
        (stranger, newer["id"], "denied", "no_grant"),
        (physio, draft["id"], "denied", "not_current"),
        (ana, draft["id"], "denied", "draft"),
        (other, own["id"], "denied", "athlete_note"),
        (physio, psych_note["id"], "denied", "psych_note"),
        (other, summary["id"], "denied", "not_recipient"),
        (coach, summary["id"], "allowed", "grant"),
    ]
    problems = []
    for person, rid, outcome, reason in cases:
        seen = audit_ids(world, person)
        get(person, rid)
        rows = audit_since(world, person, seen)
        got = [(str(r.object_id), r.outcome, r.reason) for r in rows]
        if got != [(rid, outcome, reason)]:
            problems.append(f"{person.name} {reason}: {got}")
    clock.now = NOW + timedelta(days=1)
    seen = audit_ids(world, coach)
    get(coach, summary["id"])
    if [r.reason for r in audit_since(world, coach, seen)] != ["summary_ended"]:
        problems.append("summary_ended")
    # The athlete's allowed read writes nothing; an unknown id writes nothing.
    total = len(audit_rows := audit_for(world, ana))
    get(ana, newer["id"])
    get(stranger, str(uuid.uuid4()))
    if len(audit_for(world, ana)) != total or not audit_rows:
        problems.append("athlete read audited")
    # Versions: a denied lineage is audited once; a list audits only what it returns.
    before = len(audit_for(world, stranger))
    versions(stranger, newer["id"])
    if len(audit_for(world, stranger)) != before + 1:
        problems.append("versions denial not audited exactly once")
    seen = audit_ids(world, other)
    listed = ids(listing(other, athlete_id=ana.athlete_id))
    new = audit_since(world, other, seen)
    if {str(r.object_id) for r in new} != listed or listed != {newer["id"]}:
        problems.append(f"list audit {[(str(r.object_id), r.reason) for r in new]} vs {listed}")
    if "SENT-" in all_audit_text(world):
        problems.append("audit carries content")
    assert problems == [], "\n".join(problems)


def test_an_unknown_stored_record_type_is_shown_to_nobody_and_cannot_be_written(
    world: World,
) -> None:
    ana, physio = world.person("Ana"), world.person("Physio")
    store_grant(world, ana, physio, "physio", FULL_CATEGORIES["physio"])
    with world.factory() as db:
        lid = uuid.uuid4()
        db.add(Record(id=lid, lineage_id=lid, version=1, athlete_id=ana.athlete_id,
                      record_type="future_note", status="approved", event_at=NOW,
                      author_user_id=physio.user_id, approved_by_user_id=physio.user_id,
                      approved_at=NOW, source="reported", confidence=1.0,
                      payload={"text": "SENTINEL-FUTURE"}))  # fmt: skip
        db.commit()
    rid = str(lid)
    for person in (ana, physio):
        assert get(person, rid).json() == NOT_FOUND
        assert versions(person, rid).json() == NOT_FOUND
        assert "SENTINEL-FUTURE" not in listing(person, athlete_id=ana.athlete_id).text
    assert listing(ana).json()["total"] == 0
    for path, body in ((f"{REC}/{rid}/revisions", revision_body("practice_note", 1, "x")),
                       (f"{REC}/{rid}/approve", {"version": 1}),
                       (f"{REC}/{rid}/archive", None)):  # fmt: skip
        kwargs: dict[str, Any] = {"json": body} if body is not None else {}
        assert physio.client.post(path, **kwargs).json() == NOT_FOUND
    reasons = {r.reason for r in audit_for(world, physio)}
    assert reasons == {"unknown_type"}
    with world.factory() as db:
        row = db.get(Record, lid)
        assert row is not None and row.status == "approved"
