"""Phase 7b T4: role x record type x action matrix for the shared record (docs/API.md "Records
(Phase 7b)"; docs/PROGRESS.md P7-D1..D6, D12, D13, D25..D28, D32, D34..D41).

Covers AC7b.2 (scope: a live grant in another team scope, or a personal grant, never reads a
team record and vice versa), AC7b.3 (org_admin / team_manager read nothing), AC7b.4 (a coach
never reads a clinical note; a summary only as a named recipient with a live grant), AC7b.5
(author-only revise / approve / archive / delete; versions; forbidden client fields for every
type) and AC7b.11 (nutritionist, sport psychologist, athletic trainer = physio).

Every role is tested against every record type, in a personal and a team scope, with five
reader personas each (no grant, a live grant in the record's scope, a live grant only in
another scope, an expired grant, a revoked grant). Expectations come from the hand-written
oracle in `tests/phase7b_helpers.py`.
"""

import json
import uuid
from typing import Any

import pytest
from sqlalchemy import func, select

from app.db.models import Record
from tests.phase7b_helpers import (
    AUTHOR_ROLE,
    CATEGORY,
    FULL_CATEGORIES,
    READERS,
    RECORD_TYPES,
    ROLES,
    SUMMARY_RECIPIENT_ROLES,
    TEAM_STAFF_ROLES,
    WRITERS,
    ReadScene,
    access_categories,
    all_audit_text,
    approve_body,
    approved_ok,
    audit_ids,
    audit_since,
    build_read_scene,
    create_body,
    expire,
    join_team,
    revised,
    revision_body,
    revoke_now,
    store_grant,
)
from tests.test_permissions import Person, World
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world
from tests.test_phase7b_records import (
    EVENT_AT,
    NOT_FOUND,
    OPTIONS,
    REC,
    RECEIVED,
    created,
    export_text,
    make_team,
    member,
)
from tests.test_phase7b_records import clinical_on as clinical_on

EVENT_DAY = EVENT_AT[:10]


def _expected_denial_reason(scene: ReadScene, state: str) -> str:
    if scene.record_type == "psych_note":
        return "psych_note"
    named = scene.role in SUMMARY_RECIPIENT_ROLES and state != "none"
    if scene.record_type == "restriction_summary" and not named:
        return "not_recipient"
    return "no_grant"


def _ids(res: Any) -> set[str]:
    return {item["id"] for item in res.json()["items"]}


def _check_reader(world: World, scene: ReadScene, state: str, person: Person) -> list[str]:
    """Every read path for one persona; returns the mismatches (empty when all hold)."""
    problems: list[str] = []
    role, rtype = scene.role, scene.record_type
    is_athlete = role == "athlete"
    readable = is_athlete or (state == "matching" and role in READERS[rtype])
    v1, v2, v3, draft = scene.v1["id"], scene.v2["id"], scene.v3["id"], scene.draft["id"]
    never = [scene.text("V3"), scene.text("DRAFT")]
    if not is_athlete:
        never.append(scene.text("V1"))
    if not readable:
        never.append(scene.text("V2"))

    def expect(label: str, condition: bool) -> None:
        if not condition:
            problems.append(f"{state}: {label}")

    bodies: list[str] = []

    # Direct URL: the current approved version.
    seen = audit_ids(world, person)
    res = person.client.get(f"{REC}/{v2}")
    bodies.append(res.text)
    expect(f"GET v2 -> {res.status_code}", res.status_code == (200 if readable else 404))
    if not readable:
        expect("GET v2 denial is the plain 404", res.json() == NOT_FOUND)
    elif res.status_code == 200:
        body = res.json()
        expect("v2 status approved", body["status"] == "approved")
        expect("v2 is_latest (a pending draft is never hinted at)", body["is_latest"] is True)
        expect("v2 source/confidence", (body["source"], body["confidence"]) == ("reported", 1.0))
        expect("v2 category", body["category"] == CATEGORY[rtype])
        expect("v2 is not the reader's", body["is_author"] is False)
        if rtype == "restriction_summary":
            recipients = body["payload"]["recipients"]
            expect("recipients hidden from a recipient", (recipients is None) != is_athlete)
    new = audit_since(world, person, seen)
    if is_athlete:
        expect("the athlete's own read is not audited", new == [])
    else:
        expect(f"one audit row for GET v2 (got {len(new)})", len(new) == 1)
        if new:
            row = new[0]
            expect("audit object is v2", str(row.object_id) == v2)
            expect("audit subject is the athlete", row.subject_athlete_id == scene.ana.athlete_id)
            wanted = ("allowed", "grant") if readable else (
                "denied", _expected_denial_reason(scene, state))  # fmt: skip
            expect(f"audit {wanted} got {(row.outcome, row.reason)}",
                   (row.outcome, row.reason) == wanted)  # fmt: skip

    # Older and unapproved versions.
    res = person.client.get(f"{REC}/{v1}")
    bodies.append(res.text)
    expect(
        f"GET superseded v1 -> {res.status_code}", res.status_code == (200 if is_athlete else 404)
    )
    if is_athlete and res.status_code == 200:
        expect("v1 superseded, not latest", (res.json()["status"], res.json()["is_latest"]) == (
            "superseded", False))  # fmt: skip
    for label, rid in (("pending draft v3", v3), ("draft-only lineage", draft)):
        res = person.client.get(f"{REC}/{rid}")
        bodies.append(res.text)
        expect(f"GET {label} -> {res.status_code}", res.json() == NOT_FOUND)

    # Versions.
    res = person.client.get(f"{REC}/{v2}/versions")
    bodies.append(res.text)
    if readable:
        got = [v["version"] for v in res.json().get("items", [])]
        expect(f"versions {got}", got == ([2, 1] if is_athlete else [2]))
    else:
        expect(f"versions -> {res.status_code}", res.json() == NOT_FOUND)
    res = person.client.get(f"{REC}/{draft}/versions")
    bodies.append(res.text)
    expect("versions of a draft-only lineage", res.json() == NOT_FOUND)
    # Review fix B: the id asked for must itself be readable. The pending draft's id is a 404
    # to everyone but its author (the athlete and a reading grantee included), audited as a
    # denied read of that id; a superseded id is a 404 to a grantee.
    seen = audit_ids(world, person)
    res = person.client.get(f"{REC}/{v3}/versions")
    bodies.append(res.text)
    expect(f"versions(v3 draft) -> {res.status_code}", res.json() == NOT_FOUND)
    new = audit_since(world, person, seen)
    if is_athlete:
        expect("the athlete's own denied versions read is audited", len(new) == 1)
    else:
        expect(f"one audit row for versions(v3) (got {len(new)})", len(new) == 1)
    if new:
        expect("versions(v3) audited against v3", str(new[0].object_id) == v3)
        expect("versions(v3) audited as denied", new[0].outcome == "denied")
    res = person.client.get(f"{REC}/{v1}/versions")
    bodies.append(res.text)
    if is_athlete:
        got = [v["version"] for v in res.json().get("items", [])]
        expect(f"versions(v1) for the athlete {got}", got == [2, 1])
    else:
        expect(f"versions(v1 superseded) -> {res.status_code}", res.json() == NOT_FOUND)

    # List, timeline, search and filters about the athlete.
    variants: list[dict[str, str]] = [
        {},
        {"from": EVENT_DAY, "to": EVENT_DAY},
        {"record_type": rtype},
        {"q": scene.text("V2").lower()},
    ]
    if scene.scoped:
        variants.append({"team_id": str(scene.team_a)})
    for params in variants:
        query = {"athlete_id": str(scene.ana.athlete_id), **params}
        res = person.client.get(REC, params=query)
        bodies.append(res.text)
        # Review fix C (supersedes P7-D38): never a 404 because of `athlete_id`; a caller who
        # may read nothing gets the same empty 200 as for an unknown athlete or a minor.
        expect(f"list {params} -> {res.status_code}", res.status_code == 200)
        if res.status_code == 200:
            want = {v2} if readable else set()
            expect(f"list {params} ids", _ids(res) == want)
            expect(f"list {params} total", res.json()["total"] == len(want))
    for hidden in ("V1", "V3", "DRAFT"):
        res = person.client.get(
            REC, params={"athlete_id": str(scene.ana.athlete_id), "q": scene.text(hidden)}
        )
        bodies.append(res.text)
        expect(f"search {hidden} finds nothing", res.json().get("total") == 0)
    if is_athlete:
        res = person.client.get(REC)  # default: records about the caller
        bodies.append(res.text)
        expect("own default list", _ids(res) == {v2})

    # Received summaries.
    res = person.client.get(RECEIVED)
    bodies.append(res.text)
    want = {v2} if rtype == "restriction_summary" and readable and not is_athlete else set()
    expect(f"received {_ids(res)}", res.status_code == 200 and _ids(res) == want)

    # No hidden version text in any response.
    joined = "\n".join(bodies)
    for text in never:
        expect(f"{text} leaked", text not in joined)

    # Access log: one category, only for an allowed grantee read.
    categories = set(access_categories(world, person))
    if readable and not is_athlete:
        expect(f"access_log {categories}", categories == {CATEGORY[rtype]})
    else:
        expect(f"no access_log row {categories}", categories == set())
    return problems


@pytest.mark.parametrize("scoped", [False, True], ids=["personal", "team"])
@pytest.mark.parametrize("record_type", RECORD_TYPES)
@pytest.mark.parametrize("role", ROLES)
def test_read_matrix(
    world: World, clinical_on: None, role: str, record_type: str, scoped: bool
) -> None:
    scene = build_read_scene(world, record_type, scoped, role)
    problems: list[str] = []
    for state, person in scene.readers.items():
        problems += _check_reader(world, scene, state, person)
    # The most-privileged persona's export never carries another person's record.
    reader = scene.readers.get("matching", scene.readers["none"])
    if role != "athlete":
        if scene.tag in export_text(reader):
            problems.append("export carries the record")
    else:
        exported = {r["id"] for r in json.loads(export_text(reader))["tables"]["records"]}
        if exported != {scene.v1["id"], scene.v2["id"]}:
            problems.append(f"athlete export {exported}: every ever-approved version, no draft")
    if scene.tag in all_audit_text(world):
        problems.append("audit rows carry record content")
    # The author keeps every version they wrote (P7-D2).
    got = [
        v["version"]
        for v in scene.author.client.get(f"{REC}/{scene.v2['id']}/versions").json()["items"]
    ]
    if got != [3, 2, 1]:
        problems.append(f"author versions {got}")
    assert problems == [], "\n".join(problems)


def test_read_matrix_covers_every_role_and_type() -> None:
    """The oracle names every role and record type (a new one must be added to the matrix)."""
    from app.core.sharing import RecordType
    from app.schemas.sharing import GrantRole

    assert set(RECORD_TYPES) == {t.value for t in RecordType}
    assert {r.value for r in GrantRole} <= set(ROLES)
    assert set(FULL_CATEGORIES) == set(ROLES) - {"athlete", "stranger"}


# --- writes: create and recipient options ---------------------------------------------------


@pytest.mark.parametrize("record_type", RECORD_TYPES)
@pytest.mark.parametrize("role", ROLES)
def test_create_matrix(world: World, clinical_on: None, role: str, record_type: str) -> None:
    ana = world.person("Ana")
    team_a, team_b = make_team(world, "Team A"), make_team(world, "Team B")
    member(world, team_a, ana, "athlete")
    rcpt = world.person("Recipient")
    member(world, team_a, rcpt, "coach")
    store_grant(world, ana, rcpt, "coach", ["restriction_summary"])
    store_grant(world, ana, rcpt, "coach", ["restriction_summary"], team_a)

    # (caller, scope) -> expected 201
    cases: list[tuple[str, Person, uuid.UUID | None, bool]] = []
    if role == "athlete":
        own = record_type == "practice_note"
        cases = [("own personal", ana, None, own), ("own team A (member)", ana, team_a, own),
                 ("own team B (not a member)", ana, team_b, False)]  # fmt: skip
    elif role == "stranger":
        stranger = world.person("Stranger")
        cases = [("stranger personal", stranger, None, False),
                 ("stranger team A", stranger, team_a, False)]  # fmt: skip
    else:
        writer = role in WRITERS[record_type]
        cats = FULL_CATEGORIES[role]
        nobody = world.person(f"{role}-none")
        join_team(world, team_a, nobody, role)
        personal = world.person(f"{role}-personal")
        join_team(world, team_a, personal, role)
        store_grant(world, ana, personal, role, cats)
        team = world.person(f"{role}-team")
        join_team(world, team_a, team, role)
        store_grant(world, ana, team, role, cats, team_a)
        expired = world.person(f"{role}-expired")
        expire(world, store_grant(world, ana, expired, role, cats))
        revoked = world.person(f"{role}-revoked")
        revoke_now(world, store_grant(world, ana, revoked, role, cats))
        cases = [
            ("no grant, personal", nobody, None, False),
            ("no grant, team A", nobody, team_a, False),
            ("personal grant, personal", personal, None, writer),
            ("personal grant, team A", personal, team_a, False),
            ("team A grant, team A", team, team_a, writer and role in TEAM_STAFF_ROLES),
            ("team A grant, personal", team, None, False),
            ("team A grant, team B", team, team_b, False),
            ("expired grant", expired, None, False),
            ("revoked grant", revoked, None, False),
        ]

    problems: list[str] = []
    made = 0
    for label, caller, scope, ok in cases:
        body = create_body(record_type, ana, f"Note {label}", scope, [rcpt])
        res = caller.client.post(REC, json=body)
        if res.status_code != (201 if ok else 404):
            problems.append(f"create {label}: {res.status_code} {res.text[:120]}")
            continue
        if not ok:
            if res.json() != NOT_FOUND:
                problems.append(f"create {label}: not the plain 404")
            continue
        made += 1
        out = res.json()
        stamps = (out["version"], out["status"], out["is_author"], out["source"],
                  out["confidence"], out["category"], out["team_id"])  # fmt: skip
        want = (1, "draft", True, "reported", 1.0, CATEGORY[record_type],
                None if scope is None else str(scope))  # fmt: skip
        if stamps != want:
            problems.append(f"create {label}: stamps {stamps}")
    # Recipient options answer exactly when a summary could be written in that scope.
    for label, caller, scope, _ in cases:
        params = {"athlete_id": str(ana.athlete_id)}
        if scope is not None:
            params["team_id"] = str(scope)
        may_summarise = (
            role in WRITERS["restriction_summary"]
            and ("personal grant, personal" in label or "team A grant, team A" in label)
            and (scope is None or role in TEAM_STAFF_ROLES)
        )
        res = caller.client.get(OPTIONS, params=params)
        if res.status_code != (200 if may_summarise else 404):
            problems.append(f"recipient options {label}: {res.status_code}")
        elif may_summarise and [i["user_id"] for i in res.json()["items"]] != [str(rcpt.user_id)]:
            problems.append(f"recipient options {label}: {res.json()}")
    with world.factory() as db:
        stored = db.scalar(select(func.count()).select_from(Record))
    if stored != made:
        problems.append(f"{stored} records stored, {made} created")
    assert problems == [], "\n".join(problems)


# --- author-only actions --------------------------------------------------------------------


def _snapshot(world: World) -> list[tuple[str, int, str]]:
    with world.factory() as db:
        rows = db.scalars(select(Record).order_by(Record.lineage_id, Record.version)).all()
        return [(str(r.lineage_id), r.version, r.status) for r in rows]


@pytest.mark.parametrize("record_type", RECORD_TYPES)
@pytest.mark.parametrize("role", ROLES)
def test_author_only_actions_matrix(
    world: World, clinical_on: None, role: str, record_type: str
) -> None:
    """Revise, approve, archive, delete draft and share preview are the author's alone; deleting
    a whole lineage is the subject athlete's alone and only for a version they can read."""
    ana = world.person("Ana")
    author_role = AUTHOR_ROLE[record_type]
    author = world.person("Author")
    store_grant(world, ana, author, author_role, FULL_CATEGORIES[author_role])
    rcpt = world.person("Recipient")
    store_grant(world, ana, rcpt, "coach", ["restriction_summary"])
    if role == "athlete":
        caller = ana
    else:
        caller = world.person(f"Caller {role}")
        if role != "stranger":
            store_grant(world, ana, caller, role, FULL_CATEGORIES[role])
    recipients = [rcpt]  # a recipient caller still has no author rights
    if record_type == "restriction_summary" and role in SUMMARY_RECIPIENT_ROLES:
        recipients.append(caller)
    approved_one = approved_ok(
        author, created(author, create_body(record_type, ana, "Approved", None, recipients))
    )
    draft = created(author, create_body(record_type, ana, "Draft", None, recipients))
    before = _snapshot(world)

    problems: list[str] = []
    attempts = [
        ("revise", "post", f"{REC}/{approved_one['id']}/revisions",
         revision_body(record_type, 1, "Not mine", recipients)),
        ("approve", "post", f"{REC}/{draft['id']}/approve", approve_body(draft)),
        ("archive", "post", f"{REC}/{approved_one['id']}/archive", None),
        ("delete draft", "delete", f"{REC}/{draft['id']}", None),
        ("share preview", "get", f"{REC}/{draft['id']}/share-preview", None),
        ("delete draft lineage", "delete", f"{REC}/{draft['id']}/lineage", None),
    ]  # fmt: skip
    for label, method, path, body in attempts:
        kwargs: dict[str, Any] = {"json": body} if body is not None else {}
        res = caller.client.request(method.upper(), path, **kwargs)
        if res.json() != NOT_FOUND:
            problems.append(f"{label}: {res.status_code} {res.text[:120]}")
    if _snapshot(world) != before:
        problems.append("a refused action changed the stored records")
    res = caller.client.delete(f"{REC}/{approved_one['id']}/lineage")
    if role == "athlete":
        if res.status_code != 204:
            problems.append(f"athlete lineage delete: {res.status_code}")
        if author.client.get(f"{REC}/{approved_one['id']}").json() != NOT_FOUND:
            problems.append("the author still reads a lineage the athlete deleted")
    else:
        if res.json() != NOT_FOUND:
            problems.append(f"lineage delete by {role}: {res.status_code}")
        if author.client.get(f"{REC}/{approved_one['id']}").status_code != 200:
            problems.append("author lost the record")
    if author.client.get(f"{REC}/{draft['id']}").status_code != 200:
        problems.append("author lost their draft")
    assert problems == [], "\n".join(problems)


# --- the author's own path (AC7b.5, P7-D2, D39, D41) ----------------------------------------


@pytest.mark.parametrize("record_type", RECORD_TYPES)
def test_author_revises_approves_archives_and_keeps_every_version(
    world: World, clinical_on: None, record_type: str
) -> None:
    ana = world.person("Ana")
    role = AUTHOR_ROLE[record_type]
    author = world.person("Author")
    author_grant = store_grant(world, ana, author, role, FULL_CATEGORIES[role])
    rcpt = world.person("Recipient")
    store_grant(world, ana, rcpt, "coach", ["restriction_summary"])
    v1 = approved_ok(author, created(author, create_body(record_type, ana, "One", None, [rcpt])))
    v2 = revised(author, v1["id"], revision_body(record_type, 1, "Two", [rcpt]))
    assert (v2["version"], v2["status"], v2["lineage_id"]) == (2, "draft", v1["lineage_id"])
    assert v2["approved_by_display_name"] is None and v2["approved_at"] is None
    # Version n stays readable to its author, unchanged, while n+1 is a draft.
    one = author.client.get(f"{REC}/{v1['id']}").json()
    assert one["status"] == "approved" and one["is_latest"] is False
    text = one["payload"].get("text") or one["payload"]["lines"][0]
    assert text == "One"
    preview = author.client.get(f"{REC}/{v2['id']}/share-preview")
    if record_type == "restriction_summary":
        assert preview.status_code == 200
        assert author.client.get(f"{REC}/{v1['id']}/share-preview").json()["detail"]["code"] == (
            "invalid_record_state"
        )
    else:
        assert preview.json() == NOT_FOUND  # P7-D41: not a summary
    done = approved_ok(author, v2)
    assert done["approved_by_display_name"] == "Author"
    states = {v["version"]: v["status"] for v in
              author.client.get(f"{REC}/{v1['id']}/versions").json()["items"]}  # fmt: skip
    assert states == {1: "superseded", 2: "approved"}
    assert author.client.get(f"{REC}/{v1['id']}").json()["status"] == "superseded"
    # After the grant ends the author still reads every version but can no longer write
    # (P7-D39); archiving needs no grant.
    pending = revised(author, v1["id"], revision_body(record_type, 2, "Three", [rcpt]))
    revoke_now(world, author_grant)
    listed = author.client.get(f"{REC}/{v1['id']}/versions").json()["items"]
    assert [v["version"] for v in listed] == [3, 2, 1]
    res = author.client.post(
        f"{REC}/{v1['id']}/revisions", json=revision_body(record_type, 3, "Four", [rcpt])
    )
    assert res.json() == NOT_FOUND
    assert author.client.post(
        f"{REC}/{pending['id']}/approve", json=approve_body(pending)
    ).json() == (NOT_FOUND)
    archived = author.client.post(f"{REC}/{v1['id']}/archive")
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    states = {v["version"]: v["status"] for v in
              author.client.get(f"{REC}/{v1['id']}/versions").json()["items"]}  # fmt: skip
    assert states == {1: "superseded", 2: "archived", 3: "superseded"}
    assert ana.client.get(f"{REC}/{v2['id']}").json()["status"] == "archived"
    # Drafts are deleted by their author only.
    store_grant(world, ana, author, role, FULL_CATEGORIES[role])
    draft = created(author, create_body(record_type, ana, "Scrap", None, [rcpt]))
    assert author.client.delete(f"{REC}/{draft['id']}").status_code == 204
    assert author.client.get(f"{REC}/{draft['id']}").json() == NOT_FOUND


FORBIDDEN = (
    "author_user_id", "created_by", "approved_by", "approved_by_user_id", "approved_at",
    "status", "version", "lineage_id", "category", "sensitivity", "source", "confidence",
)  # fmt: skip


@pytest.mark.parametrize("field_name", FORBIDDEN)
@pytest.mark.parametrize("record_type", RECORD_TYPES)
def test_no_record_type_accepts_server_fields(
    world: World, clinical_on: None, record_type: str, field_name: str
) -> None:
    """AC7b.5 for every type: created_by, approved_by, sensitivity (and every other stamp) are
    a 422 on create and on revision; nothing is stored."""
    ana = world.person("Ana")
    role = AUTHOR_ROLE[record_type]
    author = world.person("Author")
    store_grant(world, ana, author, role, FULL_CATEGORIES[role])
    rcpt = world.person("Recipient")
    store_grant(world, ana, rcpt, "coach", ["restriction_summary"])
    body = create_body(record_type, ana, "x", None, [rcpt])
    res = author.client.post(REC, json={**body, field_name: str(author.user_id)})
    assert res.status_code == 422, res.text
    res = author.client.post(REC, json={**body, "payload": {**body["payload"], field_name: "x"}})
    assert res.status_code == 422, res.text
    record = created(author, body)
    revision = {**revision_body(record_type, 1, "y", [rcpt]), field_name: "x"}
    assert author.client.post(f"{REC}/{record['id']}/revisions", json=revision).status_code == 422
    with world.factory() as db:
        rows = db.scalars(select(Record)).all()
        assert [(r.version, r.author_user_id, r.approved_by_user_id) for r in rows] == [
            (1, author.user_id, None)
        ]
