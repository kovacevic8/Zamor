"""Daily wellness check-ins and personal baselines (docs/API.md "Wellness",
docs/DATA_MODEL.md "Phase 3").

The baseline math is pure (`baseline_window`, `baseline`, `compare_with_usual`,
`describe_vs_usual`, `baselines_as_of`): the 28 days before a date, excluding it; a mean once
3 or more of those days are logged. "Different from your usual" (medical and biomechanics
review 2026-12-04, package H): "above" / "below your usual" only when the value is at least
one sample standard deviation from that mean and at least 14 of those days are logged (a
standard deviation of 0 makes any different value count); closer than that is "about your
usual"; under 14 days is "not enough days yet". The comparison is with the athlete's own
history only, never a population norm, and the descriptors are not health assessments or
alerts. Every query is filtered by the calling athlete's
id. Log lines carry ids, dates and counts only, never ratings or the note.
"""

import logging
import statistics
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
    COMPARISON_LABELS,
    WELLNESS_METRICS,
    ComparisonMetric,
    ComparisonStatus,
    SleepHoursSummary,
    VsUsual,
    WellnessBaseline,
    WellnessComparison,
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
MIN_COMPARISON_DAYS = 14
"""Logged days needed in the window before a value is called above or below the usual."""
SLEEP_MEAN_DAYS = 7
"""The hours-slept mean covers the 7 days ending on the reference date (inclusive)."""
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


def _values(entries: Iterable[object], metric: str) -> list[float]:
    """The logged values of `metric` (a rating or `sleep_hours`); days without one are left
    out. Reads `sleep_hours` with a default so plain test doubles need not define it."""
    found = (getattr(entry, metric, None) for entry in entries)
    return [float(value) for value in found if value is not None]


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


def compare_with_usual(value: float, usual: Sequence[float]) -> WellnessComparison:
    """`value` against `usual`, the athlete's own logged values in the 28 days before it.

    Fewer than `MIN_COMPARISON_DAYS` values -> `not_enough_days`. Otherwise `above` / `below`
    when `value` is at least one sample standard deviation from their mean (with a standard
    deviation of 0, whenever it differs from the mean at all), else `about`. `value` is a
    day's value or, for the weekly narrative facts, a week mean
    (`app.services.reports.build_wellness`)."""
    days = len(usual)
    status: ComparisonStatus
    if days < MIN_COMPARISON_DAYS:
        status = "not_enough_days"
        return WellnessComparison(
            status=status,
            label=COMPARISON_LABELS[status],
            days_used=days,
            mean_28d=None,
            sd_28d=None,
        )
    mean = statistics.fmean(usual)
    sd = statistics.stdev(usual)
    distance = abs(value - mean)
    status = "about"
    if distance > 0 and distance >= sd:
        status = "above" if value > mean else "below"
    return WellnessComparison(
        status=status,
        label=COMPARISON_LABELS[status],
        days_used=days,
        mean_28d=round(mean, 2),
        sd_28d=round(sd, 2),
    )


def describe_vs_usual(value: float, usual: Sequence[float]) -> VsUsual | None:
    """The older descriptor form of `compare_with_usual`: its label, or None when there are
    not enough days yet."""
    comparison = compare_with_usual(value, usual)
    if comparison.status == "above":
        return "above your usual"
    if comparison.status == "below":
        return "below your usual"
    return "about your usual" if comparison.status == "about" else None


def metric_values(entries_before_date: Iterable[object], metric: ComparisonMetric) -> list[float]:
    """The logged values of `metric` over entries already windowed with `baseline_window`."""
    return _values(entries_before_date, metric)


def _baseline_row(window: Sequence[WellnessLike], metric: WellnessMetric) -> WellnessBaseline:
    mean, days = baseline(window, metric)
    values = _values(window, metric)
    return WellnessBaseline(
        metric=metric,
        mean_28d=None if mean is None else round(mean, 2),
        days_logged=days,
        sd_28d=round(statistics.stdev(values), 2) if days >= MIN_COMPARISON_DAYS else None,
    )


def baselines_as_of(entries: Iterable[WellnessLike], as_of: date) -> list[WellnessBaseline]:
    """One `WellnessBaseline` per metric as of `as_of` (means rounded to 2 decimals)."""
    window = baseline_window(entries, as_of)
    return [_baseline_row(window, metric) for metric in WELLNESS_METRICS]


def sleep_summary[T: WellnessLike](entries: Iterable[T], as_of: date) -> SleepHoursSummary:
    """Hours slept around `as_of`: the mean over the `SLEEP_MEAN_DAYS` days ending on it
    (inclusive) and the mean and standard deviation of the 28 days before it."""
    rows = list(entries)
    week_start = window_start(as_of, SLEEP_MEAN_DAYS - 1)
    week = _values((row for row in rows if week_start <= row.date <= as_of), "sleep_hours")
    usual = _values(baseline_window(rows, as_of), "sleep_hours")
    return SleepHoursSummary(
        mean_7d=round(statistics.fmean(week), 2) if week else None,
        days_7d=len(week),
        mean_28d=round(statistics.fmean(usual), 2) if len(usual) >= MIN_BASELINE_DAYS else None,
        sd_28d=round(statistics.stdev(usual), 2) if len(usual) >= MIN_COMPARISON_DAYS else None,
        days_logged=len(usual),
    )


def to_out(entry: WellnessCheckin, history: Iterable[WellnessLike]) -> WellnessOut:
    """`entry` with its `vs_usual` descriptors and baselines computed from `history` (any
    iterable of the athlete's check-ins; the window and the exclusion of `entry.date` are
    applied here)."""
    rows = list(history)
    window = baseline_window(rows, entry.date)
    vs_usual: dict[WellnessMetric, VsUsual | None] = {}
    comparison: dict[ComparisonMetric, WellnessComparison | None] = {}
    for metric in WELLNESS_METRICS:
        compared = compare_with_usual(int(getattr(entry, metric)), _values(window, metric))
        comparison[metric] = compared
        vs_usual[metric] = describe_vs_usual(int(getattr(entry, metric)), _values(window, metric))
    comparison["sleep_hours"] = (
        None
        if entry.sleep_hours is None
        else compare_with_usual(entry.sleep_hours, _values(window, "sleep_hours"))
    )
    return WellnessOut(
        date=entry.date,
        sleep_quality=entry.sleep_quality,
        fatigue=entry.fatigue,
        stress=entry.stress,
        soreness=entry.soreness,
        sleep_hours=entry.sleep_hours,
        note=entry.note,
        vs_usual=vs_usual,
        comparison=comparison,
        sleep=sleep_summary(
            rows if any(row is entry for row in rows) else [*rows, entry], entry.date
        ),
        baselines=[_baseline_row(window, metric) for metric in WELLNESS_METRICS],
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
    entry.sleep_hours = payload.sleep_hours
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
        items=items,
        baselines=baselines_as_of(history, end),
        sleep=sleep_summary(history, end),
        start=start,
        end=end,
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
