"""Phase 5 safeguarding follow-up (docs/PROGRESS.md Decisions 2026-10-11 item 5 and the T3 entry;
docs/research/phase5-privacy-safeguarding.md: SafeSport MAAPP "open and transparent, copy a
parent", NSPCC CPSU "no private 1:1 messages from staff to a young person").

1. Stored plans carry no sender words in activity names (KB name or "Activity").
2. A proposal title is one of the fixed `PROPOSAL_TITLES` (422 otherwise, never echoed); stored
   free titles are shown as "Planned session". An own plan's title is at most 60 characters
   and passes the language checker (`invalid_plan`).
3. A minor's ACTIVE guardians read every proposal sent to that minor, without any grant from the
   minor and without an access-log row; everyone else gets the same 404.
4. Grant role `family`: adult owners only, any adult grantee, no guardian link.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.db.models import AccessLogEntry, Grant, GroupPlan, PlannedSession
from app.knowledge.models import KnowledgeBase
from app.schemas.parsed_session import ParsedSession
from app.schemas.planning import PROPOSAL_TITLES
from app.services.planning import plan_for_storage, stored_activity_name
from tests.conftest import make_activity, make_session
from tests.test_permissions import MINOR_DOB, NOT_FOUND, NOW, Clock, Person, World

PLANNING = "/api/v1/planning"
GROUPS = f"{PLANNING}/groups"
PLANS = f"{PLANNING}/plans"
PROPOSALS = f"{PLANNING}/proposals"
GRANTS = "/api/v1/sharing/grants"
SHARED = "/api/v1/shared/athletes"
GUARDIAN = "/api/v1/guardian"

PLANNED_DATE = "2026-10-13"
SENDER_WORDS = ("SENTINEL-CALL-ME", "SENTINEL-SECRET", "SENTINEL-UNKNOWN-ID")
KB_NAME = "Side-to-side groundstroke drill"  # tennis_side_to_side_drill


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


def worded_plan() -> dict[str, Any]:
    """A plan whose activity names are free text a coach could use to message an athlete."""
    return make_session(
        [
            make_activity(name_raw="SENTINEL-CALL-ME on 555", duration_min=30, intensity="high"),
            make_activity(
                name_raw="SENTINEL-SECRET keep this between us",
                canonical_id=None,
                kind="strength",
                sets=3,
                reps=10,
                load_kg=20,
                intensity="moderate",
                duration_min=None,
            ),
            make_activity(
                name_raw="SENTINEL-UNKNOWN-ID text", canonical_id="not_in_the_kb", duration_min=10
            ),
        ],
        duration_min=60,
        session_rpe=6,
    )


def group_body(athletes: list[Person], **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Technique session",
        "planned_date": PLANNED_DATE,
        "plan": worded_plan(),
        "athlete_ids": [str(athlete.athlete_id) for athlete in athletes],
    }
    body.update(overrides)
    return body


def propose(coach: Person, athletes: list[Person], **overrides: Any) -> Any:
    return coach.client.post(GROUPS, json=group_body(athletes, **overrides))


def counts(world: World) -> tuple[int, int, int]:
    with world.factory() as db:
        return (
            db.scalar(select(func.count()).select_from(GroupPlan)) or 0,
            db.scalar(select(func.count()).select_from(PlannedSession)) or 0,
            db.scalar(select(func.count()).select_from(AccessLogEntry)) or 0,
        )


def stored_plans(world: World) -> list[dict[str, Any]]:
    with world.factory() as db:
        return [*db.scalars(select(GroupPlan.plan)), *db.scalars(select(PlannedSession.plan))]


def assert_structure_only(plan: dict[str, Any]) -> None:
    activities = plan["activities"]
    assert [a["name_raw"] for a in activities] == [KB_NAME, "Activity", "Activity"]
    # Everything except the name is kept, except that an id that is not a knowledge-base entry
    # is the sender's words too and is stored null (Phase 5 T5, B2).
    assert [a["canonical_id"] for a in activities] == [
        "tennis_side_to_side_drill",
        None,
        None,
    ]
    assert [a["kind"] for a in activities] == ["sport_drill", "strength", "sport_drill"]
    assert [a["intensity"] for a in activities] == ["high", "moderate", "high"]
    assert (activities[0]["duration_min"], activities[2]["duration_min"]) == (30, 10)
    assert (activities[1]["sets"], activities[1]["reps"], activities[1]["load_kg"]) == (3, 10, 20)
    assert [a["confidence"] for a in activities] == [0.8, 0.8, 0.8]
    assert [a["source"] for a in activities] == ["reported"] * 3


# --- 1. activity names --------------------------------------------------------------------------


def test_group_proposal_activity_names_become_kb_names(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    res = propose(coach, [athlete])
    assert res.status_code == 201, res.text
    assert_structure_only(res.json()["plan"])
    listed = athlete.client.get(PROPOSALS)
    (item,) = listed.json()["items"]
    assert_structure_only(item["plan"])
    groups = coach.client.get(GROUPS)
    for text in (res.text, listed.text, groups.text):
        assert not any(word in text for word in SENDER_WORDS)
    plans = stored_plans(world)
    assert len(plans) == 2
    for plan in plans:
        assert_structure_only(plan)
        assert not any(word in str(plan) for word in SENDER_WORDS)


def test_own_plan_activity_names_become_kb_names(world: World) -> None:
    athlete = world.person("Athlete")
    res = athlete.client.post(
        PLANS, json={"title": "Recovery hit", "planned_date": PLANNED_DATE, "plan": worded_plan()}
    )
    assert res.status_code == 201, res.text
    assert_structure_only(res.json()["plan"])
    (plan,) = stored_plans(world)
    assert_structure_only(plan)


def test_plan_for_storage_is_pure_and_uses_the_kb(kb: KnowledgeBase) -> None:
    parsed = ParsedSession.model_validate(worded_plan())
    stored = plan_for_storage(parsed, parsed.session_date or NOW.date(), kb)
    assert [a.name_raw for a in stored.activities] == [KB_NAME, "Activity", "Activity"]
    assert parsed.activities[0].name_raw.startswith("SENTINEL")  # input untouched
    assert stored_activity_name("tennis_side_to_side_drill", kb) == KB_NAME
    assert stored_activity_name(None, kb) == "Activity"


# --- 2. title -----------------------------------------------------------------------------------


def assert_title_rejected_without_echo(res: Any, title: str) -> None:
    """A proposal title outside the fixed list: request validation 422 on `title`, never the
    submitted value in the response."""
    assert res.status_code == 422, res.text
    (entry,) = res.json()["detail"]
    assert entry["loc"] == ["body", "title"] and entry["type"] == "literal_error"
    assert title not in res.text


@pytest.mark.parametrize("title", sorted(PROPOSAL_TITLES))
def test_every_fixed_proposal_title_is_accepted(world: World, title: str) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    assert propose(coach, [athlete], title=title).status_code == 201
    assert only_title(athlete) == title


def only_title(athlete: Person) -> str:
    (item,) = athlete.client.get(PROPOSALS).json()["items"]
    return str(item["title"])


@pytest.mark.parametrize(
    "title",
    [
        "text me 555-0101",
        "Drills to prevent injury",
        "You should come alone",
        "technique session",  # exact strings only
        " Technique session",
        "Tuesday group",
        "x" * 61,
        "",
    ],
)
def test_proposal_titles_outside_the_fixed_list_are_422_and_not_echoed(
    world: World, title: str
) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    res = propose(coach, [athlete], title=title)
    if title:
        assert_title_rejected_without_echo(res, title)
    else:
        assert res.status_code == 422
    assert counts(world) == (0, 0, 0)  # nothing stored, nothing logged


def test_own_plan_title_is_at_most_60_characters(world: World) -> None:
    athlete = world.person("Athlete")
    res = athlete.client.post(
        PLANS, json={"title": "y" * 61, "planned_date": PLANNED_DATE, "plan": worded_plan()}
    )
    assert res.status_code == 422
    assert counts(world) == (0, 0, 0)
    res = athlete.client.post(
        PLANS,
        json={"title": " " + "y" * 60 + " ", "planned_date": PLANNED_DATE, "plan": worded_plan()},
    )
    assert res.status_code == 201


@pytest.mark.parametrize(
    "title",
    [
        "Drills to prevent injury",
        "You should come alone",
        "Overtraining check",
        "High risk session",
    ],
)
def test_own_plan_title_must_pass_the_language_checker(world: World, title: str) -> None:
    athlete = world.person("Athlete")
    res = athlete.client.post(
        PLANS, json={"title": title, "planned_date": PLANNED_DATE, "plan": worded_plan()}
    )
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_plan"
    assert counts(world) == (0, 0, 0)


def test_invalid_title_is_checked_before_authorisation(world: World) -> None:
    """A coach without any grant gets the title 422, which reveals nothing about the athlete
    (it depends only on the coach's own input)."""
    coach = world.person("Coach")
    res = propose(coach, [], athlete_ids=[str(uuid.uuid4())], title="You should come alone")
    assert_title_rejected_without_echo(res, "You should come alone")


def test_a_stored_proposal_with_a_free_title_is_redacted_for_the_athlete_and_guardian(
    world: World,
) -> None:
    """Rows stored before the fixed list keep their title in the database, but the recipient
    and the recipient's guardians see "Planned session" (and so does the accepted session's
    default text). The athlete's own plan keeps its own title."""
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    with world.factory() as db:
        for row in db.scalars(select(PlannedSession)):
            row.title = "text me 555-0101"
        db.commit()
    own = teen.client.post(
        PLANS, json={"title": "My own hit", "planned_date": PLANNED_DATE, "plan": worded_plan()}
    )
    assert own.status_code == 201
    (proposal,) = teen.client.get(PROPOSALS).json()["items"]
    assert proposal["title"] == "Planned session"
    listed = teen.client.get(f"{PLANS}?start=2026-10-01&end=2026-10-31").json()["items"]
    assert sorted(item["title"] for item in listed) == ["My own hit", "Planned session"]
    (seen,) = guardian_proposals(parent, teen).json()["items"]
    assert seen["title"] == "Planned session"
    res = teen.client.post(f"{PROPOSALS}/{proposal['id']}/accept", json={})
    assert res.status_code == 201, res.text
    assert res.json()["plan"]["title"] == "Planned session"
    assert res.json()["session"]["original_text"] == "Planned session"
    for text in (
        teen.client.get(PROPOSALS).text,
        teen.client.get(f"{PLANS}?start=2026-10-01&end=2026-10-31").text,
        guardian_proposals(parent, teen).text,
        res.text,
    ):
        assert "555-0101" not in text


# --- 3. guardian transparency -------------------------------------------------------------------


def minor_setup(world: World) -> tuple[Person, Person, Person]:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    world.grant(teen, coach, "coach", ["training"], approver=parent)
    return teen, parent, coach


def guardian_proposals(guardian: Person, minor: Person) -> Any:
    return guardian.client.get(f"{GUARDIAN}/minors/{minor.athlete_id}/proposals")


def test_guardian_sees_every_proposal_sent_to_their_minor(world: World) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen], title="Technique session").status_code == 201
    assert propose(
        coach, [teen], title="Serve practice", planned_date="2026-10-15"
    ).status_code == (201)
    # The minor's own plan is not a proposal and is not shown.
    own = teen.client.post(
        PLANS, json={"title": "My own hit", "planned_date": PLANNED_DATE, "plan": worded_plan()}
    )
    assert own.status_code == 201
    # The minor accepts one proposal with adjustments: the guardian sees only the status.
    (first, *_) = teen.client.get(PROPOSALS).json()["items"]
    adjusted = make_session([make_activity(name_raw="SENTINEL-MINOR-WORDS")], notes="SENTINEL-N")
    res = teen.client.post(
        f"{PROPOSALS}/{first['id']}/accept",
        json={"adjustments": adjusted, "original_text": "SENTINEL-MINOR-TEXT"},
    )
    assert res.status_code == 201, res.text
    logs_before = world.log_count(teen)

    res = guardian_proposals(parent, teen)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert [item["title"] for item in items] == ["Serve practice", "Technique session"]
    assert {item["proposed_by_display_name"] for item in items} == {"Coach"}
    assert [item["planned_date"] for item in items] == ["2026-10-15", "2026-10-13"]
    assert {item["status"] for item in items} == {"accepted", "proposed"}
    for item in items:
        assert set(item) == {
            "id",
            "proposed_by_display_name",
            "title",
            "planned_date",
            "plan",
            "status",
            "created_at",
        }
        assert_structure_only(item["plan"])
    for word in ("SENTINEL-MINOR", "SENTINEL-N", "My own hit", *SENDER_WORDS):
        assert word not in res.text
    # Not a read of the minor's data: no access-log row.
    assert world.log_count(teen) == logs_before


def test_guardian_still_sees_proposals_after_the_coach_loses_access(world: World) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    with world.factory() as db:
        for grant in db.scalars(select(Grant)):
            grant.status = "revoked"
        db.commit()
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    (item,) = guardian_proposals(parent, teen).json()["items"]
    assert item["status"] == "proposed" and item["title"] == "Technique session"


def test_guardian_needs_no_grant_from_the_minor(world: World) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    with world.factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Grant)
                .where(Grant.grantee_user_id == parent.user_id)
            )
            == 0
        )
    assert len(guardian_proposals(parent, teen).json()["items"]) == 1
    # ...and the link still exposes none of the minor's data.
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").json() == NOT_FOUND


def test_non_guardians_get_404(world: World) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    other_teen = world.person("Other", MINOR_DOB)
    other_parent = world.person("OtherParent")
    world.link(other_parent, other_teen)
    stranger = world.person("Stranger")
    for person in (coach, stranger, other_parent, teen, other_teen):
        res = guardian_proposals(person, teen)
        assert res.status_code == 404 and res.json() == NOT_FOUND
    assert parent.client.get(f"{GUARDIAN}/minors/{uuid.uuid4()}/proposals").json() == NOT_FOUND
    # A guardian of another minor sees their own minor's (empty) list, not this one.
    assert guardian_proposals(other_parent, other_teen).json() == {"items": []}


def test_cooling_off_guardian_gets_404(world: World) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    new_parent = world.person("NewParent")
    world.link(new_parent, teen, active=False)  # still in the 48-hour cooling-off
    assert guardian_proposals(new_parent, teen).json() == NOT_FOUND
    pending = world.person("Pending")
    world.link(pending, teen, status="pending_acceptance", active=False)
    assert guardian_proposals(pending, teen).json() == NOT_FOUND
    assert guardian_proposals(parent, teen).status_code == 200


def test_cancelled_link_and_adult_athlete_get_404(world: World, clock: Clock) -> None:
    teen, parent, coach = minor_setup(world)
    assert propose(coach, [teen]).status_code == 201
    clock.now = datetime(2028, 6, 1, 0, 0, tzinfo=UTC) + timedelta(hours=1)  # turned 18
    assert guardian_proposals(parent, teen).json() == NOT_FOUND
    clock.now = NOW
    other = world.person("Other")
    link_id = world.link(other, teen)
    assert guardian_proposals(other, teen).status_code == 200
    assert other.client.post(f"{GUARDIAN}/links/{link_id}/cancel").status_code == 200
    assert guardian_proposals(other, teen).json() == NOT_FOUND


def test_guardian_proposals_needs_the_cookie(world: World) -> None:
    teen, _, _ = minor_setup(world)
    anonymous = world.person("Anon", login=False)
    res = guardian_proposals(anonymous, teen)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_guardian_proposals_route_is_documented(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    path = spec["paths"]["/api/v1/guardian/minors/{minor_id}/proposals"]
    assert set(path) == {"get"}
    props = set(spec["components"]["schemas"]["GuardianProposalOut"]["properties"])
    assert "accepted_session_id" not in props and "decided_at" not in props
    title = spec["components"]["schemas"]["GroupPlanCreate"]["properties"]["title"]
    assert (
        set(title["enum"])
        == PROPOSAL_TITLES
        == {
            "Match preparation",
            "Technique session",
            "Serve practice",
            "Footwork and movement",
            "Fitness session",
            "Strength session",
            "Recovery session",
            "Mixed session",
            "Practice match",
            "Tournament week",
        }
    )
    own = spec["components"]["schemas"]["PlanCreate"]["properties"]["title"]
    assert own["maxLength"] == 60


# --- 4. family role -----------------------------------------------------------------------------


def family_body(grantee: Person, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "grantee_email": grantee.email,
        "role": "family",
        "categories": ["training"],
        "purpose": "Mum",
        "ends_at": (NOW + timedelta(days=90)).isoformat(),
    }
    body.update(overrides)
    return body


def test_adult_grants_family_to_any_adult(world: World) -> None:
    owner = world.person("Owner")
    mum = world.person("Mum")
    res = owner.client.post(GRANTS, json=family_body(mum))
    assert res.status_code == 201, res.text
    grant = res.json()
    assert grant["role"] == "family" and grant["status"] == "pending_acceptance"
    assert grant["categories"] == ["training"]
    world.accept(mum, grant["id"])
    assert mum.client.get(f"{SHARED}/{owner.athlete_id}/sessions").status_code == 200
    # Same per-category opt-ins: no `load` without naming it.
    res = mum.client.get(f"{SHARED}/{owner.athlete_id}/load/weekly", params={"start": "2026-10-05"})
    assert res.json() == NOT_FOUND


def test_family_grantee_must_be_an_adult(world: World) -> None:
    """Launch final L3: the owner gets the same `201 pending_acceptance` as for an adult (no
    enumeration), but the invitation is never attached to an under-18 account: the minor does
    not see it and cannot accept it."""
    owner = world.person("Owner")
    sibling = world.person("Sibling", MINOR_DOB)
    res = owner.client.post(GRANTS, json=family_body(sibling))
    assert res.status_code == 201
    assert res.json()["status"] == "pending_acceptance"
    assert sibling.client.get("/api/v1/sharing/invitations").json() == {"items": []}
    grant_id = res.json()["id"]
    res = sibling.client.post(
        f"/api/v1/sharing/invitations/{grant_id}/accept", json=world.invitation_seen(grant_id)
    )
    assert res.json() == NOT_FOUND
    assert sibling.client.get(f"{SHARED}/{owner.athlete_id}/sessions").json() == NOT_FOUND


def test_minor_cannot_use_family(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    world.link(parent, teen)
    res = teen.client.post(GRANTS, json=family_body(parent))
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "family_not_applicable"
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(Grant)) == 0


def test_family_grant_on_a_minor_fails_closed(world: World) -> None:
    """Should a `family` row ever exist on a minor's account, it allows nothing and no guardian
    can approve it."""
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    relative = world.person("Relative")
    world.link(parent, teen)
    grant_id = world.grant(teen, relative, "family", ["training"])
    assert relative.client.get(f"{SHARED}/{teen.athlete_id}/sessions").json() == NOT_FOUND
    res = world.approve(parent, grant_id)
    assert res.json() == NOT_FOUND


def test_turned_18_athlete_regrants_a_parent_as_family(world: World, clock: Clock) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    world.link(parent, teen)
    world.grant(teen, parent, "guardian", ["training"])
    clock.now = datetime(2028, 6, 2, 12, 0, tzinfo=UTC)
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").json() == NOT_FOUND
    res = teen.client.post(
        GRANTS, json=family_body(parent, ends_at=(clock.now + timedelta(days=30)).isoformat())
    )
    assert res.status_code == 201, res.text
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").json() == NOT_FOUND
    world.accept(parent, res.json()["id"])
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").status_code == 200


# --- 5. grant role restrictions (proposals: coach / s_and_c; digest: + physio) -----------------

DIGEST = "/api/v1/coach/digest"


def digest_logs(world: World, owner: Person) -> int:
    with world.factory() as db:
        return (
            db.scalar(
                select(func.count())
                .select_from(AccessLogEntry)
                .where(
                    AccessLogEntry.owner_athlete_id == owner.athlete_id,
                    AccessLogEntry.endpoint == "coach.digest",
                )
            )
            or 0
        )


@pytest.mark.parametrize("role", ["coach", "s_and_c"])
def test_coach_and_s_and_c_can_propose(world: World, role: str) -> None:
    athlete = world.person("Athlete")
    proposer = world.person("Proposer")
    world.grant(athlete, proposer, role, ["training"])
    assert propose(proposer, [athlete]).status_code == 201


@pytest.mark.parametrize("role", ["physio", "family"])
def test_physio_and_family_cannot_propose(world: World, role: str) -> None:
    athlete = world.person("Athlete")
    grantee = world.person("Grantee")
    world.grant(athlete, grantee, role, ["training", "load"])
    res = propose(grantee, [athlete])
    assert res.status_code == 404 and res.json() == NOT_FOUND
    assert counts(world) == (0, 0, 0)  # nothing stored, no access-log row


@pytest.mark.parametrize("role", ["physio", "family"])
def test_a_revoked_coachs_open_proposals_stay_hidden_after_a_non_proposer_grant(
    world: World, role: str
) -> None:
    """A coach proposes, the athlete revokes them, then grants the same person `training`
    again as a physio (or family): the old open proposal stays hidden and cannot be answered,
    because only coach / S&C grants back a proposal."""
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    grant_id = world.grant(athlete, coach, "coach", ["training"])
    assert propose(coach, [athlete]).status_code == 201
    (proposal,) = athlete.client.get(PROPOSALS).json()["items"]
    assert athlete.client.post(f"{GRANTS}/{grant_id}/revoke").status_code == 200
    assert athlete.client.get(PROPOSALS).json() == {"items": []}

    world.grant(athlete, coach, role, ["training", "load"])
    assert coach.client.get(f"{SHARED}/{athlete.athlete_id}/sessions").status_code == 200
    assert athlete.client.get(PROPOSALS).json() == {"items": []}
    listed = athlete.client.get(f"{PLANS}?start=2026-10-01&end=2026-10-31").json()["items"]
    assert listed == []
    url = f"{PROPOSALS}/{proposal['id']}"
    assert athlete.client.post(f"{url}/accept", json={}).json() == NOT_FOUND
    assert athlete.client.post(f"{url}/decline").json() == NOT_FOUND


def test_guardian_grantee_cannot_propose(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    world.link(parent, teen)
    world.grant(teen, parent, "guardian", ["training"])
    # The grant itself works for reads...
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").status_code == 200
    logs = world.log_count(teen)
    # ...but never for proposals.
    assert propose(parent, [teen]).json() == NOT_FOUND
    assert world.log_count(teen) == logs
    assert counts(world)[:2] == (0, 0)


def test_one_ineligible_role_fails_the_whole_group(world: World) -> None:
    a = world.person("A")
    b = world.person("B")
    coach = world.person("Coach")
    world.grant(a, coach, "coach", ["training"])
    world.grant(b, coach, "physio", ["training"])
    assert propose(coach, [a, b]).json() == NOT_FOUND
    assert counts(world) == (0, 0, 0)


@pytest.mark.parametrize(
    ("role", "digest", "included"),
    [
        ("coach", True, True),
        ("s_and_c", True, True),
        ("physio", True, True),
        ("family", True, False),
        # The `digest` option applies to adults too (2026-10-11 review decision): off means
        # excluded for every role.
        ("coach", False, False),
        ("s_and_c", False, False),
        ("physio", False, False),
    ],
)
def test_digest_roles_for_adults(world: World, role: str, digest: bool, included: bool) -> None:
    athlete = world.person("Athlete")
    grantee = world.person("Grantee")
    grant_id = world.grant(athlete, grantee, role, ["load"])
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        grant.digest = digest
        db.commit()
    res = grantee.client.get(DIGEST, params={"start": "2026-10-05"})
    assert res.status_code == 200, res.text
    assert digest_logs(world, athlete) == (1 if included else 0)


def test_guardian_grantee_is_not_in_the_digest(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    world.link(parent, teen)
    grant_id = world.grant(teen, parent, "guardian", ["load"])
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        grant.digest = True
        db.commit()
    res = parent.client.get(DIGEST, params={"start": "2026-10-05"})
    assert res.status_code == 200 and res.json()["items"] == []
    assert digest_logs(world, teen) == 0
