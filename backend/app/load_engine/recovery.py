"""Recovery metric summaries (Phase 6). See docs/LOAD_MODEL.md section 11.2.

Pure functions: no I/O, clock, randomness, LLM or database. Resting heart rate, HRV (SDNN, as
Apple Health reports it), HRV (RMSSD, as WHOOP and Garmin report it) and sleep duration are
described against the athlete's **own** last 28 days only: the latest value,
the median of the 28 days before it and a usual range (25th to 75th percentile). The output is
descriptive: no readiness score, no good/bad verdict, no "recovered", no advice. The sentences
are fixed templates (never AI-written) that pass `app.safety.language.find_violations`.

Thresholds (28 days, 7 values, the confidence ramp) are expert defaults, not yet reviewed by a
sport scientist (pre-launch checklist).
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

Descriptor = Literal["within_usual", "above_usual", "below_usual", "not_enough_data"]

BASELINE_DAYS = 28
"""The baseline window: the 28 calendar days before the latest value's date (excluding it)."""
MIN_BASELINE_VALUES = 7
"""Values needed in the window before a baseline and a usual range are reported."""
FULL_CONFIDENCE_VALUES = 14
"""Values in the window at which the sample-size factor reaches 1.0 (`min(1, n / 14)`)."""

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

TEMPLATES: Mapping[Descriptor, str] = {
    "within_usual": (
        "Your {label} on {date} was {value}, within your usual range of {low} to {high} "
        "over the last 28 days."
    ),
    "above_usual": (
        "Your {label} on {date} was {value}, above your usual range of {low} to {high} "
        "over the last 28 days."
    ),
    "below_usual": (
        "Your {label} on {date} was {value}, below your usual range of {low} to {high} "
        "over the last 28 days."
    ),
    "not_enough_data": (
        "Your {label} on {date} was {value}. There are {n} values in the 28 days before it; "
        "a usual range needs at least 7."
    ),
}
"""Fixed sentences per descriptor (section 11.2). Placeholders only; no other wording."""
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
    """The latest value of one metric against the athlete's own 28-day baseline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric: RecoveryMetric
    unit: str
    latest_date: dt.date | None
    latest_value: float | None
    baseline_start: dt.date | None = Field(description="First day of the 28-day window.")
    baseline_end: dt.date | None = Field(description="Last day of the window (latest - 1).")
    n: int = Field(ge=0, description="Values in the 28-day window.")
    min_n: int = MIN_BASELINE_VALUES
    baseline_median: float | None
    usual_low: float | None = Field(description="25th percentile of the window (type 7).")
    usual_high: float | None = Field(description="75th percentile of the window (type 7).")
    difference: float | None = Field(description="latest - median, in `unit`.")
    difference_pct: float | None = Field(description="(latest - median) / median x 100.")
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
    h = (len(sorted_values) - 1) * p
    lo = math.floor(h)
    if lo + 1 >= len(sorted_values):
        return float(sorted_values[-1])
    return float(sorted_values[lo] + (h - lo) * (sorted_values[lo + 1] - sorted_values[lo]))


def _round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def format_value(metric: RecoveryMetric, value: float) -> str:
    """Presentation rounding: whole bpm / ms; sleep as `7 h 20 min` (whole minutes)."""
    whole = _round_half_up(value)
    if metric == "sleep_min":
        hours, minutes = divmod(whole, 60)
        return f"{hours} h {minutes} min" if hours else f"{minutes} min"
    return f"{whole} {METRIC_UNIT[metric]}"


def format_date(day: dt.date) -> str:
    """Locale-free `10 Oct 2026`."""
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def _confidence(values: Sequence[RecoveryValue], n: int) -> float:
    return min(v.confidence for v in values) * min(1.0, n / FULL_CONFIDENCE_VALUES)


def recovery_summary(metric: RecoveryMetric, values: Sequence[RecoveryValue]) -> RecoverySummary:
    """Describe the latest value of `metric` against the 28 days before it (section 11.2).

    `ValueError` when two values share a date (the caller reduces a day to one value first).
    """
    if metric not in RECOVERY_METRICS:
        raise ValueError(f"unknown recovery metric: {metric}")
    dates = [v.date for v in values]
    if len(set(dates)) != len(dates):
        raise ValueError("duplicate date in recovery values")
    unit = METRIC_UNIT[metric]
    label = METRIC_LABEL[metric]
    if not values:
        return RecoverySummary(
            metric=metric,
            unit=unit,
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

    ordered = sorted(values, key=lambda v: v.date)
    latest = ordered[-1]
    window_start = latest.date - dt.timedelta(days=BASELINE_DAYS)
    window_end = latest.date - dt.timedelta(days=1)
    window = [v for v in ordered if window_start <= v.date <= window_end]
    n = len(window)
    common = {
        "date": format_date(latest.date),
        "value": format_value(metric, latest.value),
        "label": label,
    }

    if n < MIN_BASELINE_VALUES:
        return RecoverySummary(
            metric=metric,
            unit=unit,
            latest_date=latest.date,
            latest_value=latest.value,
            baseline_start=window_start,
            baseline_end=window_end,
            n=n,
            baseline_median=None,
            usual_low=None,
            usual_high=None,
            difference=None,
            difference_pct=None,
            descriptor="not_enough_data",
            sentence=TEMPLATES["not_enough_data"].format(n=n, **common),
            source=latest.source,
            confidence=latest.confidence,
        )

    xs = sorted(v.value for v in window)
    median = percentile(xs, 0.5)
    low = percentile(xs, 0.25)
    high = percentile(xs, 0.75)
    descriptor: Descriptor
    if latest.value > high:
        descriptor = "above_usual"
    elif latest.value < low:
        descriptor = "below_usual"
    else:
        descriptor = "within_usual"
    difference = latest.value - median
    used = [*window, latest]
    return RecoverySummary(
        metric=metric,
        unit=unit,
        latest_date=latest.date,
        latest_value=latest.value,
        baseline_start=window_start,
        baseline_end=window_end,
        n=n,
        baseline_median=median,
        usual_low=low,
        usual_high=high,
        difference=difference,
        difference_pct=(difference / median * 100.0) if median != 0 else None,
        descriptor=descriptor,
        sentence=TEMPLATES[descriptor].format(
            low=format_value(metric, low), high=format_value(metric, high), **common
        ),
        source=max((v.source for v in used), key=SOURCE_CERTAINTY_ORDER.index),
        confidence=_confidence(used, n),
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
    counts = {
        source_app: len({v.date for v in values if window_start <= v.date <= latest_date})
        for source_app, values in values_by_source.items()
        if values
    }
    if not counts:
        return None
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
