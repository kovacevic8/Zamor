"""Derived, read-only context of one session (docs/API.md "Session timing and context",
migration 0030): hours since the previous session, how long after the session its effort
rating was given, and the linked wearable workout's average heart rate as a share of the
athlete's own entered maximum.

Descriptions only. Nothing here is stored, nothing is an input to a load number, and nothing is
part of a shared payload: `SessionDetail` (the owner's view) is the only place these appear.
The pure functions take plain values so tests can check them against hand-computed numbers.
"""

import datetime as dt
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, TrainingSession

RECALL_HOURS = 24.0
"""A rating given more than this many hours after the session ended is marked as recalled."""


def round_hours(hours: float) -> float:
    """Hours to one decimal, half up (so 0.25 h reads 0.3, never banker's 0.2)."""
    return int(hours * 10 + 0.5) / 10


def session_start(
    session_date: dt.date, start_time: dt.time | None, timezone: str
) -> dt.datetime | None:
    """The session's start as an aware datetime in the athlete's timezone; None without a
    start time."""
    if start_time is None:
        return None
    return dt.datetime.combine(session_date, start_time, tzinfo=ZoneInfo(timezone))


def session_end(
    session_date: dt.date, start_time: dt.time | None, duration_min: float | None, timezone: str
) -> dt.datetime | None:
    """Start plus `duration_min`; None unless both are known. The minutes are added in UTC so
    a clock change during the session does not shift the end."""
    start = session_start(session_date, start_time, timezone)
    if start is None or duration_min is None:
        return None
    return start.astimezone(dt.UTC) + dt.timedelta(minutes=duration_min)


def hours_between(previous_end: dt.datetime | None, start: dt.datetime | None) -> float | None:
    """Hours from the previous session's end to this session's start, one decimal. None when
    either is unknown or the previous session had not ended yet (overlap)."""
    if previous_end is None or start is None:
        return None
    seconds = (start - previous_end).total_seconds()
    if seconds < 0:
        return None
    return round_hours(seconds / 3600)


def rating_delay_hours(end: dt.datetime | None, rated_at: dt.datetime | None) -> float | None:
    """Hours from the session's end to the time its effort rating was given or last changed,
    one decimal; 0.0 when the rating was given before the logged end. None when either is
    unknown."""
    if end is None or rated_at is None:
        return None
    return round_hours(max(0.0, (rated_at - end).total_seconds() / 3600))


def rating_recalled(
    session_date: dt.date,
    end: dt.datetime | None,
    rated_at: dt.datetime | None,
    timezone: str,
) -> bool | None:
    """True when the rating was given more than `RECALL_HOURS` after the session ended.

    With a known end it is exact. Without one (no start time or no duration) the session is
    taken to lie within its `session_date` in the athlete's timezone: a rating given before the
    end of that date is not recalled (false), one given on or after the start of the second day
    after it is (true), and anything between is not known (None). None without a rating time."""
    if rated_at is None:
        return None
    if end is not None:
        return (rated_at - end).total_seconds() / 3600 > RECALL_HOURS
    zone = ZoneInfo(timezone)
    midnight = dt.time(0, 0)
    day_end = dt.datetime.combine(session_date + dt.timedelta(days=1), midnight, tzinfo=zone)
    certain = dt.datetime.combine(session_date + dt.timedelta(days=2), midnight, tzinfo=zone)
    if rated_at < day_end:
        return False
    if rated_at >= certain:
        return True
    return None


def avg_hr_pct_of_max(avg_hr: float | None, max_heart_rate: int | None) -> int | None:
    """`avg_hr / max_heart_rate` as a whole percent, half up. None when either is missing.
    A description of the two entered and imported values; no zone or threshold is implied."""
    if avg_hr is None or max_heart_rate is None or max_heart_rate <= 0:
        return None
    return int(avg_hr / max_heart_rate * 100 + 0.5)


def previous_session(
    db: Session, athlete: Athlete, session: TrainingSession
) -> TrainingSession | None:
    """The athlete's session that started last before `session`, or None when that cannot be
    told from what was logged.

    `session` needs a start time. Among the athlete's other sessions on the same date, those
    that started earlier are candidates; if there is none, the sessions of the latest earlier
    date are. The candidate with the latest start time is the previous session. If any session
    whose order matters has no start time (another session on the same date, or any session on
    that earlier date), the order is unknown and the answer is None. Every query is filtered by
    the athlete's id."""
    if session.start_time is None:
        return None
    same_day = _others_on(db, athlete.id, session.session_date, session.id)
    if any(other.start_time is None for other in same_day):
        return None
    earlier = [
        other
        for other in same_day
        if other.start_time is not None and other.start_time < session.start_time
    ]
    if not earlier:
        day = db.scalar(
            select(func.max(TrainingSession.session_date)).where(
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.session_date < session.session_date,
            )
        )
        if day is None:
            return None
        earlier = _others_on(db, athlete.id, day, session.id)
        if any(other.start_time is None for other in earlier):
            return None
    return max(earlier, key=lambda other: (other.start_time or dt.time.min, other.created_at))


def _others_on(
    db: Session, athlete_id: uuid.UUID, day: dt.date, session_id: uuid.UUID
) -> list[TrainingSession]:
    return list(
        db.scalars(
            select(TrainingSession).where(
                TrainingSession.athlete_id == athlete_id,
                TrainingSession.session_date == day,
                TrainingSession.id != session_id,
            )
        )
    )


def hours_since_previous_session(
    db: Session, athlete: Athlete, session: TrainingSession
) -> float | None:
    """Hours from the end of the previous session (`previous_session`) to this session's start.
    None unless this session has a start time and the previous one has a start time and a
    duration, or when the two overlap."""
    previous = previous_session(db, athlete, session)
    if previous is None:
        return None
    return hours_between(
        session_end(
            previous.session_date, previous.start_time, previous.duration_min, athlete.timezone
        ),
        session_start(session.session_date, session.start_time, athlete.timezone),
    )
