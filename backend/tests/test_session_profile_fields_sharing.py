"""Sharing rules for the fields of migration 0030 (medical and biomechanics review, package S).

Nothing new is shared. A `training` grant, which already carries the session, now also shows
its start time; a `matches` grant, which already carries the match, also shows its format, games
and singles or doubles. Differential effort, the rating time and everything derived from it, the
profile's maximum heart rate and backhand, and the wearable-derived share of maximum heart rate
never leave the athlete's own endpoints.
"""

from typing import Any

from app.schemas.sharing import SharedAthleteOut, SharedSessionOut
from tests.conftest import collect_keys, make_create_payload
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    SESSIONS,
    WEEKLY,
    WORKOUTS,
    berlin,
    clock,
    fixture_bytes,
    imported,
    only_workouts,
    settings_box,
    upload_dir,
    world,
)
from tests.test_edge_phase6_privacy import WEARABLE_KEYS
from tests.test_permissions import ENDPOINTS, MINOR_DOB, SHARED, World, shared_get

PROFILE = "/api/v1/auth/profile"
OWNER_ONLY_KEYS = {
    "effort_legs",
    "effort_upper_body",
    "effort_breathing",
    "rpe_rated_at",
    "rating_delay_hours",
    "rating_recalled",
    "hours_since_previous_session",
    "avg_hr_pct_of_max",
    "max_heart_rate",
    "backhand",
}
MAX_HEART_RATE = 187
EFFORTS = {"effort_legs": 7.3, "effort_upper_body": 4.1, "effort_breathing": 9.7}
OWNER_ONLY_NUMBERS = {float(MAX_HEART_RATE), *EFFORTS.values(), 142.0, 178.0}
"""The entered maximum, the three ratings and the fixture workout's average / maximum HR."""


def _numbers(node: Any, out: set[float]) -> set[float]:
    if isinstance(node, dict):
        for value in node.values():
            _numbers(value, out)
    elif isinstance(node, list):
        for value in node:
            _numbers(value, out)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        out.add(float(node))
    return out


def _strings(node: Any, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        for value in node.values():
            _strings(value, out)
    elif isinstance(node, list):
        for value in node:
            _strings(value, out)
    elif isinstance(node, str):
        out.add(node)
    return out


def _seed(world: World, owner: Any) -> str:  # noqa: F811
    """A session with every new field, a match with its detail, a linked tennis workout
    (average heart rate 142) and a profile with a maximum heart rate. Returns the session id."""
    res = owner.client.patch(
        PROFILE, json={"max_heart_rate": MAX_HEART_RATE, "backhand": "two_handed"}
    )
    assert res.status_code == 200, res.text
    payload = make_create_payload(session_date="2026-10-05", duration_min=60, session_rpe=6)
    payload["extras"] = {
        "matches": [{"score": "6-4 6-4", "result": "won", "opponent_level": "club"}]
    }
    payload["match_details"] = [
        {"position": 0, "format": "best_of_3", "games_played": 20, "doubles": True}
    ]
    payload.update({"start_time": "18:00", **EFFORTS})
    res = owner.client.post(SESSIONS, json=payload)
    assert res.status_code == 201, res.text
    session_id: str = res.json()["id"]
    imported(owner, fixture_bytes())
    items = {i["workout"]["workout_type"]: i["workout"]["id"] for i in only_workouts(owner)}
    res = owner.client.post(
        f"{WORKOUTS}/{items['tennis']}/link",
        json={"session_id": session_id, "use_wearable_duration": False},
    )
    assert res.status_code == 200, res.text
    return session_id


def test_the_shared_models_do_not_declare_an_owner_only_field() -> None:
    for model in (SharedSessionOut, SharedAthleteOut):
        assert OWNER_ONLY_KEYS.isdisjoint(model.model_fields), model.__name__
    assert "start_time" in SharedSessionOut.model_fields
    # The derived heart-rate share is not one of the wearable keys the older guards list, so
    # this file guards it by name.
    assert "avg_hr_pct_of_max" not in WEARABLE_KEYS


def test_the_owner_sees_every_new_field_on_their_own_session(world: World) -> None:  # noqa: F811
    ana = berlin(world)
    session_id = _seed(world, ana)
    body = ana.client.get(f"{SESSIONS}/{session_id}").json()
    assert body["start_time"] == "18:00:00"
    assert {key: body[key] for key in EFFORTS} == EFFORTS
    assert body["rpe_rated_at"] is not None
    # 142 / 187 = 75.9 % -> 76.
    assert body["avg_hr_pct_of_max"] == 76
    (match,) = body["matches"]
    assert (match["format"], match["games_played"], match["doubles"]) == ("best_of_3", 20, True)
    # The owner's own weekly view words the backhand beside their counts (engine 0.8.0 sites).
    weekly = ana.client.get(WEEKLY, params={"start": "2026-10-05"}).json()
    facts = {fact["key"]: fact["value"] for site in weekly["sites"] for fact in site["facts"]}
    assert facts.get("backhand") == "two_handed"
    # Without an entered maximum there is no share.
    assert ana.client.patch(PROFILE, json={"max_heart_rate": None}).status_code == 200
    assert ana.client.get(f"{SESSIONS}/{session_id}").json()["avg_hr_pct_of_max"] is None


def test_a_grantee_sees_start_time_and_match_detail_and_nothing_owner_only(
    world: World,  # noqa: F811
) -> None:
    ana = berlin(world)
    coach = berlin(world, "Coach")
    session_id = _seed(world, ana)
    world.grant(ana, coach, "coach", ["training", "load", "wellness", "soreness", "matches"])

    bodies: dict[str, Any] = {}
    for category in ENDPOINTS:
        res = shared_get(coach, ana.athlete_id, category)
        assert res.status_code == 200, (category, res.text)
        bodies[str(category.value)] = res.json()
    listing = coach.client.get(SHARED)
    assert listing.status_code == 200
    bodies["athletes"] = listing.json()
    assert [item["athlete_id"] for item in bodies["athletes"]["items"]] == [str(ana.athlete_id)]

    for label, body in bodies.items():
        keys: set[str] = set()
        collect_keys(body, keys)
        assert keys.isdisjoint(OWNER_ONLY_KEYS), (label, keys & OWNER_ONLY_KEYS)
        assert keys.isdisjoint(WEARABLE_KEYS), (label, keys & WEARABLE_KEYS)
        assert OWNER_ONLY_NUMBERS.isdisjoint(_numbers(body, set())), label
        # The backhand answer is not a value anywhere either (the weekly `sites` block, which
        # words it beside the athlete's own counts, is set for the owner's view only).
        assert "two_handed" not in _strings(body, set()), label

    # What the existing categories now also carry.
    (session,) = [item for item in bodies["training"]["items"] if item["id"] == session_id]
    assert session["start_time"] == "18:00:00"
    assert "matches" not in session  # a `training` grant still does not reveal matches
    (match,) = bodies["matches"]["items"]
    assert (match["format"], match["games_played"], match["doubles"]) == ("best_of_3", 20, True)
    assert match["opponent_level"] is None  # unchanged: never shared

    # The owner's own endpoints stay closed to the grantee, whatever the grant.
    assert coach.client.get(f"{SESSIONS}/{session_id}").status_code == 404
    assert coach.client.patch(f"{SESSIONS}/{session_id}", json={"effort_legs": 1}).status_code == (
        404
    )
    me = coach.client.get("/api/v1/auth/me").json()["athlete"]
    assert (me["max_heart_rate"], me["backhand"]) == (None, None)


def test_a_training_only_grant_shows_start_time_but_no_match_detail(
    world: World,  # noqa: F811
) -> None:
    ana = berlin(world)
    coach = berlin(world, "Coach")
    session_id = _seed(world, ana)
    world.grant(ana, coach, "coach", ["training"])
    sessions = coach.client.get(f"{SHARED}/{ana.athlete_id}/sessions").json()["items"]
    assert [item["start_time"] for item in sessions if item["id"] == session_id] == ["18:00:00"]
    assert coach.client.get(f"{SHARED}/{ana.athlete_id}/matches").status_code == 404


def test_without_a_grant_nothing_is_readable(world: World) -> None:  # noqa: F811
    ana = berlin(world)
    stranger = berlin(world, "Stranger")
    _seed(world, ana)
    for path in ("sessions", "matches"):
        assert stranger.client.get(f"{SHARED}/{ana.athlete_id}/{path}").status_code == 404, path


def test_a_minors_new_fields_follow_the_same_rules(world: World) -> None:  # noqa: F811
    """A minor's fields are stored and read by the minor exactly as an adult's, and an adult
    without a grant reads none of them."""
    kid = world.person("Kid", dob=MINOR_DOB, timezone="Europe/Berlin")
    adult = berlin(world, "Adult")
    session_id = _seed(world, kid)
    body = kid.client.get(f"{SESSIONS}/{session_id}").json()
    assert (body["start_time"], body["avg_hr_pct_of_max"]) == ("18:00:00", 76)
    assert adult.client.get(f"{SESSIONS}/{session_id}").status_code == 404
    for path in ("sessions", "matches"):
        assert adult.client.get(f"{SHARED}/{kid.athlete_id}/{path}").status_code == 404, path
