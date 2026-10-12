"""Phase 6 T6 races on the migrated Postgres schema (run with `make test-db`; FAILS rather than
skips when DATABASE_URL is not Postgres, like `test_concurrency_postgres.py`).

Each test runs two service calls in two threads with their own sessions and holds both at a
barrier after they have read the workout's state, so the interleaving is deterministic: both
requests saw an `unreviewed` workout (a double tap, two tabs, a retried request). AC6.2 needs
exactly one of them to win: an imported workout reaches the load at most once.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.orm import Session

from alembic import command
from app.api.errors import ApiError
from app.core.config import get_settings
from app.core.rate_limit import DatabaseRateLimiter
from app.db.models import (
    Activity,
    Athlete,
    Correction,
    TrainingSession,
    User,
    WearableWorkout,
)
from app.knowledge.loader import load_knowledge_base
from app.schemas.imports import AddAsSessionRequest, ImportBatchIn, LinkRequest
from app.services import imports as import_service
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
DAY = date(2026, 10, 5)
START = datetime(2026, 10, 5, 15, 0, tzinfo=UTC)


@pytest.fixture()
def pg(postgres_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(postgres_url), "head")
    engine = create_engine(postgres_url)
    try:
        yield engine
    finally:
        engine.dispose()


def _athlete(db: Session) -> Athlete:
    user = User(email=f"race-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", is_active=True)
    athlete = Athlete(
        user=user,
        display_name="Racer",
        date_of_birth=date(1990, 1, 1),
        is_minor=False,
        primary_sport="tennis",
        timezone="Europe/Berlin",
        units="metric",
    )
    db.add_all([user, athlete])
    db.flush()
    return athlete


def _session(db: Session, athlete: Athlete, minutes: float = 60) -> uuid.UUID:
    session = TrainingSession(
        athlete_id=athlete.id,
        session_date=DAY,
        sport="tennis",
        duration_min=minutes,
        session_rpe=6,
        original_text="",
        overall_confidence=0.8,
        source="reported",
    )
    session.activities.append(
        Activity(
            position=0,
            name_raw="drill",
            canonical_id="tennis_side_to_side_drill",
            kind="sport_drill",
            duration_min=minutes,
            confidence=0.8,
            source="reported",
            assumptions=[],
        )
    )
    db.add(session)
    db.flush()
    return session.id


def _workout(db: Session, athlete: Athlete, minutes: float = 90, key: str = "w") -> uuid.UUID:
    workout = WearableWorkout(
        athlete_id=athlete.id,
        source_app="apple_health",
        source_key=key,
        workout_type="tennis",
        family="tennis",
        start_at=START,
        end_at=START + timedelta(minutes=minutes),
        local_date=DAY,
        duration_min=minutes,
        source="wearable",
        confidence=0.9,
        status="unreviewed",
    )
    db.add(workout)
    db.flush()
    return workout.id


def _cleanup(engine: Engine, athlete_id: uuid.UUID) -> None:
    with Session(engine) as db:
        user_id = db.scalar(select(Athlete.user_id).where(Athlete.id == athlete_id))
        db.execute(delete(User).where(User.id == user_id))
        db.commit()


def _race(
    engine: Engine, athlete_id: uuid.UUID, calls: list[Callable[[Session, Athlete], Any]]
) -> list[Any]:
    """Run each call in its own thread and session; return 'ok' or the ApiError status."""
    outcomes: list[Any] = [None] * len(calls)

    def run(index: int) -> None:
        with Session(engine) as db:
            athlete = db.get(Athlete, athlete_id)
            assert athlete is not None
            try:
                calls[index](db, athlete)
                outcomes[index] = "ok"
            except ApiError as exc:
                db.rollback()
                outcomes[index] = exc.status_code
            except threading.BrokenBarrierError:
                db.rollback()
                outcomes[index] = "barrier"

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
        assert not thread.is_alive()
    return outcomes


def _gate_after_state_check(monkeypatch: pytest.MonkeyPatch, parties: int = 2) -> None:
    """Hold every caller of `_check_duration` (called after the workout's state was read and
    checked, before anything is written) until all have arrived."""
    barrier = threading.Barrier(parties, timeout=5)
    real = import_service._check_duration

    def gated(workout: WearableWorkout) -> None:
        real(workout)
        barrier.wait()

    monkeypatch.setattr(import_service, "_check_duration", gated)


def _count_sessions(engine: Engine, athlete_id: uuid.UUID) -> int:
    with Session(engine) as db:
        return db.scalar(
            select(func.count()).select_from(TrainingSession)
            .where(TrainingSession.athlete_id == athlete_id)
        ) or 0  # fmt: skip


def test_the_same_workout_added_twice_concurrently_creates_one_session(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`add_as_session` re-reads the workout `FOR UPDATE` and re-checks its status before
    writing, so of two concurrent adds one creates the session and the other gets a 409: the
    workout's minutes reach the weekly load once."""
    with Session(pg) as db:
        athlete = _athlete(db)
        workout_id = _workout(db, athlete)
        db.commit()
        athlete_id = athlete.id
    kb = load_knowledge_base()
    _gate_after_state_check(monkeypatch)

    def add(db: Session, athlete: Athlete) -> None:
        import_service.add_as_session(
            db, athlete, workout_id, AddAsSessionRequest(session_rpe=5), kb, NOW
        )

    try:
        outcomes = _race(pg, athlete_id, [add, add])
        sessions = _count_sessions(pg, athlete_id)
        assert sessions == 1, f"{sessions} sessions created from one workout ({outcomes})"
        assert sorted(outcomes, key=str) == [409, "ok"], outcomes
    finally:
        _cleanup(pg, athlete_id)


def test_one_workout_linked_to_two_sessions_concurrently_changes_one_session(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`link` re-reads the workout `FOR UPDATE` and re-checks its status before changing any
    session, so of two concurrent links one session gets the workout's duration (and one
    correction) and the other request gets a 409 with its session untouched."""
    with Session(pg) as db:
        athlete = _athlete(db)
        first = _session(db, athlete)
        second = _session(db, athlete)
        workout_id = _workout(db, athlete)
        db.commit()
        athlete_id = athlete.id
    _gate_after_state_check(monkeypatch)

    def link_to(session_id: uuid.UUID) -> Callable[[Session, Athlete], None]:
        def call(db: Session, athlete: Athlete) -> None:
            payload = LinkRequest(session_id=session_id, use_wearable_duration=True)
            import_service.link(db, athlete, workout_id, payload, NOW)

        return call

    try:
        outcomes = _race(pg, athlete_id, [link_to(first), link_to(second)])
        with Session(pg) as db:
            workout = db.get(WearableWorkout, workout_id)
            assert workout is not None
            durations = {
                s.id: (s.duration_min, s.source)
                for s in db.scalars(
                    select(TrainingSession).where(TrainingSession.athlete_id == athlete_id)
                )
            }
            corrections = db.scalar(
                select(func.count()).select_from(Correction)
                .where(Correction.athlete_id == athlete_id)
            )  # fmt: skip
        changed = [sid for sid, (minutes, _) in durations.items() if minutes == 90.0]
        assert changed == [workout.linked_session_id], (outcomes, durations)
        assert corrections == 1
        assert sorted(outcomes, key=str) == [409, "ok"], outcomes
    finally:
        _cleanup(pg, athlete_id)


def test_two_workouts_linked_to_one_session_concurrently_one_wins(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The unique constraint on `linked_session_id` decides; the loser's duration change and
    correction are rolled back with it."""
    with Session(pg) as db:
        athlete = _athlete(db)
        session_id = _session(db, athlete)
        a = _workout(db, athlete, 90, "a")
        b = _workout(db, athlete, 75, "b")
        db.commit()
        athlete_id = athlete.id
    _gate_after_state_check(monkeypatch)

    def link(workout_id: uuid.UUID) -> Callable[[Session, Athlete], None]:
        def call(db: Session, athlete: Athlete) -> None:
            payload = LinkRequest(session_id=session_id, use_wearable_duration=True)
            import_service.link(db, athlete, workout_id, payload, NOW)

        return call

    try:
        outcomes = _race(pg, athlete_id, [link(a), link(b)])
        assert sorted(outcomes, key=str) == [409, "ok"], outcomes
        with Session(pg) as db:
            query = select(WearableWorkout).where(WearableWorkout.athlete_id == athlete_id)
            rows = {w.id: w for w in db.scalars(query)}
            winner = [w for w in rows.values() if w.status == "linked"]
            assert len(winner) == 1
            session = db.get(TrainingSession, session_id)
            assert session is not None
            assert session.duration_min == winner[0].duration_min
            assert db.scalar(
                select(func.count()).select_from(Correction)
                .where(Correction.session_id == session_id)
            ) == 1  # fmt: skip
            loser = [w for w in rows.values() if w.status != "linked"]
            assert loser[0].status == "unreviewed" and not loser[0].duration_replaced
    finally:
        _cleanup(pg, athlete_id)


def test_the_same_batch_imported_concurrently_is_stored_once(
    pg: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both imports see no existing keys; the loser hits the unique constraint, retries once and
    then counts every item as existing."""
    with Session(pg) as db:
        athlete = _athlete(db)
        db.commit()
        athlete_id = athlete.id
    payload = ImportBatchIn.model_validate(
        {
            "source_app": "health_connect",
            "workouts": [
                {
                    "source_key": f"k{i}",
                    "workout_type": "EXERCISE_TYPE_TENNIS",
                    "start_at": (START + timedelta(hours=i)).isoformat(),
                    "end_at": (START + timedelta(hours=i, minutes=45)).isoformat(),
                }
                for i in range(5)
            ],
            "recovery": [{"metric": "resting_hr", "date": "2026-10-09", "value": 51}],
        }
    )
    barrier = threading.Barrier(2, timeout=5)
    real = import_service._existing_workouts
    waited: set[int] = set()

    def gated(db: Session, athlete: Athlete, source_app: str, keys: Any) -> dict[str, Any]:
        found = real(db, athlete, source_app, keys)
        ident = threading.get_ident()
        if ident not in waited:
            waited.add(ident)
            barrier.wait()
        return found

    monkeypatch.setattr(import_service, "_existing_workouts", gated)
    results: list[Any] = []
    settings = get_settings()

    def run(db: Session, athlete: Athlete) -> None:
        limiter = DatabaseRateLimiter.single("batch_import", 100, 3600, pepper=uuid.uuid4().bytes)
        results.append(import_service.import_batch(db, athlete, payload, limiter, settings, NOW))

    try:
        outcomes = _race(pg, athlete_id, [run, run])
        assert outcomes == ["ok", "ok"], outcomes
        counts = sorted(
            (r.counts.workouts_new, r.counts.workouts_existing, r.counts.recovery_days,
             r.counts.recovery_existing)
            for r in results
        )  # fmt: skip
        assert counts == [(0, 5, 0, 1), (5, 0, 1, 0)]
        with Session(pg) as db:
            assert db.scalar(
                select(func.count()).select_from(WearableWorkout)
                .where(WearableWorkout.athlete_id == athlete_id)
            ) == 5  # fmt: skip
    finally:
        _cleanup(pg, athlete_id)
