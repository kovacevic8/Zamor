"""Weekly tennis counts: sets, match minutes and serves (docs/LOAD_MODEL.md section 9.4).

Pure functions: no I/O, clock or database. Everything here is a count of what the athlete
logged, or one openly labelled estimate built from such a count. Nothing is AU, nothing is a
load estimate, and nothing is compared with a limit: no published serve limit for tennis
exists (docs/research/athlete-load-monitoring-evidence.md, tennis section, source [30]).

- Sets come from the match scores the athlete entered (`matches.score`): one per set score,
  including a set stopped by a retirement. A match without a score adds no sets and is counted
  as such, never guessed.
- Match minutes are the `duration_min` of `tennis_match` activities. A match activity without
  a duration adds no minutes and is counted as such.
- Serves: the stated counts are section 9.1's. Only for a session that has sets from a score
  and no stated serve count on any of its match activities, an estimate of
  `SERVES_PER_SET_ESTIMATE` serves per set is offered next to (never added into) the stated
  total. A stated count always wins: one stated match serve count in a session switches the
  estimate off for that session.
- Games played (2026-12-04) are the `matches.games_played` the athlete entered by hand, summed.
  A match without an entered number adds no games and is counted as such; games are never
  worked out from a score.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.load_engine.regional import MATCH_ID, serves_of
from app.schemas.common import Source
from app.schemas.load import WeeklyTennisCounts
from app.schemas.parsed_session import ParsedActivity

# about 40 serves a set, from the paper. only used when nobody told me the real count
SERVES_PER_SET_ESTIMATE = 40
"""Default serves per set for one player, used only when no serve count was stated. Source: 43
+/- 8 serves per set for professionals and 39 +/- 8 for juniors in singles match play, and the
authors' proposed "unit dose" of about 40 (evidence file, source [30]). A population default,
`expert_estimate`, not reviewed by a sport scientist; doubles is not distinguished because the
match format is not stored."""

SERVES_FROM_SETS_CONFIDENCE = 0.5
"""Fixed confidence of the sets-based serve estimate: a population mean with a spread of about
a fifth applied to one athlete's match, singles assumed. A placeholder, not a measured
accuracy; kept because every estimate carries a confidence (CLAUDE.md rule 3)."""

SERVES_ESTIMATE_NOTE = (
    f"Assumes about {SERVES_PER_SET_ESTIMATE} serves per set. Counts per set vary a lot between "
    "players and are usually lower in women's matches."
)
"""Fixed explanation served with the sets-based estimate (engine 0.8.0, section 9.4). The
default stays 40 for every athlete; the sentence says what that hides
(docs/research/medical-biomechanics-review.md 2.3)."""

_SET_SCORE = re.compile(r"^[0-9]{1,2}-[0-9]{1,2}(?:\([0-9]{1,2}\))?$")
"""One set of a normalised score (`app.schemas.tennis.SCORE_PATTERN`)."""


def sets_in_score(score: str | None) -> int:
    """Sets in a normalised match score: `6-4 7-6(5)` -> 2, `6-4 2-1 ret` -> 2 (the set that was
    stopped was started), `ret`, `w/o` or no score -> 0."""
    if not score:
        return 0
    # count the parts that look like a set score, so "6-4 2-1 ret" is 2 sets
    return sum(1 for part in score.split(" ") if _SET_SCORE.match(part))


@dataclass(frozen=True)
class TennisSession:
    """What one session contributes: its activities and the scores of its matches (None for a
    match recorded without a score)."""

    activities: Sequence[ParsedActivity]
    match_scores: Sequence[str | None]
    match_games: Sequence[int | None] = field(default_factory=tuple)
    """Games the athlete entered for each match, in the order of `match_scores` (None: not
    entered). Shorter than `match_scores` (or empty) means the rest were not entered."""


def games_entered(session: TennisSession) -> list[int]:
    """The entered games of the session's matches (matches without a number are left out)."""
    return [games for games in session.match_games if games is not None]


def match_serves_stated(activities: Iterable[ParsedActivity]) -> int:
    """Serves the athlete stated on the session's match activities (section 9.1's rule)."""
    return sum(serves_of(a) for a in activities if a.canonical_id == MATCH_ID)


def estimated_match_serves(sets: int, stated_match_serves: int) -> int:
    """`sets x SERVES_PER_SET_ESTIMATE` when the session has sets and no stated match serve
    count; 0 otherwise (the stated count wins)."""
    # a real count always beats my estimate
    if sets <= 0 or stated_match_serves > 0:
        return 0
    return sets * SERVES_PER_SET_ESTIMATE


def weekly_tennis_counts(
    week: Sequence[TennisSession], previous_week: Sequence[TennisSession] | None
) -> WeeklyTennisCounts:
    """The week's sets, match minutes and sets-based serve estimate, with the previous week's
    sets and match minutes for a completed-week comparison (None when that week has no logged
    session: `previous_week` is None)."""
    sets = 0
    matches = 0
    matches_without_score = 0
    minutes = 0.0
    without_minutes = 0
    minute_sources: list[Source] = []
    estimated = 0
    sets_behind_estimate = 0
    games = 0
    matches_with_games = 0
    for session in week:
        entered = games_entered(session)
        games += sum(entered)
        matches_with_games += len(entered)
        session_sets = 0
        for score in session.match_scores:
            matches += 1
            in_score = sets_in_score(score)
            # a match with no score adds no sets. I don't guess
            if in_score == 0:
                matches_without_score += 1
            session_sets += in_score
        sets += session_sets
        for activity in session.activities:
            if activity.canonical_id != MATCH_ID:
                continue
            if activity.duration_min is None:
                without_minutes += 1
            else:
                minutes += activity.duration_min
                minute_sources.append(activity.source)
        session_estimate = estimated_match_serves(
            session_sets, match_serves_stated(session.activities)
        )
        # the estimate is shown next to the stated serves, never added into them
        if session_estimate > 0:
            estimated += session_estimate
            sets_behind_estimate += session_sets
    return WeeklyTennisCounts(
        sets=sets,
        matches=matches,
        matches_without_score=matches_without_score,
        match_minutes=minutes,
        match_activities_without_minutes=without_minutes,
        match_minutes_source=(
            max(minute_sources, key=SOURCE_CERTAINTY_ORDER.index) if minute_sources else None
        ),
        serves_estimated_from_sets=estimated,
        sets_behind_serve_estimate=sets_behind_estimate,
        serves_per_set_assumed=SERVES_PER_SET_ESTIMATE,
        serves_estimate_confidence=SERVES_FROM_SETS_CONFIDENCE if estimated > 0 else None,
        serves_estimate_source=Source.REPORTED if estimated > 0 else None,
        serves_estimate_note=SERVES_ESTIMATE_NOTE,
        games_played=games,
        matches_without_games=max(0, matches - matches_with_games),
        previous_week_games_played=(
            None if previous_week is None else sum(sum(games_entered(s)) for s in previous_week)
        ),
        previous_week_sets=(
            None
            if previous_week is None
            else sum(sets_in_score(score) for s in previous_week for score in s.match_scores)
        ),
        previous_week_match_minutes=(
            None
            if previous_week is None
            else sum(
                a.duration_min
                for s in previous_week
                for a in s.activities
                if a.canonical_id == MATCH_ID and a.duration_min is not None
            )
        ),
    )
