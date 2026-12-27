"""Response analyses: associations in the athlete's own history (Phase 6). See
docs/LOAD_MODEL.md section 11.3.

Pure functions: no I/O, clock, randomness, LLM or database. A fixed catalogue of pairs of series
is described with Spearman's rank correlation and its sample size n. A result is shown only at or
above a minimum sample (12 weeks / 30 days) and when neither series is constant, and a tendency
is described only when |rho| reaches the two-sided 5% critical value of Spearman's rho for its n
(the chance threshold, `critical_rho`); below it the fixed "no clear pattern" sentence is used.
Wording is fixed: "Across n weeks in your log, heavier weeks tended to ...", with no strength
adjective, always with n and a fixed caveat. No p-values, no predictions, no causal verbs.

Recovery series (engine 0.5.0): a series is always one metric from one source app, the one
`recovery.select_recovery_source` chose; the caller passes it, the engine never merges sources.
No analysis uses HRV yet; any future HRV analysis is metric-specific (`hrv_sdnn` or `hrv_rmssd`,
never both in one series).

Minimum samples (raised from 8 / 20 on 2026-12-04, docs/research/medical-biomechanics-review.md
sections 3.9 and 4.7) and strength bands are expert defaults, not yet reviewed by a sport
scientist (pre-launch checklist).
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

MIN_PAIRS: Mapping[Period, int] = {"week": 12, "day": 30}
"""Minimum number of pairs before a result is shown (owner decision 2026-12-04; was 8 / 20)."""

SPEARMAN_CRITICAL_05: Mapping[int, float] = {
    5: 1.000,
    6: 0.885,
    7: 0.785,
    8: 0.738,
    9: 0.700,
    10: 0.648,
    11: 0.618,
    12: 0.587,
    13: 0.560,
    14: 0.538,
    15: 0.521,
    16: 0.502,
    17: 0.487,
    18: 0.471,
    19: 0.460,
    20: 0.447,
    21: 0.436,
    22: 0.425,
    23: 0.416,
    24: 0.407,
    25: 0.398,
    26: 0.390,
    27: 0.383,
    28: 0.375,
    29: 0.368,
    30: 0.362,
}
"""Two-sided alpha = 0.05 critical values of Spearman's rho, n = 5 .. 30: a tendency is described
when |rho| >= the value. Source: Zar J.H. (1972) "Significance testing of the Spearman rank
correlation coefficient", J Am Stat Assoc 67:578-580, reproduced as Table B.20 in Zar,
Biostatistical Analysis (column alpha(2) = 0.05). n = 5 .. 18 were re-derived here from the exact
null distribution of sum d^2 over all n! rank orders: the smallest attainable r with
P(|rho| >= r) <= 0.05, truncated (rounded down) to 3 decimals, so that the threshold selects
exactly the exact rejection set (2026-12-04: n 6, 7, 16, 17, 18 were rounded up to 0.886, 0.786,
0.503, 0.488, 0.472, which excluded the attainable 0.88571, 0.78571, 0.50294, 0.48775 and 0.47162,
each with P <= 0.05, and would have described them as no clear pattern); n = 19 .. 30 are the
published values (Zar's approximation), checked only by simulation (1,000,000 random orders each
gave P(|rho| >= value) between 0.048 and 0.0501).
**These values must be checked against the published table before launch** (pre-launch
checklist). n < 5 cannot reach the 5% level (`critical_rho` returns infinity)."""

Z_975 = 1.959963984540054
"""Standard normal 0.975 quantile."""

STRENGTH_BANDS: tuple[tuple[float, Strength], ...] = (
    (0.1, "no_clear_pattern"),
    (0.3, "weak"),
    (0.5, "moderate"),
    (math.inf, "clear"),
)
"""`|rho| < bound` -> strength, first match wins (so `|rho| >= 0.5` is `clear`)."""

CAVEAT = "A pattern in your own log, not proof of cause; it may change."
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
    """Sentence with `{direction}` and `{n}` placeholders, used when rho clears the chance
    threshold. No strength adjective (2026-12-04): "heavier" = higher estimated session-RPE
    load."""
    direction_words: Mapping[Direction, str]
    no_pattern: str
    """Sentence with an `{n}` placeholder, used when rho does not clear the chance threshold."""


CATALOGUE: Mapping[AnalysisId, AnalysisSpec] = {
    "weekly_load_vs_next_week_soreness": AnalysisSpec(
        analysis_id="weekly_load_vs_next_week_soreness",
        period="week",
        lag_days=7,
        x_description="estimated weekly session-RPE load (AU)",
        y_description="mean overall soreness rating (1-7) of the following week",
        tendency=(
            "Across {n} weeks in your log, heavier weeks tended to be followed by {direction} "
            "soreness on your check-ins (the 1-7 soreness rating)."
        ),
        direction_words={"higher": "more", "lower": "less"},
        no_pattern=(
            "In your data, there was no clear pattern between weekly estimated load and the "
            "following week's soreness check-ins ({n} weeks)."
        ),
    ),
    "daily_load_vs_next_day_sleep": AnalysisSpec(
        analysis_id="daily_load_vs_next_day_sleep",
        period="day",
        lag_days=1,
        x_description="estimated daily session-RPE load (AU)",
        y_description="sleep duration (min) dated the next day (the night after)",
        tendency=(
            "Across {n} days in your log, heavier days tended to be followed by {direction} "
            "sleep that night."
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
            "Across {n} days in your log, heavier days tended to be followed by a {direction} "
            "resting heart rate the next day."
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
            "Across {n} weeks in your log, heavier weeks tended to come with {direction} "
            "fatigue on your check-ins (the 1-7 fatigue rating)."
        ),
        direction_words={"higher": "more", "lower": "less"},
        no_pattern=(
            "In your data, there was no clear pattern between weekly estimated load and "
            "fatigue check-ins in the same week ({n} weeks)."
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
    strength: Strength | None = Field(
        description=(
            "`no_clear_pattern` when |rho| is below the chance threshold for n (critical_rho); "
            "otherwise the |rho| band, at least `weak`. Null unless `status` is `shown`."
        )
    )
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
    # find the run of tied values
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
    # NaN or inf would wreck the ranks
    if any(not math.isfinite(v) for v in (*xs, *ys)):
        raise ValueError("series values must be finite")
    n = len(xs)
    # one pair can't have a correlation
    if n < 2:
        return None
    rx = average_ranks(xs)
    ry = average_ranks(ys)
    mean = (n + 1) / 2  # mean rank, with or without ties
    sxy = math.fsum((a - mean) * (b - mean) for a, b in zip(rx, ry, strict=True))
    sxx = math.fsum((a - mean) ** 2 for a in rx)
    syy = math.fsum((b - mean) ** 2 for b in ry)
    # a flat series has no ranking, so no correlation
    if sxx == 0 or syy == 0:
        return None
    rho = sxy / math.sqrt(sxx * syy)
    # clip float noise so it stays between -1 and 1
    return max(-1.0, min(1.0, rho))


def t_quantile_975(df: int) -> float:
    """Two-sided 5% (0.975 one-sided) quantile of Student's t with `df` degrees of freedom, by the
    Cornish-Fisher expansion around the normal quantile (Abramowitz & Stegun 1964, 26.7.5, terms
    to 1/df^4). Used only for df >= 29 (n > 30), where it agrees with published t tables to 4
    decimals (e.g. df 30: 2.0423; df 60: 2.0003; df 120: 1.9799)."""
    if df < 1:
        raise ValueError("df must be at least 1")
    z = Z_975
    g1 = (z**3 + z) / 4
    g2 = (5 * z**5 + 16 * z**3 + 3 * z) / 96
    g3 = (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / 384
    g4 = (79 * z**9 + 776 * z**7 + 1482 * z**5 - 1920 * z**3 - 945 * z) / 92160
    v = float(df)
    return z + g1 / v + g2 / v**2 + g3 / v**3 + g4 / v**4


def critical_rho(n: int) -> float:
    """Two-sided alpha = 0.05 critical value of Spearman's rho for n pairs (the chance threshold).

    n <= 30: the published table `SPEARMAN_CRITICAL_05` (infinity for n < 5, where the 5% level
    cannot be reached). n > 30: the t approximation r = t / sqrt(n - 2 + t^2) with t the 0.975
    quantile of Student's t on n - 2 degrees of freedom (`t_quantile_975`); e.g. n 31: 0.355,
    n 60: 0.254, n 100: 0.197. An approximation: its false-positive rate under no association is
    about 5%, not exactly 5% (Monte Carlo: 0.0506 at n = 31 .. 35, 0.0503 at n = 60).
    Deterministic, no dependency."""
    # with fewer than 5 pairs the 5% level can't be reached at all
    if n < 5:
        return math.inf
    # up to 30 pairs I use the published table
    if n <= 30:
        return SPEARMAN_CRITICAL_05[n]
    # above that, the t approximation
    t = t_quantile_975(n - 2)
    return t / math.sqrt(n - 2 + t * t)


def clears_chance(rho: float, n: int) -> bool:
    """True when |rho| reaches the two-sided 5% critical value for n (`critical_rho`)."""
    return abs(rho) >= critical_rho(n)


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
        # only keep days where both sides have a value. nothing gets filled in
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
    # least certain source of the two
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

    # too few pairs to say anything
    if n < min_n:
        return result(
            "not_enough_data", NOT_ENOUGH_TEMPLATE.format(n=n, periods=periods, min_n=min_n)
        )
    rho = spearman_rho([p[1] for p in pairs], [p[2] for p in pairs])
    # one of the series never changes
    if rho is None:
        return result("constant_series", CONSTANT_TEMPLATE.format(n=n, periods=periods))
    # could easily be chance, so it says no clear pattern
    if not clears_chance(rho, n):
        return result("shown", spec.no_pattern.format(n=n), rho, "no_clear_pattern")
    band = strength_of(rho)
    strength: Strength = "weak" if band == "no_clear_pattern" else band
    direction: Direction = "higher" if rho > 0 else "lower"
    sentence = spec.tendency.format(direction=spec.direction_words[direction], n=n)
    return result("shown", sentence, rho, strength, direction)
