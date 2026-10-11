"""Phase 5 T5: adversarial edge cases for planning (AC5.6-AC5.8; docs/API.md "Planning (Phase
5)"; docs/PROGRESS.md Decisions 2026-10-11 item 9 and the T3 entry).

Covers what `test_planning_api.py` and `test_planning_safeguarding.py` do not: mixed
recipient lists with ids of the wrong kind or malformed ids, answering twice (accept/accept,
accept/decline, decline/decline) on proposals and own plans, a declined or withdrawn proposal
everywhere it can appear (athlete lists, guardian view, comparison), the comparison's log row
being rolled back when it ends in a 404, and the plan as a channel: no athlete text in any
stored plan, and no coach words through structured plan fields other than the title.

The clock is injected (`Clock`); people and rows come from the permission-core harness.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.db.models import (
    AccessLogEntry,
    GroupPlan,
    LoadEstimateRow,
    PlannedSession,
    TrainingSession,
)
from tests.conftest import collect_strings, make_activity, make_session
from tests.test_permissions import (
    ADULT_DOB,
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    Clock,
    Person,
    World,
)
from tests.test_planning_api import (
    GROUPS,
    PLANNED_DATE,
    PLANS,
    PROPOSALS,
    counts,
    group_body,
    only_proposal,
    propose,
)

GUARDIAN_MINORS = "/api/v1/guardian/minors"
RANGE = {"start": "2026-10-01", "end": "2026-10-31"}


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


def row_counts(world: World) -> tuple[int, int, int]:
    """(sessions, load_estimates, access_log) rows."""
    with world.factory() as db:
        return (
            db.scalar(select(func.count()).select_from(TrainingSession)) or 0,
            db.scalar(select(func.count()).select_from(LoadEstimateRow)) or 0,
            db.scalar(select(func.count()).select_from(AccessLogEntry)) or 0,
        )


def plan_status(world: World, plan_id: str) -> tuple[str, Any]:
    with world.factory() as db:
        row = db.get(PlannedSession, uuid.UUID(plan_id))
        assert row is not None
        return row.status, row.accepted_session_id


# --- mixed recipient lists --------------------------------------------------------------------


@pytest.mark.parametrize("intruder", ["random_uuid", "user_id_of_eligible", "cancelled_backing"])
@pytest.mark.parametrize("position", ["first", "last"])
def test_one_unknown_or_unbacked_recipient_makes_the_whole_group_404(
    world: World, intruder: str, position: str
) -> None:
    """Eligible athletes plus one id that is unknown, the right person by the wrong kind of id
    (their user id), or a minor whose approving guardian's link was cancelled: 404 with the
    body of an unknown id, and nothing stored or logged."""
    ana = world.person("Ana")
    bo = world.person("Bo")
    coach = world.person("Coach")
    for athlete in (ana, bo):
        world.grant(athlete, coach, "coach", ["training"])
    if intruder == "random_uuid":
        extra = str(uuid.uuid4())
    elif intruder == "user_id_of_eligible":
        extra = str(bo.user_id)
    else:
        teen = world.person("Teen", MINOR_DOB)
        guardian = world.person("Guardian")
        world.link(guardian, teen, status="cancelled")
        world.grant(teen, coach, "coach", ["training"], approver=guardian)
        extra = str(teen.athlete_id)
    ids = [str(ana.athlete_id)] + (
        [] if intruder == "user_id_of_eligible" else [str(bo.athlete_id)]
    )
    ids = [extra, *ids] if position == "first" else [*ids, extra]
    res = coach.client.post(GROUPS, json=group_body([], athlete_ids=ids))
    assert res.status_code == 404 and res.json() == NOT_FOUND
    assert counts(world) == (0, 0, 0)
    assert ana.client.get("/api/v1/planning/proposals").json() == {"items": []}


@pytest.mark.parametrize("bad", ["not-a-uuid", "", "123", None, 7])
def test_a_malformed_recipient_id_is_422_and_stores_nothing(world: World, bad: Any) -> None:
    ana = world.person("Ana")
    coach = world.person("Coach")
    world.grant(ana, coach, "coach", ["training"])
    res = coach.client.post(GROUPS, json=group_body([], athlete_ids=[str(ana.athlete_id), bad]))
    assert res.status_code == 422
    assert counts(world) == (0, 0, 0)


# --- answering twice --------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["proposal", "own_plan"])
def test_second_answer_is_409_and_creates_nothing(world: World, kind: str) -> None:
    """After an accept, a second accept or a decline is `409 invalid_plan_state`: exactly one
    session and one estimate exist, and the plan keeps its first answer and session link."""
    athlete = world.person("Athlete")
    if kind == "proposal":
        coach = world.person("Coach")
        world.grant(athlete, coach, "coach", ["training"])
        assert propose(coach, [athlete]).status_code == 201
        plan_id = str(only_proposal(athlete)["id"])
    else:
        res = athlete.client.post(
            PLANS,
            json={"title": "Own", "planned_date": PLANNED_DATE.isoformat(), "plan": make_session()},
        )
        plan_id = str(res.json()["id"])
    res = athlete.client.post(f"{PROPOSALS}/{plan_id}/accept", json={})
    assert res.status_code == 201, res.text
    first_session = res.json()["session"]["id"]
    after_first = row_counts(world)
    assert after_first[:2] == (1, 1)
    for action, body in (
        ("accept", {}),
        ("accept", {"session_date": "2026-10-20"}),
        ("decline", None),
    ):
        res = athlete.client.post(f"{PROPOSALS}/{plan_id}/{action}", json=body)
        assert res.status_code == 409, (action, res.text)
        assert res.json()["detail"]["code"] == "invalid_plan_state"
    assert row_counts(world) == after_first
    status, linked = plan_status(world, plan_id)
    assert status == "accepted" and str(linked) == first_session


def test_a_declined_proposal_is_closed_everywhere(world: World) -> None:
    """Declined: not in the open list, listed under plans as declined, a second decline or an
    accept is 409, no comparison for anyone, and the minor's guardian sees `declined`."""
    teen = world.person("Teen", MINOR_DOB)
    guardian = world.person("Guardian")
    coach = world.person("Coach")
    world.link(guardian, teen)
    world.grant(teen, coach, "coach", ["training", "load"], approver=guardian)
    assert propose(coach, [teen]).status_code == 201
    plan_id = str(only_proposal(teen)["id"])
    assert teen.client.post(f"{PROPOSALS}/{plan_id}/decline").status_code == 200
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    (listed,) = teen.client.get(PLANS, params=RANGE).json()["items"]
    assert listed["id"] == plan_id and listed["status"] == "declined"
    for action, body in (("decline", None), ("accept", {})):
        res = teen.client.post(f"{PROPOSALS}/{plan_id}/{action}", json=body)
        assert res.status_code == 409
    for viewer in (teen, coach):
        assert viewer.client.get(f"{PROPOSALS}/{plan_id}/comparison").json() == NOT_FOUND
    (seen,) = guardian.client.get(f"{GUARDIAN_MINORS}/{teen.athlete_id}/proposals").json()["items"]
    assert seen["id"] == plan_id and seen["status"] == "declined"
    assert row_counts(world)[0] == 0


def test_a_withdrawn_proposal_leaves_the_minors_open_list_but_stays_in_the_guardian_view(
    world: World,
) -> None:
    """Withdrawn: gone from the minor's open proposals, unanswerable (409), still listed in the
    minor's dated plans as `withdrawn` (docs/API.md: any status), and still in the guardian's
    copy as `withdrawn` (the guardian sees everything that was sent)."""
    teen = world.person("Teen", MINOR_DOB)
    guardian = world.person("Guardian")
    coach = world.person("Coach")
    world.link(guardian, teen)
    world.grant(teen, coach, "coach", ["training"], approver=guardian)
    group_id = propose(coach, [teen]).json()["id"]
    plan_id = str(only_proposal(teen)["id"])
    assert coach.client.post(f"{GROUPS}/{group_id}/withdraw").status_code == 200
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    for action, body in (("accept", {}), ("decline", None)):
        res = teen.client.post(f"{PROPOSALS}/{plan_id}/{action}", json=body)
        assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_plan_state"
    (listed,) = teen.client.get(PLANS, params=RANGE).json()["items"]
    assert listed["status"] == "withdrawn"
    (seen,) = guardian.client.get(f"{GUARDIAN_MINORS}/{teen.athlete_id}/proposals").json()["items"]
    assert seen["id"] == plan_id and seen["status"] == "withdrawn"
    assert seen["title"] == "Technique session"
    assert row_counts(world)[0] == 0


# --- comparison: a 404 after the gate leaves no log row ---------------------------------------


def test_comparison_404_after_authorisation_commits_no_log_row(world: World) -> None:
    """The proposing coach holds `load`, so `authorize` passes and stages a log row, but the
    plan is still open (or its session was deleted): the 404 must not leave that row behind."""
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training", "load"])
    assert propose(coach, [athlete]).status_code == 201
    plan_id = str(only_proposal(athlete)["id"])
    before = row_counts(world)[2]
    assert coach.client.get(f"{PROPOSALS}/{plan_id}/comparison").json() == NOT_FOUND
    assert row_counts(world)[2] == before

    res = athlete.client.post(f"{PROPOSALS}/{plan_id}/accept", json={})
    session_id = res.json()["session"]["id"]
    assert coach.client.get(f"{PROPOSALS}/{plan_id}/comparison").status_code == 200
    assert row_counts(world)[2] == before + 1
    assert athlete.client.delete(f"/api/v1/sessions/{session_id}").status_code == 204
    for viewer in (coach, athlete):
        assert viewer.client.get(f"{PROPOSALS}/{plan_id}/comparison").json() == NOT_FOUND
    assert row_counts(world)[2] == before + 1


# --- the plan is not a channel ----------------------------------------------------------------


def test_no_stored_plan_ever_contains_athlete_text(world: World) -> None:
    """An athlete accepting with their own words (adjusted names, notes, assumptions, text)
    changes nothing in the coach's group plan or the stored proposal copy."""
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training", "load"])
    assert propose(coach, [athlete]).status_code == 201
    plan_id = str(only_proposal(athlete)["id"])
    adjusted = make_session(
        [make_activity(name_raw="ZQXNAME", duration_min=25, assumptions=["ZQXASSUME"])],
        duration_min=50,
        session_rpe=7,
        notes="ZQXNOTE",
    )
    res = athlete.client.post(
        f"{PROPOSALS}/{plan_id}/accept",
        json={"adjustments": adjusted, "original_text": "ZQXTEXT"},
    )
    assert res.status_code == 201
    with world.factory() as db:
        stored = [str(row.plan) + row.title for row in db.scalars(select(PlannedSession))]
        stored += [str(row.plan) + row.title for row in db.scalars(select(GroupPlan))]
    assert stored and not any("zqx" in text.lower() for text in stored)
    for text in (
        coach.client.get(GROUPS).text,
        coach.client.get(f"{PROPOSALS}/{plan_id}/comparison").text,
    ):
        assert "zqx" not in text.lower()


@pytest.mark.parametrize("owner_kind", ["adult", "minor"])
def test_structured_plan_fields_carry_no_words_from_the_proposer(
    world: World, owner_kind: str
) -> None:
    """Planning is not a free-text channel (decision 5, AC5.6): the title is the only words a
    coach writes, and it passes the language checker. `count_unit` (1-40 characters of any
    text) and a `canonical_id` that is not a knowledge-base entry (any `[a-z0-9_]+`, 80
    characters) are words too: the athlete, and a minor's guardian, must not receive them as
    sent."""
    athlete = world.person("Athlete", MINOR_DOB if owner_kind == "minor" else ADULT_DOB)
    coach = world.person("Coach")
    guardian: Person | None = None
    if owner_kind == "minor":
        guardian = world.person("Guardian")
        world.link(guardian, athlete)
        world.grant(athlete, coach, "coach", ["training"], approver=guardian)
    else:
        world.grant(athlete, coach, "coach", ["training"])
    plan = make_session(
        [
            make_activity(duration_min=20, count=30, count_unit="zqx text me after practice"),
            make_activity(canonical_id="zqx_meet_me_at_the_park_alone", duration_min=10),
        ]
    )
    res = coach.client.post(GROUPS, json=group_body([athlete], plan=plan))
    assert res.status_code == 201, res.text
    responses = {
        "proposals": athlete.client.get(PROPOSALS),
        "plans": athlete.client.get(PLANS, params=RANGE),
    }
    if guardian is not None:
        url = f"{GUARDIAN_MINORS}/{athlete.athlete_id}/proposals"
        responses["guardian"] = guardian.client.get(url)
    leaking: list[tuple[str, str, str]] = []
    for name, res in responses.items():
        assert res.status_code == 200
        found: list[tuple[str, str]] = []
        collect_strings(res.json(), found)
        leaking += [(name, path, value) for path, value in found if "zqx" in value.lower()]
    assert leaking == []
