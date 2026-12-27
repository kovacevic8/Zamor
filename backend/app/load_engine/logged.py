"""What the athlete logged in one session, as the count-based weekly blocks read it
(engine 0.8.0; docs/LOAD_MODEL.md sections 6.18, 15 and 16).

Pure data: no I/O, clock or database. The caller (the API) builds one `LoggedSession` per stored
session. Nothing here is an estimate.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.schemas.common import Intensity, Sport, Surface
from app.schemas.parsed_session import ParsedActivity

# 7 and up counts as hard. it's just my cut for counting, not a limit
HARD_EFFORT_RPE = 7.0
"""Effort rating (0 to 10) from which a session or a set is counted as hard: a plain cut used
for counting (`hard_days`, hard sets), not a limit and not advice. Expert-set."""

HARD_INTENSITIES: frozenset[Intensity] = frozenset({Intensity.HIGH, Intensity.VERY_HIGH})
"""Stated intensities counted as hard ("hard", "all out")."""


@dataclass(frozen=True)
class LoggedSession:
    """One stored session: its date, sport, effort, duration, surface, activities, the distance
    stated for each activity (aligned with `activities`; None when not stated) and the scores of
    its matches (None for a match without a score)."""

    session_date: dt.date
    sport: Sport
    activities: Sequence[ParsedActivity]
    duration_min: float | None = None
    session_rpe: float | None = None
    session_rpe_load: float | None = None
    surface: Surface | None = None
    distances_m: Sequence[float | None] = field(default_factory=tuple)
    match_scores: Sequence[str | None] = field(default_factory=tuple)

    def distance_of(self, index: int) -> float | None:
        """The distance stated for the activity at `index`, or None."""
        # older sessions might not have distances at all, so a short list shouldn't crash
        return self.distances_m[index] if index < len(self.distances_m) else None


def is_hard(activity: ParsedActivity, session_rpe: float | None) -> bool:
    """True when the activity was hard, by the first rating that exists: the activity's stated
    intensity (high or very high), else the activity's own effort rating (7 or more), else the
    session's effort rating (7 or more). No rating at all: not hard."""
    # use the most specific thing I was told: the activity's intensity, then its own effort, then
    # the whole session's effort
    if activity.intensity is not None:
        return activity.intensity in HARD_INTENSITIES
    if activity.rpe is not None:
        return activity.rpe >= HARD_EFFORT_RPE
    # no rating anywhere means not hard, I don't assume
    return session_rpe is not None and session_rpe >= HARD_EFFORT_RPE
