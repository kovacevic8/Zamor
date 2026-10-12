"""Response analyses: associations in the athlete's own history (Phase 6). See
docs/LOAD_MODEL.md section 11.3.

Pure functions: no I/O, clock, randomness, LLM or database. A fixed catalogue of pairs of series
is described with Spearman's rank correlation and its sample size n. A result is shown only above
a minimum sample and when neither series is constant. Wording is fixed: "in your data ...
tended to ...", always with n and a fixed caveat. No p-values, no predictions, no causal verbs.

Recovery series (engine 0.5.0): a series is always one metric from one source app, the one
`recovery.select_recovery_source` chose; the caller passes it, the engine never merges sources.
No analysis uses HRV yet; any future HRV analysis is metric-specific (`hrv_sdnn` or `hrv_rmssd`,
never both in one series).

Minimum samples and strength bands are expert defaults, not yet reviewed by a sport scientist
(pre-launch checklist).
"""

import datetime as dt
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.schemas.common import Source

AnalysisId = Literal[
    "weekly_load_vs_next_week_soreness",
    "daily_load_vs_next_day_sleep",
    "daily_load_vs_next_day_resting_hr",
    "weekly_load_vs_weekly_fatigue",
]
Period = Literal["week", "day"]
Status = Literal["shown", "not_enough_data", "constant_series"]
Strength = Literal["no_clear_pattern", "weak", "moderate", "clear"]
Direction = Literal["higher", "lower"]

MIN_PAIRS: Mapping[Period, int] = {"week": 8, "day": 20}
"""Minimum number of pairs before a result is shown."""

STRENGTH_BANDS: tuple[tuple[float, Strength], ...] = (
    (0.1, "no_clear_pattern"),
    (0.3, "weak"),
    (0.5, "moderate"),
    (math.inf, "clear"),
)
"""`|rho| < bound` -> strength, first match wins (so `|rho| >= 0.5` is `clear`)."""

STRENGTH_WORDS: Mapping[Strength, str] = {
    "no_clear_pattern": "no clear pattern",
    "weak": "a weak tendency",
    "moderate": "a moderate tendency",
    "clear": "a stronger tendency",
}

CAVEAT = "This describes your past data only. It does not show that one causes the other."
"""Fixed caveat shown under every analysis, whatever its status."""


@dataclass(frozen=True)
class AnalysisSpec:
    """One catalogue entry. `lag_days`: y is read at x's key + lag (7 = the following week,
    1 = the next day, 0 = the same period)."""

    analysis_id: AnalysisId
    period: Period
    lag_days: int
    x_description: str
    y_description: str
    tendency: str
    """Sentence with `{direction}`, `{strength}` and `{n}` placeholders."""
    direction_words: Mapping[Direction, str]
    no_pattern: str
    """Sentence with an `{n}` placeholder, used when the strength is `no_clear_pattern`."""


CATALOGUE: Mapping[AnalysisId, AnalysisSpec] = {
    "weekly_load_vs_next_week_soreness": AnalysisSpec(
        analysis_id="weekly_load_vs_next_week_soreness",
        period="week",
        lag_days=7,
        x_description="estimated weekly session-RPE load (AU)",
        y_description="mean overall soreness rating (1-7) of the following week",
        tendency=(
            "In your data, weeks with higher estimated load tended to be followed by weeks "
            "with {direction} soreness ratings ({strength}, {n} weeks)."
        ),
        direction_words={"higher": "higher", "lower": "lower"},
        no_pattern=(
            "In your data, there was no clear pattern between weekly estimated load and the "
            "following week's soreness ratings ({n} weeks)."
        ),
    ),
    "daily_load_vs_next_day_sleep": AnalysisSpec(
        analysis_id="daily_load_vs_next_day_sleep",
        period="day",
        lag_days=1,
        x_description="estimated daily session-RPE load (AU)",
        y_description="sleep duration (min) dated the next day (the night after)",
        tendency=(
            "In your data, days with higher estimated load tended to be followed by nights "
            "with {direction} sleep ({strength}, {n} days)."
        ),
        direction_words={"higher": "more", "lower": "less"},
        no_pattern=(
            "In your data, there was no clear pattern between daily estimated load and the "
            "following night's sleep duration ({n} days)."
        ),
    ),
    "daily_load_vs_next_day_resting_hr": AnalysisSpec(
        analysis_id="daily_load_vs_next_day_resting_hr",
        period="day",
        lag_days=1,
        x_description="estimated daily session-RPE load (AU)",
        y_description="resting heart rate (bpm) the next day",
        tendency=(
            "In your data, days with higher estimated load tended to be followed by days with "
            "a {direction} resting heart rate ({strength}, {n} days)."
        ),
        direction_words={"higher": "higher", "lower": "lower"},
        no_pattern=(
            "In your data, there was no clear pattern between daily estimated load and the "
            "next day's resting heart rate ({n} days)."
        ),
    ),
    "weekly_load_vs_weekly_fatigue": AnalysisSpec(
        analysis_id="weekly_load_vs_weekly_fatigue",
        period="week",
        lag_days=0,
        x_description="estimated weekly session-RPE load (AU)",
        y_description="mean fatigue rating (1-7) of the same week",
        tendency=(
            "In your data, weeks with higher estimated load tended to be weeks with "
            "{direction} fatigue ratings ({strength}, {n} weeks)."
        ),
        direction_words={"higher": "higher", "lower": "lower"},
        no_pattern=(
            "In your data, there was no clear pattern between weekly estimated load and "
            "fatigue ratings in the same week ({n} weeks)."
        ),
    ),
}

PERIOD_WORDS: Mapping[Period, str] = {"week": "weeks", "day": "days"}
NOT_ENOUGH_TEMPLATE = (
    "Not shown yet: {n} {periods} have both values, and at least {min_n} are needed."
)
CONSTANT_TEMPLATE = (
    "Not shown: one of the two values was the same in all {n} {periods}, so there is no "
    "pattern to describe."
)


class Association(BaseModel):
    """One catalogue analysis over the athlete's own history (section 11.3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    analysis_id: AnalysisId
    period: Period
    x_description: str
    y_description: str
    n: int = Field(ge=0, description="Pairs with both values.")
    min_n: int
    status: Status
    rho: float | None = Field(
        ge=-1.0, le=1.0, description="Spearman's rho; null unless `status` is `shown`."
    )
    strength: Strength | None
    direction: Direction | None = Field(description="Null for `no_clear_pattern`.")
    first: dt.date | None = Field(description="Key (date / week start) of the first pair.")
    last: dt.date | None = Field(description="Key of the last pair.")
    sentence: str
    caveat: str = CAVEAT
    source: Source = Field(description="Least certain of the two series' sources.")
    confidence: float | None = Field(
        ge=0.0,
        le=1.0,
        description="min(series confidences) x min(1, n / (2 x min_n)); null unless shown.",
    )
    label: Literal["Association"] = "Association"
    engine_version: str = ENGINE_VERSION


# --- statistics -------------------------------------------------------------------------------


def average_ranks(values: Sequence[float]) -> list[float]:
    """1-based ranks; tied values share the mean of the positions they occupy."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        rank = (i + j) / 2 + 1  # mean of positions i+1 .. j+1
        for k in range(i, j + 1):
            ranks[order[k]] = rank
        i = j + 1
    return ranks


def spearman_rho(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Spearman's rho = Pearson correlation of the average ranks. None when fewer than 2 pairs
    or either series is constant (zero rank variance). Sums use `math.fsum` (exactly rounded),
    so the result does not depend on pair order."""
    if len(xs) != len(ys):
        raise ValueError("series must have the same length")
    if any(not math.isfinite(v) for v in (*xs, *ys)):
        raise ValueError("series values must be finite")
    n = len(xs)
    if n < 2:
        return None
    rx = average_ranks(xs)
    ry = average_ranks(ys)
    mean = (n + 1) / 2  # mean rank, with or without ties
    sxy = math.fsum((a - mean) * (b - mean) for a, b in zip(rx, ry, strict=True))
    sxx = math.fsum((a - mean) ** 2 for a in rx)
    syy = math.fsum((b - mean) ** 2 for b in ry)
    if sxx == 0 or syy == 0:
        return None
    rho = sxy / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, rho))


def strength_of(rho: float) -> Strength:
    magnitude = abs(rho)
    for bound, strength in STRENGTH_BANDS:
        if magnitude < bound:
            return strength
    return "clear"  # pragma: no cover - the last bound is infinite


def lagged_pairs(
    x: Mapping[dt.date, float], y: Mapping[dt.date, float], lag_days: int
) -> list[tuple[dt.date, float, float]]:
    """`(key, x[key], y[key + lag])` for every key of x whose partner exists in y, sorted by key.
    Missing values are skipped, never imputed."""
    pairs: list[tuple[dt.date, float, float]] = []
    for key in sorted(x):
        partner = key + dt.timedelta(days=lag_days)
        if partner in y:
            pairs.append((key, float(x[key]), float(y[partner])))
    return pairs


REPORTED_SERIES_CONFIDENCE = 0.8
"""Default confidence of a series whose source is `reported` (athlete self-report)."""
OTHER_SERIES_CONFIDENCE = 1.0
"""Default confidence of a series with any other source when the caller gives none."""


def series_confidence(source: Source, confidence: float | None) -> float:
    """The caller's confidence for a series, else the default for its source."""
    if confidence is not None:
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("series confidence must be in [0, 1]")
        return confidence
    return REPORTED_SERIES_CONFIDENCE if source is Source.REPORTED else OTHER_SERIES_CONFIDENCE


def association(
    analysis_id: AnalysisId,
    x: Mapping[dt.date, float],
    y: Mapping[dt.date, float],
    *,
    x_source: Source = Source.REPORTED,
    y_source: Source = Source.REPORTED,
    x_confidence: float | None = None,
    y_confidence: float | None = None,
) -> Association:
    """Run one catalogue analysis.

    `source` = the least certain of the two series' sources (section 6.3 order). `confidence`
    (only when shown) = min(x, y series confidence) x min(1, n / (2 x min_n)); a series without
    a given confidence counts 0.8 when `reported`, else 1.0.

    `x` and `y` are keyed by date (daily analyses) or week start (weekly analyses); the
    catalogue's lag pairs `x[key]` with `y[key + lag]`. The caller passes series exactly as the
    catalogue describes (e.g. weekly session-RPE totals of logged weeks, weekly mean soreness of
    weeks with check-ins); missing keys are skipped.
    """
    spec = CATALOGUE[analysis_id]
    pairs = lagged_pairs(x, y, spec.lag_days)
    n = len(pairs)
    min_n = MIN_PAIRS[spec.period]
    periods = PERIOD_WORDS[spec.period]
    source = max((x_source, y_source), key=SOURCE_CERTAINTY_ORDER.index)
    base_confidence = min(
        series_confidence(x_source, x_confidence), series_confidence(y_source, y_confidence)
    )

    def result(
        status: Status,
        sentence: str,
        rho: float | None = None,
        strength: Strength | None = None,
        direction: Direction | None = None,
    ) -> Association:
        return Association(
            analysis_id=analysis_id,
            period=spec.period,
            x_description=spec.x_description,
            y_description=spec.y_description,
            n=n,
            min_n=min_n,
            status=status,
            rho=rho,
            strength=strength,
            direction=direction,
            first=pairs[0][0] if pairs else None,
            last=pairs[-1][0] if pairs else None,
            sentence=sentence,
            source=source,
            confidence=(base_confidence * min(1.0, n / (2 * min_n)) if status == "shown" else None),
        )

    if n < min_n:
        return result(
            "not_enough_data", NOT_ENOUGH_TEMPLATE.format(n=n, periods=periods, min_n=min_n)
        )
    rho = spearman_rho([p[1] for p in pairs], [p[2] for p in pairs])
    if rho is None:
        return result("constant_series", CONSTANT_TEMPLATE.format(n=n, periods=periods))
    strength = strength_of(rho)
    if strength == "no_clear_pattern":
        return result("shown", spec.no_pattern.format(n=n), rho, strength)
    direction: Direction = "higher" if rho > 0 else "lower"
    sentence = spec.tendency.format(
        direction=spec.direction_words[direction], strength=STRENGTH_WORDS[strength], n=n
    )
    return result("shown", sentence, rho, strength, direction)
