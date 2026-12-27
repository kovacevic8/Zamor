"""Recovery metric summaries (Phase 6). See docs/LOAD_MODEL.md section 11.2.

Pure functions: no I/O, clock, randomness, LLM or database. Resting heart rate, HRV (SDNN, as
Apple Health reports it), HRV (RMSSD, as WHOOP and Garmin report it) and sleep duration are
described against the athlete's **own** history only. Since 2026-12-04 (medical and
biomechanics review 4.6, impl spec E6) the headline is the **mean of the last 7 days** (the
days with a value; at least 3), compared with the **10th to 90th percentile** of the 28 days
before those 7 days (at least 7 values; the `usual_low` / `usual_high` fields). Before that the
latest single value was compared with the 25th to 75th percentile, which put about half of all
ordinary days outside the band. The output is
descriptive: no readiness score, no good/bad verdict, no "recovered", no advice. The sentences
are fixed templates (never AI-written) that pass `app.safety.language.find_violations`.

Thresholds (7 days and 3 values, 28 days and 7 values, the percentiles, the confidence ramp)
are expert defaults, not yet reviewed by a sport scientist (pre-launch checklist).
"""

import datetime as dt
import math
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.schemas.common import Source

RecoveryMetric = Literal["resting_hr", "hrv_sdnn", "hrv_rmssd", "sleep_min"]
RECOVERY_METRICS: tuple[RecoveryMetric, ...] = ("resting_hr", "hrv_sdnn", "hrv_rmssd", "sleep_min")
"""`hrv_sdnn` and `hrv_rmssd` are different statistics of the beat-to-beat intervals (SDNN: the
standard deviation of the intervals; RMSSD: the root mean square of successive differences).
They are separate metrics with separate baselines and are never mixed (section 11.2)."""

Descriptor = Literal[
    "within_usual", "above_usual", "below_usual", "not_enough_data", "not_enough_nights"
]
"""`not_enough_nights`: fewer than `MIN_WEEK_VALUES` values in the last 7 days, so there is no
7-day mean. `not_enough_data`: a 7-day mean, but fewer than `MIN_BASELINE_VALUES` values in the
baseline window, so there is no range to compare it with."""
Precision = Literal["standard", "lower"]
CountUnit = Literal["nights", "days"]

WEEK_DAYS = 7
"""The headline window: the 7 calendar days ending on `as_of` (inclusive)."""
MIN_WEEK_VALUES = 3
"""Values needed in the 7 days before a 7-day mean is reported."""
BASELINE_DAYS = 28
"""The baseline window: the 28 calendar days before the 7-day window (`as_of - 34` to
`as_of - 7`). It does not overlap the 7 days it is compared with: a week that shifted would
otherwise widen its own range."""
MIN_BASELINE_VALUES = 7
"""Values needed in the baseline window before the median and the range are reported."""
LOW_PERCENTILE = 0.10
HIGH_PERCENTILE = 0.90
"""The range is the 10th to 90th percentile of the baseline values (type 7): about 8 in 10 of
those days fall inside it."""
FULL_CONFIDENCE_VALUES = 14
"""Baseline values at which the sample-size factor reaches 1.0 (`min(1, n / 14)`)."""

RANGE_LABEL = "the range most of your last 28 days fell in"
"""The one name of the 10th-90th percentile band (impl spec E6), used in every sentence, in the
Ask Zamor facts and, capitalised, on the Recovery screen. "Your last 28 days" are the 28 days
of the baseline window, which end the day before the 7 days being averaged. Never "your usual
range" and never "the middle half" (that was the 25th-75th band)."""

METRIC_UNIT: Mapping[RecoveryMetric, str] = {
    "resting_hr": "bpm",
    "hrv_sdnn": "ms",
    "hrv_rmssd": "ms",
    "sleep_min": "min",
}
METRIC_LABEL: Mapping[RecoveryMetric, str] = {
    "resting_hr": "resting heart rate",
    "hrv_sdnn": "heart rate variability (SDNN)",
    "hrv_rmssd": "heart rate variability (RMSSD)",
    "sleep_min": "sleep duration",
}
"""Each metric's own label, so every rendered sentence names its metric: the two HRV metrics
always read "(SDNN)" / "(RMSSD)" and can never be confused (section 11.2)."""

METRIC_PRECISION: Mapping[RecoveryMetric, Precision] = {
    "resting_hr": "standard",
    "hrv_sdnn": "lower",
    "hrv_rmssd": "standard",
    "sleep_min": "standard",
}
"""`lower` for HRV recorded as SDNN: Apple Health samples it through the day in short
readings, so single values scatter more than an overnight RMSSD. The client labels it "Less
precise; trend only" (review 4.6). Decided here, never by the client."""
METRIC_COUNT_UNIT: Mapping[RecoveryMetric, CountUnit] = {
    "resting_hr": "nights",
    "hrv_sdnn": "days",
    "hrv_rmssd": "nights",
    "sleep_min": "nights",
}
"""The word for one value in "from N nights": SDNN is sampled through the day, so its values
are counted in days."""

_COMPARISON = (
    "Over the 7 days to {date} your {label} averaged {value} (from {week_count}), {word} "
    + RANGE_LABEL
    + " ({low} to {high})."
)
TEMPLATES: Mapping[Descriptor, str] = {
    "within_usual": _COMPARISON.replace("{word}", "within"),
    "above_usual": _COMPARISON.replace("{word}", "above"),
    "below_usual": _COMPARISON.replace("{word}", "below"),
    "not_enough_data": (
        "Over the 7 days to {date} your {label} averaged {value} (from {week_count}). There "
        "are {n} values in the 28 days before that; the range needs at least 7."
    ),
    "not_enough_nights": (
        "Not enough {count_unit} this week for a 7-day average of your {label}: {week_n} of "
        "the 7 days to {date} have a value; it needs at least 3."
    ),
}
"""Fixed sentences per descriptor (section 11.2). Placeholders only; no other wording. The
10th-90th percentile band is named `RANGE_LABEL`, never "your usual range"
(docs/research/medical-biomechanics-review.md 3.8) and no longer "the middle half" (that named
the 25th-75th band). The descriptor ids (`within_usual`, ...) and the `usual_low` /
`usual_high` fields keep their names."""
EMPTY_TEMPLATE = "No {label} values have been imported yet."

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class RecoveryValue(BaseModel):
    """One day's value of one metric (the caller has already reduced a day to one value)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    date: dt.date
    value: float = Field(ge=0, allow_inf_nan=False)
    source: Source = Source.WEARABLE
    confidence: float = Field(ge=0.0, le=1.0)


class RecoverySummary(BaseModel):
    """The 7-day mean of one metric against the athlete's own 28-day range."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: RecoveryMetric
    unit: str
    precision: Precision = Field(
        description="`lower` for HRV recorded as SDNN (sampled through the day): shown as "
        '"Less precise; trend only". `standard` otherwise.'
    )
    count_unit: CountUnit = Field(
        description='The word for one value in "from N nights": `days` for SDNN.'
    )
    as_of: dt.date | None = Field(description="Last day of the 7-day window.")
    week_start: dt.date | None = Field(description="First day of the 7-day window (as_of - 6).")
    week_n: int = Field(ge=0, description="Values in the 7-day window.")
    min_week_n: int = MIN_WEEK_VALUES
    week_mean: float | None = Field(
        description="The headline: mean of the values in the 7-day window; null under "
        "`min_week_n` values."
    )
    latest_date: dt.date | None = Field(description="Date of the most recent value.")
    latest_value: float | None = Field(description="The most recent value (context only).")
    baseline_start: dt.date | None = Field(description="First day of the 28-day window.")
    baseline_end: dt.date | None = Field(description="Last day of the window (as_of - 7).")
    n: int = Field(ge=0, description="Values in the 28-day window.")
    min_n: int = MIN_BASELINE_VALUES
    baseline_median: float | None
    usual_low: float | None = Field(description="10th percentile of the window (type 7).")
    usual_high: float | None = Field(description="90th percentile of the window (type 7).")
    range_label: str = RANGE_LABEL
    difference: float | None = Field(description="week_mean - median, in `unit`.")
    difference_pct: float | None = Field(description="(week_mean - median) / median x 100.")
    descriptor: Descriptor
    sentence: str
    source: Source | None
    confidence: float | None = Field(ge=0.0, le=1.0)
    label: Literal["Measured"] = "Measured"
    engine_version: str = ENGINE_VERSION


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """Linear interpolation between closest ranks (Hyndman & Fan type 7, the default of R,
    NumPy and spreadsheet PERCENTILE.INC): h = (n - 1) p, q = x[floor h] + (h - floor h)
    (x[floor h + 1] - x[floor h]). `sorted_values` must be sorted ascending and non-empty."""
    if not sorted_values:
        raise ValueError("percentile of an empty sequence")
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must be in [0, 1]")
    # position in the sorted list, usually it lands between two values
    h = (len(sorted_values) - 1) * p
    lo = math.floor(h)
    if lo + 1 >= len(sorted_values):
        return float(sorted_values[-1])
    # go part of the way from the lower value to the upper one
    return float(sorted_values[lo] + (h - lo) * (sorted_values[lo + 1] - sorted_values[lo]))


def _round_half_up(value: float) -> int:
    # python's round() rounds halves to even, I want plain half up
    return math.floor(value + 0.5)


SLEEP_ROUNDING_MIN = 15
"""Sleep is shown to the nearest 15 minutes: consumer sleep time is within about an hour of the
laboratory at best, so whole minutes would claim a precision it does not have
(docs/research/medical-biomechanics-review.md 4.6). Presentation only."""


def presentation_value(metric: RecoveryMetric, value: float) -> int:
    """The number a sentence shows: whole bpm / ms (half up); sleep minutes to the nearest 15
    (half up). Also what the descriptor compares, so the word always agrees with the numbers."""
    if metric == "sleep_min":
        # sleep to the nearest 15 minutes
        return _round_half_up(value / SLEEP_ROUNDING_MIN) * SLEEP_ROUNDING_MIN
    return _round_half_up(value)


def format_value(metric: RecoveryMetric, value: float) -> str:
    """Presentation rounding: whole bpm / ms (half up); sleep to the nearest 15 minutes (half
    up), as `7 h 15 min`, `7 h` or `45 min`. The stored and returned numbers are unchanged."""
    if metric == "sleep_min":
        total = presentation_value(metric, value)
        hours, minutes = divmod(total, 60)
        if not hours:
            return f"{minutes} min"
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    return f"{presentation_value(metric, value)} {METRIC_UNIT[metric]}"


def format_date(day: dt.date) -> str:
    """Locale-free `10 Oct 2026`."""
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def count_text(metric: RecoveryMetric, count: int) -> str:
    """`6 nights`, `1 night`; `3 days` for SDNN."""
    unit = METRIC_COUNT_UNIT[metric]
    return f"{count} {unit[:-1] if count == 1 else unit}"


def recovery_summary(
    metric: RecoveryMetric,
    values: Sequence[RecoveryValue],
    *,
    as_of: dt.date | None = None,
) -> RecoverySummary:
    """Describe the 7-day mean of `metric` against the 28 days before those 7 (section 11.2).

    `as_of` is the last day of the 7-day window (the caller passes the athlete's today);
    without it, the date of the most recent value. Values after `as_of` are ignored.
    `ValueError` when two values share a date (the caller reduces a day to one value first).
    """
    if metric not in RECOVERY_METRICS:
        raise ValueError(f"unknown recovery metric: {metric}")
    dates = [v.date for v in values]
    # two values on one day is the caller's mistake
    if len(set(dates)) != len(dates):
        raise ValueError("duplicate date in recovery values")
    unit = METRIC_UNIT[metric]
    label = METRIC_LABEL[metric]
    precision = METRIC_PRECISION[metric]
    count_unit = METRIC_COUNT_UNIT[metric]
    # ignore anything after as_of
    ordered = sorted((v for v in values if as_of is None or v.date <= as_of), key=lambda v: v.date)
    if not ordered:
        return RecoverySummary(
            metric=metric,
            unit=unit,
            precision=precision,
            count_unit=count_unit,
            as_of=as_of,
            week_start=as_of - dt.timedelta(days=WEEK_DAYS - 1) if as_of is not None else None,
            week_n=0,
            week_mean=None,
            latest_date=None,
            latest_value=None,
            baseline_start=None,
            baseline_end=None,
            n=0,
            baseline_median=None,
            usual_low=None,
            usual_high=None,
            difference=None,
            difference_pct=None,
            descriptor="not_enough_data",
            sentence=EMPTY_TEMPLATE.format(label=label),
            source=None,
            confidence=None,
        )

    latest = ordered[-1]
    end = as_of if as_of is not None else latest.date
    # the last 7 days, and the 28 days before them. the two don't overlap
    week_start = end - dt.timedelta(days=WEEK_DAYS - 1)
    window_end = week_start - dt.timedelta(days=1)
    window_start = week_start - dt.timedelta(days=BASELINE_DAYS)
    week = [v for v in ordered if week_start <= v.date <= end]
    window = [v for v in ordered if window_start <= v.date <= window_end]
    week_n = len(week)
    n = len(window)

    median: float | None = None
    low: float | None = None
    high: float | None = None
    # need at least 7 values before a range means anything
    if n >= MIN_BASELINE_VALUES:
        xs = sorted(v.value for v in window)
        median = percentile(xs, 0.5)
        low = percentile(xs, LOW_PERCENTILE)
        high = percentile(xs, HIGH_PERCENTILE)

    # the 7-day average needs at least 3 values
    week_mean = math.fsum(v.value for v in week) / week_n if week_n >= MIN_WEEK_VALUES else None
    descriptor: Descriptor
    used: list[RecoveryValue]
    difference: float | None = None
    if week_mean is None:
        # No headline: the range (when there is one) is still reported, with nothing compared.
        descriptor = "not_enough_nights"
        used = [latest]
        confidence = latest.confidence
        sentence = TEMPLATES[descriptor].format(
            count_unit=count_unit, label=label, week_n=week_n, date=format_date(end)
        )
    else:
        common = {
            "date": format_date(end),
            "label": label,
            "value": format_value(metric, week_mean),
            "week_count": count_text(metric, week_n),
        }
        if median is None or low is None or high is None:
            descriptor = "not_enough_data"
            used = week
            confidence = min(v.confidence for v in week)
            sentence = TEMPLATES[descriptor].format(n=n, **common)
        else:
            # Compared on the rounded (shown) values, so a sentence can never read "7 h 15
            # min, above the range (7 h to 7 h 15 min)" (section 11.2, 2026-12-04).
            shown = presentation_value(metric, week_mean)
            if shown > presentation_value(metric, high):
                descriptor = "above_usual"
            elif shown < presentation_value(metric, low):
                descriptor = "below_usual"
            else:
                descriptor = "within_usual"
            difference = week_mean - median
            used = [*window, *week]
            # less confident until there are 14 baseline values
            confidence = min(v.confidence for v in used) * min(1.0, n / FULL_CONFIDENCE_VALUES)
            sentence = TEMPLATES[descriptor].format(
                low=format_value(metric, low), high=format_value(metric, high), **common
            )
    return RecoverySummary(
        metric=metric,
        unit=unit,
        precision=precision,
        count_unit=count_unit,
        as_of=end,
        week_start=week_start,
        week_n=week_n,
        week_mean=week_mean,
        latest_date=latest.date,
        latest_value=latest.value,
        baseline_start=window_start,
        baseline_end=window_end,
        n=n,
        baseline_median=median,
        usual_low=low,
        usual_high=high,
        difference=difference,
        difference_pct=(difference / median * 100.0 if difference is not None and median else None),
        descriptor=descriptor,
        sentence=sentence,
        source=max((v.source for v in used), key=SOURCE_CERTAINTY_ORDER.index),
        confidence=confidence,
    )


# --- source selection (one value per metric per day) -----------------------------------------

SELECTION_DAYS = 28
"""Source selection window: the 28 calendar days up to and including `latest_date`."""
SOURCE_PRIORITY: tuple[str, ...] = ("whoop", "garmin", "apple_health", "health_connect")
"""Fixed tie-break order between source apps; any other source app ranks after these,
alphabetically (section 11.2)."""

SelectionReason = Literal["only_source", "most_days", "tie_break_order"]


class SourceSelection(BaseModel):
    """The source app whose series is used for one metric (section 11.2). The other sources
    stay stored and are listed so the UI can show them as "also from"."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: RecoveryMetric
    source_app: str
    reason: SelectionReason = Field(
        description="`only_source`: no other source has values; `most_days`: strictly the most "
        "days in the window; `tie_break_order`: tied on days, chosen by the fixed order."
    )
    days: int = Field(ge=0, description="Distinct dates of the chosen source in the window.")
    window_start: dt.date = Field(description="latest_date - 27.")
    window_end: dt.date = Field(description="latest_date.")
    other_sources: list[str] = Field(
        description="Every other source app with at least one value, in selection order."
    )
    engine_version: str = ENGINE_VERSION


def source_priority_key(source_app: str) -> tuple[int, str]:
    """Sort key of the fixed order: whoop, garmin, apple_health, health_connect, then others
    alphabetically."""
    if source_app in SOURCE_PRIORITY:
        return (SOURCE_PRIORITY.index(source_app), "")
    return (len(SOURCE_PRIORITY), source_app)


def select_recovery_source(
    values_by_source: Mapping[str, Sequence[RecoveryValue]],
    *,
    metric: RecoveryMetric,
    latest_date: dt.date,
) -> SourceSelection | None:
    """Choose the one source app whose series describes `metric` (section 11.2).

    Rank = (distinct dates in `latest_date - 27 .. latest_date` desc, fixed order
    `SOURCE_PRIORITY`, then source app name). Values after `latest_date` are ignored. Sources
    with no values at all are not candidates; none left -> None. The caller passes one metric's
    values only (an `hrv_sdnn` series never competes with an `hrv_rmssd` one). Input order never
    changes the result.
    """
    if metric not in RECOVERY_METRICS:
        raise ValueError(f"unknown recovery metric: {metric}")
    window_start = latest_date - dt.timedelta(days=SELECTION_DAYS - 1)
    # how many different days each app has in the last 28
    counts = {
        source_app: len({v.date for v in values if window_start <= v.date <= latest_date})
        for source_app, values in values_by_source.items()
        if values
    }
    if not counts:
        return None
    # most days wins, ties go by the fixed order
    ranked = sorted(counts, key=lambda s: (-counts[s], source_priority_key(s)))
    chosen = ranked[0]
    reason: SelectionReason
    if len(ranked) == 1:
        reason = "only_source"
    elif counts[ranked[1]] == counts[chosen]:
        reason = "tie_break_order"
    else:
        reason = "most_days"
    return SourceSelection(
        metric=metric,
        source_app=chosen,
        reason=reason,
        days=counts[chosen],
        window_start=window_start,
        window_end=latest_date,
        other_sources=ranked[1:],
    )
