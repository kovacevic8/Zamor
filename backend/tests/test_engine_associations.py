"""Engine 0.4.0 response analyses (LOAD_MODEL.md section 11.3, AC6.5); minimums, chance threshold
and wording of 2026-12-04 (medical-biomechanics review sections 3.9 and 4.7)."""

import datetime as dt
import itertools
import random
import re
from collections.abc import Sequence

import pytest

from app.load_engine import ENGINE_VERSION
from app.load_engine.associations import (
    CATALOGUE,
    CAVEAT,
    CONSTANT_TEMPLATE,
    MIN_PAIRS,
    NOT_ENOUGH_TEMPLATE,
    PERIOD_WORDS,
    SPEARMAN_CRITICAL_05,
    AnalysisId,
    association,
    average_ranks,
    clears_chance,
    critical_rho,
    lagged_pairs,
    spearman_rho,
    strength_of,
    t_quantile_975,
)
from app.safety.language import find_violations
from app.schemas.common import Source

MONDAY = dt.date(2026, 6, 1)  # a Monday
D = dt.timedelta


def weeks(values: Sequence[float], *, offset_weeks: int = 0) -> dict[dt.date, float]:
    return {MONDAY + D(weeks=i + offset_weeks): float(x) for i, x in enumerate(values)}


def days(values: Sequence[float], *, offset_days: int = 0) -> dict[dt.date, float]:
    return {MONDAY + D(days=i + offset_days): float(x) for i, x in enumerate(values)}


def ranks_with_sum_d2(n: int, target: int) -> list[float]:
    """A permutation of 1..n whose sum of squared rank differences from 1..n is `target` (even),
    so that rho against x = 1..n is 1 - 6 target / (n (n^2 - 1)).

    Built from disjoint swaps of the identity: swapping positions i and i + g adds 2 g^2, and
    disjoint swaps add up. Greedy, largest gap first; asserts the exact target was reached."""
    assert target % 2 == 0
    ys = list(range(1, n + 1))
    free = [True] * n
    left = target // 2
    gap = n - 1
    while left > 0 and gap >= 1:
        if gap * gap <= left:
            i = next((i for i in range(n - gap) if free[i] and free[i + gap]), None)
            if i is not None:
                ys[i], ys[i + gap] = ys[i + gap], ys[i]
                free[i] = free[i + gap] = False
                left -= gap * gap
                continue
        gap -= 1
    assert sum((a - b) ** 2 for a, b in zip(range(1, n + 1), ys, strict=True)) == target
    return [float(y) for y in ys]


# --- ranks and rho ---------------------------------------------------------------------------


def test_average_ranks_with_ties() -> None:
    assert average_ranks([10, 20, 20, 30]) == [1, 2.5, 2.5, 4]
    assert average_ranks([5, 5, 5]) == [2, 2, 2]
    assert average_ranks([3, 1, 2]) == [3, 1, 2]
    assert average_ranks([]) == []


def test_spearman_hand_computed_without_ties() -> None:
    # ranks equal the values; d = +-1 for all 8 pairs, sum d^2 = 8
    # rho = 1 - 6 x 8 / (8 x (64 - 1)) = 1 - 48 / 504 = 0.904762
    rho = spearman_rho([1, 2, 3, 4, 5, 6, 7, 8], [2, 1, 4, 3, 6, 5, 8, 7])
    assert rho == pytest.approx(1 - 48 / 504)


def test_spearman_hand_computed_with_ties() -> None:
    # rx = [1, 2.5, 2.5, 4], ry = [1, 2, 3, 4], mean rank 2.5
    # sxy = 2.25 + 0 + 0 + 2.25 = 4.5; sxx = 4.5; syy = 2.25 + 0.25 + 0.25 + 2.25 = 5
    # rho = 4.5 / sqrt(4.5 x 5) = 0.948683
    assert spearman_rho([1, 2, 2, 3], [1, 2, 3, 4]) == pytest.approx(4.5 / (4.5 * 5) ** 0.5)


def test_spearman_extremes_and_undefined() -> None:
    assert spearman_rho([1, 2, 3], [30, 20, 10]) == -1.0
    assert spearman_rho([1, 2, 3], [1, 4, 9]) == 1.0  # monotonic, not linear
    assert spearman_rho([1, 2, 3], [5, 5, 5]) is None  # constant y
    assert spearman_rho([7, 7, 7], [1, 2, 3]) is None  # constant x
    assert spearman_rho([1], [1]) is None
    assert spearman_rho([], []) is None
    with pytest.raises(ValueError):
        spearman_rho([1, 2], [1])
    with pytest.raises(ValueError):
        spearman_rho([1, float("nan")], [1, 2])


def test_spearman_is_independent_of_pair_order() -> None:
    rng = random.Random(3)
    xs = [rng.random() * 900 for _ in range(40)]
    ys = [rng.random() * 9 for _ in range(40)]
    reference = spearman_rho(xs, ys)
    pairs = list(zip(xs, ys, strict=True))
    for _ in range(25):
        rng.shuffle(pairs)
        assert spearman_rho([p[0] for p in pairs], [p[1] for p in pairs]) == reference


@pytest.mark.parametrize(
    ("rho", "strength"),
    [
        (0.0, "no_clear_pattern"),
        (0.0999, "no_clear_pattern"),
        (-0.0999, "no_clear_pattern"),
        (0.1, "weak"),
        (0.2999, "weak"),
        (0.3, "moderate"),
        (-0.4999, "moderate"),
        (0.5, "clear"),
        (-1.0, "clear"),
    ],
)
def test_strength_bands(rho: float, strength: str) -> None:
    assert strength_of(rho) == strength


# --- chance threshold --------------------------------------------------------------------------


def test_minimum_pairs_are_twelve_weeks_and_thirty_days() -> None:
    # Owner decision 2026-12-04 (review section 4.7); was 8 weeks / 20 days.
    assert MIN_PAIRS == {"week": 12, "day": 30}


@pytest.mark.parametrize(
    ("n", "value"),
    # n 8 and 20 are the values quoted in review section 3.9 (about 0.74 and 0.45).
    [(5, 1.0), (8, 0.738), (12, 0.587), (18, 0.471), (20, 0.447), (30, 0.362)],
)
def test_critical_values_from_the_published_table(n: int, value: float) -> None:
    assert critical_rho(n) == value


def test_critical_table_covers_5_to_30_and_decreases() -> None:
    assert list(SPEARMAN_CRITICAL_05) == list(range(5, 31))
    values = [critical_rho(n) for n in range(5, 200)]
    assert all(a > b for a, b in itertools.pairwise(values))
    assert critical_rho(4) == float("inf") and critical_rho(0) == float("inf")


@pytest.mark.parametrize(
    ("df", "t"),
    # published two-sided 5% t quantiles
    [(28, 2.0484), (29, 2.0452), (30, 2.0423), (40, 2.0211), (60, 2.0003), (120, 1.9799)],
)
def test_t_quantile_matches_published_values(df: int, t: float) -> None:
    assert t_quantile_975(df) == pytest.approx(t, abs=5e-5)


def test_t_quantile_rejects_zero_df() -> None:
    with pytest.raises(ValueError):
        t_quantile_975(0)


def test_t_approximation_above_thirty() -> None:
    # n 30 via the t route: t(28) = 2.0484, r = 2.0484 / sqrt(28 + 2.0484^2) = 0.3610, within
    # rounding of the table's 0.362 (review: 0.362 to 0.364)
    t28 = t_quantile_975(28)
    assert t28 / (28 + t28 * t28) ** 0.5 == pytest.approx(0.361, abs=0.0015)
    # n 31: t(29) = 2.0452 -> 2.0452 / sqrt(29 + 4.1828) = 0.3550
    assert critical_rho(31) == pytest.approx(0.3550, abs=5e-4)
    # n 62: t(60) = 2.0003 -> 2.0003 / sqrt(60 + 4.0012) = 0.2500
    assert critical_rho(62) == pytest.approx(0.2500, abs=5e-4)
    # n 122: t(120) = 1.9799 -> 1.9799 / sqrt(120 + 3.9200) = 0.1778
    assert critical_rho(122) == pytest.approx(0.1778, abs=5e-4)


def test_clears_chance_is_two_sided_and_inclusive() -> None:
    assert clears_chance(0.587, 12) and clears_chance(-0.587, 12)
    assert not clears_chance(0.5869, 12) and not clears_chance(-0.5869, 12)
    assert not clears_chance(1.0, 4)


def test_ranks_helper() -> None:
    assert ranks_with_sum_d2(8, 8) != list(range(1, 9))
    assert spearman_rho(list(range(1, 13)), ranks_with_sum_d2(12, 118)) == pytest.approx(
        1 - 6 * 118 / 1716
    )


@pytest.mark.parametrize("analysis_id", ["weekly_load_vs_weekly_fatigue"])
def test_threshold_at_twelve_weeks(analysis_id: AnalysisId) -> None:
    load = weeks(list(range(1, 13)))
    # n 12: n (n^2 - 1) = 1716. sum d^2 = 118 -> rho = 1 - 708 / 1716 = 0.58741 >= 0.587
    above = association(analysis_id, load, weeks(ranks_with_sum_d2(12, 118)))
    assert above.rho == pytest.approx(1 - 708 / 1716)
    assert (above.status, above.strength, above.direction) == ("shown", "clear", "higher")
    assert above.sentence == (
        "Across 12 weeks in your log, heavier weeks tended to come with more fatigue on your "
        "check-ins (the 1-7 fatigue rating)."
    )
    # sum d^2 = 120 (the next attainable value) -> rho = 1 - 720 / 1716 = 0.58042 < 0.587:
    # |rho| >= 0.5, the old "a stronger tendency", but not distinguishable from chance at n 12
    below = association(analysis_id, load, weeks(ranks_with_sum_d2(12, 120)))
    assert below.rho == pytest.approx(1 - 720 / 1716)
    assert (below.status, below.strength, below.direction) == ("shown", "no_clear_pattern", None)
    assert below.sentence == (
        "In your data, there was no clear pattern between weekly estimated load and fatigue "
        "check-ins in the same week (12 weeks)."
    )
    # negative side: reversed y, the same magnitudes
    neg = association(analysis_id, load, weeks([13 - y for y in ranks_with_sum_d2(12, 118)]))
    assert neg.rho == pytest.approx(-(1 - 708 / 1716))
    assert (neg.strength, neg.direction) == ("clear", "lower")
    assert "less fatigue" in neg.sentence
    neg_below = association(analysis_id, load, weeks([13 - y for y in ranks_with_sum_d2(12, 120)]))
    assert (neg_below.strength, neg_below.direction) == ("no_clear_pattern", None)


def test_threshold_at_thirty_days() -> None:
    loads = days([float(i) for i in range(1, 31)])
    # n 30: n (n^2 - 1) = 26970. sum d^2 = 2866 -> rho = 1 - 17196 / 26970 = 0.36240 >= 0.362
    above = association(
        "daily_load_vs_next_day_resting_hr",
        loads,
        days(ranks_with_sum_d2(30, 2866), offset_days=1),
    )
    assert above.rho == pytest.approx(1 - 17196 / 26970)
    assert (above.n, above.min_n, above.status) == (30, 30, "shown")
    assert (above.strength, above.direction) == ("moderate", "higher")
    assert above.sentence == (
        "Across 30 days in your log, heavier days tended to be followed by a higher resting "
        "heart rate the next day."
    )
    # sum d^2 = 2868 -> rho = 1 - 17208 / 26970 = 0.36196 < 0.362
    below = association(
        "daily_load_vs_next_day_resting_hr",
        loads,
        days(ranks_with_sum_d2(30, 2868), offset_days=1),
    )
    assert below.rho == pytest.approx(1 - 17208 / 26970)
    assert (below.status, below.strength, below.direction) == ("shown", "no_clear_pattern", None)
    assert below.sentence == (
        "In your data, there was no clear pattern between daily estimated load and the next "
        "day's resting heart rate (30 days)."
    )


@pytest.mark.parametrize(
    ("n", "d2", "next_d2"),
    # Exact null distribution of sum d^2 (all n! orders): `d2` is the largest attainable sum
    # with two-sided P <= 0.05, `next_d2` the next attainable one (P > 0.05).
    # n 6: 4 (P 0.0333) / 6 (P 0.0583); n 7: 12 (P 0.0480) / 14 (P 0.0663);
    # n 16: 338 (P 0.0493) / 340 (P 0.0508); n 17: 418 (P 0.0490) / 420 (P 0.0503);
    # n 18: 512 (P 0.0500) / 514 (P 0.0511).
    [(6, 4, 6), (7, 12, 14), (16, 338, 340), (17, 418, 420), (18, 512, 514)],
)
def test_threshold_selects_exactly_the_exact_rejection_set(n: int, d2: int, next_d2: int) -> None:
    denom = n * (n * n - 1)
    assert clears_chance(1 - 6 * d2 / denom, n)
    assert not clears_chance(1 - 6 * next_d2 / denom, n)


def test_sixteen_weeks_at_the_exact_critical_rho_is_a_tendency() -> None:
    # n 16: n (n^2 - 1) = 4080. sum d^2 = 338 -> rho = 1 - 2028 / 4080 = 0.50294, exact two-sided
    # P = 0.0493 <= 0.05; the old threshold 0.503 (rounded up) reported it as no clear pattern.
    load = weeks(list(range(1, 17)))
    a = association("weekly_load_vs_weekly_fatigue", load, weeks(ranks_with_sum_d2(16, 338)))
    assert a.rho == pytest.approx(1 - 2028 / 4080)
    assert (a.status, a.strength, a.direction) == ("shown", "clear", "higher")
    assert a.sentence == (
        "Across 16 weeks in your log, heavier weeks tended to come with more fatigue on your "
        "check-ins (the 1-7 fatigue rating)."
    )


def test_a_significant_rho_below_point_one_still_reads_as_weak() -> None:
    # Only reachable at very large n (critical_rho(400) is about 0.098); the strength field
    # is never `no_clear_pattern` for a described tendency.
    n = 400
    assert critical_rho(n) < 0.1
    loads = days([float(i) for i in range(1, n + 1)])
    d2 = round((1 - 0.099) * n * (n * n - 1) / 6)
    d2 -= d2 % 2
    sleep = days(ranks_with_sum_d2(n, d2), offset_days=1)
    a = association("daily_load_vs_next_day_sleep", loads, sleep)
    assert a.rho is not None and critical_rho(n) <= a.rho < 0.1
    assert (a.strength, a.direction) == ("weak", "higher")
    assert a.sentence == (
        f"Across {n} days in your log, heavier days tended to be followed by more sleep that night."
    )


# --- pairing ---------------------------------------------------------------------------------


def test_lagged_pairs_skip_missing_partners_and_sort() -> None:
    x = {MONDAY + D(days=2): 3.0, MONDAY: 1.0, MONDAY + D(days=1): 2.0}
    y = {MONDAY + D(days=1): 10.0, MONDAY + D(days=3): 30.0}  # nothing for MONDAY + 2
    assert lagged_pairs(x, y, 1) == [(MONDAY, 1.0, 10.0), (MONDAY + D(days=2), 3.0, 30.0)]
    assert lagged_pairs(x, y, 0) == [(MONDAY + D(days=1), 2.0, 10.0)]


# --- catalogue analyses ----------------------------------------------------------------------

LOADS_12 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
PAIRWISE_SWAPPED_12 = [2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11]
"""d = +-1 for all 12 pairs, sum d^2 = 12: rho = 1 - 6 x 12 / 1716 = 0.958042."""


def test_weekly_soreness_pairs_with_the_following_week() -> None:
    load = weeks([100 * x for x in LOADS_12])
    # soreness keyed one week later: week i's load pairs with soreness of week i + 1
    soreness = weeks(PAIRWISE_SWAPPED_12, offset_weeks=1)
    a = association("weekly_load_vs_next_week_soreness", load, soreness)
    assert a.n == 12 and a.min_n == 12
    assert a.status == "shown"
    assert a.rho == pytest.approx(1 - 72 / 1716)
    assert (a.strength, a.direction) == ("clear", "higher")
    assert (a.first, a.last) == (MONDAY, MONDAY + D(weeks=11))
    assert a.sentence == (
        "Across 12 weeks in your log, heavier weeks tended to be followed by more soreness on "
        "your check-ins (the 1-7 soreness rating)."
    )
    assert a.caveat == CAVEAT
    assert a.label == "Association" and a.engine_version == ENGINE_VERSION
    # the same series without the one-week offset pairs differently (lag is applied)
    same_week = association("weekly_load_vs_next_week_soreness", load, weeks(PAIRWISE_SWAPPED_12))
    assert same_week.n == 11 and same_week.status == "not_enough_data"


def test_weekly_minimum_boundary_eleven_and_twelve() -> None:
    a = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12[:11]), weeks(LOADS_12[:11]))
    assert a.n == 11
    assert a.status == "not_enough_data"
    assert a.rho is None and a.strength is None and a.direction is None
    assert a.confidence is None
    assert a.sentence == "Not shown yet: 11 weeks have both values, and at least 12 are needed."
    twelve = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12), weeks(LOADS_12))
    assert (twelve.n, twelve.min_n, twelve.status, twelve.rho) == (12, 12, "shown", 1.0)
    assert (twelve.strength, twelve.direction) == ("clear", "higher")


def test_daily_minimum_boundary_twenty_nine_and_thirty() -> None:
    loads = [float(i % 3) * 5 + i for i in range(31)]
    sleep = [480 - i for i in range(31)]
    twenty_nine = association(
        "daily_load_vs_next_day_sleep", days(loads[:29]), days(sleep[:29], offset_days=1)
    )
    assert (twenty_nine.n, twenty_nine.status) == (29, "not_enough_data")
    assert twenty_nine.sentence == (
        "Not shown yet: 29 days have both values, and at least 30 are needed."
    )
    thirty = association(
        "daily_load_vs_next_day_sleep", days(loads[:30]), days(sleep[:30], offset_days=1)
    )
    assert (thirty.n, thirty.min_n, thirty.status) == (30, 30, "shown")
    assert thirty.rho is not None and thirty.rho <= -critical_rho(30)
    assert thirty.direction == "lower"
    assert thirty.sentence == (
        "Across 30 days in your log, heavier days tended to be followed by less sleep that night."
    )


def test_constant_series_is_not_shown() -> None:
    a = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12), weeks([4] * 12))
    assert a.status == "constant_series"
    assert a.rho is None
    assert a.sentence == (
        "Not shown: one of the two values was the same in all 12 weeks, so there is no pattern "
        "to describe."
    )
    zero_load = association(
        "daily_load_vs_next_day_resting_hr", days([0] * 35), days(list(range(35)), offset_days=1)
    )
    assert zero_load.status == "constant_series"


def test_no_clear_pattern_wording() -> None:
    # sum d^2 = 280: rho = 1 - 6 x 280 / 1716 = 0.020979 -> far below 0.587
    ys = ranks_with_sum_d2(12, 280)
    a = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12), weeks(ys))
    assert a.rho == pytest.approx(1 - 1680 / 1716)
    assert (a.status, a.strength, a.direction) == ("shown", "no_clear_pattern", None)
    assert a.sentence == (
        "In your data, there was no clear pattern between weekly estimated load and fatigue "
        "check-ins in the same week (12 weeks)."
    )


def test_resting_hr_clear_negative() -> None:
    # x = 1..30, next-day y = 80 - x: ranks exactly reversed -> rho = -1
    loads = days([float(i) for i in range(1, 31)])
    hr = days([80.0 - i for i in range(1, 31)], offset_days=1)
    a = association("daily_load_vs_next_day_resting_hr", loads, hr)
    assert (a.n, a.status, a.rho, a.strength, a.direction) == (30, "shown", -1.0, "clear", "lower")
    assert a.sentence == (
        "Across 30 days in your log, heavier days tended to be followed by a lower resting "
        "heart rate the next day."
    )


def test_empty_series() -> None:
    a = association("daily_load_vs_next_day_sleep", {}, {})
    assert (a.n, a.status, a.first, a.last) == (0, "not_enough_data", None, None)


def test_shuffled_input_order_gives_identical_output() -> None:
    rng = random.Random(11)
    loads = {MONDAY + D(days=i): float(rng.randint(0, 900)) for i in range(60)}
    sleep = {MONDAY + D(days=i + 1): float(rng.randint(360, 540)) for i in range(60)}
    reference = association("daily_load_vs_next_day_sleep", loads, sleep).model_dump_json()
    for _ in range(10):
        lk = list(loads.items())
        sk = list(sleep.items())
        rng.shuffle(lk)
        rng.shuffle(sk)
        again = association("daily_load_vs_next_day_sleep", dict(lk), dict(sk))
        assert again.model_dump_json() == reference


# --- wording safety --------------------------------------------------------------------------

CAUSAL = re.compile(
    r"\b(cause[sd]?|causing|leads? to|led to|because|results? in|drives?|driven|due to|"
    r"predicts?|will|p-value|significan\w*|risk|injur\w*|should)\b",
    re.IGNORECASE,
)


def _all_sentences() -> list[str]:
    texts: list[str] = []
    for spec in CATALOGUE.values():
        periods = PERIOD_WORDS[spec.period]
        texts.append(spec.no_pattern.format(n=12))
        texts.append(NOT_ENOUGH_TEMPLATE.format(n=3, periods=periods, min_n=MIN_PAIRS[spec.period]))
        texts.append(CONSTANT_TEMPLATE.format(n=9, periods=periods))
        for direction_word in spec.direction_words.values():
            texts.append(spec.tendency.format(direction=direction_word, n=12))
    return texts


def test_every_template_is_non_causal_and_passes_the_safety_checker() -> None:
    sentences = _all_sentences()
    assert len(sentences) == 4 * (3 + 2)
    for text in sentences:
        assert find_violations(text) == [], text
        assert CAUSAL.search(text) is None, text
    assert find_violations(CAVEAT) == []
    # the caveat names causation only to deny it (review section 4.7 wording)
    assert CAVEAT == "A pattern in your own log, not proof of cause; it may change."


def test_shown_sentences_carry_n_and_tentative_wording() -> None:
    strength_words = re.compile(
        r"\b(weak|moderate|strong\w*|clear|tendency|significan\w*)\b", re.IGNORECASE
    )
    for spec in CATALOGUE.values():
        assert "{n}" in spec.tendency and "{n}" in spec.no_pattern
        assert "{strength}" not in spec.tendency
        opening = "Across {n} " + PERIOD_WORDS[spec.period] + " in your log, "
        assert spec.tendency.startswith(opening)
        assert "tended to" in spec.tendency
        # no strength adjective in a described tendency (2026-12-04)
        assert strength_words.search(spec.tendency) is None, spec.tendency
        assert spec.no_pattern.startswith("In your data, ")


def test_check_in_analyses_name_the_1_to_7_check_in_item() -> None:
    checks: list[tuple[AnalysisId, str]] = [
        ("weekly_load_vs_next_week_soreness", "soreness"),
        ("weekly_load_vs_weekly_fatigue", "fatigue"),
    ]
    for analysis_id, item in checks:
        spec = CATALOGUE[analysis_id]
        assert f"on your check-ins (the 1-7 {item} rating)" in spec.tendency
        assert f"{item} check-ins" in spec.no_pattern
        assert f"{item} rating (1-7)" in spec.y_description


def test_every_rendered_association_passes_the_safety_checker() -> None:
    """Every sentence the engine can return, rendered through `association` itself."""
    rendered: set[str] = set()
    for spec in CATALOGUE.values():
        n = MIN_PAIRS[spec.period]
        step = D(weeks=1) if spec.period == "week" else D(days=1)
        lag = D(days=spec.lag_days)
        x = {MONDAY + i * step: float(i) for i in range(1, n + 1)}
        series: list[Sequence[float]] = [
            list(range(1, n + 1)),  # tendency, higher
            list(range(n, 0, -1)),  # tendency, lower
            ranks_with_sum_d2(n, n * (n * n - 1) // 12 * 2),  # rho about 0: no pattern
            [4] * n,  # constant
            list(range(1, n)),  # one short: not enough data
        ]
        for ys in series:
            y = {MONDAY + (i + 1) * step + lag: float(v) for i, v in enumerate(ys)}
            a = association(spec.analysis_id, x, y)
            rendered.update((a.sentence, a.caveat))
    # 4 analyses x (2 tendencies + no pattern), not-enough and constant once per period, caveat
    assert len(rendered) == 4 * 3 + 2 + 2 + 1
    for text in rendered:
        assert find_violations(text) == [], text


def test_catalogue_is_fixed() -> None:
    ids: list[AnalysisId] = [
        "weekly_load_vs_next_week_soreness",
        "daily_load_vs_next_day_sleep",
        "daily_load_vs_next_day_resting_hr",
        "weekly_load_vs_weekly_fatigue",
    ]
    assert list(CATALOGUE) == ids
    assert {k: (s.period, s.lag_days) for k, s in CATALOGUE.items()} == {
        "weekly_load_vs_next_week_soreness": ("week", 7),
        "daily_load_vs_next_day_sleep": ("day", 1),
        "daily_load_vs_next_day_resting_hr": ("day", 1),
        "weekly_load_vs_weekly_fatigue": ("week", 0),
    }


# --- source and confidence (CLAUDE.md rule 3) -------------------------------------------------


def test_defaults_reported_source_and_confidence() -> None:
    load = weeks([100 * x for x in LOADS_12])
    soreness = weeks(PAIRWISE_SWAPPED_12, offset_weeks=1)
    a = association("weekly_load_vs_next_week_soreness", load, soreness)
    # both series reported -> 0.8; n 12, min_n 12: 0.8 x min(1, 12 / 24) = 0.4
    assert a.source is Source.REPORTED
    assert a.confidence == pytest.approx(0.4)


def test_least_certain_source_wins_and_wearable_defaults_to_one() -> None:
    loads = days([float(i) for i in range(1, 31)])
    sleep = days([500.0 - i for i in range(1, 31)], offset_days=1)
    a = association("daily_load_vs_next_day_sleep", loads, sleep, y_source=Source.WEARABLE)
    assert a.source is Source.WEARABLE
    # min(0.8 reported load, 1.0 wearable sleep) x min(1, 30 / 60) = 0.4
    assert a.confidence == pytest.approx(0.4)


def test_given_confidences_and_full_sample_factor() -> None:
    loads = days([float(i) for i in range(1, 61)])
    hr = days([80.0 - i for i in range(1, 61)], offset_days=1)
    a = association(
        "daily_load_vs_next_day_resting_hr",
        loads,
        hr,
        y_source=Source.WEARABLE,
        x_confidence=0.9,
        y_confidence=0.95,
    )
    # min(0.9, 0.95) x min(1, 60 / 60) = 0.9
    assert a.confidence == pytest.approx(0.9)
    # 45 pairs: 0.9 x 45 / 60 = 0.675
    short = association(
        "daily_load_vs_next_day_resting_hr",
        days([float(i) for i in range(1, 46)]),
        days([80.0 - i for i in range(1, 46)], offset_days=1),
        x_confidence=0.9,
        y_confidence=0.95,
    )
    assert short.confidence == pytest.approx(0.675)


def test_confidence_is_null_when_not_shown() -> None:
    below = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12[:3]), weeks([1, 2, 3]))
    assert below.confidence is None and below.source is Source.REPORTED
    constant = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_12), weeks([4] * 12))
    assert constant.confidence is None
    # a "no clear pattern" result is shown, so it carries a confidence: 0.8 x 12 / 24 = 0.4
    flat = association(
        "weekly_load_vs_weekly_fatigue", weeks(LOADS_12), weeks(ranks_with_sum_d2(12, 280))
    )
    assert flat.strength == "no_clear_pattern"
    assert flat.confidence == pytest.approx(0.4)


def test_invalid_series_confidence_raises() -> None:
    with pytest.raises(ValueError):
        association("weekly_load_vs_weekly_fatigue", {}, {}, x_confidence=1.5)
