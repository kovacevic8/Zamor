"""Engine 0.4.0 recovery summaries (LOAD_MODEL.md section 11.2, AC6.3)."""

import datetime as dt
import random
import re

import pytest

from app.load_engine import ENGINE_VERSION
from app.load_engine.recovery import (
    EMPTY_TEMPLATE,
    METRIC_LABEL,
    RECOVERY_METRICS,
    TEMPLATES,
    RecoveryMetric,
    RecoveryValue,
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


WINDOW_8 = [
    v(1, 50),
    v(2, 52),
    v(3, 48, confidence=0.8),
    v(5, 55),
    v(8, 51),
    v(13, 49),
    v(21, 53),
    v(28, 54),  # exactly 28 days before: inside the window
]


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


def test_above_usual_hand_computed() -> None:
    s = recovery_summary("resting_hr", [*WINDOW_8, v(0, 56), v(29, 99)])
    # window (28 days before 10 Oct, 29 days before excluded): 48 49 50 51 52 53 54 55, n = 8
    assert s.n == 8
    assert (s.baseline_start, s.baseline_end) == (dt.date(2026, 9, 12), dt.date(2026, 10, 9))
    # median h = 7 x 0.5 = 3.5 -> 51 + 0.5 = 51.5
    assert s.baseline_median == 51.5
    # p25 h = 1.75 -> 49 + 0.75 = 49.75; p75 h = 5.25 -> 53 + 0.25 = 53.25
    assert (s.usual_low, s.usual_high) == (49.75, 53.25)
    assert s.latest_value == 56 and s.latest_date == LATEST
    # 56 - 51.5 = 4.5; 4.5 / 51.5 x 100 = 8.7378...
    assert s.difference == 4.5
    assert s.difference_pct == pytest.approx(8.737864, rel=1e-6)
    assert s.descriptor == "above_usual"
    # min confidence 0.8 x min(1, 8 / 14) = 0.457142...
    assert s.confidence == pytest.approx(0.8 * 8 / 14)
    assert s.source is Source.WEARABLE
    assert s.unit == "bpm" and s.label == "Measured"
    assert s.engine_version == ENGINE_VERSION
    assert s.sentence == (
        "Your resting heart rate on 10 Oct 2026 was 56 bpm, above your usual range of 50 bpm "
        "to 53 bpm over the last 28 days."
    )


def test_within_and_below_usual() -> None:
    within = recovery_summary("resting_hr", [*WINDOW_8, v(0, 51)])
    assert within.descriptor == "within_usual"
    assert "within your usual range" in within.sentence
    below = recovery_summary("resting_hr", [*WINDOW_8, v(0, 47)])
    assert below.descriptor == "below_usual"
    assert below.difference == -4.5


def test_boundaries_are_within() -> None:
    assert recovery_summary("resting_hr", [*WINDOW_8, v(0, 53.25)]).descriptor == "within_usual"
    assert recovery_summary("resting_hr", [*WINDOW_8, v(0, 49.75)]).descriptor == "within_usual"
    assert recovery_summary("resting_hr", [*WINDOW_8, v(0, 53.26)]).descriptor == "above_usual"


def test_fewer_than_seven_values_is_not_enough_data() -> None:
    values = [v(1, 50), v(2, 52), v(3, 48), v(4, 55), v(5, 51), v(6, 49), v(0, 60, 0.7)]
    s = recovery_summary("hrv_sdnn", values)
    assert s.n == 6
    assert s.descriptor == "not_enough_data"
    assert s.baseline_median is None and s.usual_low is None and s.usual_high is None
    assert s.difference is None and s.difference_pct is None
    assert s.confidence == 0.7  # the latest value's own confidence
    assert s.sentence == (
        "Your heart rate variability (SDNN) on 10 Oct 2026 was 60 ms. There are 6 values in "
        "the 28 days before it; a usual range needs at least 7."
    )


def test_exactly_seven_values_is_enough() -> None:
    values = [v(d, 40 + d) for d in range(1, 8)] + [v(0, 45)]
    s = recovery_summary("hrv_sdnn", values)
    assert s.n == 7
    assert s.descriptor != "not_enough_data"
    assert s.confidence == pytest.approx(0.5)  # 1.0 x 7 / 14


def test_old_values_outside_the_window_do_not_count() -> None:
    values = [v(d, 50) for d in range(29, 40)] + [v(0, 50)]
    s = recovery_summary("resting_hr", values)
    assert s.n == 0 and s.descriptor == "not_enough_data"


def test_confidence_reaches_full_at_fourteen_values() -> None:
    values = [v(d, 50 + d % 3) for d in range(1, 21)] + [v(0, 51)]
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
    assert s.sentence == "No sleep duration values have been imported yet."


def test_sleep_formatting_and_summary() -> None:
    assert format_value("sleep_min", 440) == "7 h 20 min"
    assert format_value("sleep_min", 45) == "45 min"
    assert format_value("sleep_min", 59.5) == "1 h 0 min"  # half up
    assert format_value("resting_hr", 52.5) == "53 bpm"
    assert format_value("hrv_sdnn", 41.4) == "41 ms"
    values = [v(d, 420 + 5 * d) for d in range(1, 11)] + [v(0, 400)]
    s = recovery_summary("sleep_min", values)
    # window 425 .. 470 step 5, n = 10; p25 h = 2.25 -> 435 + 1.25 = 436.25 (7 h 16 min)
    assert s.usual_low == 436.25
    assert s.descriptor == "below_usual"
    assert "7 h 16 min" in s.sentence and "6 h 40 min" in s.sentence


def test_zero_median_gives_null_percent() -> None:
    values = [v(d, 0) for d in range(1, 8)] + [v(0, 0)]
    s = recovery_summary("sleep_min", values)
    assert s.baseline_median == 0 and s.difference == 0
    assert s.difference_pct is None
    assert s.descriptor == "within_usual"


def test_source_is_the_least_certain_input() -> None:
    mixed = [v(d, 50, source=Source.REPORTED) for d in range(1, 8)] + [v(0, 50)]
    assert recovery_summary("resting_hr", mixed).source is Source.WEARABLE
    reported = [v(d, 50, source=Source.REPORTED) for d in range(0, 8)]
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
    values = [*WINDOW_8, v(0, 56)]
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
        }
        texts.extend(template.format(**common) for template in TEMPLATES.values())
        texts.append(EMPTY_TEMPLATE.format(label=METRIC_LABEL[metric_t]))
        # real summaries for each descriptor
        for latest in (40, 55, 70):
            values = [v(d, 50 + d % 11) for d in range(1, 15)] + [v(0, latest)]
            texts.append(recovery_summary(metric_t, values).sentence)
        texts.append(recovery_summary(metric_t, [v(0, 55)]).sentence)
    return texts


def test_every_template_passes_the_safety_checker_and_is_descriptive() -> None:
    for text in _renderings():
        assert find_violations(text) == [], text
        assert FORBIDDEN.search(text) is None, text


# --- hrv_rmssd (engine 0.5.0) ----------------------------------------------------------------


def test_hrv_rmssd_is_its_own_metric() -> None:
    assert RECOVERY_METRICS == ("resting_hr", "hrv_sdnn", "hrv_rmssd", "sleep_min")
    assert METRIC_LABEL["hrv_rmssd"] == "heart rate variability (RMSSD)"
    assert METRIC_LABEL["hrv_sdnn"] == "heart rate variability (SDNN)"  # unchanged
    assert format_value("hrv_rmssd", 61.5) == "62 ms"  # half up


def test_hrv_rmssd_summary_hand_computed() -> None:
    s = recovery_summary("hrv_rmssd", [*WINDOW_8, v(0, 47)])
    # same window as above: 48 .. 55, p25 49.75, median 51.5, p75 53.25; 47 < 49.75
    assert (s.metric, s.unit, s.n) == ("hrv_rmssd", "ms", 8)
    assert (s.usual_low, s.baseline_median, s.usual_high) == (49.75, 51.5, 53.25)
    assert s.descriptor == "below_usual"
    assert s.sentence == (
        "Your heart rate variability (RMSSD) on 10 Oct 2026 was 47 ms, below your usual range "
        "of 50 ms to 53 ms over the last 28 days."
    )
    assert "SDNN" not in s.sentence


def test_hrv_sentences_always_name_their_statistic() -> None:
    values = [*WINDOW_8, v(0, 51)]
    sdnn = recovery_summary("hrv_sdnn", values).sentence
    rmssd = recovery_summary("hrv_rmssd", values).sentence
    assert "(SDNN)" in sdnn and "RMSSD" not in sdnn
    assert "(RMSSD)" in rmssd and "SDNN" not in rmssd
    assert sdnn.replace("(SDNN)", "(RMSSD)") == rmssd
    assert recovery_summary("hrv_rmssd", []).sentence == (
        "No heart rate variability (RMSSD) values have been imported yet."
    )
