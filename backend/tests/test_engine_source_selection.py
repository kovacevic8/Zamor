"""Engine 0.5.0 recovery source selection (LOAD_MODEL.md section 11.2, "One source per metric")."""

import datetime as dt
import itertools
import random

import pytest

from app.load_engine import ENGINE_VERSION
from app.load_engine.recovery import (
    SOURCE_PRIORITY,
    RecoveryValue,
    SourceSelection,
    select_recovery_source,
    source_priority_key,
)

LATEST = dt.date(2026, 10, 10)
D = dt.timedelta


def days(*days_before: int) -> list[RecoveryValue]:
    return [RecoveryValue(date=LATEST - D(days=d), value=50.0, confidence=1.0) for d in days_before]


def select(values: dict[str, list[RecoveryValue]]) -> SourceSelection | None:
    return select_recovery_source(values, metric="resting_hr", latest_date=LATEST)


def test_empty_input_is_none() -> None:
    assert select({}) is None
    assert select({"whoop": [], "garmin": []}) is None


def test_only_source() -> None:
    s = select_recovery_source({"garmin": days(0, 1, 2)}, metric="hrv_rmssd", latest_date=LATEST)
    assert s is not None
    assert (s.metric, s.source_app, s.reason, s.days) == ("hrv_rmssd", "garmin", "only_source", 3)
    assert s.other_sources == []
    # window = 28 days up to and including latest: 13 Sep .. 10 Oct
    assert (s.window_start, s.window_end) == (dt.date(2026, 9, 13), LATEST)
    assert s.engine_version == ENGINE_VERSION


def test_most_days_beats_the_fixed_order() -> None:
    # apple_health 5 days vs whoop 4: count first, order second
    s = select({"whoop": days(0, 1, 2, 3), "apple_health": days(0, 2, 4, 6, 8)})
    assert s is not None
    assert (s.source_app, s.reason, s.days) == ("apple_health", "most_days", 5)
    assert s.other_sources == ["whoop"]


def test_tie_uses_fixed_order() -> None:
    s = select(
        {
            "health_connect": days(0, 1),
            "apple_health": days(2, 3),
            "garmin": days(4, 5),
            "whoop": days(6, 7),
        }
    )
    assert s is not None
    assert (s.source_app, s.reason, s.days) == ("whoop", "tie_break_order", 2)
    assert s.other_sources == ["garmin", "apple_health", "health_connect"]


def test_tie_garmin_before_apple_health() -> None:
    s = select({"apple_health": days(0, 1, 2), "garmin": days(3, 4, 5)})
    assert s is not None and (s.source_app, s.reason) == ("garmin", "tie_break_order")


def test_unknown_sources_rank_after_the_fixed_order_alphabetically() -> None:
    assert sorted(["zeta", "alpha", "health_connect", "whoop"], key=source_priority_key) == [
        "whoop",
        "health_connect",
        "alpha",
        "zeta",
    ]
    s = select({"zeta": days(0), "alpha": days(1)})
    assert s is not None and (s.source_app, s.other_sources) == ("alpha", ["zeta"])
    assert SOURCE_PRIORITY == ("whoop", "garmin", "apple_health", "health_connect")


def test_only_days_in_the_28_day_window_count() -> None:
    # whoop: 3 days in the window (0, 10, 27) + 20 older days (28 .. 47) and 2 future days
    future = [RecoveryValue(date=LATEST + D(days=d), value=50.0, confidence=1.0) for d in (1, 2)]
    whoop = days(0, 10, 27, *range(28, 48)) + future
    garmin = days(1, 2, 3, 4)  # 4 days, all in the window
    s = select({"whoop": whoop, "garmin": garmin})
    assert s is not None
    assert (s.source_app, s.reason, s.days) == ("garmin", "most_days", 4)


def test_gaps_count_days_not_spans() -> None:
    # whoop covers a 28-day span with gaps (5 days); garmin has 6 consecutive days
    s = select({"whoop": days(0, 7, 14, 21, 27), "garmin": days(0, 1, 2, 3, 4, 5)})
    assert s is not None and (s.source_app, s.days) == ("garmin", 6)


def test_duplicate_dates_count_once() -> None:
    s = select({"whoop": days(0, 0, 0), "garmin": days(0, 1)})
    assert s is not None and (s.source_app, s.days, s.reason) == ("garmin", 2, "most_days")


def test_sources_with_values_only_outside_the_window_stay_listed() -> None:
    s = select({"whoop": days(40, 41), "apple_health": days(0)})
    assert s is not None
    assert (s.source_app, s.other_sources) == ("apple_health", ["whoop"])
    # all at zero days in the window: the fixed order decides
    s = select({"apple_health": days(30), "whoop": days(40)})
    assert s is not None and (s.source_app, s.reason, s.days) == ("whoop", "tie_break_order", 0)


def test_shuffled_input_gives_identical_output() -> None:
    values = {
        "apple_health": days(0, 1, 2, 3),
        "whoop": days(2, 5, 9, 11),
        "garmin": days(0, 4),
        "health_connect": days(7),
    }
    reference = select(values)
    assert reference is not None and reference.source_app == "whoop"
    rng = random.Random(11)
    for order in itertools.permutations(values):
        shuffled = {k: rng.sample(values[k], len(values[k])) for k in order}
        result = select(shuffled)
        assert result == reference


def test_unknown_metric_raises() -> None:
    with pytest.raises(ValueError):
        select_recovery_source({}, metric="vo2max", latest_date=LATEST)  # type: ignore[arg-type]
