"""Phase 5 T5: adversarial edge cases for the permission core (AC5.1-AC5.6; docs/API.md
"Sharing (Phase 5)", "Shared reads", "Planning (Phase 5)", "Coach digest", "Access log";
docs/PROGRESS.md Decisions 2026-10-11).

Covers what `test_permissions.py` and `test_planning_api.py` do not: grant time boundaries on
EVERY non-owner path at once (five shared reads, the digest, a proposal, a comparison, the
coach's group view), a not-yet-started grant, tampered minor grant rows, an IDOR sweep over every
route that takes an id, a single-category matrix over every non-owner path, a free-text
sentinel sweep over every response a non-owner can obtain (and the logs), the access log as a
sequence, and the route inventory by summary and operation id.

The clock is injected (`Clock`); people and rows come from the permission-core harness.
"""

import logging
import re
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.core import permissions
from app.core.sharing import DataCategory
from app.db.base import Base
from app.db.models import (
    AccessLogEntry,
    Athlete,
    Grant,
    GroupPlan,
    GuardianLink,
    PlannedSession,
)
from tests.conftest import make_activity, make_create_payload, make_session
from tests.test_permissions import (
    ADULT_DOB,
    APPROVE_PLACEHOLDER,
    ENDPOINTS,
    MINOR_DOB,
    NOT_FOUND,
    NOW,
    SHARED,
    WEEK,
    Clock,
    Person,
    World,
    seed_owner_data,
    shared_get,
)
from tests.test_planning_api import (
    DIGEST,
    GROUPS,
    PLANS,
    PROPOSALS,
    only_proposal,
    propose,
    set_digest,
)

TABLES = Base.metadata.tables
ALL = ["training", "load", "wellness", "soreness", "matches"]
GRANTS = "/api/v1/sharing/grants"
LINKS = "/api/v1/sharing/guardian-links"
ACCESS_LOG = "/api/v1/sharing/access-log"
GUARDIAN = "/api/v1/guardian"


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


# --- helpers ----------------------------------------------------------------------------------


def log_count(world: World, endpoint: str | None = None) -> int:
    with world.factory() as db:
        query = select(func.count()).select_from(AccessLogEntry)
        if endpoint is not None:
            query = query.where(AccessLogEntry.endpoint == endpoint)
        return db.scalar(query) or 0


def tamper_grant(world: World, grant_id: uuid.UUID, **values: Any) -> None:
    with world.factory() as db:
        grant = db.get(Grant, grant_id)
        assert grant is not None
        for key, value in values.items():
            setattr(grant, key, value)
        db.commit()


def accepted_proposal(world: World, owner: Person, coach: Person) -> str:
    """The coach proposes to `owner` (who must grant `training` now) and the owner accepts;
    returns the planned-session id (for the comparison path)."""
    res = propose(coach, [owner])
    assert res.status_code == 201, res.text
    proposal = only_proposal(owner)
    res = owner.client.post(f"{PROPOSALS}/{proposal['id']}/accept", json={})
    assert res.status_code == 201, res.text
    return str(proposal["id"])


def every_coach_path(coach: Person, owner: Person, plan_id: str) -> dict[str, Any]:
    """One request per non-owner path a coach-role grantee can use on `owner`."""
    out: dict[str, Any] = {cat.value: shared_get(coach, owner.athlete_id, cat) for cat in ENDPOINTS}
    out["comparison"] = coach.client.get(f"{PROPOSALS}/{plan_id}/comparison")
    out["digest"] = coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    out["propose"] = propose(coach, [owner], title="Fitness session")
    out["groups"] = coach.client.get(GROUPS)
    out["shared_athletes"] = coach.client.get(SHARED)
    return out


def assert_all_allowed(paths: dict[str, Any], owner: Person) -> None:
    for category in ENDPOINTS:
        assert paths[category.value].status_code == 200, (category, paths[category.value].text)
    assert paths["comparison"].status_code == 200, paths["comparison"].text
    assert paths["propose"].status_code == 201, paths["propose"].text
    listed = [item["athlete_id"] for item in paths["shared_athletes"].json()["items"]]
    assert listed == [str(owner.athlete_id)]


def assert_all_denied(paths: dict[str, Any], owner: Person) -> None:
    for category in ENDPOINTS:
        res = paths[category.value]
        assert res.status_code == 404 and res.json() == NOT_FOUND, category
    assert paths["comparison"].json() == NOT_FOUND
    assert paths["propose"].json() == NOT_FOUND
    assert paths["shared_athletes"].json() == {"items": []}
    assert paths["digest"].status_code == 200 and paths["digest"].json()["items"] == []
    for group in paths["groups"].json()["items"]:
        for recipient in group["recipients"]:
            assert recipient["display_name"] is None and recipient["status"] is None


# --- time boundaries: ends_at -----------------------------------------------------------------


END = NOW + timedelta(days=2)


@pytest.mark.parametrize(
    ("offset", "allowed"),
    [
        (-timedelta(seconds=1), True),
        (timedelta(0), True),  # documented: expired means `now > ends_at` (docs/API.md)
        (timedelta(microseconds=1), False),
        (timedelta(seconds=1), False),
        (timedelta(days=400), False),
    ],
)
def test_grant_end_boundary_applies_to_every_non_owner_path(
    world: World, clock: Clock, offset: timedelta, allowed: bool
) -> None:
    """The same instant decides all nine paths together: five shared reads, the comparison, the
    digest, a new proposal, the coach's recipient view and the shared-athletes list. Every
    allowed path writes its log row; nothing at all is logged once the grant has ended."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = world.grant(owner, coach, "coach", ALL, ends_at=END)
    tamper_grant(world, grant_id, digest=True)  # the digest path needs the option, at any age
    plan_id = accepted_proposal(world, owner, coach)
    before = log_count(world)

    clock.now = END + offset
    paths = every_coach_path(coach, owner, plan_id)
    if allowed:
        assert_all_allowed(paths, owner)
        # 5 reads + comparison + digest + proposal + 2 recipient views (two groups now exist,
        # the second created by this very request before the list).
        assert log_count(world) - before == 10
        assert log_count(world, "coach.digest") == 1
    else:
        assert_all_denied(paths, owner)
        assert log_count(world) == before
        with world.factory() as db:
            assert db.scalar(select(func.count()).select_from(GroupPlan)) == 1


def test_grant_allows_is_inclusive_at_ends_at_and_starts_at() -> None:
    """Pure: `starts_at <= now <= ends_at` (both inclusive)."""
    owner = Athlete(date_of_birth=ADULT_DOB, timezone="UTC")
    grant = Grant(
        role="coach",
        categories=["training"],
        status="active",
        starts_at=NOW,
        ends_at=END,
        created_at=NOW,
    )
    allows = permissions.grant_allows
    assert not allows(grant, owner, DataCategory.TRAINING, NOW - timedelta(microseconds=1), set())
    assert allows(grant, owner, DataCategory.TRAINING, NOW, set())
    assert allows(grant, owner, DataCategory.TRAINING, END, set())
    assert not allows(grant, owner, DataCategory.TRAINING, END + timedelta(microseconds=1), set())


# --- time boundaries: starts_at in the future -------------------------------------------------


def test_a_grant_that_has_not_started_denies_every_path_until_its_start(
    world: World, clock: Clock
) -> None:
    """The API always starts a grant now, so a future `starts_at` exists only in a tampered or
    future-dated row: it must deny on every path until the instant it starts."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = world.grant(owner, coach, "coach", ALL)
    plan_id = accepted_proposal(world, owner, coach)
    start = NOW + timedelta(hours=1)
    tamper_grant(world, grant_id, starts_at=start)
    before = log_count(world)

    for instant in (NOW, start - timedelta(microseconds=1)):
        clock.now = instant
        assert_all_denied(every_coach_path(coach, owner, plan_id), owner)
    assert log_count(world) == before

    clock.now = start
    assert_all_allowed(every_coach_path(coach, owner, plan_id), owner)


# --- minors: a tampered row never bypasses the guardian ---------------------------------------

TAMPERS = [
    "no_approver",
    "approved_by_the_coach",
    "approved_by_the_minor",
    "approved_by_an_unlinked_adult",
    "approved_by_another_minors_guardian",
    "approver_link_pending_acceptance",
    "approver_link_cooling_off",
    "approver_link_cancelled",
    "approver_link_ended",
    "guardian_role_to_unlinked_adult",
    "family_role_without_approval",
    "unknown_stored_status_with_approval",
    "unknown_role_with_approval",
]


@pytest.mark.parametrize("tamper", TAMPERS)
def test_a_minors_grant_stored_active_without_a_live_guardian_approval_denies(
    world: World, tamper: str
) -> None:
    """What `authorize` checks for a minor owner (documented in `app.core.permissions`): the
    grant row must be stored `active`, started, not ended, name the category and have a known
    role; then a coach / S&C / physio (or any non-guardian role) grant's
    `guardian_approved_by_user_id` must hold an ACTIVE guardian link to this minor at this
    instant, and a guardian-role grant's grantee must. A row edited to say `active` with any
    other approver, or none, denies on every path and logs nothing."""
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    coach = world.person("Coach")
    guardian = world.person("Guardian")
    world.link(guardian, teen)  # active
    approver: Person | None = None
    role = "coach"
    status = "active"
    grantee = coach
    if tamper == "approved_by_the_coach":
        approver = coach
    elif tamper == "approved_by_the_minor":
        approver = teen
    elif tamper == "approved_by_an_unlinked_adult":
        approver = world.person("Stranger")
    elif tamper == "approved_by_another_minors_guardian":
        other_teen = world.person("OtherTeen", MINOR_DOB)
        approver = world.person("OtherGuardian")
        world.link(approver, other_teen)
    elif tamper.startswith("approver_link_"):
        approver = world.person("LinkedGuardian")
        state = tamper.removeprefix("approver_link_")
        if state == "cooling_off":
            world.link(approver, teen, active=False)
        else:
            world.link(approver, teen, status=state)
    elif tamper == "guardian_role_to_unlinked_adult":
        role = "guardian"
        grantee = world.person("NotLinked")
    elif tamper == "family_role_without_approval":
        role = "family"
    elif tamper == "unknown_stored_status_with_approval":
        approver = guardian
        status = "approved"
    elif tamper == "unknown_role_with_approval":
        approver = guardian
        role = "superuser"
    grant_id = world.grant(teen, grantee, role, ALL, status=status, approver=approver)
    set_digest(world, grant_id)

    for category in ENDPOINTS:
        res = shared_get(grantee, teen.athlete_id, category)
        assert res.status_code == 404 and res.json() == NOT_FOUND, category
    assert grantee.client.get(SHARED).json() == {"items": []}
    assert grantee.client.get(DIGEST, params={"start": WEEK.isoformat()}).json()["items"] == []
    assert propose(grantee, [teen]).json() == NOT_FOUND
    assert log_count(world) == 0
    # The effective status the owner sees is never `active`. (An unknown stored role cannot be
    # rendered as a `GrantOut` at all; the owner's list of such a row is out of scope here and
    # reported separately.)
    if tamper != "unknown_role_with_approval":
        statuses = [g["status"] for g in teen.client.get(GRANTS).json()["items"]]
        assert "active" not in statuses


def test_control_a_minors_grant_approved_by_an_active_guardian_is_effective(world: World) -> None:
    """Positive control for the tamper matrix: the same row with the active guardian as
    approver allows every path (so each tamper case above denies for its own reason)."""
    teen = world.person("Teen", MINOR_DOB)
    seed_owner_data(teen)
    coach = world.person("Coach")
    guardian = world.person("Guardian")
    world.link(guardian, teen)
    grant_id = world.grant(teen, coach, "coach", ALL, approver=guardian)
    set_digest(world, grant_id)
    for category in ENDPOINTS:
        assert shared_get(coach, teen.athlete_id, category).status_code == 200, category
    assert propose(coach, [teen]).status_code == 201
    coach.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert log_count(world, "coach.digest") == 1


# --- IDOR sweep -------------------------------------------------------------------------------


class Scene:
    """Every kind of object a route takes an id of, each owned by someone specific.

    A (adult athlete, data seeded) grants C (coach) every category; C proposed twice to A (one
    accepted, one open); A has an own plan. M (minor) is linked to G (active) and has a pending
    grant to C. X is a third party with legitimate objects of every kind elsewhere: guardian of
    M2 (with M2's pending grant to another coach), grantee of B, author of a group to B.
    """

    def __init__(self, world: World) -> None:
        self.world = world
        self.a = world.person("Ana")
        seed_owner_data(self.a)
        self.c = world.person("Coach")
        self.grant_ac = world.grant(self.a, self.c, "coach", ALL)
        self.p_accepted = accepted_proposal(world, self.a, self.c)
        res = propose(self.c, [self.a], title="Mixed session")
        assert res.status_code == 201
        self.group_c = res.json()["id"]
        self.p_open = only_proposal(self.a)["id"]
        res = self.a.client.post(
            PLANS,
            json={"title": "My plan", "planned_date": "2026-10-14", "plan": make_session()},
        )
        assert res.status_code == 201, res.text
        self.own_plan = res.json()["id"]

        self.m = world.person("Mila", MINOR_DOB)
        self.g = world.person("Guardian")
        self.link_gm = world.link(self.g, self.m)
        self.grant_mc = world.grant(
            self.m, self.c, "coach", ["training"], status="pending_guardian"
        )

        self.x = world.person("Xavier")
        self.m2 = world.person("Mo", MINOR_DOB)
        self.link_xm2 = world.link(self.x, self.m2)
        self.grant_m2 = world.grant(
            self.m2, world.person("Coach2"), "coach", ["training"], status="pending_guardian"
        )
        self.b = world.person("Bo")
        self.grant_bx = world.grant(self.b, self.x, "coach", ["training"])
        res = propose(self.x, [self.b], title="Serve practice")
        assert res.status_code == 201
        self.group_x = res.json()["id"]

    def person(self, key: str) -> Person:
        person: Person = getattr(self, key)
        return person

    def targets(self) -> list[tuple[str, str, Any, set[str]]]:
        """(method, path, json body, keys of the people for whom this is legitimate)."""
        a, m = self.a, self.m
        rows: list[tuple[str, str, Any, set[str]]] = [
            *[
                ("GET", f"{SHARED}/{a.athlete_id}/{path}", None, {"a", "c"})
                for path, _ in ENDPOINTS.values()
            ],
            ("PATCH", f"{GRANTS}/{self.grant_ac}", {"purpose": "x"}, {"a"}),
            ("POST", f"{GRANTS}/{self.grant_ac}/revoke", None, {"a"}),
            ("PATCH", f"{GRANTS}/{self.grant_mc}", {"purpose": "x"}, {"m"}),
            ("POST", f"{GRANTS}/{self.grant_bx}/revoke", None, {"b"}),
            ("POST", f"{LINKS}/{self.link_gm}/accept", None, {"m"}),
            ("POST", f"{LINKS}/{self.link_gm}/cancel", None, {"m"}),
            ("POST", f"{LINKS}/{self.link_xm2}/cancel", None, {"m2"}),
            ("GET", f"{GUARDIAN}/minors/{m.athlete_id}/proposals", None, {"g"}),
            ("GET", f"{GUARDIAN}/minors/{a.athlete_id}/proposals", None, set()),
            (
                "POST",
                f"{GUARDIAN}/grants/{self.grant_mc}/approve",
                self.world.seen(self.grant_mc),
                {"g"},
            ),
            ("POST", f"{GUARDIAN}/grants/{self.grant_mc}/revoke", None, {"g"}),
            (
                "POST",
                f"{GUARDIAN}/grants/{self.grant_m2}/approve",
                self.world.seen(self.grant_m2),
                {"x"},
            ),
            ("POST", f"{GUARDIAN}/grants/{self.grant_ac}/revoke", None, set()),
            ("POST", f"{GUARDIAN}/grants/{self.grant_bx}/revoke", None, set()),
            ("POST", f"{GUARDIAN}/links/{self.link_gm}/cancel", None, {"g"}),
            ("POST", f"{GROUPS}/{self.group_c}/withdraw", None, {"c"}),
            ("POST", f"{GROUPS}/{self.group_x}/withdraw", None, {"x"}),
            ("POST", f"{PROPOSALS}/{self.p_open}/accept", {}, {"a"}),
            ("POST", f"{PROPOSALS}/{self.p_open}/decline", None, {"a"}),
            ("POST", f"{PROPOSALS}/{self.own_plan}/accept", {}, {"a"}),
            ("GET", f"{PROPOSALS}/{self.p_accepted}/comparison", None, {"a", "c"}),
            # Ids of the wrong kind are unknown ids for everyone, owners included.
            ("GET", f"{SHARED}/{a.user_id}/sessions", None, set()),
            ("GET", f"{GUARDIAN}/minors/{m.user_id}/proposals", None, set()),
            ("POST", f"{GUARDIAN}/grants/{self.link_gm}/approve", APPROVE_PLACEHOLDER, set()),
            ("POST", f"{LINKS}/{self.grant_mc}/accept", None, set()),
            ("POST", f"{GROUPS}/{self.p_open}/withdraw", None, set()),
            ("GET", f"{PROPOSALS}/{self.group_c}/comparison", None, set()),
            ("POST", f"{PROPOSALS}/{self.grant_ac}/decline", None, set()),
        ]
        return rows

    def snapshot(self) -> tuple[Any, ...]:
        with self.world.factory() as db:
            grants = sorted(
                (str(g.id), g.status, str(g.guardian_approved_by_user_id), g.purpose)
                for g in db.scalars(select(Grant))
            )
            links = sorted((str(link.id), link.status) for link in db.scalars(select(GuardianLink)))
            plans = sorted((str(p.id), p.status) for p in db.scalars(select(PlannedSession)))
            groups = sorted((str(g.id), str(g.withdrawn_at)) for g in db.scalars(select(GroupPlan)))
            logs = db.scalar(select(func.count()).select_from(AccessLogEntry))
        return (grants, links, plans, groups, logs)


ROUTE_TEMPLATES = [
    ("GET", f"{SHARED}/{{id}}/sessions", None),
    ("GET", f"{SHARED}/{{id}}/load/weekly?start=2026-10-05", None),
    ("GET", f"{SHARED}/{{id}}/wellness?start=2026-10-05&end=2026-10-11", None),
    ("GET", f"{SHARED}/{{id}}/soreness?start=2026-10-05&end=2026-10-11", None),
    ("GET", f"{SHARED}/{{id}}/matches", None),
    ("PATCH", f"{GRANTS}/{{id}}", {"purpose": "x"}),
    ("POST", f"{GRANTS}/{{id}}/revoke", None),
    ("POST", f"{LINKS}/{{id}}/accept", None),
    ("POST", f"{LINKS}/{{id}}/cancel", None),
    ("GET", f"{GUARDIAN}/minors/{{id}}/proposals", None),
    ("POST", f"{GUARDIAN}/grants/{{id}}/approve", APPROVE_PLACEHOLDER),
    ("POST", f"{GUARDIAN}/grants/{{id}}/revoke", None),
    ("POST", f"{GUARDIAN}/links/{{id}}/cancel", None),
    ("POST", f"{GROUPS}/{{id}}/withdraw", None),
    ("POST", f"{PROPOSALS}/{{id}}/accept", {}),
    ("POST", f"{PROPOSALS}/{{id}}/decline", None),
    ("GET", f"{PROPOSALS}/{{id}}/comparison", None),
]
"""Every Phase 5 route that takes an id in its path."""


def _fix_query(path: str) -> str:
    """Shared reads need their query; the targets above give the bare path."""
    for template_path in (p for _, p, _ in ROUTE_TEMPLATES if "?" in p):
        suffix = template_path.split("{id}")[1]
        bare = suffix.split("?")[0]
        if path.endswith(bare) and "?" not in path and path.startswith(SHARED):
            return path + "?" + suffix.split("?")[1]
    return path


def test_route_templates_cover_every_phase5_route_with_an_id(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    phase5 = (SHARED, GRANTS, LINKS, GUARDIAN, GROUPS, PROPOSALS)
    documented = {
        (method.upper(), path)
        for path, operations in spec["paths"].items()
        if "{" in path and path.startswith(phase5)
        for method in operations
    }
    ours = {
        (method, re.sub(r"\{id\}", "{x}", path.split("?")[0]))
        for method, path, _ in ROUTE_TEMPLATES
    }
    assert {(m, re.sub(r"\{[a-z_]+\}", "{x}", p)) for m, p in documented} == ours


@pytest.mark.parametrize("attacker", ["x", "c", "g", "a", "m"])
def test_idor_sweep_every_foreign_id_is_the_same_404_and_changes_nothing(
    world: World, attacker: str
) -> None:
    """Each actor tries every route with every id that is not theirs to use: the answer is the
    exact body of an unknown id (`{"detail": {"code": "not_found", ...}}`), never 200 or 403,
    nothing is written (grants, links, plans, groups, access log), and the body never echoes
    the id or a name."""
    scene = Scene(world)
    actor = scene.person(attacker)
    before = scene.snapshot()
    names = ("Ana", "Mila", "Mo", "Bo", "Xavier", "Coach", "Guardian")
    for method, path, body, legit in scene.targets():
        if attacker in legit:
            continue
        url = _fix_query(path)
        res = actor.client.request(method, url, json=body)
        assert res.status_code == 404, (attacker, method, url, res.status_code, res.text)
        assert res.json() == NOT_FOUND, (attacker, method, url)
        assert not any(name in res.text for name in names)
    assert scene.snapshot() == before


@pytest.mark.parametrize(("method", "template", "body"), ROUTE_TEMPLATES)
def test_random_ids_are_the_same_404_and_malformed_ids_are_422(
    world: World, method: str, template: str, body: Any
) -> None:
    person = world.person("Someone")
    res = person.client.request(method, template.format(id=uuid.uuid4()), json=body)
    assert res.status_code == 404 and res.json() == NOT_FOUND
    for bad in ("not-a-uuid", "123", "00000000-0000-0000-0000-00000000000g", "%20", "null"):
        res = person.client.request(method, template.format(id=bad), json=body)
        assert res.status_code == 422, (bad, res.status_code, res.text)
        assert res.json()["detail"][0]["loc"][:2] == ["path", res.json()["detail"][0]["loc"][1]]
    assert log_count(world) == 0


# --- category isolation: every non-owner path, one category at a time ------------------------


REQUIRED = {
    "training": "training",
    "load": "load",
    "wellness": "wellness",
    "soreness": "soreness",
    "matches": "matches",
    "comparison": "load",
    "digest": "load",
    "propose": "training",
    "groups": "training",
}


@pytest.mark.parametrize("granted", ALL)
def test_a_single_category_grant_opens_exactly_its_own_paths(world: World, granted: str) -> None:
    """A grant naming one category opens exactly the paths gated on it, across the shared reads,
    the comparison and digest (`load`), proposing and the recipient view (`training`). Each
    open path is logged with that category; no other category is ever logged."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    grant_id = world.grant(owner, coach, "coach", ["training", "load"])
    plan_id = accepted_proposal(world, owner, coach)
    # The digest path also needs the grant's `digest` option (at any age).
    tamper_grant(world, grant_id, categories=[granted], digest=True)
    with world.factory() as db:
        db.execute(delete(TABLES["access_log"]))
        db.commit()

    paths = every_coach_path(coach, owner, plan_id)
    opened = {
        name
        for name in ("training", "load", "wellness", "soreness", "matches", "comparison", "propose")
        if paths[name].status_code in {200, 201}
    }
    for name in opened | {"training", "load", "wellness", "soreness", "matches", "comparison"}:
        if name not in opened:
            assert paths[name].json() == NOT_FOUND, name
    if paths["propose"].status_code != 201:
        assert paths["propose"].json() == NOT_FOUND
    expected = {name for name, need in REQUIRED.items() if need == granted} - {"digest", "groups"}
    assert opened == expected
    recipients = [r for g in paths["groups"].json()["items"] for r in g["recipients"]]
    shown = [r for r in recipients if r["display_name"] is not None]
    assert bool(shown) is (granted == "training")
    assert (log_count(world, "coach.digest") == 1) is (granted == "load")
    with world.factory() as db:
        categories = set(db.scalars(select(AccessLogEntry.category)))
    assert categories == {granted}
    listed = paths["shared_athletes"].json()["items"]
    assert [item["categories"] for item in listed] == [[granted]]


def test_load_only_grantee_cannot_follow_session_ids_from_the_weekly_payload(world: World) -> None:
    """The weekly payload carries session ids (to link days); a `load`-only grantee who follows
    them into the owner-scoped routes gets the same 404 as an unknown id."""
    owner = world.person("Owner")
    session_id = seed_owner_data(owner)
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ["load"])
    weekly = shared_get(coach, owner.athlete_id, DataCategory.LOAD).json()
    assert [ref["session_id"] for ref in weekly["sessions"]] == [session_id]
    for path in (
        f"/api/v1/sessions/{session_id}",
        f"/api/v1/load/sessions/{session_id}",
        f"/api/v1/sessions/{session_id}/matches",
    ):
        res = coach.client.get(path)
        assert res.status_code in {404, 405}, path
        if res.status_code == 404:
            assert res.json() == NOT_FOUND
    res = coach.client.patch(f"/api/v1/sessions/{session_id}", json={"notes": "x"})
    assert res.status_code == 404
    assert coach.client.delete(f"/api/v1/sessions/{session_id}").status_code == 404
    assert owner.client.get(f"/api/v1/sessions/{session_id}").status_code == 200


# --- free-text leakage sweep ------------------------------------------------------------------

SENTINEL = "zqx"
"""Every athlete-written string below contains this marker; no non-owner response may."""


def seed_free_text(owner: Person, coach: Person) -> None:
    """Athlete free text in every place the owner can write it (the plan title is safe text).
    `coach` must already hold a `training` grant (one proposal is accepted with adjustments)."""
    client = owner.client
    res = client.post(
        "/api/v1/sessions",
        json=make_create_payload(
            original_text="ZQXORIGINAL 60 min hitting",
            session_date="2026-10-06",
            duration_min=60,
            session_rpe=6,
            notes="ZQXNOTE",
            activities=[
                make_activity(name_raw="ZQXMAPPED", duration_min=30, assumptions=["ZQXASSUME"]),
                make_activity(
                    name_raw="ZQXUNMAPPED", canonical_id=None, kind="other", duration_min=10
                ),
            ],
        ),
    )
    assert res.status_code == 201, res.text
    session_id = res.json()["id"]
    res = client.post(
        "/api/v1/tournaments",
        json={
            "name": "ZQXTOURNAMENT",
            "start_date": "2026-10-05",
            "end_date": "2026-10-07",
            "location": "ZQXLOCATION",
        },
    )
    assert res.status_code == 201, res.text
    res = client.post(
        f"/api/v1/sessions/{session_id}/matches",
        json={
            "score": "6-4 6-3",
            "result": "won",
            "opponent_level": "ZQXOPPONENT",
            "tournament_id": res.json()["id"],
        },
    )
    assert res.status_code == 201, res.text
    wellness = {"sleep_quality": 5, "fatigue": 3, "stress": 2, "soreness": 4, "note": "ZQXWELL"}
    assert client.put("/api/v1/wellness/2026-10-06", json=wellness).status_code == 200
    res = client.post(
        "/api/v1/soreness",
        json={
            "date": "2026-10-06",
            "region_id": "knee",
            "severity": 3,
            "kind": "soreness",
            "note": "ZQXSORE",
        },
    )
    assert res.status_code == 201, res.text
    res = client.post("/api/v1/equipment", json={"kind": "racket", "name": "ZQXRACKET"})
    assert res.status_code == 201, res.text
    res = client.post(
        "/api/v1/vocabulary",
        json={"phrase": "zqx drill", "canonical_id": "tennis_side_to_side_drill"},
    )
    assert res.status_code in {200, 201}, res.text
    res = client.post(
        PLANS,
        json={"title": "Zqx own plan", "planned_date": "2026-10-08", "plan": make_session()},
    )
    assert res.status_code == 201, res.text
    # A coach proposal accepted with the athlete's own words in the adjustments.
    assert propose(coach, [owner]).status_code == 201
    proposal = only_proposal(owner)
    adjusted = make_session(
        [make_activity(name_raw="ZQXADJUSTED", duration_min=25, assumptions=["ZQXADJASSUME"])],
        duration_min=50,
        session_rpe=7,
        notes="ZQXADJNOTE",
    )
    res = client.post(
        f"{PROPOSALS}/{proposal['id']}/accept",
        json={"adjustments": adjusted, "original_text": "ZQXACCEPTTEXT"},
    )
    assert res.status_code == 201, res.text


def non_owner_texts(coach: Person, guardian: Person, owners: list[Person]) -> list[str]:
    """Every response body the coach and the guardian can obtain about `owners`."""
    texts: list[str] = []
    for viewer in (coach, guardian):
        texts.append(viewer.client.get(SHARED).text)
        for owner in owners:
            for category in ENDPOINTS:
                texts.append(shared_get(viewer, owner.athlete_id, category).text)
            texts.append(
                viewer.client.get(
                    f"{SHARED}/{owner.athlete_id}/load/weekly", params={"start": "2026-10-12"}
                ).text
            )
            texts.append(viewer.client.get(f"{GUARDIAN}/minors/{owner.athlete_id}/proposals").text)
        texts.append(viewer.client.get(f"{GUARDIAN}/minors").text)
        texts.append(viewer.client.get(DIGEST, params={"start": WEEK.isoformat()}).text)
        texts.append(viewer.client.get(DIGEST, params={"start": "2026-10-12"}).text)
        groups = viewer.client.get(GROUPS)
        texts.append(groups.text)
        for group in groups.json()["items"]:
            for recipient in group["recipients"]:
                texts.append(
                    viewer.client.get(
                        f"{PROPOSALS}/{recipient['planned_session_id']}/comparison"
                    ).text
                )
        texts.append(viewer.client.get(ACCESS_LOG).text)
        texts.append(viewer.client.get(PROPOSALS).text)
        texts.append(viewer.client.get(GRANTS).text)
    for group in coach.client.get(GROUPS).json()["items"]:
        texts.append(coach.client.post(f"{GROUPS}/{group['id']}/withdraw").text)
    return texts


def test_no_athlete_free_text_reaches_any_non_owner_response_or_the_logs(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    """Sentinels in session notes, original text, mapped and unmapped activity names,
    assumptions, wellness and soreness notes, opponent level, tournament name and location,
    equipment name, a saved phrase, an own plan title and an accepted proposal's adjustments and
    text, for an adult and for a minor whose guardian holds a guardian-role grant: none appears
    in any response the coach or the guardian can obtain, nor in any log line."""
    with caplog.at_level(logging.DEBUG):
        adult = world.person("Adult")
        teen = world.person("Teen", MINOR_DOB)
        coach = world.person("Coach")
        guardian = world.person("Guardian")
        world.link(guardian, teen)
        world.grant(adult, coach, "coach", ALL)
        teen_grant = world.grant(teen, coach, "coach", ALL, approver=guardian)
        set_digest(world, teen_grant)
        world.grant(teen, guardian, "guardian", ALL)
        seed_free_text(adult, coach)
        seed_free_text(teen, coach)
        texts = non_owner_texts(coach, guardian, [adult, teen])
    assert log_count(world) > 0  # the reads above were allowed, not denied
    leaks = [text for text in texts if SENTINEL in text.lower()]
    assert leaks == []
    assert SENTINEL not in caplog.text.lower()


def test_count_unit_written_by_the_athlete_never_reaches_a_grantee(world: World) -> None:
    """`count_unit` is athlete-written text (1-40 characters, any words: "serves", but also
    anything else). Through a `training` or `load` grant the grantee must not receive it
    verbatim (docs/API.md "Shared reads": free text never leaves through a grant)."""
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    activity = make_activity(duration_min=20, count=40, count_unit="zqx call me after practice")
    res = owner.client.post(
        "/api/v1/sessions",
        json=make_create_payload(session_date="2026-10-06", activities=[activity]),
    )
    assert res.status_code == 201, res.text
    leaking = []
    for category in ENDPOINTS:
        res = shared_get(coach, owner.athlete_id, category)
        assert res.status_code == 200
        if SENTINEL in res.text.lower():
            leaking.append(category.value)
    assert leaking == []


def test_an_unknown_canonical_id_written_by_the_athlete_never_reaches_a_grantee(
    world: World,
) -> None:
    """`canonical_id` accepts any `[a-z0-9_]+` (80 characters) on `POST /sessions`, so an id that
    is not a knowledge-base entry is athlete-chosen words ("zqx_meet_at_the_park"). A grantee
    must not receive it: shared activities replace `name_raw` for unknown ids, and the id
    itself must not carry the words either."""
    owner = world.person("Owner")
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    activity = make_activity(canonical_id="zqx_meet_at_the_park", duration_min=20)
    res = owner.client.post(
        "/api/v1/sessions",
        json=make_create_payload(session_date="2026-10-06", activities=[activity]),
    )
    assert res.status_code == 201, res.text
    leaking = []
    for category in ENDPOINTS:
        res = shared_get(coach, owner.athlete_id, category)
        assert res.status_code == 200
        if SENTINEL in res.text.lower():
            leaking.append(category.value)
    assert leaking == []


# --- access log -------------------------------------------------------------------------------


def test_access_log_records_every_allowed_read_in_order_and_no_denial(
    world: World, clock: Clock
) -> None:
    """One row per allowed non-owner read on every path (five reads, digest, proposal, recipient
    view, comparison), each at its own injected instant; denials in between (a stranger, the
    coach on a category it lacks after narrowing, another coach's comparison, the digest of a
    non-sharing athlete) add nothing. The owner sees them newest first with the clock's times;
    no one else sees any of them."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    stranger = world.person("Stranger")
    other = world.person("OtherAthlete")
    grant_id = world.grant(owner, coach, "coach", ALL)
    tamper_grant(world, grant_id, digest=True)  # the digest path needs the option, at any age
    plan_id = accepted_proposal(world, owner, coach)  # 1 row: planning.propose at NOW
    expected: list[tuple[str, str, datetime]] = [("training", "planning.propose", NOW)]

    def tick(minutes: int) -> datetime:
        clock.now = NOW + timedelta(minutes=minutes)
        return clock.now

    def read(category: DataCategory) -> Any:
        return lambda: shared_get(coach, owner.athlete_id, category)

    week = {"start": WEEK.isoformat()}
    steps: list[tuple[str, str, Any]] = [
        *[(c.value, permissions_endpoint(ENDPOINTS[c][0]), read(c)) for c in ENDPOINTS],
        ("load", "coach.digest", lambda: coach.client.get(DIGEST, params=week)),
        (
            "load",
            "planning.comparison",
            lambda: coach.client.get(f"{PROPOSALS}/{plan_id}/comparison"),
        ),
        ("training", "planning.groups", lambda: coach.client.get(GROUPS)),
    ]
    for minute, (category, endpoint, call) in enumerate(steps, start=1):
        at = tick(minute * 2)
        assert call().status_code == 200
        expected.append((category, endpoint, at))
        tick(minute * 2 + 1)  # denials in between
        assert shared_get(stranger, owner.athlete_id, DataCategory.TRAINING).status_code == 404
        assert stranger.client.get(f"{PROPOSALS}/{plan_id}/comparison").status_code == 404
        assert shared_get(coach, other.athlete_id, DataCategory.LOAD).status_code == 404
    tamper_grant(world, grant_id, categories=["training"])
    tick(100)
    assert shared_get(coach, owner.athlete_id, DataCategory.LOAD).status_code == 404
    assert coach.client.get(f"{PROPOSALS}/{plan_id}/comparison").status_code == 404
    coach.client.get(DIGEST, params={"start": WEEK.isoformat()})

    with world.factory() as db:
        rows = list(
            db.scalars(
                select(AccessLogEntry).order_by(AccessLogEntry.created_at, AccessLogEntry.id)
            )
        )
    assert [(r.category, r.endpoint, r.created_at) for r in rows] == expected
    assert all(r.viewer_user_id == coach.user_id and r.grant_id == grant_id for r in rows)
    assert all(r.owner_athlete_id == owner.athlete_id for r in rows)

    body = owner.client.get(ACCESS_LOG, params={"limit": 100}).json()
    assert body["total"] == len(expected)
    assert [(i["category"], datetime.fromisoformat(i["viewed_at"])) for i in body["items"]] == [
        (category, at) for category, _, at in reversed(expected)
    ]
    assert {i["viewer_display_name"] for i in body["items"]} == {"Coach"}
    assert {i["role"] for i in body["items"]} == {"coach"}
    for person in (coach, stranger, other):
        assert person.client.get(ACCESS_LOG).json()["total"] == 0


def permissions_endpoint(path: str) -> str:
    return f"/api/v1/shared/athletes/{{athlete_id}}/{path}"


def test_access_log_survives_the_viewer_account_being_removed(world: World) -> None:
    """There is no account-deletion route in Phase 5 (Phase 6 export/deletion), so the
    viewer's `users` row is removed directly in the database: the owner keeps every row, with
    the viewer's name and the grant's role shown as null (docs/API.md "Access log")."""
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    world.grant(owner, coach, "coach", ALL)
    for category in ENDPOINTS:
        assert shared_get(coach, owner.athlete_id, category).status_code == 200
    with world.factory() as db:
        db.execute(delete(TABLES["athletes"]).where(TABLES["athletes"].c.user_id == coach.user_id))
        db.execute(delete(TABLES["users"]).where(TABLES["users"].c.id == coach.user_id))
        db.commit()
    body = owner.client.get(ACCESS_LOG).json()
    assert body["total"] == len(ENDPOINTS)
    assert all(i["viewer_display_name"] is None and i["role"] is None for i in body["items"])
    with world.factory() as db:
        rows = list(db.scalars(select(AccessLogEntry)))
    assert len(rows) == len(ENDPOINTS)
    assert all(r.viewer_user_id is None and r.grant_id is None for r in rows)
    assert owner.client.get(GRANTS).json() == {"items": []}


def test_access_log_route_takes_no_id_and_has_no_write_method(client: TestClient) -> None:
    """Inventory: the only access-log route is `GET /sharing/access-log` (no path parameter, so
    no one can name another owner's log), and no route of any method writes to it."""
    spec = client.get("/openapi.json").json()
    paths = {path: set(ops) for path, ops in spec["paths"].items() if "access" in path.lower()}
    assert paths == {"/api/v1/sharing/access-log": {"get"}}
    params = spec["paths"]["/api/v1/sharing/access-log"]["get"].get("parameters", [])
    assert {p["in"] for p in params} == {"query"}
    assert {p["name"] for p in params} == {"limit", "offset"}


# --- AC5.6 route inventory --------------------------------------------------------------------

MESSAGING = re.compile(
    r"\b(message|messages|messaging|chat|chats|comment|comments|inbox|dm|dms|direct[ _-]?message"
    r"|conversation|conversations|reply|replies|thread|threads|mailbox)\b",
    re.IGNORECASE,
)


def _words(text: str) -> str:
    """snake_case, kebab-case and path separators become spaces so `\\b` sees each word."""
    return re.sub(r"[_\-/{}.]+", " ", text)


def test_no_route_path_summary_operation_id_or_tag_suggests_messaging(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    offenders: list[str] = []
    for path, operations in spec["paths"].items():
        if MESSAGING.search(_words(path)):
            offenders.append(path)
        for method, operation in operations.items():
            for field in ("summary", "operationId"):
                value = str(operation.get(field, ""))
                if MESSAGING.search(_words(value)):
                    offenders.append(f"{method} {path} {field}={value}")
            for tag in operation.get("tags", []):
                if MESSAGING.search(_words(tag)):
                    offenders.append(f"{method} {path} tag={tag}")
    assert offenders == []


def test_the_messaging_pattern_catches_what_it_should(client: TestClient) -> None:
    """Self-test of the inventory regex (so a pass above is meaningful)."""
    for bad in ("/api/v1/messages", "send_message_api", "Direct Message", "/coach/inbox/{id}",
                "list_dm_threads", "post-comment", "Chat"):  # fmt: skip
        assert MESSAGING.search(_words(bad)), bad
    for ok in ("/api/v1/planning/proposals", "admin", "list_grants", "random_dmz"):
        assert not MESSAGING.search(_words(ok)), ok
