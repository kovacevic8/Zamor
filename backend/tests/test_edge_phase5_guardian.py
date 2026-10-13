"""Phase 5 T5: adversarial edge cases for guardian links (AC5.3, AC5.4; docs/API.md "Guardian
links"; docs/PROGRESS.md Decisions 2026-10-11 items 2-4 and 7).

Covers what `test_permissions.py`, `test_planning_api.py` and `test_planning_safeguarding.py`
do not: invite validity one second before 7 days, the 48-hour cooling-off boundary on every
guardian path (guardian-role grant, proposals view, revoke), the 18th birthday at local
midnight in the earliest and latest time zones for a 29 February birthday in a non-leap year,
the redeem rate limiter with an injected clock (hand-computed Retry-After values), the
two-guardian cap with no active link, a guardian cancelling their own link (only their own
approvals lapse), cross-minor attempts, and approvals from links that are not ACTIVE.

The request clock is injected (`Clock`); the limiter gets its own fake monotonic clock.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_client_ip, get_now
from app.core import permissions
from app.core.config import get_settings
from app.core.sharing import DataCategory
from app.db.models import AccessLogEntry, Athlete, Grant, GuardianInvite, GuardianLink
from app.services.sharing import hash_code
from tests.test_permissions import (
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    WEEK,
    Clock,
    Person,
    World,
    seed_owner_data,
    shared_get,
)
from tests.test_planning_api import DIGEST, PROPOSALS, propose, set_digest

GRANTS = "/api/v1/sharing/grants"
INVITES = "/api/v1/sharing/guardian-invites"
LINKS = "/api/v1/sharing/guardian-links"
REDEEM = "/api/v1/guardian/redeem"
MINORS = "/api/v1/guardian/minors"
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


def grant_body(grantee: Person, **overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "grantee_email": grantee.email,
        "role": "coach",
        "categories": ["training"],
        "purpose": "Autumn block",
        "ends_at": (NOW + timedelta(days=90)).isoformat(),
    }
    body.update(overrides)
    return body


def stored_grant(world: World, grant_id: uuid.UUID | str) -> Grant:
    with world.factory() as db:
        grant = db.get(Grant, uuid.UUID(str(grant_id)))
        assert grant is not None
        db.expunge(grant)
        return grant


def log_count(world: World, endpoint: str | None = None) -> int:
    with world.factory() as db:
        query = select(func.count()).select_from(AccessLogEntry)
        if endpoint is not None:
            query = query.where(AccessLogEntry.endpoint == endpoint)
        return db.scalar(query) or 0


def linked_by_api(teen: Person, parent: Person) -> str:
    """Invite, redeem, accept at the current clock: the link is `cooling_off` for 48 h."""
    code = teen.client.post(INVITES).json()["code"]
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 201, res.text
    link_id = str(res.json()["link_id"])
    assert teen.client.post(f"{LINKS}/{link_id}/accept").status_code == 200
    return link_id


# --- invite expiry --------------------------------------------------------------------------


def test_invite_redeems_one_second_before_seven_days(world: World, clock: Clock) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    res = teen.client.post(INVITES)
    assert res.status_code == 201
    assert datetime.fromisoformat(res.json()["expires_at"]) == NOW + timedelta(days=7)
    clock.now = NOW + timedelta(days=7) - timedelta(seconds=1)
    assert parent.client.post(REDEEM, json={"code": res.json()["code"]}).status_code == 201


def test_invite_is_dead_from_exactly_seven_days_and_the_failure_consumes_nothing(
    world: World, clock: Clock
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    code = teen.client.post(INVITES).json()["code"]
    clock.now = NOW + timedelta(days=7)
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 404 and res.json() == NOT_FOUND
    with world.factory() as db:
        assert db.scalar(select(GuardianInvite.redeemed_at)) is None
        assert db.scalar(select(func.count()).select_from(GuardianLink)) == 0


# --- cooling-off: exactly 48 hours on every guardian path ------------------------------------


def test_cooling_off_ends_at_exactly_48_hours_on_every_guardian_path(
    world: World, clock: Clock
) -> None:
    """Until `accepted_at + 48 h` the guardian cannot be granted data, read proposals or revoke a
    coach grant; from that instant on they can. Nothing is logged by the denied attempts."""
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("Parent")
    coach = world.person("Coach")
    linked_by_api(teen, parent)
    coach_grant = teen.client.post(GRANTS, json=grant_body(coach)).json()["id"]
    world.accept(coach, coach_grant)

    clock.now = NOW + timedelta(hours=48) - timedelta(seconds=1)
    res = teen.client.post(GRANTS, json=grant_body(parent, role="guardian"))
    assert res.status_code == 422 and res.json()["detail"]["code"] == "grantee_not_eligible"
    res = parent.client.get(f"{MINORS}/{teen.athlete_id}/proposals")
    assert res.status_code == 404 and res.json() == NOT_FOUND
    assert parent.client.post(f"{GUARDIAN_GRANTS}/{coach_grant}/revoke").json() == NOT_FOUND
    (minor,) = parent.client.get(MINORS).json()["items"]
    assert minor["status"] == "cooling_off" and minor["grants"] == []
    assert stored_grant(world, coach_grant).status == "pending_guardian"

    clock.now = NOW + timedelta(hours=48)
    res = teen.client.post(
        GRANTS, json=grant_body(parent, role="guardian", categories=["wellness"])
    )
    assert res.status_code == 201 and res.json()["status"] == "pending_acceptance"
    world.accept(parent, res.json()["id"])
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).status_code == 200
    assert parent.client.get(f"{MINORS}/{teen.athlete_id}/proposals").status_code == 200
    (minor,) = parent.client.get(MINORS).json()["items"]
    assert minor["status"] == "active" and [g["id"] for g in minor["grants"]] == [coach_grant]
    res = parent.client.post(f"{GUARDIAN_GRANTS}/{coach_grant}/revoke")
    assert res.status_code == 200 and res.json()["status"] == "revoked"
    assert log_count(world) == 1  # the wellness read only


@pytest.mark.parametrize("canceller", ["minor", "guardian"])
def test_a_link_cancelled_one_second_before_activation_never_activates(
    world: World, clock: Clock, canceller: str
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    link_id = linked_by_api(teen, parent)
    clock.now = NOW + timedelta(hours=48) - timedelta(seconds=1)
    if canceller == "minor":
        res = teen.client.post(f"{LINKS}/{link_id}/cancel")
    else:
        res = parent.client.post(f"/api/v1/guardian/links/{link_id}/cancel")
    assert res.status_code == 200
    for later in (timedelta(hours=48), timedelta(days=30)):
        clock.now = NOW + later
        (link,) = teen.client.get(LINKS).json()["items"]
        assert link["status"] == "cancelled"
        assert parent.client.get(MINORS).json() == {"items": []}
        res = teen.client.post(GRANTS, json=grant_body(parent, role="guardian"))
        assert res.status_code == 422


# --- 18th birthday at local midnight, 29 February, extreme time zones ------------------------

LEAP_DOB = date(2012, 2, 29)
"""18 on 1 March 2030 (2030 is not a leap year); 14 at NOW, so a minor throughout setup."""

BIRTHDAYS = [
    # UTC+14: local midnight of 1 March 2030 is 10:00 UTC on 28 February 2030.
    ("Pacific/Kiritimati", datetime(2030, 2, 28, 10, 0, tzinfo=UTC)),
    # UTC-11: local midnight of 1 March 2030 is 11:00 UTC on 1 March 2030.
    ("Pacific/Pago_Pago", datetime(2030, 3, 1, 11, 0, tzinfo=UTC)),
]


def test_leap_day_birthday_instants_are_25_hours_apart_across_the_date_line() -> None:
    (zone_east, east), (zone_west, west) = BIRTHDAYS
    assert permissions.birthday_at_age(LEAP_DOB, 18) == date(2030, 3, 1)
    assert permissions.adult_from(Athlete(date_of_birth=LEAP_DOB, timezone=zone_east)) == east
    assert permissions.adult_from(Athlete(date_of_birth=LEAP_DOB, timezone=zone_west)) == west
    assert west - east == timedelta(hours=25)
    western = Athlete(date_of_birth=LEAP_DOB, timezone=zone_west)
    assert permissions.is_minor_at(western, east)  # still 17 in Pago Pago


@pytest.mark.parametrize(("zone", "midnight"), BIRTHDAYS)
def test_18th_birthday_at_local_midnight_flips_every_guardian_rule_at_once(
    world: World, clock: Clock, zone: str, midnight: datetime
) -> None:
    """One second before local midnight the athlete is a minor on every path; at midnight the
    link ends (`turned_18`, `ended_at` = that instant), the guardian-role grant ends, the
    guardian's proposals view closes, the coach grant keeps working and is flagged for review,
    the digest still follows the grant's `digest` option (off: excluded; on: included), invites
    stop, the athlete's
    own open invite is dead, and the athlete may now redeem another minor's code."""
    teen = world.person("Teen", LEAP_DOB, timezone=zone)
    seed_owner_data(teen)
    parent = world.person("Parent")
    coach = world.person("Coach")
    younger = world.person("Younger", date(2014, 1, 1))  # 16 in 2030
    outsider = world.person("Outsider")
    world.link(parent, teen)
    ends = midnight + timedelta(days=30)
    coach_grant = world.grant(
        teen, coach, "coach", ["training", "load"], approver=parent, ends_at=ends
    )
    world.grant(teen, parent, "guardian", ["wellness"], ends_at=ends)
    assert propose(coach, [teen]).status_code == 201

    clock.now = midnight - timedelta(hours=1)
    own_code = teen.client.post(INVITES).json()["code"]
    younger_code = younger.client.post(INVITES).json()["code"]

    clock.now = midnight - timedelta(seconds=1)
    (link,) = teen.client.get(LINKS).json()["items"]
    assert link["status"] == "active"
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).status_code == 200
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert parent.client.get(f"{MINORS}/{teen.athlete_id}/proposals").status_code == 200
    coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert log_count(world, "coach.digest") == 0  # a minor without the digest option
    assert not any(g["needs_review"] for g in teen.client.get(GRANTS).json()["items"])
    res = teen.client.post(REDEEM, json={"code": younger_code})
    assert res.status_code == 422 and res.json()["detail"]["code"] == "guardian_must_be_adult"

    clock.now = midnight
    (link,) = teen.client.get(LINKS).json()["items"]
    assert link["status"] == "ended" and link["ended_reason"] == "turned_18"
    assert datetime.fromisoformat(link["ended_at"]) == midnight
    assert parent.client.get(MINORS).json() == {"items": []}
    assert shared_get(parent, teen.athlete_id, DataCategory.WELLNESS).json() == NOT_FOUND
    assert parent.client.get(f"{MINORS}/{teen.athlete_id}/proposals").json() == NOT_FOUND
    grants = {g["role"]: g for g in teen.client.get(GRANTS).json()["items"]}
    assert grants["guardian"]["status"] == "expired"
    assert grants["guardian"]["ended_reason"] == "turned_18"
    assert grants["coach"]["status"] == "active" and grants["coach"]["needs_review"] is True
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    # Rule change (2026-10-11 review): the `digest` option applies to adults too, so turning 18
    # does not add the athlete to the digest; only the option does.
    coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert log_count(world, "coach.digest") == 0
    set_digest(world, coach_grant)
    coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert log_count(world, "coach.digest") == 1
    res = teen.client.post(INVITES)
    assert res.status_code == 422 and res.json()["detail"]["code"] == "guardian_not_applicable"
    assert outsider.client.post(REDEEM, json={"code": own_code}).json() == NOT_FOUND
    assert teen.client.post(REDEEM, json={"code": own_code}).json() == NOT_FOUND
    assert teen.client.post(REDEEM, json={"code": younger_code}).status_code == 201


# --- redeem rate limit with an injected limiter clock -----------------------------------------


class FakeMonotonic:
    """Seconds `t` since a fixed instant, as the UTC datetimes the database limiter stamps."""

    BASE = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)

    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> datetime:
        return self.BASE + timedelta(seconds=self.t)


def test_redeem_rate_limit_window_with_an_injected_clock(world: World) -> None:
    """10 attempts per 3600 s per user (settings defaults). Attempts at t0..t0+9 s fill the
    bucket; at t0+10 the 11th is refused with Retry-After 3590 (= t0 + 3600 - (t0 + 10)) and is
    NOT counted; at t0+3599 Retry-After is 1; at exactly t0+3600 the first attempt has left the
    window, one attempt passes, and the next is refused again with Retry-After 1 (the second
    attempt, made at t0+1, leaves at t0+3601)."""
    settings = get_settings()
    assert settings.guardian_redeem_rate_limit_attempts == 10
    assert settings.guardian_redeem_rate_limit_window_seconds == 3600
    fake = FakeMonotonic()
    limiters = world.app.state.rate_limiters
    limiters.guardian_redeem = limiters.guardian_redeem.replace(clock=fake)
    world.app.dependency_overrides[get_client_ip] = lambda: None  # per-user bucket only
    parent = world.person("Parent")
    teen = world.person("Teen", MINOR_DOB)
    t0 = fake.t
    for second in range(10):
        fake.t = t0 + second
        assert parent.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404
    code = teen.client.post(INVITES).json()["code"]

    fake.t = t0 + 10
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 429 and res.headers["Retry-After"] == "3590"
    fake.t = t0 + 3599
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 429 and res.headers["Retry-After"] == "1"
    with world.factory() as db:
        assert db.scalar(select(GuardianInvite.redeemed_at)) is None

    fake.t = t0 + 3600
    assert parent.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 429 and res.headers["Retry-After"] == "1"
    fake.t = t0 + 3601
    assert parent.client.post(REDEEM, json={"code": code}).status_code == 201


def test_redeem_rate_limit_buckets_are_per_user(world: World) -> None:
    fake = FakeMonotonic()
    limiters = world.app.state.rate_limiters
    limiters.guardian_redeem = limiters.guardian_redeem.replace(clock=fake)
    world.app.dependency_overrides[get_client_ip] = lambda: None
    first = world.person("First")
    second = world.person("Second")
    for _ in range(10):
        first.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"})
    assert first.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 429
    assert second.client.post(REDEEM, json={"code": "AAAA-BBBB-CCCC"}).status_code == 404


# --- the two-guardian cap ---------------------------------------------------------------------


def test_cap_counts_cooling_off_and_pending_links_and_refusal_changes_nothing(
    world: World,
) -> None:
    """Two links that are not yet active (one cooling off, one pending acceptance) already fill
    the cap: the third redemption is `409 guardian_limit`, creates no link and leaves the code
    unused; the same code works for that adult once a slot is free."""
    teen = world.person("Teen", MINOR_DOB)
    first = world.person("First")
    second = world.person("Second")
    third = world.person("Third")
    linked_by_api(teen, first)  # cooling off
    code = teen.client.post(INVITES).json()["code"]
    pending = second.client.post(REDEEM, json={"code": code}).json()["link_id"]
    code = teen.client.post(INVITES).json()["code"]
    res = third.client.post(REDEEM, json={"code": code})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "guardian_limit"
    with world.factory() as db:
        assert db.scalar(select(func.count()).select_from(GuardianLink)) == 2
        invite = db.scalar(
            select(GuardianInvite).where(
                GuardianInvite.code_hash == hash_code(code, get_settings())
            )
        )
        assert invite is not None and invite.redeemed_at is None
    assert second.client.post(f"/api/v1/guardian/links/{pending}/cancel").status_code == 200
    assert third.client.post(REDEEM, json={"code": code}).status_code == 201


def test_a_guardian_who_cancelled_can_be_linked_again_with_a_new_code(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    link_id = linked_by_api(teen, parent)
    assert parent.client.post(f"/api/v1/guardian/links/{link_id}/cancel").status_code == 200
    code = teen.client.post(INVITES).json()["code"]
    res = parent.client.post(REDEEM, json={"code": code})
    assert res.status_code == 201 and res.json()["link_id"] != link_id


# --- a guardian cancelling their own link -----------------------------------------------------


def test_guardian_cancelling_their_link_lapses_only_their_own_approvals(world: World) -> None:
    """Two active guardians each approved one coach. G1 cancels: G1's guardian-role grant is
    revoked (by the guardian), the coach G1 approved is suspended on every path (reads,
    proposals hidden from the minor, digest) and shows `pending_guardian`; G2's guardian grant
    and the coach G2 approved are untouched. G2 re-approves the suspended coach and everything
    works again, including the proposal that was hidden."""
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    g1 = world.person("GuardianOne")
    g2 = world.person("GuardianTwo")
    coach1 = world.person("CoachOne")
    coach2 = world.person("CoachTwo")
    link1 = world.link(g1, teen)
    world.link(g2, teen)
    grant1 = world.grant(teen, coach1, "coach", ["training", "load"], approver=g1)
    grant2 = world.grant(teen, coach2, "coach", ["training"], approver=g2)
    set_digest(world, grant1)
    g1_data = world.grant(teen, g1, "guardian", ["wellness"])
    g2_data = world.grant(teen, g2, "guardian", ["wellness"])
    assert propose(coach1, [teen]).status_code == 201
    proposal_id = teen.client.get(PROPOSALS).json()["items"][0]["id"]

    res = g1.client.post(f"/api/v1/guardian/links/{link1}/cancel")
    assert res.status_code == 200 and res.json()["status"] == "cancelled"
    assert res.json()["grants"] == []  # a cancelled link shows no grants

    revoked = stored_grant(world, g1_data)
    assert revoked.status == "revoked" and revoked.revoked_by_user_id == g1.user_id
    assert shared_get(g1, teen.athlete_id, DataCategory.WELLNESS).json() == NOT_FOUND
    assert shared_get(g2, teen.athlete_id, DataCategory.WELLNESS).status_code == 200
    assert stored_grant(world, g2_data).status == "active"
    assert shared_get(coach1, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND
    assert shared_get(coach2, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert teen.client.get(PROPOSALS).json() == {"items": []}
    assert teen.client.post(f"{PROPOSALS}/{proposal_id}/accept", json={}).json() == NOT_FOUND
    coach1.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert log_count(world, "coach.digest") == 0
    statuses = {g["id"]: g["status"] for g in teen.client.get(GRANTS).json()["items"]}
    assert statuses[str(grant1)] == "pending_guardian"
    assert statuses[str(grant2)] == "active"
    assert statuses[str(g1_data)] == "revoked"
    # G2 sees the suspended grant as pending and re-approves it.
    (minor,) = g2.client.get(MINORS).json()["items"]
    views = {g["id"]: g["status"] for g in minor["grants"]}
    assert views == {str(grant1): "pending_guardian", str(grant2): "active"}
    res = world.approve(g2, grant1)
    assert res.status_code == 200 and res.json()["status"] == "active"
    assert stored_grant(world, grant1).guardian_approved_by_user_id == g2.user_id
    assert shared_get(coach1, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    assert [p["id"] for p in teen.client.get(PROPOSALS).json()["items"]] == [proposal_id]
    # The cancelled guardian can no longer act on the minor's grants.
    assert g1.client.post(f"{GUARDIAN_GRANTS}/{grant1}/revoke").json() == NOT_FOUND
    assert g1.client.get(f"{MINORS}/{teen.athlete_id}/proposals").json() == NOT_FOUND


# --- cross-minor attempts ---------------------------------------------------------------------


def test_a_guardian_of_one_minor_cannot_touch_another_minors_grants_links_or_proposals(
    world: World,
) -> None:
    teen_a = world.person("TeenA", MINOR_DOB)
    teen_b = world.person("TeenB", MINOR_DOB)
    guardian_a = world.person("GuardianA")
    guardian_b = world.person("GuardianB")
    coach = world.person("Coach")
    world.link(guardian_a, teen_a)
    link_b = world.link(guardian_b, teen_b)
    pending_b = world.grant(teen_b, coach, "coach", ["training"], status="pending_guardian")
    active_b = world.grant(
        teen_b, world.person("Physio"), "physio", ["soreness"], approver=guardian_b
    )
    for grant_id in (pending_b, active_b):
        for action in ("approve", "revoke"):
            res = guardian_a.client.post(
                f"{GUARDIAN_GRANTS}/{grant_id}/{action}", json=world.seen(grant_id)
            )
            assert res.status_code == 404 and res.json() == NOT_FOUND, (grant_id, action)
    assert guardian_a.client.get(f"{MINORS}/{teen_b.athlete_id}/proposals").json() == NOT_FOUND
    assert guardian_a.client.post(f"/api/v1/guardian/links/{link_b}/cancel").json() == NOT_FOUND
    (only,) = guardian_a.client.get(MINORS).json()["items"]
    assert only["minor_athlete_id"] == str(teen_a.athlete_id)
    assert "TeenB" not in guardian_a.client.get(MINORS).text
    assert stored_grant(world, pending_b).status == "pending_guardian"
    assert stored_grant(world, active_b).status == "active"
    with world.factory() as db:
        link = db.get(GuardianLink, link_b)
        assert link is not None and link.status == "cooling_off"


# --- approvals need an ACTIVE link ------------------------------------------------------------


@pytest.mark.parametrize("link_state", ["pending_acceptance", "cooling_off", "cancelled", "ended"])
def test_approve_and_revoke_need_an_active_link(world: World, link_state: str) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    if link_state == "cooling_off":
        world.link(parent, teen, active=False)
    else:
        world.link(parent, teen, status=link_state)
    pending = world.grant(teen, coach, "coach", ["training"], status="pending_guardian")
    for action in ("approve", "revoke"):
        res = parent.client.post(f"{GUARDIAN_GRANTS}/{pending}/{action}", json=world.seen(pending))
        assert res.status_code == 404 and res.json() == NOT_FOUND, action
    after = stored_grant(world, pending)
    assert after.status == "pending_guardian" and after.guardian_approved_by_user_id is None
    for item in parent.client.get(MINORS).json()["items"]:
        assert item["grants"] == []


@pytest.mark.parametrize("state", ["revoked", "expired"])
def test_a_revoked_or_expired_grant_cannot_be_approved(world: World, state: str) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = world.grant(
        teen,
        coach,
        "coach",
        ["training"],
        status="revoked" if state == "revoked" else "pending_guardian",
        ends_at=NOW - timedelta(seconds=1) if state == "expired" else None,
    )
    res = world.approve(parent, grant_id)
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"
    assert stored_grant(world, grant_id).guardian_approved_by_user_id is None
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND


# --- approval is bound to what the guardian saw; no self-approval ------------------------------


def guardian_view(guardian: Person, grant_id: str) -> dict[str, object]:
    (minor,) = guardian.client.get(MINORS).json()["items"]
    (view,) = [g for g in minor["grants"] if g["id"] == grant_id]
    return dict(view)


def seen_body(view: dict[str, object]) -> dict[str, object]:
    return {key: view[key] for key in ("categories", "digest", "ends_at")}


@pytest.mark.parametrize(
    "change",
    [
        {"categories": ["training", "wellness"]},
        {"digest": True},
        {"ends_at": (NOW + timedelta(days=120)).isoformat()},
        {"ends_at": (NOW + timedelta(days=30)).isoformat()},  # narrowing changes it too
        {"categories": ["load"]},
    ],
)
def test_approval_of_a_grant_changed_after_the_guardian_looked_is_409_and_stays_pending(
    world: World, change: dict[str, object]
) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    grant_id = teen.client.post(GRANTS, json=grant_body(coach)).json()["id"]
    world.accept(coach, grant_id)
    old = seen_body(guardian_view(parent, grant_id))

    res = teen.client.patch(f"{GRANTS}/{grant_id}", json=change)
    assert res.status_code == 200 and res.json()["status"] == "pending_guardian", res.text

    res = parent.client.post(f"{GUARDIAN_GRANTS}/{grant_id}/approve", json=old)
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"
    after = stored_grant(world, grant_id)
    assert after.status == "pending_guardian" and after.guardian_approved_by_user_id is None
    assert shared_get(coach, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND

    # Looking again and approving what is now there works.
    fresh = guardian_view(parent, grant_id)
    assert fresh["status"] == "pending_guardian"
    res = parent.client.post(f"{GUARDIAN_GRANTS}/{grant_id}/approve", json=seen_body(fresh))
    assert res.status_code == 200 and res.json()["status"] == "active", res.text
    assert stored_grant(world, grant_id).guardian_approved_by_user_id == parent.user_id


def test_approval_snapshot_ignores_category_order_and_needs_every_field(world: World) -> None:
    teen = world.person("Teen", MINOR_DOB)
    parent = world.person("Parent")
    coach = world.person("Coach")
    world.link(parent, teen)
    body = grant_body(coach, categories=["training", "load"])
    grant_id = teen.client.post(GRANTS, json=body).json()["id"]
    world.accept(coach, grant_id)
    seen = seen_body(guardian_view(parent, grant_id))
    url = f"{GUARDIAN_GRANTS}/{grant_id}/approve"
    for missing in ("categories", "digest", "ends_at"):
        partial = {k: v for k, v in seen.items() if k != missing}
        assert parent.client.post(url, json=partial).status_code == 422, missing
    assert parent.client.post(url).status_code == 422
    naive = {**seen, "ends_at": str(seen["ends_at"]).replace("Z", "").split("+")[0]}
    assert parent.client.post(url, json=naive).status_code == 422
    assert stored_grant(world, grant_id).status == "pending_guardian"
    reordered = {**seen, "categories": ["load", "training"]}
    res = parent.client.post(url, json=reordered)
    assert res.status_code == 200 and res.json()["status"] == "active"


def test_a_guardian_cannot_approve_a_grant_to_themselves(world: World) -> None:
    """A parent who is also the minor's coach: the minor may create the grant, but only another
    active guardian can approve it. The parent's view flags it with `is_you`."""
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    parent = world.person("ParentCoach")
    world.link(parent, teen)
    res = teen.client.post(GRANTS, json=grant_body(parent))
    assert res.status_code == 201 and res.json()["status"] == "pending_acceptance", res.text
    grant_id = res.json()["id"]
    world.accept(parent, grant_id)

    view = guardian_view(parent, grant_id)
    assert view["is_you"] is True and view["status"] == "pending_guardian"
    res = parent.client.post(f"{GUARDIAN_GRANTS}/{grant_id}/approve", json=seen_body(view))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_grant_state"
    after = stored_grant(world, grant_id)
    assert after.status == "pending_guardian" and after.guardian_approved_by_user_id is None
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).json() == NOT_FOUND

    other = world.person("OtherParent")
    world.link(other, teen)
    view = guardian_view(other, grant_id)
    assert view["is_you"] is False
    res = other.client.post(f"{GUARDIAN_GRANTS}/{grant_id}/approve", json=seen_body(view))
    assert res.status_code == 200 and res.json()["status"] == "active", res.text
    assert res.json()["is_you"] is False
    assert stored_grant(world, grant_id).guardian_approved_by_user_id == other.user_id
    assert shared_get(parent, teen.athlete_id, DataCategory.TRAINING).status_code == 200
    # Once approved by the other guardian, the parent's view still flags it as theirs.
    (minor,) = parent.client.get(MINORS).json()["items"]
    (own,) = minor["grants"]
    assert own["is_you"] is True and own["status"] == "active"
