"""The derived session context of migration 0030 (`app.services.session_context`), checked
against numbers worked out by hand. Pure functions: no database, no API."""

import datetime as dt

import pytest

from app.services import session_context as ctx

UTC = dt.UTC
BERLIN = "Europe/Berlin"


def _utc(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=UTC)


def test_round_hours_is_one_decimal_half_up() -> None:
    assert ctx.round_hours(12.25) == 12.3  # banker's rounding would give 12.2
    assert ctx.round_hours(0.75) == 0.8
    assert ctx.round_hours(9.04) == 9.0
    assert ctx.round_hours(0.0) == 0.0


def test_session_end_needs_start_and_duration() -> None:
    day = dt.date(2026, 11, 9)
    assert ctx.session_end(day, None, 90, "UTC") is None
    assert ctx.session_end(day, dt.time(17, 30), None, "UTC") is None
    # 17:30 + 90 min = 19:00.
    assert ctx.session_end(day, dt.time(17, 30), 90, "UTC") == _utc(9, 19)
    # Berlin is UTC+1 in November: 17:30 local is 16:30 UTC, the end 18:00 UTC.
    assert ctx.session_end(day, dt.time(17, 30), 90, BERLIN) == _utc(9, 18)


def test_hours_between_previous_end_and_next_start() -> None:
    # Ended 19:00, next started 07:15 the next day: 12 h 15 min = 12.25 -> 12.3.
    start = ctx.session_start(dt.date(2026, 11, 10), dt.time(7, 15), "UTC")
    assert ctx.hours_between(_utc(9, 19), start) == 12.3
    assert ctx.hours_between(_utc(10, 7, 15), start) == 0.0  # back to back
    assert ctx.hours_between(_utc(10, 7, 16), start) is None  # the previous one had not ended
    assert ctx.hours_between(None, start) is None
    assert ctx.hours_between(_utc(9, 19), None) is None


def test_hours_between_counts_real_hours_across_a_clock_change() -> None:
    # Berlin leaves summer time on 2026-10-25 at 03:00. A session at 23:00 for 60 min on the
    # 24th ends 22:00 UTC; 08:00 on the 25th is 07:00 UTC: 9 real hours, not the 8 on the clock.
    end = ctx.session_end(dt.date(2026, 10, 24), dt.time(23, 0), 60, BERLIN)
    start = ctx.session_start(dt.date(2026, 10, 25), dt.time(8, 0), BERLIN)
    assert end == dt.datetime(2026, 10, 24, 22, 0, tzinfo=UTC)
    assert ctx.hours_between(end, start) == 9.0


def test_rating_delay_hours() -> None:
    end = _utc(10, 8, 15)
    assert ctx.rating_delay_hours(end, _utc(10, 9, 0)) == 0.8  # 45 min = 0.75 -> 0.8
    assert ctx.rating_delay_hours(end, _utc(11, 8, 30)) == 24.3  # 24 h 15 min = 24.25
    assert ctx.rating_delay_hours(end, _utc(10, 8, 0)) == 0.0  # rated before the logged end
    assert ctx.rating_delay_hours(None, _utc(10, 9, 0)) is None
    assert ctx.rating_delay_hours(end, None) is None


def test_rating_recalled_with_a_known_end_is_strictly_over_24_hours() -> None:
    day = dt.date(2026, 11, 10)
    end = _utc(10, 8, 15)
    assert ctx.rating_recalled(day, end, _utc(10, 9, 0), "UTC") is False
    assert ctx.rating_recalled(day, end, _utc(11, 8, 15), "UTC") is False  # exactly 24 h
    assert ctx.rating_recalled(day, end, _utc(11, 8, 16), "UTC") is True
    assert ctx.rating_recalled(day, end, None, "UTC") is None


def test_rating_recalled_without_an_end_only_says_what_is_certain() -> None:
    day = dt.date(2026, 11, 10)
    # Rated on the session's own date: the session cannot have ended over 24 h earlier.
    assert ctx.rating_recalled(day, None, _utc(10, 23, 59), "UTC") is False
    # Rated the next day: it depends on when the session ended, which is not known.
    assert ctx.rating_recalled(day, None, _utc(11, 0, 0), "UTC") is None
    assert ctx.rating_recalled(day, None, _utc(11, 23, 59), "UTC") is None
    # Rated two days later: more than 24 h after any end on the session's date.
    assert ctx.rating_recalled(day, None, _utc(12, 0, 0), "UTC") is True
    # The dates are the athlete's: 23:30 UTC on the 10th is already the 11th in Berlin.
    assert ctx.rating_recalled(day, None, _utc(10, 23, 30), BERLIN) is None


@pytest.mark.parametrize(
    ("avg_hr", "maximum", "expected"),
    [
        (142.0, 190, 75),  # 74.74
        (141.0, 200, 71),  # 70.5 rounds half up
        (150.0, 200, 75),
        (95.0, 190, 50),
        (None, 190, None),
        (142.0, None, None),
    ],
)
def test_avg_hr_pct_of_max(avg_hr: float | None, maximum: int | None, expected: int | None) -> None:
    assert ctx.avg_hr_pct_of_max(avg_hr, maximum) == expected
