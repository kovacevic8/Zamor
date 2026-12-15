"""Phase 5 T3: planning endpoints, planned vs actual, the coach exception digest, and the four
T1 follow-ups (AC5.6-AC5.9; docs/API.md "Planning (Phase 5)", "Coach digest", "Guardian links",
"Shared reads"; docs/PROGRESS.md Decisions 2026-10-11).

Default deny: a coach proposes, sees a recipient's status, compares or digests only through an
effective grant (training / load; minors: guardian-approved, and `digest` for the digest), every
denial is the same 404 and stores nothing, and every allowed coach access is in the athlete's
access log. The clock is injected (`Clock`); the people come from the permission-core harness.
"""

import logging
import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_client_ip, get_now
from app.core import permissions
from app.db.models import (
    AccessLogEntry,
    Athlete,
    Grant,
    GroupPlan,
    GuardianInvite,
    PlannedSession,
)
from app.knowledge.models import KnowledgeBase
from app.load_engine.planning import planned_vs_actual
from app.safety.language import find_violations
from app.schemas.load import LoadEstimate
from app.schemas.parsed_session import ParsedSession
from tests.conftest import collect_keys, make_activity, make_create_payload, make_session
from tests.test_permissions import (
    ADULT_DOB,
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    SENTINELS,
    WEEK,
    Clock,
    Person,
    World,
    assert_no_own_view_fields,
    seed_owner_data,
    without_own_view_fields,
)

PLANNING = "/api/v1/planning"
GROUPS = f"{PLANNING}/groups"
PLANS = f"{PLANNING}/plans"
PROPOSALS = f"{PLANNING}/proposals"
DIGEST = "/api/v1/coach/digest"
REDEEM = "/api/v1/guardian/redeem"
INVITES = "/api/v1/sharing/guardian-invites"
GRANTS = "/api/v1/sharing/grants"
SHARED = "/api/v1/shared/athletes"

PLANNED_DATE = date(2026, 10, 13)
PLAN_SENTINELS = ("SENTINEL-PLAN-NOTE", "SENTINEL-ASSUMPTION", "SENTINEL-CLARIFY")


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


def plan_body(**overrides: Any) -> dict[str, Any]:
    """A plan with every free-text field set (all must be dropped before storage)."""
    body = make_session(
        [make_activity(duration_min=30, assumptions=["SENTINEL-ASSUMPTION"])],
        duration_min=60,
        session_rpe=6,
        notes="SENTINEL-PLAN-NOTE",
        clarification={
            "question": "SENTINEL-CLARIFY how hard?",
            "options": ["easy", "hard"],
            "reason": "SENTINEL-CLARIFY",
        },
    )
    body.update(overrides)
    return body


def group_body(athletes: list[Person], **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Technique session",
        "planned_date": PLANNED_DATE.isoformat(),
        "plan": plan_body(),
        "athlete_ids": [str(athlete.athlete_id) for athlete in athletes],
    }
    body.update(overrides)
    return body


def counts(world: World) -> tuple[int, int, int]:
    """(group_plans, planned_sessions, access_log) rows."""
    with world.factory() as db:
        return (
            db.scalar(select(func.count()).select_from(GroupPlan)) or 0,
            db.scalar(select(func.count()).select_from(PlannedSession)) or 0,
            db.scalar(select(func.count()).select_from(AccessLogEntry)) or 0,
        )


def logs_for(world: World, owner: Person, endpoint: str) -> list[AccessLogEntry]:
    with world.factory() as db:
        return list(
            db.scalars(
                select(AccessLogEntry).where(
                    AccessLogEntry.owner_athlete_id == owner.athlete_id,
                    AccessLogEntry.endpoint == endpoint,
                )
            )
        )


def set_digest(world: World, grant_id: uuid.UUID, value: bool = True) -> None:
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        grant.digest = value
        db.commit()


def propose(coach: Person, athletes: list[Person], **overrides: Any) -> Any:
    return coach.client.post(GROUPS, json=group_body(athletes, **overrides))


def only_proposal(athlete: Person) -> dict[str, Any]:
    (item,) = athlete.client.get(PROPOSALS).json()["items"]
    return dict(item)


# --- 401 first ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", GROUPS),
        ("GET", GROUPS),
        ("POST", f"{GROUPS}/{uuid.uuid4()}/withdraw"),
        ("POST", PLANS),
        ("GET", f"{PLANS}?start=2026-10-01&end=2026-10-31"),
        ("GET", PROPOSALS),
        ("POST", f"{PROPOSALS}/{uuid.uuid4()}/accept"),
        ("POST", f"{PROPOSALS}/{uuid.uuid4()}/decline"),
        ("GET", f"{PROPOSALS}/{uuid.uuid4()}/comparison"),
        ("GET", f"{DIGEST}?start=2026-10-05"),
    ],
)
def test_every_planning_endpoint_is_401_without_a_cookie(
    client: TestClient, method: str, path: str
) -> None:
    res = client.request(method, path, json={})
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


# --- AC5.7: proposals need the grant -------------------------------------------------------------

DENIED_STATES = ["none", "revoked", "expired", "other_category", "pending_guardian", "unbacked"]


DENIED_CASES = [
    (owner_kind, state)
    for owner_kind in ("adult", "minor")
    for state in DENIED_STATES
    if owner_kind == "minor" or state not in {"pending_guardian", "unbacked"}
]


@pytest.mark.parametrize(("owner_kind", "state"), DENIED_CASES)
def test_a_proposal_without_an_effective_training_grant_is_404_and_stores_nothing(
    world: World, owner_kind: str, state: str
) -> None:
    """No grant, a revoked or expired one, one without `training`, a minor's grant still
    pending its guardian, or one whose approving guardian has no ACTIVE link: 404, and nothing
    is stored (no group, no proposal, no access-log row), also when another named athlete in
    the same request would be allowed."""
    minor = owner_kind == "minor"
    athlete = world.person("Athlete", MINOR_DOB if minor else ADULT_DOB)
    coach = world.person("Coach")
    allowed = world.person("Allowed")
    world.grant(allowed, coach, "coach", ["training"])
    approver = None
    if minor:
        guardian = world.person("Guardian")
        world.link(guardian, athlete, active=state != "unbacked")
        approver = guardian
    if state != "none":
        stored = {"revoked": "revoked", "pending_guardian": "pending_guardian"}.get(state, "active")
        world.grant(
            athlete,
            coach,
            "coach",
            ["load", "matches"] if state == "other_category" else ["training"],
            status=stored,
            approver=None if state == "pending_guardian" else approver,
            ends_at=NOW - timedelta(seconds=1) if state == "expired" else None,
        )
    for athletes in ([athlete], [allowed, athlete], [athlete, allowed]):
        res = propose(coach, athletes)
        assert res.status_code == 404, (state, res.text)
        assert res.json() == NOT_FOUND
        assert counts(world) == (0, 0, 0)
    assert athlete.client.get(PROPOSALS).json() == {"items": []}


def test_unknown_athlete_and_self_proposals_are_404(world: World) -> None:
    coach = world.person("Coach")
    assert propose(coach, [coach]).json() == NOT_FOUND
    res = coach.client.post(GROUPS, json=group_body([], athlete_ids=[str(uuid.uuid4())]))
    assert res.status_code == 404 and res.json() == NOT_FOUND
    assert counts(world) == (0, 0, 0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"athlete_ids": []},
        {"title": ""},
        {"title": "x" * 121},
        {"message": "hi"},
        {"plan": {"sport": "tennis", "activities": [], "overall_confidence": 0.8}},
    ],
)
def test_group_validation_is_422(world: World, overrides: dict[str, Any]) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    assert propose(coach, [athlete], **overrides).status_code == 422
    res = propose(coach, [athlete, athlete])
    assert res.status_code == 422
    assert counts(world) == (0, 0, 0)


def test_proposal_to_grantees_logs_access_and_stores_structure_only(world: World) -> None:
    ana = world.person("Ana")
    bo = world.person("Bo")
    coach = world.person("Coach")
    for athlete in (ana, bo):
        world.grant(athlete, coach, "s_and_c", ["training"])
    res = propose(coach, [ana, bo])
    assert res.status_code == 201, res.text
    group = res.json()
    assert [(r["display_name"], r["status"]) for r in group["recipients"]] == [
        ("Ana", "proposed"),
        ("Bo", "proposed"),
    ]
    assert not any(s in res.text for s in PLAN_SENTINELS)
    assert group["plan"]["notes"] is None and group["plan"]["clarification"] is None
    assert group["plan"]["session_date"] == PLANNED_DATE.isoformat()
    assert all(a["assumptions"] == [] for a in group["plan"]["activities"])
    for athlete in (ana, bo):
        (log,) = logs_for(world, athlete, permissions.ENDPOINT_PROPOSE)
        assert log.viewer_user_id == coach.user_id and log.category == "training"
        item = only_proposal(athlete)
        assert item["title"] == "Technique session" and item["status"] == "proposed"
        assert item["is_own"] is False and item["proposed_by_display_name"] == "Coach"
        assert not any(s in str(item) for s in PLAN_SENTINELS)
        # An athlete never learns who else received the proposal.
        other = "Bo" if athlete is ana else "Ana"
        assert other not in athlete.client.get(PROPOSALS).text
    with world.factory() as db:
        for row in db.scalars(select(PlannedSession)):
            assert not any(s in str(row.plan) for s in PLAN_SENTINELS)


def test_minor_proposal_needs_the_guardian_approved_grant_and_disappears_when_blocked(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = world.grant(teen, coach, "coach", ["training"], status="pending_guardian")
    assert propose(coach, [teen]).json() == NOT_FOUND
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    res = world.approve(parent, grant_id)
    assert res.status_code == 200, res.text
    assert propose(coach, [teen]).status_code == 201
    proposal = only_proposal(teen)
    # The guardian blocks the coach: the open proposal is no longer shown or answerable.
    assert parent.client.post(f"/api/v1/guardian/grants/{grant_id}/revoke").status_code == 200
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    res = teen.client.post(f"{PROPOSALS}/{proposal['id']}/accept", json={})
    assert res.json() == NOT_FOUND
    plans = teen.client.get(PLANS, params={"start": "2026-10-01", "end": "2026-10-31"}).json()
    assert plans == {"items": []}


# --- AC5.7: accept, decline, withdraw ------------------------------------------------------------


def test_accept_with_adjustments_logs_the_athletes_own_session(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    assert propose(coach, [athlete]).status_code == 201
    proposal = only_proposal(athlete)
    adjusted = make_session(
        [make_activity(duration_min=20)], duration_min=45, session_rpe=7, notes="my own note"
    )
    res = athlete.client.post(
        f"{PROPOSALS}/{proposal['id']}/accept",
        json={"adjustments": adjusted, "session_date": "2026-10-14"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["plan"]["status"] == "accepted"
    assert body["plan"]["decided_at"] is not None
    session = body["session"]
    assert body["plan"]["accepted_session_id"] == session["id"]
    assert session["session_date"] == "2026-10-14"
    assert session["duration_min"] == 45 and session["session_rpe"] == 7
    assert session["source"] == "reported"
    assert session["original_text"] == "Planned session: Technique session"
    assert session["notes"] == "my own note"
    # The estimate is computed as for any logged session: 45 min x RPE 7 = 315 AU.
    explain = athlete.client.get(f"/api/v1/load/sessions/{session['id']}").json()
    assert explain["estimate"]["session_rpe_load"] == 315.0
    with world.factory() as db:
        row = db.get(PlannedSession, uuid.UUID(proposal["id"]))
        assert row is not None and str(row.accepted_session_id) == session["id"]
        owner = db.get(Athlete, athlete.athlete_id)
        assert owner is not None
    listed = athlete.client.get("/api/v1/sessions").json()
    assert [s["id"] for s in listed["items"]] == [session["id"]]
    assert coach.client.get("/api/v1/sessions").json()["total"] == 0
    # Answered: no second accept, no decline, no longer an open proposal.
    for action in ("accept", "decline"):
        res = athlete.client.post(f"{PROPOSALS}/{proposal['id']}/{action}", json={})
        assert res.status_code == 409
        assert res.json()["detail"]["code"] == "invalid_plan_state"
    assert athlete.client.get(PROPOSALS).json() == {"items": []}


def test_accept_as_planned_uses_the_stored_plan_and_planned_date(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    propose(coach, [athlete])
    proposal = only_proposal(athlete)
    res = athlete.client.post(
        f"{PROPOSALS}/{proposal['id']}/accept", json={"original_text": "Did the group session"}
    )
    assert res.status_code == 201, res.text
    session = res.json()["session"]
    assert session["session_date"] == PLANNED_DATE.isoformat()
    assert session["original_text"] == "Did the group session"
    assert session["notes"] is None
    # The stored plan carries the knowledge-base name, never the sender's words.
    assert [a["name_raw"] for a in session["activities"]] == ["Side-to-side groundstroke drill"]
    explain = athlete.client.get(f"/api/v1/load/sessions/{session['id']}").json()
    assert explain["estimate"]["session_rpe_load"] == 360.0  # 60 min x RPE 6


def test_decline_and_another_athletes_proposal(world: World) -> None:
    athlete = world.person("Athlete")
    stranger = world.person("Stranger")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    propose(coach, [athlete])
    proposal = only_proposal(athlete)
    for action in ("accept", "decline"):
        res = stranger.client.post(f"{PROPOSALS}/{proposal['id']}/{action}", json={})
        assert res.json() == NOT_FOUND
        res = coach.client.post(f"{PROPOSALS}/{proposal['id']}/{action}", json={})
        assert res.json() == NOT_FOUND
    res = athlete.client.post(f"{PROPOSALS}/{proposal['id']}/decline")
    assert res.status_code == 200 and res.json()["status"] == "declined"
    assert athlete.client.get(PROPOSALS).json() == {"items": []}
    res = athlete.client.post(f"{PROPOSALS}/{proposal['id']}/accept", json={})
    assert res.status_code == 409
    assert athlete.client.get("/api/v1/sessions").json()["total"] == 0


def test_withdraw_closes_open_proposals_only(world: World) -> None:
    ana = world.person("Ana")
    bo = world.person("Bo")
    coach = world.person("Coach")
    other_coach = world.person("Other")
    for athlete in (ana, bo):
        world.grant(athlete, coach, "coach", ["training"])
    group_id = propose(coach, [ana, bo]).json()["id"]
    accepted = only_proposal(ana)
    open_bo = only_proposal(bo)
    athlete_res = ana.client.post(f"{PROPOSALS}/{accepted['id']}/accept", json={})
    assert athlete_res.status_code == 201
    assert other_coach.client.post(f"{GROUPS}/{group_id}/withdraw").json() == NOT_FOUND
    assert ana.client.post(f"{GROUPS}/{group_id}/withdraw").json() == NOT_FOUND
    res = coach.client.post(f"{GROUPS}/{group_id}/withdraw")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["withdrawn_at"] is not None
    assert {r["display_name"]: r["status"] for r in body["recipients"]} == {
        "Ana": "accepted",
        "Bo": "withdrawn",
    }
    assert bo.client.get(PROPOSALS).json() == {"items": []}
    res = bo.client.post(f"{PROPOSALS}/{open_bo['id']}/accept", json={})
    assert res.status_code == 409
    again = coach.client.post(f"{GROUPS}/{group_id}/withdraw")
    assert again.status_code == 200 and again.json()["withdrawn_at"] == body["withdrawn_at"]
    # The accepted session stays the athlete's own.
    assert ana.client.get("/api/v1/sessions").json()["total"] == 1


def test_coach_sees_recipient_status_only_while_granted_and_each_view_is_logged(
    world: World,
) -> None:
    ana = world.person("Ana")
    bo = world.person("Bo")
    coach = world.person("Coach")
    world.grant(ana, coach, "coach", ["training"])
    bo_grant = world.grant(bo, coach, "coach", ["training"])
    group_id = propose(coach, [ana, bo]).json()["id"]
    bo_proposal = only_proposal(bo)
    bo.client.post(f"{PROPOSALS}/{bo_proposal['id']}/decline")
    res = bo.client.post(f"{GRANTS}/{bo_grant}/revoke")
    assert res.status_code == 200
    (group,) = coach.client.get(GROUPS).json()["items"]
    assert group["id"] == group_id
    by_athlete = {r["athlete_id"]: r for r in group["recipients"]}
    assert by_athlete[str(ana.athlete_id)]["status"] == "proposed"
    assert by_athlete[str(ana.athlete_id)]["display_name"] == "Ana"
    hidden = by_athlete[str(bo.athlete_id)]
    assert hidden["status"] is None and hidden["display_name"] is None
    assert hidden["decided_at"] is None
    assert len(logs_for(world, ana, "planning.groups")) == 1
    assert logs_for(world, bo, "planning.groups") == []
    assert other_groups_are_empty(world)


def other_groups_are_empty(world: World) -> bool:
    stranger = world.person("Stranger")
    return bool(stranger.client.get(GROUPS).json() == {"items": []})


# --- own plans -----------------------------------------------------------------------------------


def test_own_plans_are_listed_by_range_and_never_in_proposals(world: World) -> None:
    athlete = world.person("Athlete")
    res = athlete.client.post(
        PLANS,
        json={"title": "Recovery hit", "planned_date": "2026-10-15", "plan": plan_body()},
    )
    assert res.status_code == 201, res.text
    own = res.json()
    assert own["is_own"] is True and own["proposed_by_display_name"] is None
    assert own["status"] == "proposed" and own["plan"]["notes"] is None
    assert athlete.client.get(PROPOSALS).json() == {"items": []}
    window = {"start": "2026-10-01", "end": "2026-10-31"}
    assert [p["id"] for p in athlete.client.get(PLANS, params=window).json()["items"]] == [
        own["id"]
    ]
    empty = athlete.client.get(PLANS, params={"start": "2026-10-16", "end": "2026-10-31"})
    assert empty.json() == {"items": []}
    for params in (
        {"start": "2026-10-31", "end": "2026-10-01"},
        {"start": "2026-01-01", "end": "2026-12-31"},
    ):
        res = athlete.client.get(PLANS, params=params)
        assert res.status_code == 422 and res.json()["detail"]["code"] == "invalid_range"
    other = world.person("Other")
    assert other.client.get(PLANS, params=window).json() == {"items": []}
    res = other.client.post(f"{PROPOSALS}/{own['id']}/accept", json={})
    assert res.json() == NOT_FOUND
    res = athlete.client.post(f"{PROPOSALS}/{own['id']}/accept", json={})
    assert res.status_code == 201 and res.json()["plan"]["is_own"] is True


# --- AC5.8: planned vs actual --------------------------------------------------------------------


def _accepted_proposal(world: World, coach_categories: list[str]) -> tuple[Person, Person, str]:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", coach_categories)
    assert propose(coach, [athlete]).status_code == 201
    proposal = only_proposal(athlete)
    adjusted = make_session(
        [
            make_activity(duration_min=20),
            make_activity(name_raw="SENTINEL-UNMAPPED thing", canonical_id=None),
        ],
        duration_min=45,
        session_rpe=7,
        notes="SENTINEL-NOTE",
    )
    res = athlete.client.post(
        f"{PROPOSALS}/{proposal['id']}/accept",
        json={"adjustments": adjusted, "original_text": "SENTINEL-ORIGINAL"},
    )
    assert res.status_code == 201, res.text
    return athlete, coach, str(proposal["id"])


def test_comparison_equals_the_engine_for_the_owner(world: World, kb: KnowledgeBase) -> None:
    athlete, _, plan_id = _accepted_proposal(world, ["training"])
    res = athlete.client.get(f"{PROPOSALS}/{plan_id}/comparison")
    assert res.status_code == 200, res.text
    body = res.json()
    with world.factory() as db:
        row = db.get(PlannedSession, uuid.UUID(plan_id))
        assert row is not None
        plan = ParsedSession.model_validate(row.plan)
        session_id = row.accepted_session_id
    explain = athlete.client.get(f"/api/v1/load/sessions/{session_id}").json()
    expected = planned_vs_actual(plan, LoadEstimate.model_validate(explain["estimate"]), kb)
    assert body == expected.model_dump(mode="json")
    assert body["planned_session_rpe_load"] == 360.0
    assert body["actual_session_rpe_load"] == 315.0
    assert body["session_rpe_load_difference"] == -45.0
    assert body["label"] == "Estimated" and body["unit"] == "AU"
    assert body["planned_source"] == "reported" and body["actual_source"] == "reported"
    assert world.log_count() == 1  # only the proposal; the owner's own reads are not logged


def test_comparison_for_the_proposing_coach_needs_load_and_is_logged(world: World) -> None:
    athlete, coach, plan_id = _accepted_proposal(world, ["training"])
    stranger = world.person("Stranger")
    path = f"{PROPOSALS}/{plan_id}/comparison"
    assert coach.client.get(path).json() == NOT_FOUND  # training only: no load
    assert stranger.client.get(path).json() == NOT_FOUND
    assert logs_for(world, athlete, "planning.comparison") == []
    with world.factory() as db:
        grant = db.scalar(select(Grant).where(Grant.owner_athlete_id == athlete.athlete_id))
        assert grant is not None
        grant.categories = ["training", "load"]
        db.commit()
    res = coach.client.get(path)
    assert res.status_code == 200, res.text
    assert res.json() == athlete.client.get(path).json()
    (log,) = logs_for(world, athlete, "planning.comparison")
    assert log.viewer_user_id == coach.user_id and log.category == "load"
    # No athlete free text leaves through the comparison.
    assert not any(s in res.text for s in (*SENTINELS, "SENTINEL-UNMAPPED", "my own note"))
    keys: set[str] = set()
    collect_keys(res.json(), keys)
    assert not keys & {"notes", "original_text"}


def test_comparison_is_404_until_accepted(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training", "load"])
    propose(coach, [athlete])
    proposal = only_proposal(athlete)
    path = f"{PROPOSALS}/{proposal['id']}/comparison"
    assert athlete.client.get(path).json() == NOT_FOUND
    assert coach.client.get(path).json() == NOT_FOUND
    assert logs_for(world, athlete, "planning.comparison") == []  # a failed read logs nothing
    athlete.client.post(f"{PROPOSALS}/{proposal['id']}/decline")
    assert athlete.client.get(path).json() == NOT_FOUND
    assert athlete.client.get(f"{PROPOSALS}/{uuid.uuid4()}/comparison").json() == NOT_FOUND


# --- AC5.9: coach exception digest ---------------------------------------------------------------


def _session(person: Person, day: date, minutes: float, rpe: float = 6) -> None:
    payload = make_create_payload(
        original_text="SENTINEL-ORIGINAL",
        session_date=day.isoformat(),
        duration_min=minutes,
        session_rpe=rpe,
        notes="SENTINEL-NOTE",
        activities=[make_activity(duration_min=minutes / 2)],
    )
    assert person.client.post("/api/v1/sessions", json=payload).status_code == 201


def test_digest_inclusion_rules_text_and_logging(world: World) -> None:
    coach = world.person("Coach")
    parent = world.person("Parent")

    adult = world.person("Adult")  # load + digest, a big change vs the previous week: included
    _session(adult, WEEK - timedelta(days=6), 20, 3)
    seed_owner_data(adult)
    set_digest(world, world.grant(adult, coach, "coach", ["load"]))

    # Deliberate rule change (2026-10-11 Phase 5 review, product decision), not a weakened
    # test: the grant's `digest` option now applies to adults as well as minors, so an adult
    # whose load grant has `digest` off is excluded (it was included before).
    adult_no_digest = world.person("AdultNoDigest")
    _session(adult_no_digest, WEEK - timedelta(days=6), 20, 3)
    seed_owner_data(adult_no_digest)
    world.grant(adult_no_digest, coach, "coach", ["load"])

    training_only = world.person("TrainingOnly")  # no load: excluded, not logged
    seed_owner_data(training_only)
    world.grant(training_only, coach, "coach", ["training"])

    steady = world.person("Steady")  # load grant, 3 days logged, no baseline: no observation
    for offset in range(3):
        _session(steady, WEEK + timedelta(days=offset), 40)
    set_digest(world, world.grant(steady, coach, "physio", ["load"]))

    teen_no_digest = world.person("TeenNoDigest", MINOR_DOB)
    seed_owner_data(teen_no_digest)
    world.link(parent, teen_no_digest)
    world.grant(teen_no_digest, coach, "coach", ["load"], approver=parent)

    teen_digest = world.person("TeenDigest", MINOR_DOB)
    seed_owner_data(teen_digest)
    world.link(parent, teen_digest)
    set_digest(world, world.grant(teen_digest, coach, "coach", ["load"], approver=parent))

    teen_pending = world.person("TeenPending", MINOR_DOB)
    seed_owner_data(teen_pending)
    world.link(parent, teen_pending)
    set_digest(
        world, world.grant(teen_pending, coach, "coach", ["load"], status="pending_guardian")
    )

    res = coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["start"] == WEEK.isoformat() and body["end"] == "2026-10-11"
    assert body["threshold_pct"] == 30.0
    included = {item["display_name"] for item in body["items"]}
    assert included == {"Adult", "TeenDigest"}
    ids = [item["athlete_id"] for item in body["items"]]
    assert ids == sorted(ids)  # the engine's order (by id), never a ranking
    for item in body["items"]:
        entry = item["entry"]
        assert entry["athlete_ref"] == item["athlete_id"]
        assert entry["label"] == "Estimated" and entry["unit"] == "AU"
        for observation in entry["observations"]:
            assert find_violations(observation["text"]) == [], observation["text"]
    adult_entry = next(i for i in body["items"] if i["display_name"] == "Adult")["entry"]
    codes = {o["code"] for o in adult_entry["observations"]}
    assert "region_above_previous_week" in codes and "few_days_logged" in codes
    assert not any(s in res.text for s in SENTINELS)
    # Logged for every athlete whose week was read (incl. the one without observations).
    for person, expected in (
        (adult, 1),
        (steady, 1),
        (teen_digest, 1),
        (training_only, 0),
        (adult_no_digest, 0),
        (teen_no_digest, 0),
        (teen_pending, 0),
    ):
        logs = logs_for(world, person, "coach.digest")
        assert len(logs) == expected, person.name
        assert all(log.category == "load" and log.viewer_user_id == coach.user_id for log in logs)
    # Someone nobody granted anything gets an empty digest.
    assert (
        world.person("Lonely")
        .client.get(DIGEST, params={"start": WEEK.isoformat()})
        .json()["items"]
        == []
    )
    assert coach.client.get(DIGEST).status_code == 422


# --- T1 follow-up (a): load-only shares drop the athlete's words ---------------------------------


def test_shared_weekly_replaces_unmapped_names(world: World) -> None:
    owner = world.person("Owner")
    payload = make_create_payload(
        session_date="2026-10-06",
        activities=[
            make_activity(),
            make_activity(name_raw="SENTINEL-UNMAPPED", canonical_id=None),
        ],
    )
    assert owner.client.post("/api/v1/sessions", json=payload).status_code == 201
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ["load", "training"])
    own = owner.client.get("/api/v1/load/weekly", params={"start": WEEK.isoformat()}).json()
    res = coach.client.get(
        f"{SHARED}/{owner.athlete_id}/load/weekly", params={"start": WEEK.isoformat()}
    )
    shared = res.json()
    assert [u["name_raw"] for u in own["unmapped"]] == ["SENTINEL-UNMAPPED"]
    assert [u["name_raw"] for u in shared["unmapped"]] == ["Unrecognised activity"]
    assert "SENTINEL-UNMAPPED" not in res.text
    assert shared["unmapped"][0]["reason_code"] == own["unmapped"][0]["reason_code"]
    own["sessions"] = [{**ref, "canonical_ids": []} for ref in own["sessions"]]
    # 2026-12-02: day states, coverage and the tennis counts are in the owner's own view only.
    assert_no_own_view_fields(shared)
    own = without_own_view_fields(own)
    assert {k: v for k, v in shared.items() if k != "unmapped"} == {
        k: v for k, v in own.items() if k != "unmapped"
    }


# --- T1 follow-up (b): guardian-role grants end at 18 --------------------------------------------


def test_guardian_role_grant_ends_at_18_and_the_parent_can_be_granted_again(
    world: World, clock: Clock
) -> None:
    dob = date(2008, 10, 20)
    teen = world.person("Teen", dob)
    parent = world.person("Parent")
    world.link(parent, teen)
    grant_id = world.grant(teen, parent, "guardian", ["training"])
    seed_owner_data(teen)
    clock.now = permissions.adult_from(Athlete(date_of_birth=dob, timezone="UTC")) - timedelta(
        seconds=1
    )
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").status_code == 200
    clock.now = clock.now + timedelta(seconds=1)
    assert parent.client.get(f"{SHARED}/{teen.athlete_id}/sessions").json() == NOT_FOUND
    (grant,) = teen.client.get(GRANTS).json()["items"]
    assert grant["id"] == str(grant_id)
    assert grant["status"] == "expired" and grant["ended_reason"] == "turned_18"
    assert teen.client.get("/api/v1/sharing/summary").json()["shared_with_count"] == 0
    # Ended, so it no longer blocks a new, explicit grant to the same (adult) person.
    res = teen.client.post(
        GRANTS,
        json={
            "grantee_email": parent.email,
            "role": "coach",
            "categories": ["training"],
            "purpose": "Family",
            "ends_at": (clock.now + timedelta(days=30)).isoformat(),
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "pending_acceptance" and res.json()["ended_reason"] is None
    world.accept(parent, res.json()["id"])
    assert teen.client.get(GRANTS).json()["items"][0]["status"] == "active"


def test_ended_at_18_is_pure_and_only_for_guardian_grants_made_while_minor() -> None:
    owner = Athlete(date_of_birth=date(2008, 10, 20), timezone="UTC")
    turned = permissions.adult_from(owner)

    def grant(role: str, created: Any, ends: Any = None, status: str = "active") -> Grant:
        return Grant(
            role=role,
            status=status,
            created_at=created,
            ends_at=ends or turned + timedelta(days=30),
        )

    before = turned - timedelta(days=5)
    assert permissions.ended_at_18(grant("guardian", before), owner, turned)
    assert not permissions.ended_at_18(grant("guardian", before), owner, turned - timedelta(1))
    assert not permissions.ended_at_18(grant("coach", before), owner, turned)
    assert not permissions.ended_at_18(grant("guardian", turned), owner, turned + timedelta(1))
    assert permissions.grant_ended_reason(grant("guardian", before), owner, turned) == "turned_18"
    revoked = grant("guardian", before, status="revoked")
    assert permissions.grant_ended_reason(revoked, owner, turned) is None
    expired_first = grant("guardian", before, ends=turned - timedelta(days=1))
    assert permissions.grant_ended_reason(expired_first, owner, turned) is None
    assert not permissions.is_live(grant("guardian", before), owner, turned)
    assert permissions.is_live(grant("coach", before), owner, turned)


# --- T1 follow-up (c): redeem is rate limited ----------------------------------------------------


class IpHolder:
    def __init__(self) -> None:
        self.ip: str | None = "203.0.113.1"

    def __call__(self) -> str | None:
        return self.ip


def test_redeem_is_rate_limited_per_user(world: World) -> None:
    holder = IpHolder()
    world.app.dependency_overrides[get_client_ip] = holder
    parent = world.person("Parent")
    for attempt in range(10):
        holder.ip = f"203.0.113.{attempt + 1}"
        assert parent.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404
    holder.ip = "198.51.100.7"  # a fresh IP: the per-user bucket is full
    teen = world.person("Teen", MINOR_DOB)
    code = teen.client.post(INVITES).json()["code"]
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 429
    assert res.json()["detail"] == {
        "code": "rate_limited",
        "message": "Too many attempts. Please try again later.",
    }
    assert int(res.headers["Retry-After"]) >= 1
    with world.factory() as db:  # the code was not consumed
        assert db.scalar(select(GuardianInvite.redeemed_at)) is None
    holder.ip = None  # unknown IP: the per-user bucket still applies
    assert parent.client.post(REDEEM, json={"code": code}).status_code == 429
    other = world.person("OtherAdult")
    assert other.client.post(REDEEM, json={"code": code}).status_code == 201


def test_redeem_is_rate_limited_per_ip(world: World) -> None:
    holder = IpHolder()
    world.app.dependency_overrides[get_client_ip] = holder
    adults = [world.person(f"Adult{i}") for i in range(11)]
    for adult in adults[:10]:
        assert adult.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404
    res = adults[10].client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"})
    assert res.status_code == 429 and res.json()["detail"]["code"] == "rate_limited"
    holder.ip = "198.51.100.8"
    assert adults[10].client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404


def test_redeem_rate_limit_applies_before_the_age_check(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    for _ in range(10):
        res = teen.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"})
        assert res.json()["detail"]["code"] == "guardian_must_be_adult"
    assert teen.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 429


# --- T1 follow-up (d): at most 2 guardians per minor ---------------------------------------------


def test_a_minor_has_at_most_two_guardians_linked_or_waiting(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    first = world.person("First")
    second = world.person("Second")
    third = world.person("Third")
    world.link(first, teen)  # active
    code = teen.client.post(INVITES).json()["code"]
    res = second.client.post(REDEEM, json={"code": code})
    assert res.status_code == 201  # pending acceptance counts too
    code = teen.client.post(INVITES).json()["code"]
    res = third.client.post(REDEEM, json={"code": code})
    assert res.status_code == 409
    detail = res.json()["detail"]
    assert detail["code"] == "guardian_limit"
    assert find_violations(detail["message"]) == []
    # The code stays usable once the minor removes a link (cancelled links do not count).
    link_id = res_link_id(teen, "Second")
    assert teen.client.post(f"/api/v1/sharing/guardian-links/{link_id}/cancel").status_code == 200
    assert third.client.post(REDEEM, json={"code": code}).status_code == 201


def res_link_id(minor: Person, guardian_name: str) -> str:
    links = minor.client.get("/api/v1/sharing/guardian-links").json()["items"]
    return str(next(link["id"] for link in links if link["guardian_display_name"] == guardian_name))


def test_links_ended_at_18_or_cancelled_do_not_count(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    world.link(world.person("Gone1"), teen, status="cancelled")
    world.link(world.person("Gone2"), teen, status="ended")
    world.link(world.person("Live"), teen)
    code = teen.client.post(INVITES).json()["code"]
    assert world.person("New").client.post(REDEEM, json={"code": code}).status_code == 201


# --- AC5.6: still no messaging; planning carries no free text ------------------------------------


def test_planning_adds_no_messaging_route_or_free_text_field(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    for path in spec["paths"]:
        for word in ("message", "comment", "chat", "inbox", "conversation", "note"):
            assert word not in path.lower(), path
    schemas = spec["components"]["schemas"]
    for name in ("GroupPlanCreate", "PlanCreate"):
        properties = set(schemas[name]["properties"])
        assert properties == {"title", "planned_date", "plan"} | (
            {"athlete_ids"} if name == "GroupPlanCreate" else set()
        ), name
    recipient = set(schemas["GroupRecipientOut"]["properties"])
    assert recipient == {"planned_session_id", "athlete_id", "display_name", "status", "decided_at"}


def test_planning_logs_carry_ids_only(world: World, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        athlete = world.person("Athlete")
        coach = world.person("Coach")
        world.grant(athlete, coach, "coach", ["training", "load"])
        group_id = propose(coach, [athlete]).json()["id"]
        proposal = only_proposal(athlete)
        athlete.client.post(
            f"{PROPOSALS}/{proposal['id']}/accept", json={"original_text": "SENTINEL-ORIGINAL"}
        )
        coach.client.get(f"{PROPOSALS}/{proposal['id']}/comparison")
        coach.client.get(GROUPS)
        coach.client.post(f"{GROUPS}/{group_id}/withdraw")
        coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    text = caplog.text
    assert "group plan created" in text and "plan accepted" in text
    for secret in ("Technique session", "Athlete", "Coach", athlete.email, coach.email,
                   "SENTINEL-ORIGINAL", *PLAN_SENTINELS):  # fmt: skip
        assert secret not in text, secret
