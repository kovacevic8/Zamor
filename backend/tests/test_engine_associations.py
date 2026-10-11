"""Engine 0.4.0 response analyses (LOAD_MODEL.md section 11.3, AC6.5)."""

import datetime as dt
import random
import re

import pytest

from app.load_engine import ENGINE_VERSION
from app.load_engine.associations import (
    CATALOGUE,
    CAVEAT,
    CONSTANT_TEMPLATE,
    NOT_ENOUGH_TEMPLATE,
    PERIOD_WORDS,
    STRENGTH_WORDS,
    AnalysisId,
    association,
    average_ranks,
    lagged_pairs,
    spearman_rho,
    strength_of,
)
from app.safety.language import find_violations
from app.schemas.common import Source

MONDAY = dt.date(2026, 6, 1)  # a Monday
D = dt.timedelta


def weeks(values: list[float], *, offset_weeks: int = 0) -> dict[dt.date, float]:
    return {MONDAY + D(weeks=i + offset_weeks): float(x) for i, x in enumerate(values)}


def days(values: list[float], *, offset_days: int = 0) -> dict[dt.date, float]:
    return {MONDAY + D(days=i + offset_days): float(x) for i, x in enumerate(values)}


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


def test_strength_words_do_not_overstate_small_samples() -> None:
    # Safety review 2026-10-11: with n = 8 weeks the top band must not read as "clear".
    assert STRENGTH_WORDS == {
        "no_clear_pattern": "no clear pattern",
        "weak": "a weak tendency",
        "moderate": "a moderate tendency",
        "clear": "a stronger tendency",
    }
    assert all("clear tendency" not in word for word in STRENGTH_WORDS.values())


# --- pairing ---------------------------------------------------------------------------------


def test_lagged_pairs_skip_missing_partners_and_sort() -> None:
    x = {MONDAY + D(days=2): 3.0, MONDAY: 1.0, MONDAY + D(days=1): 2.0}
    y = {MONDAY + D(days=1): 10.0, MONDAY + D(days=3): 30.0}  # nothing for MONDAY + 2
    assert lagged_pairs(x, y, 1) == [(MONDAY, 1.0, 10.0), (MONDAY + D(days=2), 3.0, 30.0)]
    assert lagged_pairs(x, y, 0) == [(MONDAY + D(days=1), 2.0, 10.0)]


# --- catalogue analyses ----------------------------------------------------------------------

LOADS_8 = [1, 2, 3, 4, 5, 6, 7, 8]


def test_weekly_soreness_pairs_with_the_following_week() -> None:
    load = weeks([100 * x for x in LOADS_8])
    # soreness keyed one week later: week i's load pairs with soreness of week i + 1
    soreness = weeks([2, 1, 4, 3, 6, 5, 8, 7], offset_weeks=1)
    a = association("weekly_load_vs_next_week_soreness", load, soreness)
    assert a.n == 8 and a.min_n == 8
    assert a.status == "shown"
    assert a.rho == pytest.approx(1 - 48 / 504)  # see the hand computation above
    assert (a.strength, a.direction) == ("clear", "higher")
    assert (a.first, a.last) == (MONDAY, MONDAY + D(weeks=7))
    assert a.sentence == (
        "In your data, weeks with higher estimated load tended to be followed by weeks with "
        "higher soreness ratings (a stronger tendency, 8 weeks)."
    )
    assert a.caveat == CAVEAT
    assert a.label == "Association" and a.engine_version == ENGINE_VERSION
    # the same series without the one-week offset pairs differently (lag is applied)
    same_week = association(
        "weekly_load_vs_next_week_soreness", load, weeks([2, 1, 4, 3, 6, 5, 8, 7])
    )
    assert same_week.n == 7


def test_weekly_below_minimum_is_not_shown() -> None:
    a = association(
        "weekly_load_vs_weekly_fatigue", weeks(LOADS_8[:7]), weeks([1, 2, 3, 4, 5, 6, 7])
    )
    assert a.n == 7
    assert a.status == "not_enough_data"
    assert a.rho is None and a.strength is None and a.direction is None
    assert a.sentence == "Not shown yet: 7 weeks have both values, and at least 8 are needed."


def test_daily_minimum_is_twenty() -> None:
    loads = [float(i % 5) * 100 + i for i in range(21)]
    sleep = [480 - i for i in range(21)]
    nineteen = association(
        "daily_load_vs_next_day_sleep", days(loads[:19]), days(sleep[:19], offset_days=1)
    )
    assert (nineteen.n, nineteen.status) == (19, "not_enough_data")
    twenty = association(
        "daily_load_vs_next_day_sleep", days(loads[:20]), days(sleep[:20], offset_days=1)
    )
    assert (twenty.n, twenty.min_n, twenty.status) == (20, 20, "shown")
    assert twenty.direction == "lower"
    assert "followed by nights with less sleep" in twenty.sentence
    assert twenty.sentence.endswith(", 20 days).")


def test_constant_series_is_not_shown() -> None:
    a = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_8), weeks([4] * 8))
    assert a.status == "constant_series"
    assert a.rho is None
    assert a.sentence == (
        "Not shown: one of the two values was the same in all 8 weeks, so there is no pattern "
        "to describe."
    )
    zero_load = association(
        "daily_load_vs_next_day_resting_hr", days([0] * 25), days(list(range(25)), offset_days=1)
    )
    assert zero_load.status == "constant_series"


def test_no_clear_pattern_wording() -> None:
    # y ranks [4, 8, 1, 5, 2, 7, 3, 6]: d = [-3, -6, 2, -1, 3, -1, 4, 2], sum d^2 = 80
    # rho = 1 - 6 x 80 / 504 = 0.047619 -> below 0.1
    a = association(
        "weekly_load_vs_weekly_fatigue", weeks(LOADS_8), weeks([4, 8, 1, 5, 2, 7, 3, 6])
    )
    assert a.rho == pytest.approx(1 - 480 / 504)
    assert (a.status, a.strength, a.direction) == ("shown", "no_clear_pattern", None)
    assert a.sentence == (
        "In your data, there was no clear pattern between weekly estimated load and fatigue "
        "ratings in the same week (8 weeks)."
    )


def test_resting_hr_clear_negative() -> None:
    # x = 1..20, next-day y = 80 - x: ranks exactly reversed -> rho = -1
    loads = days([float(i) for i in range(1, 21)])
    hr = days([80.0 - i for i in range(1, 21)], offset_days=1)
    a = association("daily_load_vs_next_day_resting_hr", loads, hr)
    assert (a.n, a.status, a.rho, a.strength, a.direction) == (20, "shown", -1.0, "clear", "lower")
    assert a.sentence == (
        "In your data, days with higher estimated load tended to be followed by days with a "
        "lower resting heart rate (a stronger tendency, 20 days)."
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
        texts.append(NOT_ENOUGH_TEMPLATE.format(n=3, periods=periods, min_n=8))
        texts.append(CONSTANT_TEMPLATE.format(n=9, periods=periods))
        for direction_word in spec.direction_words.values():
            for strength_word in STRENGTH_WORDS.values():
                texts.append(
                    spec.tendency.format(direction=direction_word, strength=strength_word, n=12)
                )
    return texts


def test_every_template_is_non_causal_and_passes_the_safety_checker() -> None:
    sentences = _all_sentences()
    assert len(sentences) == 4 * (3 + 2 * 4)
    for text in sentences:
        assert find_violations(text) == [], text
        assert CAUSAL.search(text) is None, text
    assert find_violations(CAVEAT) == []
    # the caveat names causation only to deny it
    assert CAVEAT == (
        "This describes your past data only. It does not show that one causes the other."
    )


def test_shown_sentences_carry_n_and_tentative_wording() -> None:
    for spec in CATALOGUE.values():
        assert "{n}" in spec.tendency and "{n}" in spec.no_pattern
        assert spec.tendency.startswith("In your data, ")
        assert "tended to" in spec.tendency
        assert spec.no_pattern.startswith("In your data, ")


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
    load = weeks([100 * x for x in LOADS_8])
    soreness = weeks([2, 1, 4, 3, 6, 5, 8, 7], offset_weeks=1)
    a = association("weekly_load_vs_next_week_soreness", load, soreness)
    # both series reported -> 0.8; n 8, min_n 8: 0.8 x min(1, 8 / 16) = 0.4
    assert a.source is Source.REPORTED
    assert a.confidence == pytest.approx(0.4)


def test_least_certain_source_wins_and_wearable_defaults_to_one() -> None:
    loads = days([float(i) for i in range(1, 21)])
    sleep = days([500.0 - i for i in range(1, 21)], offset_days=1)
    a = association("daily_load_vs_next_day_sleep", loads, sleep, y_source=Source.WEARABLE)
    assert a.source is Source.WEARABLE
    # min(0.8 reported load, 1.0 wearable sleep) x min(1, 20 / 40) = 0.4
    assert a.confidence == pytest.approx(0.4)


def test_given_confidences_and_full_sample_factor() -> None:
    loads = days([float(i) for i in range(1, 41)])
    hr = days([80.0 - i for i in range(1, 41)], offset_days=1)
    a = association(
        "daily_load_vs_next_day_resting_hr",
        loads,
        hr,
        y_source=Source.WEARABLE,
        x_confidence=0.9,
        y_confidence=0.95,
    )
    # min(0.9, 0.95) x min(1, 40 / 40) = 0.9
    assert a.confidence == pytest.approx(0.9)
    # 30 pairs: 0.9 x 30 / 40 = 0.675
    short = association(
        "daily_load_vs_next_day_resting_hr",
        days([float(i) for i in range(1, 31)]),
        days([80.0 - i for i in range(1, 31)], offset_days=1),
        x_confidence=0.9,
        y_confidence=0.95,
    )
    assert short.confidence == pytest.approx(0.675)


def test_confidence_is_null_when_not_shown() -> None:
    below = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_8[:3]), weeks([1, 2, 3]))
    assert below.confidence is None and below.source is Source.REPORTED
    constant = association("weekly_load_vs_weekly_fatigue", weeks(LOADS_8), weeks([4] * 8))
    assert constant.confidence is None
    # a "no clear pattern" result is shown, so it carries a confidence
    flat = association(
        "weekly_load_vs_weekly_fatigue", weeks(LOADS_8), weeks([4, 8, 1, 5, 2, 7, 3, 6])
    )
    assert flat.confidence == pytest.approx(0.4)


def test_invalid_series_confidence_raises() -> None:
    with pytest.raises(ValueError):
        association("weekly_load_vs_weekly_fatigue", {}, {}, x_confidence=1.5)
