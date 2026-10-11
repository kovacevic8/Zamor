"""Phase 5 T5 fixes: structured fields that can carry words (B1 shared reads, B2 plan storage)
and the decisions on the adversarial tests' open questions (docs/PROGRESS.md Decisions,
Phase 5 T3 entry; docs/API.md "Shared reads", "Planning (Phase 5)", "Guardian links").

- B1: a grantee never receives an unknown `canonical_id`, the engine's `unmapped[].reason` text
  (it quotes the id) or a `count_unit` outside the allowlist; the owner's own data is unchanged.
- B2: a stored plan (group proposal or own plan) carries no unknown id and only allowed units.
- Decision 2: cancelling a guardian link clears that guardian's approvals; a re-linked
  guardian must approve again.
- Decision 3: a `family` grant is never effective on a minor's account, even with an approval.
- Decision 4: a grant row with an unknown stored role or status is inactive everywhere and is
  listed to the owner (status `revoked`, `role` null when unknown) instead of a 500.
"""

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core import permissions
from app.core.redaction import (
    COUNT_UNIT_FALLBACK,
    UNMAPPED_REASON_TEXT,
    allowed_count_unit,
    known_canonical_id,
)
from app.core.sharing import DataCategory
from app.db.models import Athlete, Grant, PlannedSession
from app.knowledge.models import KnowledgeBase
from tests.conftest import make_activity, make_create_payload, make_session
from tests.test_permissions import (
    ACCESS_LOG,
    ENDPOINTS,
    GRANTS,
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    SHARED,
    SUMMARY,
    WEEK,
    Clock,
    Person,
    World,
    shared_get,
)
from tests.test_planning_api import GROUPS, PLANS, PROPOSALS, only_proposal

ALL = ["training", "load", "wellness", "soreness", "matches"]
WORDS = "zqx"
UNKNOWN_ID = "zqx_meet_at_the_park"
LINK_CANCEL_BY_GUARDIAN = "/api/v1/guardian/links/{id}/cancel"
LINK_CANCEL_BY_MINOR = "/api/v1/sharing/guardian-links/{id}/cancel"
GUARDIAN_GRANTS = "/api/v1/guardian/grants"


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


def stored_grant(world: World, grant_id: uuid.UUID) -> Grant:
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        db.expunge(grant)
        return grant


def log_session(owner: Person, activities: list[dict[str, Any]]) -> str:
    res = owner.client.post(
        "/api/v1/sessions",
        json=make_create_payload(session_date="2026-10-06", activities=activities),
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


# --- the allowlist (pure) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        ("serves", "serves"),
        ("Serve", "serve"),
        ("  SPRINTS ", "sprints"),
        ("reps", "reps"),
        ("smashes", "smashes"),
        ("count", COUNT_UNIT_FALLBACK),
        ("reps of 400m", COUNT_UNIT_FALLBACK),
        ("zqx call me after practice", COUNT_UNIT_FALLBACK),
        (None, None),
    ],
)
def test_allowed_count_unit(unit: str | None, expected: str | None) -> None:
    assert allowed_count_unit(unit) == expected


def test_known_canonical_id(kb: KnowledgeBase) -> None:
    assert known_canonical_id("tennis_side_to_side_drill", kb) == "tennis_side_to_side_drill"
    assert known_canonical_id(UNKNOWN_ID, kb) is None
    assert known_canonical_id(None, kb) is None


# --- B1: shared reads ---------------------------------------------------------------------------


def test_shared_session_restricts_units_and_unknown_ids_owner_sees_them(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    session_id = log_session(
        owner,
        [
            make_activity(duration_min=20, count=40, count_unit="Serves"),
            make_activity(duration_min=20, count=5, count_unit="zqx call me after practice"),
            make_activity(canonical_id=UNKNOWN_ID, duration_min=10),
        ],
    )
    res = shared_get(coach, owner.athlete_id, DataCategory.TRAINING)
    assert res.status_code == 200
    activities = res.json()["items"][0]["activities"]
    assert [a["count_unit"] for a in activities] == ["serves", COUNT_UNIT_FALLBACK, None]
    assert [a["count"] for a in activities] == [40, 5, None]
    assert [a["canonical_id"] for a in activities] == [
        "tennis_side_to_side_drill",
        "tennis_side_to_side_drill",
        None,
    ]
    assert WORDS not in res.text.lower()

    own = owner.client.get(f"/api/v1/sessions/{session_id}").json()["activities"]
    assert [a["count_unit"] for a in own] == ["Serves", "zqx call me after practice", None]
    assert own[2]["canonical_id"] == UNKNOWN_ID


def test_shared_weekly_unmapped_reason_is_fixed_text_owner_keeps_engine_text(
    world: World,
) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    log_session(owner, [make_activity(canonical_id=UNKNOWN_ID, duration_min=10)])

    shared = shared_get(coach, owner.athlete_id, DataCategory.LOAD)
    assert shared.status_code == 200
    [item] = shared.json()["unmapped"]
    assert item["reason_code"] == "unknown_id"
    assert item["reason"] == UNMAPPED_REASON_TEXT["unknown_id"] == "not a known activity"
    assert WORDS not in shared.text.lower()

    own = owner.client.get("/api/v1/load/weekly", params={"start": WEEK.isoformat()}).json()
    assert UNKNOWN_ID in own["unmapped"][0]["reason"]


def test_no_shared_endpoint_carries_the_words(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    log_session(
        owner,
        [
            make_activity(canonical_id=UNKNOWN_ID, duration_min=10),
            make_activity(duration_min=20, count=3, count_unit="zqx text me"),
        ],
    )
    for category in ENDPOINTS:
        res = shared_get(coach, owner.athlete_id, category)
        assert res.status_code == 200
        assert WORDS not in res.text.lower(), category


# --- B2: plan storage ---------------------------------------------------------------------------


def test_own_plan_storage_restricts_units_and_unknown_ids(world: World) -> None:
    athlete = world.person("Athlete")
    plan = make_session(
        [
            make_activity(duration_min=20, count=30, count_unit="Serves"),
            make_activity(duration_min=20, count=30, count_unit="zqx text me"),
            make_activity(canonical_id=UNKNOWN_ID, duration_min=10),
        ]
    )
    res = athlete.client.post(
        PLANS, json={"title": "Serve block", "planned_date": "2026-10-13", "plan": plan}
    )
    assert res.status_code == 201, res.text
    activities = res.json()["plan"]["activities"]
    assert [a["count_unit"] for a in activities] == ["serves", COUNT_UNIT_FALLBACK, None]
    assert [a["canonical_id"] for a in activities] == [
        "tennis_side_to_side_drill",
        "tennis_side_to_side_drill",
        None,
    ]
    assert activities[2]["name_raw"] == "Activity"
    assert WORDS not in res.text.lower()


def test_group_proposal_storage_restricts_units_and_unknown_ids(world: World) -> None:
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ["training"])
    plan = make_session(
        [
            make_activity(duration_min=20, count=12, count_unit="sprint"),
            make_activity(canonical_id=UNKNOWN_ID, duration_min=10),
        ]
    )
    body = {
        "title": "Tuesday group",
        "planned_date": "2026-10-13",
        "plan": plan,
        "athlete_ids": [str(athlete.athlete_id)],
    }
    res = coach.client.post(GROUPS, json=body)
    assert res.status_code == 201, res.text
    for activities in (
        res.json()["plan"]["activities"],
        only_proposal(athlete)["plan"]["activities"],
    ):
        assert [a["count_unit"] for a in activities] == ["sprint", None]
        assert [a["canonical_id"] for a in activities] == ["tennis_side_to_side_drill", None]
        assert activities[1]["name_raw"] == "Activity"


def test_coach_comparison_of_a_legacy_plan_carries_no_quoted_id(world: World) -> None:
    """Defence in depth: a plan stored before B2 with an unknown id still reaches the coach's
    comparison only as the fixed reason text."""
    athlete = world.person("Athlete")
    coach = world.person("Coach")
    world.grant(athlete, coach, "coach", ALL)
    body = {
        "title": "Tuesday group",
        "planned_date": "2026-10-06",
        "plan": make_session([make_activity(duration_min=20)], duration_min=20, session_rpe=5),
        "athlete_ids": [str(athlete.athlete_id)],
    }
    assert coach.client.post(GROUPS, json=body).status_code == 201
    plan_id = only_proposal(athlete)["id"]
    assert athlete.client.post(f"{PROPOSALS}/{plan_id}/accept", json={}).status_code == 201
    with world.factory() as db:
        row = db.get(PlannedSession, uuid.UUID(plan_id))
        assert row is not None
        legacy = dict(row.plan)
        legacy["activities"] = [
            *legacy["activities"],
            make_activity(name_raw="Activity", canonical_id=UNKNOWN_ID, duration_min=10),
        ]
        row.plan = legacy
        db.commit()
    res = coach.client.get(f"{PROPOSALS}/{plan_id}/comparison")
    assert res.status_code == 200, res.text
    [item] = res.json()["planned_regional"]["unmapped"]
    assert item["reason"] == "not a known activity" and item["name_raw"] == "Activity"
    assert WORDS not in res.text.lower()


# --- decision 2: cancelling a link clears that guardian's approvals ---------------------------


@pytest.mark.parametrize("canceller", ["guardian", "minor"])
def test_cancelled_link_clears_approvals_and_a_relinked_guardian_must_approve_again(
    world: World, canceller: str
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    guardian = world.person("Guardian")
    other_guardian = world.person("OtherGuardian")
    coach = world.person("Coach")
    physio = world.person("Physio")
    link_id = world.link(guardian, teen)
    world.link(other_guardian, teen)
    grant_id = world.grant(teen, coach, "coach", ["training"], approver=guardian)
    other_id = world.grant(teen, physio, "physio", ["training"], approver=other_guardian)
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200

    if canceller == "guardian":
        res = guardian.client.post(LINK_CANCEL_BY_GUARDIAN.format(id=link_id))
    else:
        res = teen.client.post(LINK_CANCEL_BY_MINOR.format(id=link_id))
    assert res.status_code == 200, res.text

    grant = stored_grant(world, grant_id)
    assert grant.status == "pending_guardian"
    assert grant.guardian_approved_by_user_id is None and grant.guardian_approved_at is None
    other = stored_grant(world, other_id)  # another guardian's approval is untouched
    assert other.status == "active" and other.guardian_approved_by_user_id == other_guardian.user_id
    assert shared_get(physio, teen.athlete_id, DataCategory.TRAINING).status_code == 200

    world.link(guardian, teen)  # re-linked (and active): the old approval does not revive
    res = shared_get(coach, teen.athlete_id, DataCategory.TRAINING)
    assert res.status_code == 404 and res.json() == NOT_FOUND
    statuses = {g["id"]: g["status"] for g in teen.client.get(GRANTS).json()["items"]}
    assert statuses[str(grant_id)] == "pending_guardian"

    res = guardian.client.post(f"{GUARDIAN_GRANTS}/{grant_id}/approve")
    assert res.status_code == 200, res.text
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200


def test_a_revoked_grant_keeps_its_record_when_the_approvers_link_is_cancelled(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    guardian = world.person("Guardian")
    coach = world.person("Coach")
    link_id = world.link(guardian, teen)
    grant_id = world.grant(teen, coach, "coach", ["training"], status="revoked", approver=guardian)
    assert guardian.client.post(LINK_CANCEL_BY_GUARDIAN.format(id=link_id)).status_code == 200
    grant = stored_grant(world, grant_id)
    assert grant.status == "revoked"
    assert grant.guardian_approved_by_user_id == guardian.user_id


# --- decision 3: no family grant on a minor's account -----------------------------------------


def test_a_family_grant_on_a_minor_is_rejected_even_with_an_active_guardians_approval(
    world: World,
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    guardian = world.person("Guardian")
    relative = world.person("Relative")
    world.link(guardian, teen)
    grant_id = world.grant(teen, relative, "family", ALL, approver=guardian)
    for category in ENDPOINTS:
        res = shared_get(relative, teen.athlete_id, category)
        assert res.status_code == 404 and res.json() == NOT_FOUND, category
    assert relative.client.get(SHARED).json() == {"items": []}
    assert world.log_count() == 0
    [item] = teen.client.get(GRANTS).json()["items"]
    assert item["id"] == str(grant_id) and item["status"] == "revoked"


def test_grant_allows_rejects_family_for_a_minor_and_allows_it_for_an_adult() -> None:
    def grant(owner_dob: Any) -> tuple[Grant, Athlete]:
        owner = Athlete(date_of_birth=owner_dob, timezone="UTC")
        row = Grant(
            role="family",
            categories=["training"],
            status="active",
            starts_at=NOW - timedelta(days=1),
            ends_at=NOW + timedelta(days=1),
            guardian_approved_by_user_id=uuid.uuid4(),
        )
        return row, owner

    row, minor = grant(MINOR_DOB)
    approver = row.guardian_approved_by_user_id
    assert approver is not None
    assert not permissions.grant_allows(row, minor, DataCategory.TRAINING, NOW, {approver})
    row, adult = grant(MINOR_DOB.replace(year=1990))
    assert permissions.grant_allows(row, adult, DataCategory.TRAINING, NOW, set())


# --- decision 4: unknown stored role or status ------------------------------------------------


def test_unknown_stored_role_or_status_is_inactive_and_listed(world: World) -> None:
    owner = world.person("Owner")
    odd_role = world.person("OddRole")
    odd_status = world.person("OddStatus")
    odd_category = world.person("OddCategory")
    role_id = world.grant(owner, odd_role, "superuser", ALL)
    status_id = world.grant(owner, odd_status, "coach", ALL, status="approved")
    category_id = world.grant(owner, odd_category, "coach", ["training", "everything"])

    for grantee in (odd_role, odd_status):
        for category in ENDPOINTS:
            res = shared_get(grantee, owner.athlete_id, category)
            assert res.status_code == 404 and res.json() == NOT_FOUND, category
        assert grantee.client.get(SHARED).json() == {"items": []}
    # An unknown category value unlocks nothing; the known one still works.
    assert shared_get(odd_category, owner.athlete_id, DataCategory.TRAINING).status_code == 200
    [shared] = odd_category.client.get(SHARED).json()["items"]
    assert shared["categories"] == ["training"]

    res = owner.client.get(GRANTS)
    assert res.status_code == 200, res.text
    items = {item["id"]: item for item in res.json()["items"]}
    assert items[str(role_id)]["role"] is None
    assert items[str(role_id)]["status"] == "revoked"
    assert items[str(status_id)]["role"] == "coach"
    assert items[str(status_id)]["status"] == "revoked"
    assert items[str(category_id)]["categories"] == ["training"]
    assert owner.client.get(SUMMARY).json()["shared_with_count"] == 1

    # Inactive rows cannot be edited (409) but can be revoked; neither blocks a new grant.
    patch = owner.client.patch(f"{GRANTS}/{role_id}", json={"purpose": "x"})
    assert patch.status_code == 409
    revoked = owner.client.post(f"{GRANTS}/{status_id}/revoke")
    assert revoked.status_code == 200 and revoked.json()["status"] == "revoked"


def test_access_log_lists_a_row_whose_grant_role_became_unknown(world: World) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    grant_id = world.grant(owner, coach, "coach", ["training"])
    assert shared_get(coach, owner.athlete_id, DataCategory.TRAINING).status_code == 200
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        grant.role = "superuser"
        db.commit()
    res = owner.client.get(ACCESS_LOG)
    assert res.status_code == 200, res.text
    [item] = res.json()["items"]
    assert item["role"] is None and item["category"] == "training"
