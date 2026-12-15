"""The hand-entered activity distance and the wearable distance are different data
(2026-12-04, migration 0029).

`activities.reported_distance_m` is what the athlete typed for one activity: `training` data,
shared with a `training` grant like the rest of the activity. `wearable_workouts.distance_m`
comes from a device and has no shared path at all. The two never share a name, so the
key-based privacy guards (`WEARABLE_KEYS`) keep working unchanged.
"""

import datetime as dt
from typing import Any

from app.db.models import ACTIVITY_MANUAL_FIELDS
from app.schemas.session import ActivityOut, ActivityPatch
from tests.conftest import api_patch_activity, collect_keys
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    WORKOUTS,
    berlin,
    clock,
    create_session,
    fixture_bytes,
    imported,
    only_workouts,
    settings_box,
    upload_dir,
    world,
)
from tests.test_edge_phase6_privacy import WEARABLE_KEYS
from tests.test_permissions import ENDPOINTS, World, shared_get

WEARABLE_DISTANCE_M = 7200.0  # the running workout of the import fixture
REPORTED_DISTANCE_M = 5150.5  # typed by the athlete; a value no fixture holds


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


def test_the_activity_field_cannot_be_mistaken_for_a_wearable_field() -> None:
    assert ACTIVITY_MANUAL_FIELDS == ("reported_distance_m",)
    for model in (ActivityOut, ActivityPatch):
        assert "reported_distance_m" in model.model_fields
        assert WEARABLE_KEYS.isdisjoint(model.model_fields)
    assert "distance_m" in WEARABLE_KEYS  # the guard still names the wearable field


def test_reported_distance_is_shared_and_wearable_distance_never_is(
    world: World,  # noqa: F811
) -> None:
    ana = berlin(world)
    coach = berlin(world, "Coach")
    linked = create_session(ana, dt.date(2026, 10, 5))
    imported(ana, fixture_bytes())
    workouts = {i["workout"]["workout_type"]: i["workout"] for i in only_workouts(ana)}
    assert workouts["running"]["distance_m"] == WEARABLE_DISTANCE_M  # the owner sees their own
    res = ana.client.post(
        f"{WORKOUTS}/{workouts['tennis']['id']}/link",
        json={"session_id": linked, "use_wearable_duration": True},
    )
    assert res.status_code == 200
    res = ana.client.post(f"{WORKOUTS}/{workouts['running']['id']}/add", json={"session_rpe": 5})
    assert res.status_code == 200
    # The athlete types a distance on the hand-logged session.
    patched = api_patch_activity(
        ana.client, linked, 0, {"reported_distance_m": REPORTED_DISTANCE_M}
    )
    assert patched.status_code == 200, patched.text

    world.grant(ana, coach, "coach", ["training", "load", "wellness", "soreness", "matches"])
    seen: list[float | None] = []
    for category in ENDPOINTS:
        res = shared_get(coach, ana.athlete_id, category)
        assert res.status_code == 200, (category, res.text)
        body = res.json()
        keys: set[str] = set()
        collect_keys(body, keys)
        assert keys.isdisjoint(WEARABLE_KEYS), (category, keys & WEARABLE_KEYS)
        assert WEARABLE_DISTANCE_M not in _numbers(body, set()), category
        if "reported_distance_m" in keys:
            seen += [
                activity["reported_distance_m"]
                for session in body["items"]
                for activity in session["activities"]
            ]
    # Shared with the training grant: the typed value on its activity. The session added from
    # the running workout has no reported distance: the device's distance was not copied.
    assert sorted(seen, key=lambda v: (v is not None, v)) == [None, REPORTED_DISTANCE_M]
