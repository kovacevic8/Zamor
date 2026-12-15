"""Engine 0.8.0, rolling averages (docs/LOAD_MODEL.md sections 2 and 6.6): a not-logged day is
skipped, a rest day is fed as 0, a logged day without a load is skipped and a day after today
is never fed. Expected values are hand-computed in the comments.
"""

import datetime as dt
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import EWMA_SETTLING_DAYS, fed_daily_series, weekly_summary
from app.load_engine.rolling import ewma, ewma_skipping
from app.schemas.common import Source, Sport
from app.schemas.load import RegionalLoadResult, SessionLoadInput, WeeklySummary

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta


def _input(n: int, day: dt.date, load: float | None) -> SessionLoadInput:
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=RegionalLoadResult(kb_version="t", exposures=[], region_totals={}, unmapped=[]),
        confidence=None,
        source=Source.REPORTED,
        stale=False,
    )


def _summary(
    kb: KnowledgeBase,
    week: list[SessionLoadInput],
    history: list[SessionLoadInput] | None = None,
    **kwargs: object,
) -> WeeklySummary:
    return weekly_summary(
        week,
        MONDAY,
        history=history or [],
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        **kwargs,  # type: ignore[arg-type]
    )


# --- ewma_skipping ----------------------------------------------------------------------------


def test_ewma_skipping_leaves_the_average_where_it_was_on_a_skipped_day() -> None:
    # span 3 -> lambda 0.5. Day 1 seeds 100; day 2 is skipped (stays 100, no decay);
    # day 3: 200 x 0.5 + 100 x 0.5 = 150.
    assert ewma_skipping([100, None, 200], 3) == pytest.approx([100, 100, 150])


def test_ewma_skipping_is_none_until_the_first_fed_day_and_seeds_there() -> None:
    assert ewma_skipping([None, None, 80, None], 7) == [None, None, 80.0, 80.0]
    assert ewma_skipping([], 7) == []
    assert ewma_skipping([None, None], 7) == [None, None]


def test_ewma_skipping_equals_ewma_of_the_fed_values_and_differs_from_zero_filling() -> None:
    series = [300.0, None, 0.0, None, None, 450.0, 120.0]
    fed = [value for value in series if value is not None]
    assert ewma_skipping(series, 7)[-1] == pytest.approx(ewma(fed, 7)[-1])
    # lambda 0.25: 300 -> 225 (rest 0) -> 281.25 (450) -> 240.9375 (120)
    assert ewma_skipping(series, 7)[-1] == pytest.approx(240.9375)
    zero_filled = ewma([value or 0.0 for value in series], 7)[-1]
    assert zero_filled < ewma_skipping(series, 7)[-1]  # zeros for unknown days pull it down


def test_ewma_skipping_without_gaps_is_the_old_ewma() -> None:
    assert ewma_skipping([100, 0, 200], 3) == pytest.approx(ewma([100, 0, 200], 3))


def test_ewma_skipping_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        ewma_skipping([1.0], 0)
    with pytest.raises(ValueError):
        ewma_skipping([None, -1.0], 7)


# --- fed_daily_series: the four kinds of day ---------------------------------------------------


def test_fed_daily_series_treats_each_kind_of_day_as_documented() -> None:
    sessions = [
        _input(1, MONDAY, 300.0),  # logged with a load
        _input(2, MONDAY + D(days=1), None),  # logged, no duration or effort: size unknown
        _input(3, MONDAY + D(days=5), 100.0),  # two sessions on one day,
        _input(4, MONDAY + D(days=5), None),  # one without a load: the known part is fed
        _input(5, MONDAY + D(days=6), 250.0),  # dated after today
    ]
    rest = {MONDAY + D(days=2), MONDAY + D(days=1), MONDAY + D(days=6)}
    series = fed_daily_series(
        sessions, MONDAY, MONDAY + D(days=6), rest_dates=rest, today=MONDAY + D(days=5)
    )
    assert series == [
        300.0,  # Mon: session-RPE load
        None,  # Tue: logged without a load -> skipped (a rest mark does not turn it into 0)
        0.0,  # Wed: rest day -> 0
        None,  # Thu: not logged -> skipped
        None,  # Fri: not logged -> skipped
        100.0,  # Sat (today): the session that has a load
        None,  # Sun: after today -> never fed, whatever is dated or marked on it
    ]
    # Without `today` nothing is cut off; without rest marks only loads are fed.
    assert fed_daily_series(sessions, MONDAY, MONDAY + D(days=6))[2] is None
    assert fed_daily_series(sessions, MONDAY, MONDAY + D(days=6))[6] == 250.0
    with pytest.raises(ValueError):
        fed_daily_series(sessions, MONDAY + D(days=1), MONDAY)


# --- weekly_summary ---------------------------------------------------------------------------


def test_weekly_averages_skip_not_logged_days(kb: KnowledgeBase) -> None:
    week = [_input(1, MONDAY, 400.0), _input(2, MONDAY + D(days=3), 200.0)]
    s = _summary(kb, week)
    # Fed days: Mon 400, Thu 200 (Tue, Wed and Fri..Sun are not logged and skipped).
    # span 7: 200 x 0.25 + 400 x 0.75 = 350. span 28: 200 x 2/29 + 400 x 27/29 = 11200/29.
    assert s.ewma_7 == pytest.approx(350.0)
    assert s.ewma_28 == pytest.approx(11200 / 29)
    assert s.ewma_days_fed == 2
    assert s.ewma_settling_days == EWMA_SETTLING_DAYS == 42
    # The old rule (zeros for every empty day) gave 400, 300, 225, 218.75, then three decays.
    assert s.ewma_7 > 218.75


def test_weekly_averages_feed_rest_days_as_zero(kb: KnowledgeBase) -> None:
    week = [_input(1, MONDAY, 400.0), _input(2, MONDAY + D(days=3), 200.0)]
    rest = {MONDAY + D(days=1), MONDAY + D(days=2)}
    s = _summary(kb, week, rest_dates=rest)
    # span 7: 400 -> 300 (rest) -> 225 (rest) -> 200 x 0.25 + 225 x 0.75 = 218.75
    assert s.ewma_7 == pytest.approx(218.75)
    assert s.ewma_days_fed == 4
    # A rest mark on a day that has a session changes nothing: the session wins.
    again = _summary(kb, week, rest_dates={*rest, MONDAY})
    assert again.ewma_7 == pytest.approx(218.75)
    assert again.ewma_days_fed == 4


def test_weekly_averages_never_feed_a_day_after_today(kb: KnowledgeBase) -> None:
    week = [_input(1, MONDAY, 400.0), _input(2, MONDAY + D(days=3), 200.0)]
    rest = {MONDAY + D(days=1), MONDAY + D(days=2), MONDAY + D(days=5)}
    s = _summary(kb, week, rest_dates=rest, today=MONDAY + D(days=2))
    # Fed up to Wednesday only: 400 -> 300 -> 225. Thursday's session and Saturday's rest
    # mark are after today.
    assert s.ewma_7 == pytest.approx(225.0)
    assert s.ewma_days_fed == 3
    assert s.total_session_rpe_load == 600.0  # the week's total is not affected


def test_weekly_averages_skip_a_logged_day_without_load(kb: KnowledgeBase) -> None:
    week = [
        _input(1, MONDAY, 400.0),
        _input(2, MONDAY + D(days=1), None),
        _input(3, MONDAY + D(days=2), 200.0),
    ]
    s = _summary(kb, week)
    assert s.ewma_7 == pytest.approx(350.0)  # Tuesday is neither 0 nor a number
    assert s.ewma_days_fed == 2
    assert s.days_logged == 3  # the day still counts as logged


def test_weekly_averages_are_null_when_no_day_was_fed(kb: KnowledgeBase) -> None:
    assert _summary(kb, []).ewma_7 is None
    only_unknown = _summary(kb, [_input(1, MONDAY, None)])
    assert only_unknown.ewma_7 is None
    assert only_unknown.ewma_28 is None
    assert only_unknown.ewma_days_fed == 0


def test_weekly_averages_hold_across_a_gap_and_can_start_on_a_rest_day(kb: KnowledgeBase) -> None:
    # Three weeks without any entry between the history and the week: the average does not
    # decay over them. History: 500 on one day, 28 days before Monday. Week: 300 on Monday.
    history = [_input(1, MONDAY - D(days=28), 500.0)]
    s = _summary(kb, [_input(2, MONDAY, 300.0)], history)
    assert s.ewma_7 == pytest.approx(300 * 0.25 + 500 * 0.75)  # 450
    assert s.ewma_days_fed == 2
    # A rest mark before the first session is the first fed day: 0, then 400 x 0.25 = 100.
    started = _summary(kb, [_input(3, MONDAY, 400.0)], rest_dates={MONDAY - D(days=1)})
    assert started.ewma_7 == pytest.approx(100.0)
    # A rest mark after the week's end is outside the series.
    later = _summary(kb, [_input(3, MONDAY, 400.0)], rest_dates={MONDAY + D(days=9)})
    assert later.ewma_7 == pytest.approx(400.0)
