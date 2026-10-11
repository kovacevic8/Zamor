"""Phase 6 T6 edge tests for AC6.3 / AC6.5 owner-only rules and AC6.6 / AC6.7 with the Phase 6
tables: for every Phase 5 role holding every grantable category (plus the digest, plus guardian
approval for a minor), imported workouts, recovery values, analyses and Ask Zamor state never
reach the viewer through any shared payload, the coach digest, the shared-athletes list, the
viewer's own owner-only routes or the viewer's export. Deletion of an athlete with linked
workouts, recovery data and audit rows; deletion of a coach whose athletes have linked sessions;
waitlist removal compares emails case-insensitively and exactly.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.sharing import GRANTABLE_CATEGORIES
from app.db.models import (
    AccessLogEntry,
    CoachQAAudit,
    Grant,
    ImportBatch,
    RecoveryMetricRow,
    TrainingSession,
    User,
    WaitlistSignup,
    WearableWorkout,
)
from tests.conftest import collect_keys
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    ASSOCIATIONS,
    RECOVERY,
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
from tests.test_permissions import ENDPOINTS, MINOR_DOB, SHARED, Person, World, shared_get

PHASE6_TABLES = ("wearable_workouts", "recovery_metrics", "import_batches", "coach_qa_audit")
WEARABLE_KEYS = {
    "avg_hr", "max_hr", "distance_m", "energy_kcal", "workout_type", "source_app",
    "source_key", "linked_session_id", "created_session_id", "duration_replaced",
    "resting_hr", "hrv_sdnn", "sleep_min", "previous_duration_min", "import_batch_id",
}  # fmt: skip
OWNER_VALUES = {142.0, 178.0, 612.4, 7200.0, 47.3, 83.7, 431.5}
"""Fixture HR average / maximum / energy / distance and the owner's distinctive recovery values."""
VIEWER_RHR = 39.1
PASSWORD = "correct horse battery"
DELETE = "/api/v1/account/delete"
EXPORT = "/api/v1/account/export"
DIGEST = "/api/v1/coach/digest"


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


def _days(metric: str, value: float, n: int = 10) -> list[dict[str, Any]]:
    last = dt.date(2026, 10, 11)
    return [
        {"metric": metric, "date": (last - dt.timedelta(days=i)).isoformat(), "value": value}
        for i in range(n)
    ]


def _assert_clean(payload: Any, label: object) -> None:
    keys: set[str] = set()
    collect_keys(payload, keys)
    assert keys.isdisjoint(WEARABLE_KEYS), (label, keys & WEARABLE_KEYS)
    assert OWNER_VALUES.isdisjoint(_numbers(payload, set())), label


def _seed_owner(world: World, owner: Person) -> dict[str, str]:
    linked = create_session(owner, dt.date(2026, 10, 5), duration=60, rpe=6)
    create_session(owner, dt.date(2026, 10, 6), duration=30, rpe=4)
    assert upload(owner, fixture_bytes()).status_code == 201
    items = {i["workout"]["workout_type"]: i["workout"]["id"] for i in only_workouts(owner)}
    res = owner.client.post(
        f"{WORKOUTS}/{items['tennis']}/link",
        json={"session_id": linked, "use_wearable_duration": True},
    )
    assert res.status_code == 200, res.text
    res = owner.client.post(f"{WORKOUTS}/{items['running']}/add", json={"session_rpe": 5})
    assert res.status_code == 200, res.text
    recovery = _days("resting_hr", 47.3) + _days("hrv_sdnn", 83.7) + _days("sleep_min", 431.5)
    assert post_batch(owner, recovery=recovery, source_app="health_connect").status_code == 201
    assert owner.client.put("/api/v1/coach-qa/opt-in", json={"enabled": True}).status_code == 200
    res = owner.client.post("/api/v1/coach-qa/ask", json={"question": "How was my week?"})
    assert res.status_code == 200, res.text  # stub provider; writes an audit row
    return {"linked": linked, **items}


@dataclass
class Viewer:
    person: Person
    role: str
    owner: Person


def _viewers(world: World, factory: sessionmaker[Session]) -> list[Viewer]:
    categories = sorted(c.value for c in GRANTABLE_CATEGORIES)
    adult = berlin(world, "Adult")
    minor = world.person("Minor", MINOR_DOB, timezone="Europe/Berlin")
    viewers: list[Viewer] = []
    for role in ("coach", "s_and_c", "physio"):
        person = world.person(role.title())
        world.grant(adult, person, role, categories)
        viewers.append(Viewer(person, role, adult))
    guardian = world.person("Guardian")
    world.link(guardian, minor)
    world.grant(minor, guardian, "guardian", categories)
    viewers.append(Viewer(guardian, "guardian", minor))
    for role in ("coach", "physio"):
        person = world.person(f"Minor{role.title()}")
        world.grant(minor, person, role, categories, approver=guardian)
        viewers.append(Viewer(person, role, minor))
    with factory() as db:
        db.execute(update(Grant).values(digest=True))
        db.commit()
    return viewers


def test_no_phase6_data_reaches_any_role_through_any_path(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    viewers = _viewers(world, session_factory)
    owners = {v.owner.athlete_id: v.owner for v in viewers}
    workout_ids = {aid: _seed_owner(world, o) for aid, o in owners.items()}
    for viewer in viewers:
        person, owner = viewer.person, viewer.owner
        label = (viewer.role, owner.name)
        # The viewer has a little data of their own.
        post_batch(person, recovery=[{"metric": "resting_hr", "date": "2026-10-10",
                                      "value": VIEWER_RHR}])  # fmt: skip
        for category in ENDPOINTS:
            res = shared_get(person, owner.athlete_id, category)
            assert res.status_code == 200, (label, category, res.text)
            _assert_clean(res.json(), (label, category))
        res = person.client.get(SHARED)
        assert res.status_code == 200
        _assert_clean(res.json(), (label, "shared athletes"))
        if viewer.role != "guardian":
            res = person.client.get(DIGEST, params={"start": WEEK.isoformat()})
            assert res.status_code == 200, (label, res.text)
            _assert_clean(res.json(), (label, "digest"))
        base = f"{SHARED}/{owner.athlete_id}"
        for path in ("recovery", "imports/workouts", "insights/associations", "coach-qa/status",
                     "coach-qa/ask", "imports/batch", "account/export"):  # fmt: skip
            assert person.client.get(f"{base}/{path}").status_code in (404, 405), (label, path)
        # The viewer's own owner-only routes show only the viewer's data.
        recovery = person.client.get(RECOVERY).json()
        values = {p["value"] for m in recovery["metrics"] for p in m["series"]}
        assert values == {VIEWER_RHR}, label
        assert only_workouts(person) == []
        for item in person.client.get(ASSOCIATIONS).json()["items"]:
            assert item["status"] != "shown", label
        assert person.client.get("/api/v1/coach-qa/status").json()["enabled"] is False
        # Acting on the owner's workouts is a 404, and changes nothing.
        for workout_id in workout_ids[owner.athlete_id].values():
            if workout_id == workout_ids[owner.athlete_id]["linked"]:
                continue
            for action in ("unlink", "ignore", "restore"):
                res = person.client.post(f"{WORKOUTS}/{workout_id}/{action}")
                assert res.status_code == 404, (label, action)
            assert person.client.delete(f"{WORKOUTS}/{workout_id}").status_code == 404
        assert person.client.delete(RECOVERY).status_code == 204  # deletes only their own
        # The viewer's export carries none of the owner's Phase 6 rows.
        res = person.client.get(EXPORT, params={"format": "json"})
        assert res.status_code == 200, res.text
        doc = res.json()
        for table in PHASE6_TABLES:
            rows = doc["tables"][table]
            assert all(r.get("athlete_display_name") in (None, person.name) for r in rows), (
                label, table,
            )  # fmt: skip
        assert doc["tables"]["wearable_workouts"] == []
        _assert_clean({k: doc["tables"][k] for k in doc["tables"] if k not in PHASE6_TABLES},
                      (label, "export"))  # fmt: skip
    with session_factory() as db:
        for owner in owners.values():
            assert db.scalar(
                select(func.count()).select_from(RecoveryMetricRow)
                .where(RecoveryMetricRow.athlete_id == owner.athlete_id)
            ) == 36  # fixture 6 + batch 30  # fmt: skip
            statuses = sorted(db.scalars(
                select(WearableWorkout.status).where(WearableWorkout.athlete_id == owner.athlete_id)
            ))  # fmt: skip
            assert statuses == ["added", "linked", "unreviewed", "unreviewed"]


def test_the_owners_export_has_no_other_athletes_imported_data(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    _seed_owner(world, bo)
    post_batch(ana, [batch_workout("ana-1", dt.datetime(2026, 10, 7, 8, tzinfo=dt.UTC))],
               [{"metric": "resting_hr", "date": "2026-10-10", "value": VIEWER_RHR}])  # fmt: skip
    doc = ana.client.get(EXPORT, params={"format": "json"}).json()
    with session_factory() as db:
        mine = {
            "wearable_workouts": set(db.scalars(select(WearableWorkout.id).where(
                WearableWorkout.athlete_id == ana.athlete_id))),
            "recovery_metrics": set(db.scalars(select(RecoveryMetricRow.id).where(
                RecoveryMetricRow.athlete_id == ana.athlete_id))),
            "import_batches": set(db.scalars(select(ImportBatch.id).where(
                ImportBatch.athlete_id == ana.athlete_id))),
            "coach_qa_audit": set(db.scalars(select(CoachQAAudit.id).where(
                CoachQAAudit.athlete_id == ana.athlete_id))),
        }  # fmt: skip
    for table, ids in mine.items():
        assert {r["id"] for r in doc["tables"][table]} == {str(i) for i in ids}, table
    assert OWNER_VALUES.isdisjoint(_numbers(doc["tables"], set()))
    # CSV too: no other athlete's values in any file.
    res = ana.client.get(EXPORT, params={"format": "csv"})
    assert res.status_code == 200
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(res.content)) as archive:
        text = "".join(archive.read(name).decode() for name in archive.namelist())
    for value in ("47.3", "83.7", "431.5", "612.4", "7200"):
        assert value not in text, value


# --- deletion ------------------------------------------------------------------------------------


def _count(db: Session, model: Any, athlete_id: uuid.UUID) -> int:
    return (
        db.scalar(select(func.count()).select_from(model).where(model.athlete_id == athlete_id))
        or 0
    )


def test_deleting_an_athlete_with_linked_workouts_recovery_and_audit_rows(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    owner = berlin(world, "Owner")
    coach = berlin(world, "Coach")
    _seed_owner(world, owner)
    coach_session = create_session(coach, dt.date(2026, 10, 5))
    _seed_coach_imports(coach, coach_session)
    world.grant(owner, coach, "coach", ["training", "load"])
    assert shared_get(coach, owner.athlete_id, next(iter(ENDPOINTS))).status_code == 200
    coach_weekly = coach.client.get(WEEKLY, params={"start": WEEK.isoformat()}).content

    res = owner.client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204, res.text
    with session_factory() as db:
        for model in (WearableWorkout, RecoveryMetricRow, ImportBatch, CoachQAAudit,
                      TrainingSession):  # fmt: skip
            assert _count(db, model, owner.athlete_id) == 0, model.__tablename__
        assert db.scalar(
            select(func.count()).select_from(AccessLogEntry)
            .where(AccessLogEntry.owner_athlete_id == owner.athlete_id)
        ) == 0  # fmt: skip
        assert _count(db, WearableWorkout, coach.athlete_id) == 1
        linked = db.scalar(
            select(WearableWorkout.linked_session_id).where(
                WearableWorkout.athlete_id == coach.athlete_id
            )
        )
        assert str(linked) == coach_session
    assert coach.client.get(WEEKLY, params={"start": WEEK.isoformat()}).content == coach_weekly
    assert shared_get(coach, owner.athlete_id, next(iter(ENDPOINTS))).status_code == 404


def _seed_coach_imports(coach: Person, session_id: str) -> None:
    start = dt.datetime(2026, 10, 5, 15, tzinfo=dt.UTC)
    assert post_batch(coach, [batch_workout("c-1", start, 75)]).status_code == 201
    (item,) = only_workouts(coach)
    res = coach.client.post(
        f"{WORKOUTS}/{item['workout']['id']}/link",
        json={"session_id": session_id, "use_wearable_duration": True},
    )
    assert res.status_code == 200, res.text


def test_deleting_a_coach_leaves_their_athletes_linked_sessions_untouched(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    athlete = berlin(world, "Athlete")
    coach = berlin(world, "Coach")
    _seed_owner(world, athlete)
    world.grant(athlete, coach, "coach", ["training", "load"])
    assert shared_get(coach, athlete.athlete_id, next(iter(ENDPOINTS))).status_code == 200
    weekly = athlete.client.get(WEEKLY, params={"start": WEEK.isoformat()}).content
    workouts_before = only_workouts(athlete)
    recovery_before = athlete.client.get(RECOVERY).content

    res = coach.client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204, res.text
    assert athlete.client.get(WEEKLY, params={"start": WEEK.isoformat()}).content == weekly
    assert only_workouts(athlete) == workouts_before
    assert athlete.client.get(RECOVERY).content == recovery_before
    with session_factory() as db:
        # The access-log row of the coach's read stays with the athlete, viewer anonymised.
        rows = list(db.scalars(
            select(AccessLogEntry).where(AccessLogEntry.owner_athlete_id == athlete.athlete_id)
        ))  # fmt: skip
        assert rows and all(r.viewer_user_id is None for r in rows)


def test_waitlist_removal_is_case_insensitive_and_exact(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    person = berlin(world, "Waiter")
    mixed = "Mixed.Case_1@Example.COM"
    with session_factory() as db:
        db.execute(update(User).where(User.id == person.user_id).values(email=mixed))
        db.add_all(
            [
                WaitlistSignup(email="mixed.case_1@example.com", age_confirmed=True),
                WaitlistSignup(email="mixedxcase_1@example.com", age_confirmed=True),
                WaitlistSignup(email="mixed.case_1@example.co", age_confirmed=True),
                WaitlistSignup(email="xmixed.case_1@example.com", age_confirmed=True),
            ]
        )
        db.commit()
    res = person.client.post(DELETE, json={"password": PASSWORD, "confirm": "DELETE"})
    assert res.status_code == 204, res.text
    with session_factory() as db:
        assert sorted(db.scalars(select(WaitlistSignup.email))) == [
            "mixed.case_1@example.co",
            "mixedxcase_1@example.com",
            "xmixed.case_1@example.com",
        ]


@pytest.mark.parametrize("confirm", ["delete", "DELETE ", " DELETE", "DELETE\n", "DÉLETE"])
def test_deletion_confirmation_must_be_exact(
    confirm: str, world: World, session_factory: sessionmaker[Session]
) -> None:
    person = berlin(world, "Careful")
    assert post_batch(person, recovery=_days("resting_hr", 50, 2)).status_code == 201
    res = person.client.post(DELETE, json={"password": PASSWORD, "confirm": confirm})
    assert res.status_code == 422
    with session_factory() as db:
        assert _count(db, RecoveryMetricRow, person.athlete_id) == 2
