"""Logging coverage: which days are accounted for (docs/LOAD_MODEL.md section 6.16).

Pure functions: no I/O, clock or database. The caller passes the dates that have a session, the
dates the athlete marked as rest days and "today" in the athlete's timezone.

A day is in exactly one of four states. Until 2026-12-02 a rest day, a day that was simply not
logged and a day that has not happened yet were all "0 AU" and indistinguishable
(docs/research/app-data-audit.md B2). Nothing here imputes or changes a load value: a rest day
and a not-logged day both still add 0 AU to every total. The states only say which zeros are
known rest and which are missing information.
"""

import datetime as dt
from collections.abc import Collection

from app.schemas.load import DayState, WeekCoverage

WEEK_DAYS = 7
BASELINE_DAYS = 28
"""The 4 weeks before a week's `start`: the windows behind the 4-week comparison."""
TREND_SHORT_DAYS = 7
TREND_LONG_DAYS = 28
"""The windows the 7-day and 28-day rolling averages are named after."""


def day_state(day: dt.date, *, has_session: bool, is_rest_day: bool, today: dt.date) -> DayState:
    """The state of one day. A logged session always wins (a rest mark on a day that later got
    a session is ignored); a day after `today` is still to come whatever is marked on it."""
    # a session always wins, even if the day was also marked as rest
    if has_session:
        return DayState.LOGGED
    # days in the future are just upcoming, whatever is marked on them
    if day > today:
        return DayState.UPCOMING
    if is_rest_day:
        return DayState.REST
    # nothing logged and not marked as rest: this is missing info, NOT rest
    return DayState.NOT_LOGGED


def count_states(
    first: dt.date,
    last: dt.date,
    *,
    session_dates: Collection[dt.date],
    rest_dates: Collection[dt.date],
    today: dt.date,
) -> dict[DayState, int]:
    """How many days of `first..last` (inclusive) are in each state; all zero when `last` is
    before `first`."""
    # start every state at 0
    counts = dict.fromkeys(DayState, 0)
    # By offset, so the last day can be `date.max` (stepping past it would overflow).
    for offset in range((last - first).days + 1):
        day = first + dt.timedelta(days=offset)
        state = day_state(
            day, has_session=day in session_dates, is_rest_day=day in rest_dates, today=today
        )
        counts[state] += 1
    return counts


def days_not_logged(
    first: dt.date,
    last: dt.date,
    *,
    session_dates: Collection[dt.date],
    rest_dates: Collection[dt.date],
    today: dt.date,
    since: dt.date | None,
) -> int | None:
    """Days of `first..last` with neither a session nor a rest mark, counted from `since` (the
    athlete's first session: days before they started logging are not "not logged") and up to
    `today`. None when the athlete has no session yet or the window ends before `since`."""
    # no sessions ever, so nothing can be "not logged" yet
    if since is None:
        return None
    # don't count days before they started logging, or days that haven't happened yet
    start = max(first, since)
    end = min(last, today)
    if end < start:
        return None
    return count_states(
        start, end, session_dates=session_dates, rest_dates=rest_dates, today=today
    )[DayState.NOT_LOGGED]


def week_coverage(
    start: dt.date,
    *,
    session_dates: Collection[dt.date],
    rest_dates: Collection[dt.date],
    today: dt.date,
    since: dt.date | None,
) -> WeekCoverage:
    """Counts for the week `start..start+6` and for the windows its comparisons and rolling
    averages rest on. `since` is the athlete's first session date (None when there is none).

    `completeness` = (elapsed days with a session + rest days) / elapsed days, where a day is
    elapsed when it is not after `today`. The earlier windows are counted with
    `days_not_logged`. No load value is read or produced.
    """
    end = start + dt.timedelta(days=WEEK_DAYS - 1)
    counts = count_states(
        start, end, session_dates=session_dates, rest_dates=rest_dates, today=today
    )
    # how many days of this week have actually happened so far (0 to 7)
    elapsed = max(0, min(WEEK_DAYS, (today - start).days + 1))
    logged_elapsed = elapsed - counts[DayState.REST] - counts[DayState.NOT_LOGGED]

    def not_logged(first: dt.date, last: dt.date) -> int | None:
        return days_not_logged(
            first,
            last,
            session_dates=session_dates,
            rest_dates=rest_dates,
            today=today,
            since=since,
        )

    return WeekCoverage(
        today=today,
        days_elapsed=elapsed,
        days_logged=counts[DayState.LOGGED],
        rest_days=counts[DayState.REST],
        days_not_logged=counts[DayState.NOT_LOGGED],
        days_upcoming=counts[DayState.UPCOMING],
        completeness=((logged_elapsed + counts[DayState.REST]) / elapsed if elapsed > 0 else None),
        previous_week_days_not_logged=not_logged(
            start - dt.timedelta(days=WEEK_DAYS), start - dt.timedelta(days=1)
        ),
        four_week_days_not_logged=not_logged(
            start - dt.timedelta(days=BASELINE_DAYS), start - dt.timedelta(days=1)
        ),
        ewma_7_days_not_logged=not_logged(end - dt.timedelta(days=TREND_SHORT_DAYS - 1), end),
        ewma_28_days_not_logged=not_logged(end - dt.timedelta(days=TREND_LONG_DAYS - 1), end),
    )
