"""Load, minutes and sessions per session type, and the hard-day count (engine 0.8.0,
docs/LOAD_MODEL.md section 6.18).

Pure functions: no I/O, clock or database. Sums and counts of what was logged; nothing here is
a new estimate, a limit or a target.
"""

from collections import defaultdict
from collections.abc import Sequence
from typing import get_args

from app.load_engine.logged import HARD_EFFORT_RPE, LoggedSession
from app.schemas.common import ActivityKind
from app.schemas.load import SessionType, SessionTypeLoad

SESSION_TYPES: tuple[SessionType, ...] = get_args(SessionType)
"""court, match, gym, conditioning, other: the order of the output."""

KIND_TYPE: dict[ActivityKind, SessionType] = {
    ActivityKind.SPORT_DRILL: "court",
    ActivityKind.MATCH: "match",
    ActivityKind.STRENGTH: "gym",
    ActivityKind.CONDITIONING: "conditioning",
    ActivityKind.MOBILITY: "other",
    ActivityKind.RECOVERY: "other",
    ActivityKind.OTHER: "other",
}
"""Activity kind -> session type. `court` is sport drills and point play (point play is a
`sport_drill` entry in the knowledge base), whatever the sport."""


def session_type_shares(session: LoggedSession) -> dict[SessionType, float]:
    """The share of one session that belongs to each type; the shares sum to 1.

    - No activities: everything is `other`.
    - Every activity states minutes above 0: each activity weighs its minutes.
    - Otherwise (any activity without minutes): each activity weighs the same (equal parts).
    """
    # no activities at all, so the whole session goes under other
    if not session.activities:
        return {"other": 1.0}
    minutes = [activity.duration_min for activity in session.activities]
    # I only split by minutes if every single activity has minutes. otherwise it's unfair to the
    # ones without
    by_minutes = all(value is not None and value > 0 for value in minutes)
    # if not, every activity just counts the same
    weights = [float(value or 0.0) if by_minutes else 1.0 for value in minutes]
    total = sum(weights)
    shares: dict[SessionType, float] = defaultdict(float)
    for activity, weight in zip(session.activities, weights, strict=True):
        # add each activity's share to its type
        shares[KIND_TYPE[activity.kind]] += weight / total
    return dict(shares)


def by_session_type(sessions: Sequence[LoggedSession]) -> list[SessionTypeLoad]:
    """The week's session-RPE load, minutes and session count per type, always the five types
    in `SESSION_TYPES` order.

    Each session is shared out by `session_type_shares`. Load: the session's session-RPE load x
    the share (a session without a load adds 0 AU), so the five loads sum to the week's total.
    Minutes: the session's `duration_min` x the share; for a session without a duration, the
    minutes its activities of that type state themselves. Sessions: +1 for every type the
    session has an activity of.
    """
    load: dict[SessionType, float] = defaultdict(float)
    minutes: dict[SessionType, float] = defaultdict(float)
    count: dict[SessionType, int] = defaultdict(int)
    for session in sessions:
        # one session can be part court and part gym, so it gets shared out
        shares = session_type_shares(session)
        for session_type, share in shares.items():
            count[session_type] += 1
            # a session without a load adds 0 here but still counts as a session
            load[session_type] += (session.session_rpe_load or 0.0) * share
            if session.duration_min is not None:
                minutes[session_type] += session.duration_min * share
        # no session duration, so fall back to whatever minutes the activities say themselves
        if session.duration_min is None:
            for activity in session.activities:
                if activity.duration_min is not None:
                    minutes[KIND_TYPE[activity.kind]] += activity.duration_min
    return [
        SessionTypeLoad(
            type=session_type,
            session_rpe_load=load[session_type],
            minutes=minutes[session_type],
            sessions=count[session_type],
        )
        for session_type in SESSION_TYPES
    ]


def hard_days(sessions: Sequence[LoggedSession]) -> int:
    """Distinct dates with at least one session whose effort rating is `HARD_EFFORT_RPE` (7) or
    more. A session without an effort rating never makes a day hard."""
    # it's a set of dates, so two hard sessions on one day is still one hard day
    return len(
        {
            session.session_date
            for session in sessions
            if session.session_rpe is not None and session.session_rpe >= HARD_EFFORT_RPE
        }
    )
