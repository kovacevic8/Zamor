"""Hardening H3: `GET /load/weekly` reads only the history the engine needs, with outputs
identical to the unbounded read (docs/API.md "GET /load/weekly", docs/LOAD_MODEL.md 6.6-6.9).

`unbounded_weekly` below is the pre-H3 service: every session dated up to the week's end read in
full. Property-style: seeded random histories over more than a year (several sessions a day,
missing duration or RPE, serves, unmapped activities, surfaces, stale rows, sessions saved
without a stored row) and many week starts, before, inside and after the history. Floats must
match exactly (`model_dump` equality), not approximately.
"""

import datetime as dt
import random
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Activity, Athlete, LoadEstimateRow, TrainingSession, User
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    COMPARISON_WEEKS,
    WEEK_DAYS,
    regional_reference,
    weekly_summary,
)
from app.load_engine.muscle_view import weekly_muscle_view
from app.load_engine.structures import structure_reference, weekly_structures
from app.schemas.load import SessionLoadInput, WeeklySummary
from app.schemas.parsed_session import ParsedActivity
from app.services import load as load_service

FIRST_DAY = date(2025, 6, 2)
HISTORY_DAYS = 430

ACTIVITIES: list[dict[str, object]] = [
    {"name_raw": "side to side", "canonical_id": "tennis_side_to_side_drill",
     "kind": "sport_drill", "duration_min": 30, "intensity": "high", "confidence": 0.8},
    {"name_raw": "rally", "canonical_id": "tennis_groundstroke_rally", "kind": "sport_drill",
     "duration_min": 20, "intensity": "moderate", "confidence": 1.0},
    {"name_raw": "squats", "canonical_id": "back_squat", "kind": "strength", "sets": 3,
     "reps": 8, "load_kg": 60, "intensity": "moderate", "confidence": 0.9},
    {"name_raw": "serves", "canonical_id": "tennis_serve_practice", "kind": "sport_drill",
     "count": 80, "count_unit": "serves", "intensity": "moderate", "confidence": 0.7},
    {"name_raw": "mystery drill", "canonical_id": None, "kind": "sport_drill",
     "duration_min": 15, "confidence": 0.4},
]  # fmt: skip


def _athlete(db: Session, handedness: str | None) -> Athlete:
    user = User(email=f"w-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", is_active=True)
    athlete = Athlete(
        user=user,
        display_name="Window",
        date_of_birth=date(1995, 1, 1),
        is_minor=False,
        primary_sport="tennis",
        handedness=handedness,
        timezone="UTC",
        units="metric",
    )
    db.add_all([user, athlete])
    db.commit()
    return athlete


def _seed_history(db: Session, athlete: Athlete, kb: KnowledgeBase, seed: int) -> None:
    """Random sessions over `HISTORY_DAYS` days; ~10% have no stored row, ~5% a stale row."""
    rng = random.Random(seed)
    created = datetime(2026, 1, 1, tzinfo=UTC)
    for offset in range(HISTORY_DAYS):
        day = FIRST_DAY + timedelta(days=offset)
        if rng.random() < 0.45:
            continue
        for _ in range(rng.choice((1, 1, 1, 2, 3))):
            session = TrainingSession(
                athlete_id=athlete.id,
                session_date=day,
                sport=rng.choice(("tennis", "tennis", "strength", "running")),
                duration_min=rng.choice((None, 30.0, 45.0, 60.0, 90.0, 120.0, 37.5)),
                session_rpe=rng.choice((None, 3.0, 5.0, 6.5, 7.0, 8.0, 9.5)),
                surface=rng.choice((None, "clay", "hard", "grass")),
                original_text="seeded",
                overall_confidence=rng.choice((0.5, 0.75, 0.9)),
                source="reported",
                created_at=created,
                updated_at=created,
            )
            for position, spec in enumerate(rng.sample(ACTIVITIES, rng.randint(1, 3))):
                values = ParsedActivity.model_validate(spec).model_dump(mode="json")
                session.activities.append(Activity(position=position, **values))
            db.add(session)
            db.flush()
            roll = rng.random()
            if roll < 0.10:
                continue  # saved before Phase 2: no stored row
            db.refresh(session)
            row = load_service._apply_estimate(db, session, kb, now=created)
            if roll < 0.15:
                row.engine_version = "0.0.1"  # stale: used as stored
    db.commit()


def unbounded_weekly(
    db: Session, athlete: Athlete, start: date, kb: KnowledgeBase
) -> WeeklySummary:
    """The pre-H3 `load_service.weekly`: every session dated up to the week's end, in full."""
    end = start + timedelta(days=WEEK_DAYS - 1)
    sessions = db.scalars(
        load_service._owned_sessions_query(athlete).where(TrainingSession.session_date <= end)
    ).all()
    week: list[SessionLoadInput] = []
    history: list[SessionLoadInput] = []
    for session in sessions:
        row = session.load_estimate
        assert row is not None, "the bounded read stores every missing row first"
        target = week if session.session_date >= start else history
        target.append(load_service._to_input(session, row, kb))
    summary = weekly_summary(
        week,
        start,
        history=history,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=load_service.athlete_handedness(athlete),
    )
    # The regional reference (LOAD_MODEL 6.15) over the full, unbounded history: the bounded
    # read must give the same one.
    # Engine 0.6.0: the same for the per-structure estimates and their reference.
    return summary.model_copy(
        update={
            "regional_reference": regional_reference(week, history, start),
            "structures": weekly_structures(week, kb),
            "structure_reference": structure_reference(week, history, start, kb),
            # Engine 0.8.0: and for the muscle view and its own reference.
            "muscle_view": weekly_muscle_view(week, history, start, kb),
        }
    )


def _starts(rng: random.Random) -> list[date]:
    fixed = [
        FIRST_DAY - timedelta(days=30),  # before any history
        FIRST_DAY,
        FIRST_DAY + timedelta(days=3),
        FIRST_DAY + timedelta(days=34),  # the window edge is the first day
        FIRST_DAY + timedelta(days=35),
        FIRST_DAY + timedelta(days=36),
        FIRST_DAY + timedelta(days=HISTORY_DAYS - 3),  # the last week overlaps the end
        FIRST_DAY + timedelta(days=HISTORY_DAYS + 60),  # weeks after the last session
    ]
    return fixed + [FIRST_DAY + timedelta(days=rng.randrange(HISTORY_DAYS)) for _ in range(14)]


@pytest.mark.parametrize(("seed", "handedness"), [(1, "right"), (2, "left"), (3, None)])
def test_bounded_weekly_equals_the_unbounded_read_on_long_histories(
    session_factory: sessionmaker[Session], kb: KnowledgeBase, seed: int, handedness: str | None
) -> None:
    with session_factory() as db:
        athlete = _athlete(db, handedness)
        _seed_history(db, athlete, kb, seed)
        athlete_id = athlete.id
        missing_before = len(
            db.scalars(
                select(TrainingSession.id)
                .outerjoin(LoadEstimateRow)
                .where(LoadEstimateRow.id.is_(None))
            ).all()
        )
    assert missing_before > 0, "the fixture must exercise the lazy-compute path"

    rng = random.Random(seed * 101)
    compared = 0
    with_old_history = 0
    for start in _starts(rng):
        with session_factory() as db:
            athlete = db.get(Athlete, athlete_id)
            assert athlete is not None
            bounded = load_service.weekly(db, athlete, start, kb)
        with session_factory() as db:
            athlete = db.get(Athlete, athlete_id)
            assert athlete is not None
            reference = unbounded_weekly(db, athlete, start, kb)
        # Launch final L4: the service adds `previous_week` and each ref's `canonical_ids` on
        # top of the engine's output; 2026-12-02: also the four disclosure fields (LOAD_MODEL
        # 6.14, counts and a date). Everything else is the engine's, unchanged.
        assert bounded.sessions_without_load == sum(
            1 for r in bounded.sessions if r.session_rpe_load is None
        )
        assert bounded.four_week_baseline_weeks is not None
        assert bounded.four_week_logged_weeks is not None
        assert bounded.four_week_baseline_weeks <= bounded.four_week_logged_weeks <= 4
        # a 4-week change exists exactly when a week stands behind it and its mean is above 0
        assert (bounded.change_vs_4_week_average_pct is not None) == (
            bounded.four_week_baseline_weeks > 0
        )
        engine_part = bounded.model_copy(
            update={
                "previous_week": None,
                "sessions": [
                    r.model_copy(update={"canonical_ids": [], "matched_activities": None})
                    for r in bounded.sessions
                ],
                "sessions_without_load": None,
                "four_week_baseline_weeks": None,
                "four_week_logged_weeks": None,
                "first_session_date": None,
            }
        )
        assert engine_part.model_dump(mode="json") == reference.model_dump(mode="json"), start
        assert engine_part == reference
        # `previous_week` is the earlier week's own summary, totals only.
        with session_factory() as db:
            athlete = db.get(Athlete, athlete_id)
            assert athlete is not None
            earlier = unbounded_weekly(db, athlete, start - timedelta(days=WEEK_DAYS), kb)
        previous = bounded.previous_week
        assert previous is not None
        assert (previous.start, previous.end) == (earlier.start, earlier.end)
        assert previous.total_session_rpe_load == earlier.total_session_rpe_load
        assert previous.days_logged == earlier.days_logged
        assert previous.sessions == len(earlier.sessions)
        assert previous.logged == bool(earlier.sessions)
        assert [(r.region_id, r.total, r.by_load_type) for r in previous.regions] == [
            (r.region_id, r.total, r.by_load_type) for r in earlier.regions if r.total > 0
        ]  # the earlier week also lists regions that dropped to 0 against its own last week
        assert (previous.confidence, previous.source) == (earlier.confidence, earlier.source)
        for ref in bounded.sessions:
            assert ref.canonical_ids == sorted(set(ref.canonical_ids))
        compared += 1
        if start - timedelta(days=load_service.FULL_HISTORY_DAYS) > FIRST_DAY:
            with_old_history += 1
    assert compared >= 20 and with_old_history >= 10


def test_the_window_covers_every_comparison_window_with_a_week_of_margin() -> None:
    assert load_service.FULL_HISTORY_DAYS == WEEK_DAYS * COMPARISON_WEEKS + WEEK_DAYS == 35


def test_sessions_older_than_the_window_are_not_loaded_in_full(
    session_factory: sessionmaker[Session], kb: KnowledgeBase
) -> None:
    """Older history is read as scalars only: no `TrainingSession`, `Activity` or
    `LoadEstimateRow` object (and so no regional JSON) is loaded for it."""
    with session_factory() as db:
        athlete = _athlete(db, "right")
        _seed_history(db, athlete, kb, 7)
        athlete_id = athlete.id
    start = FIRST_DAY + timedelta(days=300)
    window_first = start - timedelta(days=load_service.FULL_HISTORY_DAYS)
    with session_factory() as db:
        load_service.weekly(db, db.get_one(Athlete, athlete_id), start, kb)  # stores missing rows
    with session_factory() as db:
        athlete = db.get_one(Athlete, athlete_id)
        loaded: list[object] = []
        event.listen(db, "loaded_as_persistent", lambda _s, obj: loaded.append(obj))
        load_service.weekly(db, athlete, start, kb)
    sessions = [obj for obj in loaded if isinstance(obj, TrainingSession)]
    rows = [obj for obj in loaded if isinstance(obj, LoadEstimateRow)]
    activities = [obj for obj in loaded if isinstance(obj, Activity)]
    assert sessions and rows and activities
    assert all(s.session_date >= window_first for s in sessions)
    loaded_ids = {s.id for s in sessions}
    assert all(row.session_id in loaded_ids for row in rows)
    assert all(a.session_id in loaded_ids for a in activities)
    with session_factory() as db:
        older = db.scalars(
            select(TrainingSession.id).where(TrainingSession.session_date < window_first)
        ).all()
    assert len(older) > 50  # the bounded read skipped real history, not an empty one


def test_the_earliest_accepted_start_does_not_overflow(
    session_factory: sessionmaker[Session], kb: KnowledgeBase
) -> None:
    """`start` may be 0001-01-29 (docs/API.md): the window is clamped at `date.min`."""
    with session_factory() as db:
        athlete = _athlete(db, None)
        summary = load_service.weekly(db, athlete, dt.date.min + timedelta(days=28), kb)
        assert summary.total_session_rpe_load == 0.0 and summary.ewma_7 is None
