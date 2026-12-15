"""Recovery summaries (LOAD_MODEL.md section 11.2, AC6.3).

Since 2026-12-04 (impl spec E6, engine 0.8.0) the headline is the mean of the last 7 days
(at least 3 values) against the 10th to 90th percentile of the 28 days before those 7 (at
least 7 values). Every expectation below that used to describe "the latest value against the
25th to 75th percentile of the 28 days before it" was recomputed by hand for the new rule;
no test was removed.
"""

import datetime as dt
import random
import re

import pytest

from app.load_engine import ENGINE_VERSION
from app.load_engine.recovery import (
    BASELINE_DAYS,
    EMPTY_TEMPLATE,
    HIGH_PERCENTILE,
    LOW_PERCENTILE,
    METRIC_COUNT_UNIT,
    METRIC_LABEL,
    METRIC_PRECISION,
    MIN_BASELINE_VALUES,
    MIN_WEEK_VALUES,
    RANGE_LABEL,
    RECOVERY_METRICS,
    TEMPLATES,
    WEEK_DAYS,
    RecoveryMetric,
    RecoveryValue,
    count_text,
    format_date,
    format_value,
    percentile,
    recovery_summary,
)
from app.safety.language import find_violations
from app.schemas.common import Source

LATEST = dt.date(2026, 10, 10)
D = dt.timedelta


def v(
    days_before: int, value: float, confidence: float = 1.0, source: Source = Source.WEARABLE
) -> RecoveryValue:
    return RecoveryValue(
        date=LATEST - D(days=days_before), value=value, source=source, confidence=confidence
    )


# The 7-day window is days 0..6 before LATEST; the baseline window is days 7..34.
BASE_8 = [
    v(7, 50),  # the first day outside the 7-day window
    v(8, 52),
    v(9, 48, confidence=0.8),
    v(11, 55),
    v(14, 51),
    v(19, 49),
    v(27, 53),
    v(34, 54),  # exactly 28 days before the 7-day window starts: inside the baseline
]
"""Sorted: 48 49 50 51 52 53 54 55 (n = 8). Median h = 3.5 -> 51.5. 10th percentile
h = 7 x 0.1 = 0.7 -> 48 + 0.7 = 48.7 (shown 49). 90th h = 6.3 -> 54 + 0.3 = 54.3 (shown 54)."""


def week(*values: float) -> list[RecoveryValue]:
    """Values on the last days of the 7-day window: day 0, 1, 2, ..."""
    return [v(i, x) for i, x in enumerate(values)]


# --- percentiles -----------------------------------------------------------------------------


def test_percentile_type_7() -> None:
    xs = [1.0, 2.0, 3.0, 4.0]
    # h = 3 x 0.25 = 0.75 -> 1 + 0.75 x (2 - 1) = 1.75
    assert percentile(xs, 0.25) == 1.75
    # h = 1.5 -> 2.5 (the median)
    assert percentile(xs, 0.5) == 2.5
    # h = 2.25 -> 3.25
    assert percentile(xs, 0.75) == 3.25
    assert percentile(xs, 0.0) == 1.0
    assert percentile(xs, 1.0) == 4.0
    assert percentile([7.0], 0.25) == 7.0
    # odd n: [1, 2, 3, 4, 5] median h = 2 -> 3; p25 h = 1 -> 2
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.5) == 3.0
    assert percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.25) == 2.0


def test_percentile_validation() -> None:
    with pytest.raises(ValueError):
        percentile([], 0.5)
    with pytest.raises(ValueError):
        percentile([1.0], 1.5)


# --- summaries -------------------------------------------------------------------------------


def test_thresholds_are_the_documented_ones() -> None:
    assert (WEEK_DAYS, MIN_WEEK_VALUES) == (7, 3)
    assert (BASELINE_DAYS, MIN_BASELINE_VALUES) == (28, 7)
    assert (LOW_PERCENTILE, HIGH_PERCENTILE) == (0.10, 0.90)
    assert RANGE_LABEL == "the range most of your last 28 days fell in"


def test_percentiles_10_and_90_hand_computed() -> None:
    xs = [float(x) for x in range(48, 56)]  # 48 .. 55, n = 8
    assert percentile(xs, 0.10) == pytest.approx(48.7)  # h = 0.7
    assert percentile(xs, 0.90) == pytest.approx(54.3)  # h = 6.3
    # n = 11, 0 .. 100 step 10: h = 1 and 9 exactly -> 10 and 90
    eleven = [float(x) for x in range(0, 101, 10)]
    assert (percentile(eleven, 0.10), percentile(eleven, 0.90)) == (10.0, 90.0)


def test_seven_day_mean_hand_computed() -> None:
    # days 0, 1, 3 and 6 are in the 7-day window; day 7 (value 99) is the baseline's, not the
    # week's: (50 + 53 + 55 + 60) / 4 = 218 / 4 = 54.5
    s = recovery_summary("resting_hr", [v(0, 50), v(1, 53), v(3, 55), v(6, 60), v(7, 99)])
    assert s.week_n == 4 and s.week_mean == 54.5
    assert (s.week_start, s.as_of) == (dt.date(2026, 10, 4), LATEST)
    assert s.n == 1 and s.descriptor == "not_enough_data"
    assert s.latest_value == 50 and s.latest_date == LATEST


def test_above_usual_hand_computed() -> None:
    s = recovery_summary("resting_hr", [*BASE_8, v(0, 56), v(2, 57), v(5, 58), v(35, 99)])
    # baseline: the 28 days before 4 Oct (day 35 excluded): 48 49 50 51 52 53 54 55, n = 8
    assert s.n == 8
    assert (s.baseline_start, s.baseline_end) == (dt.date(2026, 9, 6), dt.date(2026, 10, 3))
    assert s.baseline_median == 51.5
    # 10th percentile h = 0.7 -> 48.7; 90th h = 6.3 -> 54.3
    assert s.usual_low == pytest.approx(48.7) and s.usual_high == pytest.approx(54.3)
    # (56 + 57 + 58) / 3 = 57
    assert s.week_n == 3 and s.week_mean == 57
    assert s.latest_value == 56 and s.latest_date == LATEST
    # 57 - 51.5 = 5.5; 5.5 / 51.5 x 100 = 10.6796...
    assert s.difference == 5.5
    assert s.difference_pct == pytest.approx(10.679612, rel=1e-6)
    assert s.descriptor == "above_usual"
    # min confidence 0.8 x min(1, 8 / 14) = 0.457142...
    assert s.confidence == pytest.approx(0.8 * 8 / 14)
    assert s.source is Source.WEARABLE
    assert s.unit == "bpm" and s.label == "Measured"
    assert s.range_label == RANGE_LABEL
    assert s.engine_version == ENGINE_VERSION
    assert s.sentence == (
        "Over the 7 days to 10 Oct 2026 your resting heart rate averaged 57 bpm (from 3 "
        "nights), above the range most of your last 28 days fell in (49 bpm to 54 bpm)."
    )


def test_within_and_below_usual() -> None:
    within = recovery_summary("resting_hr", [*BASE_8, *week(51, 52, 50)])  # mean 51
    assert within.descriptor == "within_usual"
    assert "within the range most of your last 28 days fell in" in within.sentence
    below = recovery_summary("resting_hr", [*BASE_8, *week(47, 46, 48)])  # mean 47
    assert below.descriptor == "below_usual"
    assert below.difference == -4.5


def test_a_single_night_outside_the_range_does_not_move_the_descriptor() -> None:
    # The old rule compared the latest value alone; now one night of 60 among six ordinary
    # ones gives (60 + 51 x 6) / 7 = 366 / 7 = 52.29 -> 52, inside 49 to 54.
    s = recovery_summary("resting_hr", [*BASE_8, *week(60, 51, 51, 51, 51, 51, 51)])
    assert s.week_mean == pytest.approx(366 / 7) and s.latest_value == 60
    assert s.descriptor == "within_usual"


def test_boundaries_are_within() -> None:
    def descriptor(mean: float) -> str:
        return recovery_summary("resting_hr", [*BASE_8, *week(mean, mean, mean)]).descriptor

    assert descriptor(54.3) == "within_usual"
    assert descriptor(48.7) == "within_usual"
    # compared on the shown (rounded) values: the 90th percentile 54.3 shows as 54; a mean of
    # 54.49 also shows as 54, so within; 54.5 shows as 55 (half up), so above. The 10th
    # percentile 48.7 shows as 49; 48.5 shows as 49 (within), 48.49 as 48 (below).
    assert descriptor(54.49) == "within_usual"
    assert descriptor(54.5) == "above_usual"
    assert descriptor(48.5) == "within_usual"
    assert descriptor(48.49) == "below_usual"


def test_sleep_descriptor_compares_the_rounded_values() -> None:
    # baseline 380, 390, 400, 410, 440, 440, 440, 440 (n = 8): 90th h = 6.3 -> 440;
    # 10th h = 0.7 -> 380 + 0.7 x 10 = 387.
    xs = [380, 390, 400, 410, 440, 440, 440, 440]
    window = [v(d, x) for d, x in zip(range(7, 15), xs, strict=True)]
    s = recovery_summary("sleep_min", [*window, *week(441, 442, 443)])
    assert s.usual_low == pytest.approx(387) and s.usual_high == 440
    # mean 442 > 440 unrounded, but both show as 7 h 15 min (442 / 15 = 29.47 -> 435;
    # 440 / 15 = 29.33 -> 435), so the descriptor is within, matching the shown numbers.
    # 10th percentile 387 / 15 = 25.8 -> 26 x 15 = 390 (6 h 30 min).
    assert s.week_mean == 442 and s.difference is not None
    assert s.descriptor == "within_usual"
    assert s.sentence == (
        "Over the 7 days to 10 Oct 2026 your sleep duration averaged 7 h 15 min (from 3 "
        "nights), within the range most of your last 28 days fell in (6 h 30 min to 7 h 15 "
        "min)."
    )
    # one quarter hour more is shown as above: mean 443 / 15 = 29.53 -> 450 (7 h 30 min)
    above = recovery_summary("sleep_min", [*window, *week(442, 443, 444)])
    assert above.week_mean == 443 and above.descriptor == "above_usual"


def test_fewer_than_seven_values_is_not_enough_data() -> None:
    values = [v(d, 50) for d in range(7, 13)] + [v(0, 60, 0.7), v(1, 58), v(2, 62)]
    s = recovery_summary("hrv_sdnn", values)
    assert s.n == 6 and s.min_n == 7
    assert s.descriptor == "not_enough_data"
    assert s.baseline_median is None and s.usual_low is None and s.usual_high is None
    assert s.difference is None and s.difference_pct is None
    assert s.week_mean == 60  # (60 + 58 + 62) / 3: the headline is still reported
    assert s.confidence == 0.7  # the lowest confidence among the week's values
    assert s.sentence == (
        "Over the 7 days to 10 Oct 2026 your heart rate variability (SDNN) averaged 60 ms "
        "(from 3 days). There are 6 values in the 28 days before that; the range needs at "
        "least 7."
    )


def test_exactly_seven_values_is_enough() -> None:
    values = [v(d, 40 + d) for d in range(7, 14)] + week(45, 45, 45)
    s = recovery_summary("hrv_sdnn", values)
    assert s.n == 7
    assert s.descriptor not in ("not_enough_data", "not_enough_nights")
    assert s.confidence == pytest.approx(0.5)  # 1.0 x 7 / 14


def test_two_values_this_week_is_not_enough_nights() -> None:
    s = recovery_summary("resting_hr", [*BASE_8, v(0, 56, 0.6), v(4, 57)])
    assert s.week_n == 2 and s.min_week_n == 3
    assert s.descriptor == "not_enough_nights"
    assert s.week_mean is None and s.difference is None and s.difference_pct is None
    # the range is still reported (nothing is compared with it)
    assert s.n == 8 and s.usual_low == pytest.approx(48.7) and s.baseline_median == 51.5
    assert s.latest_value == 56 and s.confidence == 0.6  # the latest value's own
    assert s.sentence == (
        "Not enough nights this week for a 7-day average of your resting heart rate: 2 of "
        "the 7 days to 10 Oct 2026 have a value; it needs at least 3."
    )
    sdnn = recovery_summary("hrv_sdnn", [v(0, 40)])
    assert sdnn.descriptor == "not_enough_nights"
    assert sdnn.sentence.startswith("Not enough days this week for a 7-day average")


def test_exactly_three_values_this_week_is_enough() -> None:
    s = recovery_summary("resting_hr", [*BASE_8, v(0, 50), v(4, 52), v(6, 54)])
    assert s.week_n == 3 and s.week_mean == 52  # (50 + 52 + 54) / 3
    assert s.descriptor == "within_usual"


def test_as_of_sets_the_window_and_later_values_are_ignored() -> None:
    values = [*BASE_8, *week(51, 52, 50)]
    # three days on, the 7-day window is days -3 .. 3: days 0, 1, 2 are still inside
    later = recovery_summary("resting_hr", values, as_of=LATEST + D(days=3))
    assert (later.week_start, later.as_of) == (LATEST - D(days=3), LATEST + D(days=3))
    assert later.week_n == 3 and later.week_mean == 51
    # the baseline moved with it (days 4 .. 31): 50, 52, 48, 55, 51, 49, 53; day 34 dropped
    assert later.n == 7 and later.baseline_end == LATEST - D(days=4)
    # eleven days on nothing is left in the window; the latest value is still reported
    stale = recovery_summary("resting_hr", values, as_of=LATEST + D(days=11))
    assert stale.week_n == 0 and stale.descriptor == "not_enough_nights"
    assert stale.latest_date == LATEST and stale.latest_value == 51
    # values after as_of are not read
    early = recovery_summary("resting_hr", values, as_of=LATEST - D(days=7))
    assert early.latest_date == LATEST - D(days=7) and early.week_n == 4  # days 7, 8, 9, 11
    assert recovery_summary("resting_hr", [v(0, 50)], as_of=LATEST - D(days=1)).n == 0
    assert recovery_summary("resting_hr", [v(0, 50)], as_of=LATEST - D(days=1)).sentence == (
        "No resting heart rate values have been imported yet."
    )


def test_sdnn_is_marked_lower_precision_and_counted_in_days() -> None:
    assert METRIC_PRECISION == {
        "resting_hr": "standard",
        "hrv_sdnn": "lower",
        "hrv_rmssd": "standard",
        "sleep_min": "standard",
    }
    values = [*BASE_8, *week(51, 52, 50)]
    for metric in RECOVERY_METRICS:
        full = recovery_summary(metric, values)
        empty = recovery_summary(metric, [])
        expected = "lower" if metric == "hrv_sdnn" else "standard"
        assert full.precision == expected and empty.precision == expected
        assert full.count_unit == METRIC_COUNT_UNIT[metric]
    assert METRIC_COUNT_UNIT["hrv_sdnn"] == "days" and METRIC_COUNT_UNIT["hrv_rmssd"] == "nights"
    assert count_text("sleep_min", 1) == "1 night" and count_text("sleep_min", 6) == "6 nights"
    assert count_text("hrv_sdnn", 1) == "1 day" and count_text("hrv_sdnn", 3) == "3 days"


def test_old_values_outside_the_window_do_not_count() -> None:
    values = [v(d, 50) for d in range(35, 46)] + week(50, 50, 50)
    s = recovery_summary("resting_hr", values)
    assert s.n == 0 and s.descriptor == "not_enough_data"


def test_confidence_reaches_full_at_fourteen_values() -> None:
    values = [v(d, 50 + d % 3) for d in range(7, 27)] + week(51, 51, 51)
    s = recovery_summary("resting_hr", values)
    assert s.n == 20
    assert s.confidence == 1.0


def test_empty_input() -> None:
    s = recovery_summary("sleep_min", [])
    assert s.descriptor == "not_enough_data"
    assert (s.latest_date, s.latest_value, s.n, s.confidence, s.source) == (
        None,
        None,
        0,
        None,
        None,
    )
    assert (s.week_n, s.week_mean, s.as_of) == (0, None, None)
    assert s.sentence == "No sleep duration values have been imported yet."


def test_sleep_formatting_and_summary() -> None:
    # sleep to the nearest 15 minutes, half up (section 11.2): 440 / 15 = 29.33 -> 29 x 15 = 435
    assert format_value("sleep_min", 440) == "7 h 15 min"
    assert format_value("sleep_min", 45) == "45 min"
    assert format_value("sleep_min", 59.5) == "1 h"  # 3.97 -> 4 x 15 = 60
    assert format_value("sleep_min", 52.5) == "1 h"  # 3.5 -> 4 (half up)
    assert format_value("sleep_min", 442.5) == "7 h 30 min"  # 29.5 -> 30 x 15 = 450
    assert format_value("sleep_min", 442) == "7 h 15 min"  # 29.47 -> 29
    assert format_value("sleep_min", 7) == "0 min"  # 0.47 -> 0
    assert format_value("resting_hr", 52.5) == "53 bpm"
    assert format_value("hrv_sdnn", 41.4) == "41 ms"
    values = [v(d, 420 + 5 * (d - 6)) for d in range(7, 17)] + week(400, 400, 400)
    s = recovery_summary("sleep_min", values)
    # baseline 425 .. 470 step 5, n = 10; 10th percentile h = 0.9 -> 425 + 0.9 x 5 = 429.5
    # shown: 429.5 / 15 = 28.63 -> 435 (7 h 15 min); mean 400 / 15 = 26.67 -> 405 (6 h 45 min)
    assert s.usual_low == pytest.approx(429.5)  # the returned number is not rounded
    assert s.week_mean == 400
    assert s.descriptor == "below_usual"
    assert "7 h 15 min" in s.sentence and "6 h 45 min" in s.sentence
    assert "7 h 9 min" not in s.sentence and "7 h 10 min" not in s.sentence


def test_zero_median_gives_null_percent() -> None:
    values = [v(d, 0) for d in range(7, 14)] + week(0, 0, 0)
    s = recovery_summary("sleep_min", values)
    assert s.baseline_median == 0 and s.difference == 0
    assert s.difference_pct is None
    assert s.descriptor == "within_usual"


def test_source_is_the_least_certain_input() -> None:
    mixed = [v(d, 50, source=Source.REPORTED) for d in range(1, 14)] + [v(0, 50)]
    assert recovery_summary("resting_hr", mixed).source is Source.WEARABLE
    reported = [v(d, 50, source=Source.REPORTED) for d in range(0, 14)]
    assert recovery_summary("resting_hr", reported).source is Source.REPORTED


def test_validation() -> None:
    with pytest.raises(ValueError, match="duplicate date"):
        recovery_summary("resting_hr", [v(0, 50), v(0, 51)])
    with pytest.raises(ValueError):
        RecoveryValue(date=LATEST, value=-1, confidence=1.0)
    with pytest.raises(ValueError):
        RecoveryValue(date=LATEST, value=float("nan"), confidence=1.0)
    with pytest.raises(ValueError):
        recovery_summary("vo2max", [])  # type: ignore[arg-type]


def test_shuffled_input_order_gives_identical_output() -> None:
    values = [*BASE_8, *week(56, 57, 58)]
    reference = recovery_summary("resting_hr", values).model_dump_json()
    rng = random.Random(7)
    for _ in range(20):
        shuffled = values[:]
        rng.shuffle(shuffled)
        assert recovery_summary("resting_hr", shuffled).model_dump_json() == reference


def test_format_date_is_locale_free() -> None:
    assert format_date(dt.date(2026, 1, 3)) == "3 Jan 2026"


# --- copy safety -----------------------------------------------------------------------------

FORBIDDEN = re.compile(
    r"\b(recovered|recovery score|readiness|ready|good|bad|poor|normal|abnormal|healthy|"
    r"unhealthy|warning|alert|should|risk|injur\w*|fatigued|overtrain\w*|rest more|"
    r"train less|improve\w*|worse|better)\b",
    re.IGNORECASE,
)


def _renderings() -> list[str]:
    texts = []
    for metric in RECOVERY_METRICS:
        metric_t: RecoveryMetric = metric
        common = {
            "label": METRIC_LABEL[metric_t],
            "date": format_date(LATEST),
            "value": format_value(metric_t, 55),
            "low": format_value(metric_t, 50),
            "high": format_value(metric_t, 60),
            "n": 3,
            "week_n": 2,
            "week_count": count_text(metric_t, 4),
            "count_unit": METRIC_COUNT_UNIT[metric_t],
        }
        texts.extend(template.format(**common) for template in TEMPLATES.values())
        texts.append(EMPTY_TEMPLATE.format(label=METRIC_LABEL[metric_t]))
        # real summaries for each descriptor
        seen = set()
        # baseline 50 .. 60; far enough apart to differ after sleep's 15-minute rounding too
        for mean in (10, 55, 100):
            values = [v(d, 50 + d % 11) for d in range(7, 21)] + week(mean, mean, mean)
            summary = recovery_summary(metric_t, values)
            seen.add(summary.descriptor)
            texts.append(summary.sentence)
        assert seen == {"below_usual", "within_usual", "above_usual"}
        texts.append(recovery_summary(metric_t, week(55, 55, 55)).sentence)  # not_enough_data
        texts.append(recovery_summary(metric_t, [v(0, 55)]).sentence)  # not_enough_nights
    return texts


def test_every_template_passes_the_safety_checker_and_is_descriptive() -> None:
    for text in _renderings():
        assert find_violations(text) == [], text
        assert FORBIDDEN.search(text) is None, text
        # the band is never called a "usual range" (review 3.8), and the 10th-90th percentile
        # band is not "the middle half" (that named the 25th-75th band)
        assert "usual" not in text.lower(), text
        assert "middle half" not in text.lower(), text


# --- hrv_rmssd (engine 0.5.0) ----------------------------------------------------------------


def test_hrv_rmssd_is_its_own_metric() -> None:
    assert RECOVERY_METRICS == ("resting_hr", "hrv_sdnn", "hrv_rmssd", "sleep_min")
    assert METRIC_LABEL["hrv_rmssd"] == "heart rate variability (RMSSD)"
    assert METRIC_LABEL["hrv_sdnn"] == "heart rate variability (SDNN)"  # unchanged
    assert format_value("hrv_rmssd", 61.5) == "62 ms"  # half up


def test_hrv_rmssd_summary_hand_computed() -> None:
    s = recovery_summary("hrv_rmssd", [*BASE_8, *week(47, 46, 48)])
    # same baseline as above: 48 .. 55, 10th 48.7, median 51.5, 90th 54.3; mean 47 shows
    # below 49
    assert (s.metric, s.unit, s.n) == ("hrv_rmssd", "ms", 8)
    assert s.usual_low == pytest.approx(48.7) and s.usual_high == pytest.approx(54.3)
    assert s.baseline_median == 51.5 and s.week_mean == 47
    assert s.descriptor == "below_usual"
    assert s.sentence == (
        "Over the 7 days to 10 Oct 2026 your heart rate variability (RMSSD) averaged 47 ms "
        "(from 3 nights), below the range most of your last 28 days fell in (49 ms to 54 ms)."
    )
    assert "SDNN" not in s.sentence


def test_hrv_sentences_always_name_their_statistic() -> None:
    values = [*BASE_8, *week(51, 52, 50)]
    sdnn = recovery_summary("hrv_sdnn", values).sentence
    rmssd = recovery_summary("hrv_rmssd", values).sentence
    assert "(SDNN)" in sdnn and "RMSSD" not in sdnn
    assert "(RMSSD)" in rmssd and "SDNN" not in rmssd
    # Identical apart from the statistic's name and the counting word: SDNN is sampled through
    # the day, so its values are counted in days, not nights (2026-12-04).
    assert sdnn.replace("(SDNN)", "(RMSSD)").replace("3 days)", "3 nights)") == rmssd
    assert recovery_summary("hrv_rmssd", []).sentence == (
        "No heart rate variability (RMSSD) values have been imported yet."
    )
