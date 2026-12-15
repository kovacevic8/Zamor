"""Phase 7b review fix A: a personal and a team-scoped grant to the same person can coexist
(P7-D17), so every site that needs a property of the grant (proposer role, digest role and the
`digest` option) must pick a grant that has it, not the first effective grant.

Each site is tested with one qualifying and one non-qualifying grant to the same person, in
both creation orders, and with the qualifying grant personal or team-scoped. The `access_log`
row must name the grant that allowed the access.
"""

import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now
from app.db.models import AccessLogEntry
from tests.phase7b_helpers import set_grant, store_grant
from tests.test_permissions import NOW, WEEK, Clock, Person, World, seed_owner_data
from tests.test_phase7b_records import make_team, member
from tests.test_planning_api import DIGEST, GROUPS, PROPOSALS, _session, propose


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


CASES = [
    # (personal grant role, team grant role, which one qualifies, qualifying grant first?)
    pytest.param("physio", "coach", "team", True, id="team-coach-first"),
    pytest.param("physio", "coach", "team", False, id="team-coach-second"),
    pytest.param("coach", "physio", "personal", True, id="personal-coach-first"),
    pytest.param("coach", "physio", "personal", False, id="personal-coach-second"),
]


def two_grants(
    world: World,
    ana: Person,
    dual: Person,
    personal_role: str,
    team_role: str,
    categories: dict[str, list[str]],
    qualifying: str,
    qualifying_first: bool,
) -> dict[str, uuid.UUID]:
    """A personal grant and a team-scoped grant from `ana` to `dual`, created in the order
    asked for (`find_effective_grant` orders by `created_at`)."""
    team = make_team(world, "Team A")
    member(world, team, ana, "athlete")
    member(world, team, dual, team_role)
    ids = {
        "personal": store_grant(world, ana, dual, personal_role, categories[personal_role]),
        "team": store_grant(world, ana, dual, team_role, categories[team_role], team),
    }
    other = "team" if qualifying == "personal" else "personal"
    first, second = (qualifying, other) if qualifying_first else (other, qualifying)
    set_grant(world, ids[first], created_at=NOW - timedelta(days=12))
    set_grant(world, ids[second], created_at=NOW - timedelta(days=11))
    return ids


def logged_grants(world: World, owner: Person, endpoint: str) -> list[uuid.UUID | None]:
    with world.factory() as db:
        return list(
            db.scalars(
                select(AccessLogEntry.grant_id).where(
                    AccessLogEntry.owner_athlete_id == owner.athlete_id,
                    AccessLogEntry.endpoint == endpoint,
                )
            ).all()
        )


TRAINING = {"coach": ["training"], "physio": ["training"]}


@pytest.mark.parametrize(("personal_role", "team_role", "qualifying", "first"), CASES)
def test_proposal_uses_the_proposer_role_grant(
    world: World, personal_role: str, team_role: str, qualifying: str, first: bool
) -> None:
    """`authorize_proposal` (and the `authorize` inside it)."""
    ana, dual = world.person("Ana"), world.person("Dual")
    ids = two_grants(world, ana, dual, personal_role, team_role, TRAINING, qualifying, first)
    res = propose(dual, [ana])
    assert res.status_code == 201, res.text
    assert logged_grants(world, ana, "planning.propose") == [ids[qualifying]]


@pytest.mark.parametrize(("personal_role", "team_role", "qualifying", "first"), CASES)
def test_open_proposal_stays_visible_while_a_proposer_role_grant_is_live(
    world: World, personal_role: str, team_role: str, qualifying: str, first: bool
) -> None:
    """`_visible_to_owner` (hiding a lapsed proposer's proposals from the athlete)."""
    ana, dual = world.person("Ana"), world.person("Dual")
    ids = two_grants(world, ana, dual, personal_role, team_role, TRAINING, qualifying, first)
    assert propose(dual, [ana]).status_code == 201
    (item,) = ana.client.get(PROPOSALS).json()["items"]
    assert item["status"] == "proposed"
    # Once the proposer-role grant ends, the remaining physio grant does not keep it visible.
    set_grant(world, ids[qualifying], status="revoked", revoked_at=NOW - timedelta(minutes=1))
    assert ana.client.get(PROPOSALS).json() == {"items": []}


@pytest.mark.parametrize(("personal_role", "team_role", "qualifying", "first"), CASES)
def test_group_recipient_is_shown_through_the_proposer_role_grant(
    world: World, personal_role: str, team_role: str, qualifying: str, first: bool
) -> None:
    """`_recipient` (a group recipient's name and status)."""
    ana, dual = world.person("Ana"), world.person("Dual")
    ids = two_grants(world, ana, dual, personal_role, team_role, TRAINING, qualifying, first)
    assert propose(dual, [ana]).status_code == 201
    (group,) = dual.client.get(GROUPS).json()["items"]
    (recipient,) = group["recipients"]
    assert recipient["display_name"] == "Ana" and recipient["status"] == "proposed"
    assert logged_grants(world, ana, "planning.groups") == [ids[qualifying]]
    # The physio grant alone does not show the recipient.
    set_grant(world, ids[qualifying], status="revoked", revoked_at=NOW - timedelta(minutes=1))
    (group,) = dual.client.get(GROUPS).json()["items"]
    (recipient,) = group["recipients"]
    assert recipient["display_name"] is None and recipient["status"] is None
    assert logged_grants(world, ana, "planning.groups") == [ids[qualifying]]


DIGEST_CASES = [
    # (personal role, team role, which qualifies, qualifying first?, digest on the other one)
    pytest.param("nutritionist", "coach", "team", True, True, id="team-coach-first"),
    pytest.param("nutritionist", "coach", "team", False, True, id="team-coach-second"),
    pytest.param("coach", "nutritionist", "personal", True, True, id="personal-coach-first"),
    pytest.param("coach", "nutritionist", "personal", False, True, id="personal-coach-second"),
    pytest.param("coach", "coach", "team", True, False, id="digest-off-personal-second"),
    pytest.param("coach", "coach", "team", False, False, id="digest-off-personal-first"),
    pytest.param("coach", "coach", "personal", True, False, id="digest-off-team-second"),
    pytest.param("coach", "coach", "personal", False, False, id="digest-off-team-first"),
]


@pytest.mark.parametrize(
    ("personal_role", "team_role", "qualifying", "first", "other_digest"), DIGEST_CASES
)
def test_digest_uses_a_digest_role_grant_with_digest_on(
    world: World,
    personal_role: str,
    team_role: str,
    qualifying: str,
    first: bool,
    other_digest: bool,
) -> None:
    """`coach_digest`: the other grant is either a non-digest role with `digest` on, or a
    digest role with `digest` off."""
    ana, dual = world.person("Ana"), world.person("Dual")
    _session(ana, WEEK - timedelta(days=6), 20, 3)
    seed_owner_data(ana)
    load = {"coach": ["load"], "nutritionist": ["load"]}
    ids = two_grants(world, ana, dual, personal_role, team_role, load, qualifying, first)
    other = "team" if qualifying == "personal" else "personal"
    set_grant(world, ids[qualifying], digest=True)
    set_grant(world, ids[other], digest=other_digest)
    res = dual.client.get(DIGEST, params={"start": WEEK.isoformat()})
    assert res.status_code == 200, res.text
    assert logged_grants(world, ana, "coach.digest") == [ids[qualifying]]
    assert [item["display_name"] for item in res.json()["items"]] == ["Ana"]
