"""Phase 6 T6 edge tests for AC6.2 (reconciliation): no double counting under any sequence of
actions, exact restoration on unlink, links to deleted or foreign sessions, session deletion
while linked, and the load staying identical until the athlete confirms.

After every step `_invariants` checks: one-to-one links (a workout points at one session, a
session is pointed at by one workout, through either column), status / column consistency, and
that the weekly total equals the sum of the logged sessions' own duration x RPE (an imported
workout contributes nothing of its own).
"""

import datetime as dt
import uuid
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.db.models import Correction, LoadEstimateRow, TrainingSession, WearableWorkout
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    WEEK,
    WEEKLY,
    WORKOUTS,
    batch_workout,
    berlin,
    clock,
    create_session,
    only_workouts,
    post_batch,
    settings_box,
    upload_dir,
    world,
)
from tests.test_permissions import Person, World

EXPLAIN = "/api/v1/load/sessions"
MONDAY = dt.date(2026, 10, 5)
TENNIS_START = dt.datetime(2026, 10, 5, 15, 0, tzinfo=dt.UTC)  # 17:00 Berlin


def _weekly(person: Person) -> dict[str, Any]:
    res = person.client.get(WEEKLY, params={"start": WEEK.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _weekly_bytes(person: Person) -> bytes:
    res = person.client.get(WEEKLY, params={"start": WEEK.isoformat()})
    assert res.status_code == 200, res.text
    return res.content


def _load(person: Person, session_id: str) -> tuple[Any, Any]:
    res = person.client.get(f"{EXPLAIN}/{session_id}")
    assert res.status_code == 200, res.text
    estimate = res.json()["estimate"]
    return estimate["session_rpe_load"], estimate["source"]


def _post(person: Person, workout_id: str, action: str, body: dict[str, Any] | None = None) -> Any:
    return person.client.post(f"{WORKOUTS}/{workout_id}/{action}", json=body or {})


def _ok(res: Any) -> dict[str, Any]:
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _import(person: Person, minutes: float = 90, key: str = "w1", start: dt.datetime = TENNIS_START,
            workout_type: str = "HKWorkoutActivityTypeTennis") -> str:  # fmt: skip
    res = post_batch(person, [batch_workout(key, start, minutes, workout_type)])
    assert res.status_code == 201, res.text
    (item,) = [i for i in only_workouts(person) if i["workout"]["start_at"].startswith(
        start.strftime("%Y-%m-%dT%H:%M"))]  # fmt: skip
    return str(item["workout"]["id"])


def _invariants(factory: sessionmaker[Session], person: Person) -> None:
    with factory() as db:
        workouts = list(
            db.scalars(
                select(WearableWorkout).where(WearableWorkout.athlete_id == person.athlete_id)
            )
        )
        linked = [w.linked_session_id for w in workouts if w.linked_session_id is not None]
        created = [w.created_session_id for w in workouts if w.created_session_id is not None]
        assert len(linked) == len(set(linked)), "a session linked to two workouts"
        assert len(created) == len(set(created)), "a session created from two workouts"
        assert not set(linked) & set(created), "a session both linked and created"
        for w in workouts:
            assert w.linked_session_id is None or w.created_session_id is None, w.id
            if w.status in ("unreviewed", "ignored"):
                assert w.linked_session_id is None and w.created_session_id is None, w.status
                assert not w.duration_replaced and w.previous_duration_min is None
            if w.status == "added":
                assert w.linked_session_id is None and not w.duration_replaced
            if w.duration_replaced:
                assert w.status == "linked"
        sessions = list(
            db.scalars(
                select(TrainingSession)
                .where(
                    TrainingSession.athlete_id == person.athlete_id,
                    TrainingSession.session_date >= WEEK,
                    TrainingSession.session_date <= WEEK + dt.timedelta(days=6),
                )
                .options(selectinload(TrainingSession.activities))
            )
        )
        expected = 0.0
        for s in sessions:
            minutes = s.duration_min
            if minutes is None:
                minutes = sum(a.duration_min or 0 for a in s.activities)
            expected += minutes * (s.session_rpe or 0)
            rows = db.scalar(
                select(func.count())
                .select_from(LoadEstimateRow)
                .where(LoadEstimateRow.session_id == s.id)
            )
            assert (rows or 0) <= 1, "two estimates for one session"
    assert _weekly(person)["total_session_rpe_load"] == pytest.approx(expected)


def _session(factory: sessionmaker[Session], session_id: str) -> TrainingSession:
    with factory() as db:
        row = db.get(TrainingSession, uuid.UUID(session_id))
        assert row is not None
        db.expunge(row)
        return row


def _corrections(factory: sessionmaker[Session], session_id: str) -> list[tuple[Any, Any]]:
    with factory() as db:
        return [
            (c.before, c.after)
            for c in db.scalars(
                select(Correction)
                .where(Correction.session_id == uuid.UUID(session_id))
                .order_by(Correction.created_at, Correction.id)
            )
        ]


# --- sequences -----------------------------------------------------------------------------------


def test_link_unlink_then_add_counts_the_workout_once_as_a_new_session(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    before = _weekly(ana)["total_session_rpe_load"]
    _invariants(session_factory, ana)

    _ok(_post(ana, workout, "link", {"session_id": logged}))
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == before
    _ok(_post(ana, workout, "unlink"))
    _invariants(session_factory, ana)
    added = _ok(_post(ana, workout, "add", {"session_rpe": 5}))
    _invariants(session_factory, ana)
    assert added["status"] == "added" and added["linked_session_id"] is None
    assert _weekly(ana)["total_session_rpe_load"] == before + 90 * 5
    assert _load(ana, logged) == (360.0, "reported")  # the logged session is untouched


def test_wearable_link_unlink_then_add_restores_first(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 540.0
    _ok(_post(ana, workout, "unlink"))
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 360.0
    _ok(_post(ana, workout, "add", {"session_rpe": 6}))
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 360.0 + 540.0


def test_add_delete_session_restore_and_add_again_never_leaves_two_sessions(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    workout = _import(ana)
    empty = _weekly_bytes(ana)
    first = _ok(_post(ana, workout, "add", {"session_rpe": 4}))["created_session_id"]
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 360.0

    assert ana.client.delete(f"/api/v1/sessions/{first}").status_code == 204
    _invariants(session_factory, ana)
    assert _weekly_bytes(ana) == empty
    (item,) = only_workouts(ana)
    assert item["workout"]["status"] == "added" and item["workout"]["created_session_id"] is None
    assert item["suggestion"] is None
    # Still "added": adding again needs a restore first.
    assert _post(ana, workout, "add", {"session_rpe": 4}).status_code == 409

    assert _ok(_post(ana, workout, "restore"))["status"] == "unreviewed"
    second = _ok(_post(ana, workout, "add", {"session_rpe": 7}))["created_session_id"]
    assert second != first
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 90 * 7
    with session_factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(TrainingSession)
                .where(TrainingSession.athlete_id == ana.athlete_id)
            )
            == 1
        )


def test_wearable_link_then_rpe_edit_then_unlink_restores_duration_with_the_new_rpe(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    res = ana.client.patch(f"/api/v1/sessions/{logged}", json={"session_rpe": 8})
    assert res.status_code == 200, res.text
    assert _load(ana, logged) == (90.0 * 8, "wearable")
    _ok(_post(ana, workout, "unlink"))
    _invariants(session_factory, ana)
    session = _session(session_factory, logged)
    assert (session.duration_min, session.source) == (60.0, "reported")
    assert _load(ana, logged) == (60.0 * 8, "reported")


def test_wearable_link_then_duration_edit_then_unlink_keeps_the_edit_and_its_load(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    assert ana.client.patch(f"/api/v1/sessions/{logged}", json={"duration_min": 75}).status_code \
        == 200  # fmt: skip
    _ok(_post(ana, workout, "unlink"))
    _invariants(session_factory, ana)
    assert _session(session_factory, logged).duration_min == 75.0
    assert _load(ana, logged)[0] == 75.0 * 6
    # Re-linking plain afterwards changes nothing.
    _ok(_post(ana, workout, "link", {"session_id": logged}))
    assert _load(ana, logged)[0] == 75.0 * 6
    _invariants(session_factory, ana)


def test_edit_back_to_the_wearable_value_then_unlink_restores_the_original(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Documented rule: restore only when the session "still has the workout's duration"."""
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    ana.client.patch(f"/api/v1/sessions/{logged}", json={"duration_min": 80})
    ana.client.patch(f"/api/v1/sessions/{logged}", json={"duration_min": 90})
    _ok(_post(ana, workout, "unlink"))
    assert _session(session_factory, logged).duration_min == 60.0
    _invariants(session_factory, ana)


def test_repeated_wearable_link_and_unlink_is_byte_identical_and_audited(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    weekly_before = _weekly_bytes(ana)
    load_before = _load(ana, logged)
    for _ in range(3):
        _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
        _invariants(session_factory, ana)
        _ok(_post(ana, workout, "unlink"))
        _invariants(session_factory, ana)
    assert _weekly_bytes(ana) == weekly_before
    assert _load(ana, logged) == load_before
    assert _corrections(session_factory, logged) == [(60.0, 90.0), (90.0, 60.0)] * 3


def test_wearable_link_on_a_session_without_its_own_duration_restores_null(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=None, rpe=6)  # one 45-min activity
    workout = _import(ana)
    before = _load(ana, logged)
    weekly_before = _weekly_bytes(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    assert _load(ana, logged) == (90.0 * 6, "wearable")
    _invariants(session_factory, ana)
    _ok(_post(ana, workout, "unlink"))
    session = _session(session_factory, logged)
    assert session.duration_min is None and session.source == "reported"
    assert _load(ana, logged) == before
    assert _weekly_bytes(ana) == weekly_before
    assert _corrections(session_factory, logged) == [(None, 90.0), (90.0, None)]


def test_wearable_duration_with_seconds_round_trips_exactly(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """61 min 14 s is a non-terminating float in minutes; the session stays readable and
    editable, and unlink still recognises the workout's duration."""
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana, minutes=61 + 14 / 60)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    assert ana.client.get(f"/api/v1/sessions/{logged}").status_code == 200
    res = ana.client.patch(f"/api/v1/sessions/{logged}", json={"session_rpe": 7})
    assert res.status_code == 200, res.text
    _ok(_post(ana, workout, "unlink"))
    assert _session(session_factory, logged).duration_min == 60.0
    _invariants(session_factory, ana)


# --- deleted and foreign sessions ----------------------------------------------------------------


def test_link_to_a_deleted_or_unknown_session_is_404_and_changes_nothing(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    gone = create_session(ana, MONDAY)
    assert ana.client.delete(f"/api/v1/sessions/{gone}").status_code == 204
    workout = _import(ana)
    for session_id in (gone, str(uuid.uuid4())):
        for wearable in (False, True):
            res = _post(ana, workout, "link",
                        {"session_id": session_id, "use_wearable_duration": wearable})  # fmt: skip
            assert res.status_code == 404, res.text
    assert only_workouts(ana)[0]["workout"]["status"] == "unreviewed"
    assert _post(ana, workout, "link", {"session_id": "not-a-uuid"}).status_code == 422
    assert _post(ana, workout, "link", {}).status_code == 422
    res = _post(ana, workout, "link", {"session_id": gone, "extra": 1})
    assert res.status_code == 422
    _invariants(session_factory, ana)


def test_link_to_another_athletes_session_never_touches_it(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    bos = create_session(bo, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    res = _post(ana, workout, "link", {"session_id": bos, "use_wearable_duration": True})
    assert res.status_code == 404
    assert res.json() == {"detail": {"code": "not_found", "message": "Not found."}}
    assert _session(session_factory, bos).duration_min == 60.0
    assert _corrections(session_factory, bos) == []
    assert _load(bo, bos) == (360.0, "reported")


def test_a_session_is_not_suggested_to_another_athlete_or_after_being_taken(
    world: World,
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    create_session(bo, MONDAY)
    first = _import(ana, key="a")
    assert only_workouts(ana, "unreviewed")[0]["suggestion"] is None
    mine = create_session(ana, MONDAY)
    second = _import(ana, key="b", start=TENNIS_START + dt.timedelta(minutes=5))
    suggestions = {i["workout"]["id"]: i["suggestion"] for i in only_workouts(ana, "unreviewed")}
    suggested = [s["session"]["id"] for s in suggestions.values() if s is not None]
    assert suggested == [mine]  # one-to-one: one of the two workouts gets it
    _ok(_post(ana, first, "add", {"session_rpe": 5}))
    # The session created from `first` and `mine` are both on Monday; only `mine` is free.
    remaining = only_workouts(ana, "unreviewed")
    assert [i["workout"]["id"] for i in remaining] == [second]
    assert remaining[0]["suggestion"]["session"]["id"] == mine


def test_deleting_a_session_linked_with_the_wearable_duration(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    keep = create_session(ana, dt.date(2026, 10, 6), duration=30, rpe=5)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    assert ana.client.delete(f"/api/v1/sessions/{logged}").status_code == 204
    _invariants(session_factory, ana)
    assert _weekly(ana)["total_session_rpe_load"] == 150.0  # only `keep`
    (item,) = only_workouts(ana)
    assert item["workout"]["status"] == "linked" and item["workout"]["linked_session_id"] is None
    restored = _ok(_post(ana, workout, "restore"))
    assert restored["status"] == "unreviewed" and restored["duration_replaced"] is False
    _invariants(session_factory, ana)
    # It can now be linked to another session, whose duration is restored exactly on unlink.
    _ok(_post(ana, workout, "link", {"session_id": keep, "use_wearable_duration": True}))
    assert _load(ana, keep)[0] == 90.0 * 5
    _ok(_post(ana, workout, "unlink"))
    assert _session(session_factory, keep).duration_min == 30.0
    assert _load(ana, keep) == (150.0, "reported")
    _invariants(session_factory, ana)


def test_unlink_of_an_orphaned_wearable_link(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """The session of a wearable link was deleted: the workout is still `linked` (orphaned),
    so `unlink` takes it back to `unreviewed` with the replacement bookkeeping cleared."""
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    ana.client.delete(f"/api/v1/sessions/{logged}")
    body = _ok(_post(ana, workout, "unlink"))
    assert (body["status"], body["duration_replaced"], body["linked_session_id"]) == (
        "unreviewed", False, None,
    )  # fmt: skip
    _invariants(session_factory, ana)


@pytest.mark.parametrize(
    ("action", "body"),
    [("unlink", {}), ("ignore", {}), ("add", {"session_rpe": 5}), ("link", None)],
)
def test_state_machine_refuses_actions_on_an_added_workout(
    action: str, body: dict[str, Any] | None, world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    other = create_session(ana, dt.date(2026, 10, 6))
    workout = _import(ana)
    _ok(_post(ana, workout, "add", {"session_rpe": 5}))
    payload = {"session_id": other} if body is None else body
    res = _post(ana, workout, action, payload)
    assert res.status_code == 409, res.text
    assert res.json()["detail"]["code"] == "invalid_workout_state"
    assert ana.client.delete(f"{WORKOUTS}/{workout}").status_code == 409
    _invariants(session_factory, ana)


def test_ignored_workout_cannot_be_linked_or_added(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY)
    workout = _import(ana)
    weekly = _weekly_bytes(ana)
    _ok(_post(ana, workout, "ignore"))
    assert _post(ana, workout, "link", {"session_id": logged}).status_code == 409
    assert _post(ana, workout, "add", {"session_rpe": 5}).status_code == 409
    assert _post(ana, workout, "ignore").status_code == 409
    assert _weekly_bytes(ana) == weekly
    assert ana.client.delete(f"{WORKOUTS}/{workout}").status_code == 204
    assert _weekly_bytes(ana) == weekly
    _invariants(session_factory, ana)


def test_deleting_a_workout_never_changes_the_load(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    weekly = _weekly_bytes(ana)
    assert ana.client.delete(f"{WORKOUTS}/{workout}").status_code == 204
    assert _weekly_bytes(ana) == weekly
    assert _load(ana, logged) == (360.0, "reported")


def test_reimport_after_deleting_a_workout_brings_it_back_unreviewed(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """A deleted workout is not remembered: re-posting it imports it again, unreviewed, and it
    still counts toward nothing until confirmed."""
    ana = berlin(world)
    workout = _import(ana)
    _ok(_post(ana, workout, "add", {"session_rpe": 5}))
    weekly = _weekly_bytes(ana)
    created = only_workouts(ana)[0]["workout"]["created_session_id"]
    ana.client.delete(f"/api/v1/sessions/{created}")
    ana.client.delete(f"{WORKOUTS}/{workout}")
    again = post_batch(ana, [batch_workout("w1", TENNIS_START, 90)]).json()["counts"]
    assert again["workouts_new"] == 1
    assert only_workouts(ana)[0]["workout"]["status"] == "unreviewed"
    assert _weekly(ana)["total_session_rpe_load"] == 0.0
    assert _weekly_bytes(ana) != weekly
    _invariants(session_factory, ana)


def test_reimport_of_a_linked_workout_changes_nothing(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    logged = create_session(ana, MONDAY, duration=60, rpe=6)
    workout = _import(ana)
    _ok(_post(ana, workout, "link", {"session_id": logged, "use_wearable_duration": True}))
    weekly = _weekly_bytes(ana)
    again = post_batch(ana, [batch_workout("w1", TENNIS_START, 120)]).json()["counts"]
    assert again["workouts_existing"] == 1
    assert _weekly_bytes(ana) == weekly
    (item,) = only_workouts(ana)
    assert item["workout"]["duration_min"] == 90.0 and item["workout"]["status"] == "linked"
    _invariants(session_factory, ana)


def test_add_uses_the_athletes_local_date_and_week(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """A workout at 23:30 UTC on Sunday 4 Oct is Monday 5 Oct in Berlin: it lands in the
    week starting 5 Oct, never the week before."""
    ana = berlin(world)
    workout = _import(ana, minutes=60, start=dt.datetime(2026, 10, 4, 23, 30, tzinfo=dt.UTC))
    created = _ok(_post(ana, workout, "add", {"session_rpe": 5}))["created_session_id"]
    assert _session(session_factory, created).session_date == MONDAY
    assert _weekly(ana)["total_session_rpe_load"] == 300.0
    _invariants(session_factory, ana)
