"""Phase 6 T4, AC6.2: imported workouts never change a load until the athlete confirms.

Weekly and session load API output is byte-identical before and after an import, after ignoring
a workout and after a plain link; it changes only after a link with the wearable duration or an
"add as session". Suggestions are deterministic and one-to-one; confirmed links are one-to-one
(service checks and unique constraints); everything is owner-only.
"""

import datetime as dt
import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Correction, TrainingSession, WearableWorkout
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    WEEK,
    WEEKLY,
    WORKOUTS,
    batch_workout,
    berlin,
    clock,
    create_session,
    fixture_bytes,
    only_workouts,
    post_batch,
    settings_box,
    upload,
    upload_dir,
    world,
)
from tests.test_permissions import Person, World

EXPLAIN = "/api/v1/load/sessions"
TENNIS_START = dt.datetime(2026, 10, 5, 15, 0, tzinfo=dt.UTC)  # 17:00 in Berlin, 90 min


def _weekly(person: Person) -> bytes:
    res = person.client.get(WEEKLY, params={"start": WEEK.isoformat()})
    assert res.status_code == 200, res.text
    return res.content


def _explain(person: Person, session_id: str) -> dict[str, Any]:
    res = person.client.get(f"{EXPLAIN}/{session_id}")
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _workout_id(person: Person, workout_type: str) -> str:
    items = [i for i in only_workouts(person) if i["workout"]["workout_type"] == workout_type]
    assert len(items) == 1
    return str(items[0]["workout"]["id"])


def _load_numbers(person: Person, session_id: str) -> tuple[Any, Any]:
    body = _explain(person, session_id)
    return body["estimate"]["session_rpe_load"], body["estimate"]["source"]


def _post(person: Person, workout_id: str, action: str, body: dict[str, Any] | None = None) -> Any:
    return person.client.post(f"{WORKOUTS}/{workout_id}/{action}", json=body or {})


# --- AC6.2: byte-identical until confirmed -----------------------------------------------------


def test_weekly_and_session_loads_are_identical_until_the_athlete_confirms(world: World) -> None:
    ana = berlin(world)
    tennis = create_session(ana, dt.date(2026, 10, 5), duration=60, rpe=6)
    create_session(
        ana, dt.date(2026, 10, 7), sport="strength", duration=45, rpe=7,
        canonical_id="back_squat", kind="strength",
    )  # fmt: skip
    weekly_before = _weekly(ana)
    explain_before = _explain(ana, tennis)

    assert upload(ana, fixture_bytes()).status_code == 201
    assert _weekly(ana) == weekly_before
    assert _explain(ana, tennis) == explain_before

    strength = _workout_id(ana, "traditional_strength_training")
    assert _post(ana, strength, "ignore").status_code == 200
    assert _weekly(ana) == weekly_before

    workout = _workout_id(ana, "tennis")
    res = _post(ana, workout, "link", {"session_id": tennis})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "linked" and res.json()["duration_replaced"] is False
    assert _weekly(ana) == weekly_before  # a plain link changes nothing
    assert _explain(ana, tennis) == explain_before

    assert _post(ana, workout, "unlink").status_code == 200
    res = _post(ana, workout, "link", {"session_id": tennis, "use_wearable_duration": True})
    assert res.status_code == 200, res.text
    assert res.json()["duration_replaced"] is True
    assert _weekly(ana) != weekly_before
    assert _load_numbers(ana, tennis) == (90.0 * 6, "wearable")  # 90 min x RPE 6

    assert _post(ana, workout, "unlink").status_code == 200
    assert _load_numbers(ana, tennis) == (60.0 * 6, "reported")
    assert _weekly(ana) == weekly_before


def test_add_as_session_is_the_only_other_way_into_the_load(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    weekly_before = _weekly(ana)
    assert upload(ana, fixture_bytes()).status_code == 201
    assert _weekly(ana) == weekly_before
    workout = _workout_id(ana, "tennis")
    res = _post(ana, workout, "add", {"session_rpe": 7})
    assert res.status_code == 200, res.text
    added = res.json()
    assert added["status"] == "added" and added["created_session_id"]
    weekly_after = ana.client.get(WEEKLY, params={"start": WEEK.isoformat()}).json()
    assert weekly_after["total_session_rpe_load"] == 90.0 * 7
    assert weekly_after["source"] == "wearable"
    with session_factory() as db:
        session = db.get(TrainingSession, uuid.UUID(added["created_session_id"]))
        assert session is not None
        assert (session.session_date, session.sport, session.duration_min) == (
            dt.date(2026, 10, 5),
            "tennis",
            90.0,
        )
        assert (session.session_rpe, session.source, session.overall_confidence) == (
            7.0,
            "wearable",
            0.9,
        )
        assert session.original_text == ""
        (activity,) = session.activities
        assert activity.canonical_id == "tennis_point_play"
        assert activity.name_raw == "Point play / practice sets"  # the KB name, never free text
        assert activity.source == "wearable"
        assert activity.assumptions == ["Duration from an imported workout"]


def test_add_with_a_chosen_compatible_activity(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    upload(ana, fixture_bytes())
    running = _workout_id(ana, "running")
    res = _post(ana, running, "add", {"session_rpe": 5, "canonical_id": "interval_run"})
    assert res.status_code == 200, res.text
    strength = _workout_id(ana, "traditional_strength_training")
    res = _post(ana, strength, "add", {"session_rpe": 6})
    assert res.status_code == 200, res.text
    with session_factory() as db:
        sessions = {s.sport: s for s in db.scalars(select(TrainingSession))}
        assert sessions["running"].activities[0].canonical_id == "interval_run"
        assert sessions["strength"].activities[0].canonical_id is None  # no minutes-based KB
        assert sessions["strength"].activities[0].name_raw == "Imported strength workout"


@pytest.mark.parametrize(
    "canonical_id",
    [
        "back_squat",  # strength, reps-based, wrong family
        "tennis_serve_practice",  # tennis but count-based
        "easy_run",  # wrong family for a tennis workout
        "no_such_activity",
    ],
)
def test_add_rejects_an_incompatible_activity(world: World, canonical_id: str) -> None:
    ana = berlin(world)
    upload(ana, fixture_bytes())
    workout = _workout_id(ana, "tennis")
    res = _post(ana, workout, "add", {"session_rpe": 6, "canonical_id": canonical_id})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_activity"
    assert only_workouts(ana, "unreviewed")  # nothing changed


@pytest.mark.parametrize("rpe", [-1, 11, "high", None])
def test_add_requires_a_valid_rpe(world: World, rpe: Any) -> None:
    ana = berlin(world)
    upload(ana, fixture_bytes())
    workout = _workout_id(ana, "tennis")
    assert _post(ana, workout, "add", {"session_rpe": rpe}).status_code == 422


def test_a_workout_longer_than_a_session_cannot_be_used_for_one(world: World) -> None:
    ana = berlin(world)
    start = dt.datetime(2026, 10, 6, 6, 0, tzinfo=dt.UTC)
    post_batch(ana, [batch_workout("hike", start, 11 * 60, "HKWorkoutActivityTypeHiking")])
    session = create_session(ana, dt.date(2026, 10, 6), sport="running", canonical_id="easy_run",
                             kind="conditioning")  # fmt: skip
    workout = _workout_id(ana, "hiking")
    res = _post(ana, workout, "add", {"session_rpe": 4})
    assert res.status_code == 422 and res.json()["detail"]["code"] == "invalid_workout"
    res = _post(ana, workout, "link", {"session_id": session, "use_wearable_duration": True})
    assert res.status_code == 422
    assert _post(ana, workout, "link", {"session_id": session}).status_code == 200


# --- suggestions --------------------------------------------------------------------------------


def test_suggestions_are_deterministic_and_one_to_one(world: World) -> None:
    ana = berlin(world)
    tennis_a = create_session(ana, dt.date(2026, 10, 5), duration=90)
    create_session(ana, dt.date(2026, 10, 5), duration=30)
    create_session(ana, dt.date(2026, 10, 8), sport="running", canonical_id="easy_run",
                   kind="conditioning", duration=40)  # fmt: skip
    upload(ana, fixture_bytes())
    # Two tennis workouts on 5 Oct compete for the sessions of that day.
    post_batch(ana, [batch_workout("second", TENNIS_START + dt.timedelta(hours=3), 30)])

    first = ana.client.get(WORKOUTS).json()
    second = ana.client.get(WORKOUTS).json()
    assert first == second
    by_key = {
        (i["workout"]["workout_type"], i["workout"]["start_at"]): i["suggestion"]
        for i in first["items"]
    }
    big = by_key[("tennis", "2026-10-05T15:00:00Z")]
    small = by_key[("tennis", "2026-10-05T18:00:00Z")]
    assert big is not None and small is not None
    assert big["session"]["id"] == tennis_a  # 90 vs 90 min: duration_similar
    assert big["reasons"][-1] == "duration_similar" and big["score"] == 0.6  # no start time
    assert small["session"]["id"] != tennis_a  # each session suggested at most once
    assert big["session"]["activity_names"] == ["Side-to-side groundstroke drill"]
    running = by_key[("running", "2026-10-08T04:30:00Z")]
    assert running is not None and running["session"]["sport"] == "running"
    assert by_key[("traditional_strength_training", "2026-10-07T05:00:00Z")] is None
    assert by_key[("other", "2026-10-09T16:00:00Z")] is None
    assert first["engine_version"]


def test_a_linked_session_is_no_longer_suggested(world: World) -> None:
    ana = berlin(world)
    tennis = create_session(ana, dt.date(2026, 10, 5), duration=90)
    upload(ana, fixture_bytes())
    post_batch(ana, [batch_workout("second", TENNIS_START + dt.timedelta(hours=3), 90)])
    items = ana.client.get(WORKOUTS).json()["items"]
    suggested = [i for i in items if i["suggestion"] is not None]
    assert len(suggested) == 1
    workout = suggested[0]["workout"]["id"]
    assert _post(ana, workout, "link", {"session_id": tennis}).status_code == 200
    remaining = ana.client.get(WORKOUTS).json()["items"]
    assert all(i["suggestion"] is None for i in remaining)


def test_status_filters_and_pagination(world: World) -> None:
    ana = berlin(world)
    upload(ana, fixture_bytes())
    workout = _workout_id(ana, "running")
    _post(ana, workout, "ignore")
    assert len(only_workouts(ana, "unreviewed")) == 3
    assert [i["workout"]["id"] for i in only_workouts(ana, "ignored")] == [workout]
    assert only_workouts(ana, "linked") == []
    page = ana.client.get(WORKOUTS, params={"status": "all", "limit": 2, "offset": 1}).json()
    assert (page["total"], len(page["items"]), page["limit"], page["offset"]) == (4, 2, 2, 1)
    assert ana.client.get(WORKOUTS, params={"status": "deleted"}).status_code == 422
    assert ana.client.get(WORKOUTS, params={"limit": 500}).status_code == 422


# --- one-to-one ---------------------------------------------------------------------------------


def test_links_are_one_to_one(world: World) -> None:
    ana = berlin(world)
    tennis = create_session(ana, dt.date(2026, 10, 5))
    other = create_session(ana, dt.date(2026, 10, 6))
    upload(ana, fixture_bytes())
    a = _workout_id(ana, "tennis")
    b = _workout_id(ana, "running")
    c = _workout_id(ana, "other")
    assert _post(ana, a, "link", {"session_id": tennis}).status_code == 200
    res = _post(ana, b, "link", {"session_id": tennis})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "session_already_linked"
    res = _post(ana, a, "link", {"session_id": other})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "invalid_workout_state"
    for action in ("add", "ignore"):
        body = {"session_rpe": 5} if action == "add" else {}
        assert _post(ana, a, action, body).status_code == 409
    # A session created from a workout cannot be linked to another workout.
    created = _post(ana, b, "add", {"session_rpe": 5}).json()["created_session_id"]
    res = _post(ana, c, "link", {"session_id": created})
    assert res.status_code == 409 and res.json()["detail"]["code"] == "session_already_linked"


def test_the_database_enforces_one_workout_per_session(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    session = create_session(ana, dt.date(2026, 10, 5))
    upload(ana, fixture_bytes())
    for column in ("linked_session_id", "created_session_id"):
        with session_factory() as db:
            rows = list(db.scalars(select(WearableWorkout).limit(2)))
            for row in rows:
                setattr(row, column, uuid.UUID(session))
            with pytest.raises(IntegrityError):
                db.commit()


def test_unlink_keeps_a_duration_the_athlete_edited_since(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    tennis = create_session(ana, dt.date(2026, 10, 5), duration=60)
    upload(ana, fixture_bytes())
    workout = _workout_id(ana, "tennis")
    _post(ana, workout, "link", {"session_id": tennis, "use_wearable_duration": True})
    res = ana.client.patch(f"/api/v1/sessions/{tennis}", json={"duration_min": 80})
    assert res.status_code == 200
    assert _post(ana, workout, "unlink").status_code == 200
    with session_factory() as db:
        session = db.get(TrainingSession, uuid.UUID(tennis))
        assert session is not None and session.duration_min == 80
        fields = [
            (c.before, c.after)
            for c in db.scalars(
                select(Correction)
                .where(Correction.session_id == session.id)
                .order_by(Correction.created_at)
            )
        ]
        assert fields == [(60.0, 90.0), (90.0, 80.0)]  # the link's correction, then the edit


def test_restore_and_delete_rules(world: World, session_factory: sessionmaker[Session]) -> None:
    ana = berlin(world)
    tennis = create_session(ana, dt.date(2026, 10, 5))
    upload(ana, fixture_bytes())
    a = _workout_id(ana, "tennis")
    b = _workout_id(ana, "running")
    assert _post(ana, a, "restore").status_code == 409  # unreviewed already
    assert _post(ana, b, "ignore").json()["status"] == "ignored"
    assert _post(ana, b, "restore").json()["status"] == "unreviewed"
    assert _post(ana, b, "unlink").status_code == 409

    assert _post(ana, a, "link", {"session_id": tennis}).status_code == 200
    assert ana.client.delete(f"{WORKOUTS}/{a}").status_code == 409  # unlink first
    assert ana.client.delete(f"/api/v1/sessions/{tennis}").status_code == 204
    # The session is gone: the link is orphaned and the workout can be restored or deleted.
    assert _post(ana, a, "restore").json()["status"] == "unreviewed"
    assert ana.client.delete(f"{WORKOUTS}/{a}").status_code == 204
    assert ana.client.delete(f"{WORKOUTS}/{b}").status_code == 204
    assert ana.client.delete(f"{WORKOUTS}/{b}").status_code == 404
    with session_factory() as db:
        assert {w.workout_type for w in db.scalars(select(WearableWorkout))} == {
            "traditional_strength_training",
            "other",
        }


# --- owner-only ---------------------------------------------------------------------------------


def test_reconciliation_is_owner_only(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    anas_session = create_session(ana, dt.date(2026, 10, 5))
    bos_session = create_session(bo, dt.date(2026, 10, 5))
    upload(ana, fixture_bytes())
    workout = _workout_id(ana, "tennis")
    assert only_workouts(bo) == []
    for action, body in (
        ("link", {"session_id": bos_session}),
        ("unlink", {}),
        ("add", {"session_rpe": 5}),
        ("ignore", {}),
        ("restore", {}),
    ):
        res = _post(bo, workout, action, body)
        assert res.status_code == 404, action
        assert res.json() == {"detail": {"code": "not_found", "message": "Not found."}}
    assert bo.client.delete(f"{WORKOUTS}/{workout}").status_code == 404
    # Ana cannot link her workout to Bo's session either.
    assert _post(ana, workout, "link", {"session_id": bos_session}).status_code == 404
    assert _post(ana, workout, "link", {"session_id": anas_session}).status_code == 200


def test_reconciliation_requires_login(client: Any) -> None:
    some = uuid.uuid4()
    assert client.get(WORKOUTS).status_code == 401
    assert client.post(f"{WORKOUTS}/{some}/ignore").status_code == 401
    assert client.delete(f"{WORKOUTS}/{some}").status_code == 401
