"""Daily wellness check-ins and personal baselines (docs/API.md "Wellness",
docs/DATA_MODEL.md "Phase 3").

The baseline math is pure (`baseline_window`, `baseline`, `describe_vs_usual`,
`baselines_as_of`): the 28 days before a date, excluding it; a mean once 3 or more of those
days are logged; "about your usual" within +-0.5 of that mean, else "above" / "below your
usual". The comparison is with the athlete's own history only, never a population norm, and
the descriptors are not health assessments. Every query is filtered by the calling athlete's
id. Log lines carry ids, dates and counts only, never ratings or the note.
"""

import logging
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta
from typing import Protocol

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, WeeklyReport, WellnessCheckin
from app.schemas.wellness import (
    WELLNESS_METRICS,
    VsUsual,
    WellnessBaseline,
    WellnessIn,
    WellnessMetric,
    WellnessOut,
    WellnessRangeResponse,
)
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

BASELINE_DAYS = 28
"""Length of the personal-baseline window: the 28 days before the reference date."""
MIN_BASELINE_DAYS = 3
"""Logged days needed in the window before a mean (and a descriptor) is reported."""
ABOUT_USUAL_TOLERANCE = 0.5
"""A value within this distance of the mean is "about your usual"."""
MAX_RANGE_DAYS = 90
"""`GET /wellness` accepts `end - start` of at most this many days."""
REPORT_WEEK_DAYS = 7
"""Length of a weekly-report week (`app.services.reports.WEEK_DAYS`)."""


class WellnessLike(Protocol):
    """What the pure functions read from a check-in (the ORM row satisfies it)."""

    @property
    def date(self) -> date: ...
    @property
    def sleep_quality(self) -> int: ...
    @property
    def fatigue(self) -> int: ...
    @property
    def stress(self) -> int: ...
    @property
    def soreness(self) -> int: ...


# --- pure functions ---------------------------------------------------------------------------


def window_start(as_of: date, days: int = BASELINE_DAYS) -> date:
    """`as_of - days`, clamped to `date.min` so dates near the calendar's start do not raise."""
    try:
        return as_of - timedelta(days=days)
    except OverflowError:
        return date.min


def baseline_window[T: WellnessLike](entries: Iterable[T], as_of: date) -> list[T]:
    """The entries dated in the 28 days before `as_of`: `as_of - 28 <= date < as_of`.
    `as_of` itself and anything older than 28 days before it are excluded."""
    start = window_start(as_of)
    return [entry for entry in entries if start <= entry.date < as_of]


def baseline(
    entries_before_date: Sequence[WellnessLike], metric: WellnessMetric
) -> tuple[float | None, int]:
    """`(mean, days_logged)` of `metric` over `entries_before_date` (already windowed with
    `baseline_window`). The mean is None under `MIN_BASELINE_DAYS` logged days."""
    values = [int(getattr(entry, metric)) for entry in entries_before_date]
    days = len(values)
    if days < MIN_BASELINE_DAYS:
        return None, days
    return sum(values) / days, days


def describe_vs_usual(value: float, mean: float | None) -> VsUsual | None:
    """ "about your usual" within +-`ABOUT_USUAL_TOLERANCE` of `mean`, else "above your usual"
    / "below your usual"; None when there is no mean yet. `value` is a day's rating or, for
    the weekly narrative facts, a week mean (`app.services.reports.build_wellness`)."""
    if mean is None:
        return None
    if abs(value - mean) <= ABOUT_USUAL_TOLERANCE:
        return "about your usual"
    return "above your usual" if value > mean else "below your usual"


def baselines_as_of(entries: Iterable[WellnessLike], as_of: date) -> list[WellnessBaseline]:
    """One `WellnessBaseline` per metric as of `as_of` (means rounded to 2 decimals)."""
    window = baseline_window(entries, as_of)
    out: list[WellnessBaseline] = []
    for metric in WELLNESS_METRICS:
        mean, days = baseline(window, metric)
        out.append(
            WellnessBaseline(
                metric=metric, mean_28d=None if mean is None else round(mean, 2), days_logged=days
            )
        )
    return out


def to_out(entry: WellnessCheckin, history: Iterable[WellnessLike]) -> WellnessOut:
    """`entry` with its `vs_usual` descriptors and baselines computed from `history` (any
    iterable of the athlete's check-ins; the window and the exclusion of `entry.date` are
    applied here)."""
    window = baseline_window(history, entry.date)
    vs_usual: dict[WellnessMetric, VsUsual | None] = {}
    baselines: list[WellnessBaseline] = []
    for metric in WELLNESS_METRICS:
        mean, days = baseline(window, metric)
        vs_usual[metric] = describe_vs_usual(int(getattr(entry, metric)), mean)
        baselines.append(
            WellnessBaseline(
                metric=metric, mean_28d=None if mean is None else round(mean, 2), days_logged=days
            )
        )
    return WellnessOut(
        date=entry.date,
        sleep_quality=entry.sleep_quality,
        fatigue=entry.fatigue,
        stress=entry.stress,
        soreness=entry.soreness,
        note=entry.note,
        vs_usual=vs_usual,
        baselines=baselines,
    )


def check_range(start: date, end: date, max_days: int = MAX_RANGE_DAYS) -> None:
    """`start <= end` and `end - start <= max_days` days, else 422 `invalid_range`."""
    if start > end or (end - start).days > max_days:
        raise errors.invalid_range(max_days)


# --- persistence ------------------------------------------------------------------------------


def fetch_checkins(db: Session, athlete: Athlete, start: date, end: date) -> list[WellnessCheckin]:
    """The athlete's check-ins dated `start..end` inclusive, oldest first. Shared with the
    weekly narrative facts (Phase 3 T4)."""
    return list(
        db.scalars(
            select(WellnessCheckin)
            .where(
                WellnessCheckin.athlete_id == athlete.id,
                WellnessCheckin.date >= start,
                WellnessCheckin.date <= end,
            )
            .order_by(WellnessCheckin.date)
        ).all()
    )


def _owned(db: Session, athlete: Athlete, day: date) -> WellnessCheckin | None:
    return db.scalar(
        select(WellnessCheckin).where(
            WellnessCheckin.athlete_id == athlete.id, WellnessCheckin.date == day
        )
    )


def _apply(entry: WellnessCheckin, payload: WellnessIn) -> WellnessCheckin:
    entry.sleep_quality = payload.sleep_quality
    entry.fatigue = payload.fatigue
    entry.stress = payload.stress
    entry.soreness = payload.soreness
    entry.note = payload.note
    return entry


def upsert(
    db: Session,
    athlete: Athlete,
    day: date,
    payload: WellnessIn,
    *,
    now: datetime | None = None,
) -> WellnessOut:
    """Create or replace the athlete's check-in for `day` (one row per athlete and day).

    `day` after today in the athlete's timezone -> 422 `date_in_future`. The response carries
    `vs_usual` and the baselines computed from the 28 days before `day`.
    """
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if day > today:
        raise errors.date_in_future()
    entry = _owned(db, athlete, day)
    created = entry is None
    if entry is None:
        entry = _apply(WellnessCheckin(athlete_id=athlete.id, date=day), payload)
        db.add(entry)
        try:
            db.commit()
        except IntegrityError:
            # Lost a race on the unique (athlete_id, date): update the row that won.
            db.rollback()
            entry = _owned(db, athlete, day)
            if entry is None:  # pragma: no cover - the row that won the race is gone again
                raise
            created = False
    if not created:
        _apply(entry, payload)
        db.commit()
    logger.info(
        "wellness checkin %s athlete_id=%s date=%s",
        "created" if created else "updated",
        athlete.id,
        day.isoformat(),
    )
    history = fetch_checkins(db, athlete, window_start(day), day)
    return to_out(entry, history)


def get_range(db: Session, athlete: Athlete, start: date, end: date) -> WellnessRangeResponse:
    """Check-ins in `start..end` (at most `MAX_RANGE_DAYS` days, else 422 `invalid_range`),
    each with its own descriptors, plus the baselines as of `end`."""
    check_range(start, end)
    history = fetch_checkins(db, athlete, window_start(start), end)
    items = [to_out(entry, history) for entry in history if start <= entry.date <= end]
    logger.info(
        "wellness range athlete_id=%s start=%s end=%s entries=%d",
        athlete.id,
        start.isoformat(),
        end.isoformat(),
        len(items),
    )
    return WellnessRangeResponse(
        items=items, baselines=baselines_as_of(history, end), start=start, end=end
    )


def _report_window_start(day: date) -> date:
    """Earliest `week_start` whose 7-day week (`week_start..week_start+6`) contains `day`."""
    try:
        return day - timedelta(days=REPORT_WEEK_DAYS - 1)
    except OverflowError:
        return date.min


def _report_window_end(day: date) -> date:
    """Latest `week_start` whose `vs_usual` baseline (the `BASELINE_DAYS` days before
    `week_start`) includes `day`."""
    try:
        return day + timedelta(days=BASELINE_DAYS)
    except OverflowError:
        return date.max


def delete_checkin(db: Session, athlete: Athlete, day: date) -> None:
    """Delete the athlete's check-in for `day`; none -> 404. Also deletes every stored weekly
    narrative of the athlete written from it: those whose week (`week_start..week_start+6`;
    reports are keyed by the caller's arbitrary `start`) contains `day`, and those whose 28-day
    `vs_usual` baseline (`week_start-28..week_start-1`) includes it, i.e. every row with
    `day - 6 <= week_start <= day + 28`. No narrative written from the deleted check-in
    outlives it."""
    entry = _owned(db, athlete, day)
    if entry is None:
        raise errors.not_found()
    db.delete(entry)
    # The narrative of every stored week containing `day`, or whose baseline includes it, was
    # written from this check-in: drop it with the check-in (it is rewritten from the remaining
    # data on the next view).
    reports = db.execute(
        delete(WeeklyReport).where(
            WeeklyReport.athlete_id == athlete.id,
            WeeklyReport.week_start <= _report_window_end(day),
            WeeklyReport.week_start >= _report_window_start(day),
        )
    )
    db.commit()
    logger.info(
        "wellness checkin deleted athlete_id=%s date=%s reports_deleted=%d",
        athlete.id,
        day.isoformat(),
        int(getattr(reports, "rowcount", 0) or 0),
    )
