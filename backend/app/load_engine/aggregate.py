"""Weekly aggregation of stored per-session estimates. See docs/LOAD_MODEL.md section 6.

Pure functions: no I/O, clock, randomness, LLM or database. The caller (the API) loads the
athlete's estimates and passes them in as `SessionLoadInput`s. Every number produced here is a
relative descriptor of training load in arbitrary units (AU); none of them is an injury-risk
indicator, and the week-over-week comparisons are descriptors, not a risk ratio.

All list outputs are deterministically ordered so that the same inputs give identical JSON.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Collection, Iterator, Sequence
from statistics import fmean
from uuid import UUID

from app.knowledge.models import UPPER_LIMB_REGIONS, KnowledgeBase
from app.load_engine.rolling import ewma_skipping, weekly_monotony, weekly_strain
from app.load_engine.side import SidePart, session_side_parts, side_split
from app.schemas.common import Handedness, Source, Sport
from app.schemas.load import (
    Contributor,
    DailyLoad,
    RegionalLoadResult,
    RegionalReference,
    RegionDay,
    RegionSummary,
    ServeDay,
    SessionLoadInput,
    SportShare,
    UnmappedActivityRef,
    WeeklyServes,
    WeeklySessionRef,
    WeeklySummary,
    WindowLoad,
)

WEEK_DAYS = 7
COMPARISON_WEEKS = 4
EWMA_ACUTE_DAYS = 7
EWMA_CHRONIC_DAYS = 28
EWMA_SETTLING_DAYS = 42
"""Fed days after which a client stops calling the rolling averages "still settling" (six
weeks; docs/research/medical-biomechanics-review.md 4.1). A presentation length only."""

# most certain first. a result is only as certain as its worst input
SOURCE_CERTAINTY_ORDER: tuple[Source, ...] = (
    Source.REPORTED,
    Source.WEARABLE,
    Source.VIDEO,
    Source.AI_ESTIMATED,
)
"""Sources from most to least certain; an estimate inherits the least certain of its inputs and
a week the least certain of its sessions' estimates (docs/LOAD_MODEL.md section 6.3)."""


def change_pct(current: float, previous: float | None) -> float | None:
    """Percentage change from `previous` to `current`; None when there is no usable baseline.

    `(current - previous) / previous x 100`. A baseline of None or 0 has no defined change.
    """
    # can't compare against nothing, and against 0 it would be dividing by zero, so None
    if previous is None or previous == 0:
        return None
    return (current - previous) / previous * 100.0


def is_stale(
    kb_version: str,
    engine_version: str,
    current_kb: str,
    current_engine: str,
    *,
    estimator_version: str | None = None,
    current_estimator: str | None = None,
) -> bool:
    """A stored estimate is stale when either version it was computed with has moved on.

    Extended rule (ADR 0003, docs/LOAD_MODEL.md section 14.9): a row with AI parts carries the
    estimator version it was computed with (`estimator_version`, null for a row without AI
    parts); when the caller passes the current one and they differ, the row is stale too. A row
    without AI parts never becomes stale through an estimator change.
    """
    # computed with an older knowledge base or engine -> needs to be recalculated
    if kb_version != current_kb or engine_version != current_engine:
        return True
    # same idea for the AI estimator version, but only for rows that have AI parts
    return (
        estimator_version is not None
        and current_estimator is not None
        and estimator_version != current_estimator
    )


def session_estimate_confidence(regional: RegionalLoadResult) -> float | None:
    """Value-weighted mean of the exposure confidences; None when nothing was mapped.

    Also None when every exposure has value 0 (no mass to weight by), which the engine never
    produces but the schema allows.
    """
    total = sum(exposure.value for exposure in regional.exposures)
    if not regional.exposures or total <= 0:
        return None
    # weighted by value so the big exposures decide the confidence
    return sum(e.value * e.confidence for e in regional.exposures) / total


def estimate_source(activity_sources: Sequence[Source], session_source: Source) -> Source:
    """The source of a session's estimate: the least certain among the session's own source and
    its activities' sources, ordered reported < wearable < video < ai_estimated
    (docs/LOAD_MODEL.md section 6.3). With no activities it is the session's source."""
    # the least certain source wins
    return max([session_source, *activity_sources], key=SOURCE_CERTAINTY_ORDER.index)


def _load_of(session: SessionLoadInput) -> float:
    """A session without a session-RPE load (missing duration or RPE) contributes 0 AU."""
    return 0.0 if session.session_rpe_load is None else session.session_rpe_load


def _days(first: dt.date, last: dt.date) -> Iterator[dt.date]:
    for offset in range((last - first).days + 1):
        yield first + dt.timedelta(days=offset)


def _session_key(session: SessionLoadInput) -> tuple[dt.date, UUID]:
    return (session.session_date, session.session_id)


def daily_totals(sessions: Sequence[SessionLoadInput], start: dt.date) -> list[DailyLoad]:
    """Seven entries for start..start+6. Sessions outside the window are ignored.

    `session_rpe_load` sums the day's session loads (a missing load counts 0), `sessions` counts
    every session on that date, `logged` is true when at least one session exists. A day with
    no session is a missing day: it counts as 0 AU in monotony/strain and as not logged.
    """
    end = start + dt.timedelta(days=WEEK_DAYS - 1)
    load: dict[dt.date, float] = defaultdict(float)
    count: dict[dt.date, int] = defaultdict(int)
    for session in sessions:
        # only sessions inside the 7 days
        if start <= session.session_date <= end:
            load[session.session_date] += _load_of(session)
            count[session.session_date] += 1
    # always 7 entries, also for the days with nothing
    return [
        DailyLoad(
            date=day,
            session_rpe_load=load[day],
            sessions=count[day],
            logged=count[day] > 0,
        )
        for day in _days(start, end)
    ]


def daily_series(
    sessions: Sequence[SessionLoadInput], first: dt.date, last: dt.date
) -> list[float]:
    """Gap-free daily session-RPE loads for first..last inclusive (rest days = 0.0), for EWMA."""
    if last < first:
        raise ValueError("daily_series needs first <= last")
    load: dict[dt.date, float] = defaultdict(float)
    for session in sessions:
        if first <= session.session_date <= last:
            load[session.session_date] += _load_of(session)
    return [load[day] for day in _days(first, last)]


def fed_daily_series(
    sessions: Sequence[SessionLoadInput],
    first: dt.date,
    last: dt.date,
    *,
    rest_dates: Collection[dt.date] = (),
    today: dt.date | None = None,
) -> list[float | None]:
    """What each day of first..last feeds into the rolling averages (engine 0.8.0,
    docs/LOAD_MODEL.md section 6.6); None = the day is skipped.

    - A day with at least one session that has a session-RPE load: the sum of those loads (a
      second session without a load adds 0).
    - A day whose sessions all lack a session-RPE load (no duration or no effort rating): None.
      The training happened but its size is unknown, so it is neither 0 nor a number.
    - A day without a session that the athlete marked as rest (`rest_dates`): 0.0.
    - A day without a session and without a rest mark (not logged): None.
    - A day after `today` (when given): None, whatever is dated or marked on it.
    """
    if last < first:
        raise ValueError("fed_daily_series needs first <= last")
    load: dict[dt.date, float] = defaultdict(float)
    with_load: set[dt.date] = set()
    with_session: set[dt.date] = set()
    for session in sessions:
        if first <= session.session_date <= last:
            with_session.add(session.session_date)
            # remember which days have a session with a real load
            if session.session_rpe_load is not None:
                with_load.add(session.session_date)
                load[session.session_date] += session.session_rpe_load
    series: list[float | None] = []
    for day in _days(first, last):
        # the future never gets fed, whatever is dated on it
        if today is not None and day > today:
            series.append(None)
        # a real load -> feed it
        elif day in with_load:
            series.append(load[day])
        # I trained but don't know how much (no duration or no effort) -> skip. it's not 0
        elif day in with_session:
            series.append(None)
        # marked as rest -> a real 0
        elif day in rest_dates:
            series.append(0.0)
        # not logged -> skip. forgetting to log is not the same as resting
        else:
            series.append(None)
    return series


def window_load(inputs: Sequence[SessionLoadInput], first: dt.date, last: dt.date) -> WindowLoad:
    """Session-RPE load and its confidence and source over first..last inclusive
    (docs/LOAD_MODEL.md section 6.13).

    Unlike `weekly_summary`, sessions outside the window are **filtered**, not rejected: the
    caller passes everything it loaded and the window selects. `total_session_rpe_load` is the
    sum of `daily_series` over the window (a missing load counts 0 AU); `confidence` is the
    value-weighted mean of the window's exposure confidences (section 6.3 over the window's
    exposures, null when nothing was mapped); `source` is the least certain session source, null
    for an empty window. Raises ValueError when `last < first` or a session id repeats.
    """
    if last < first:
        raise ValueError("window_load needs first <= last")
    # the same session twice would double count, so stop
    ids = [session.session_id for session in inputs]
    if len(set(ids)) != len(ids):
        raise ValueError("the same session_id appears more than once in the inputs")
    # here sessions outside the window are filtered instead of raising, because the caller passes
    # everything it has
    inside = sorted(
        (session for session in inputs if first <= session.session_date <= last),
        key=_session_key,
    )
    exposures = [exposure for session in inside for exposure in session.regional.exposures]
    mass = sum(exposure.value for exposure in exposures)
    confidence = (
        sum(exposure.value * exposure.confidence for exposure in exposures) / mass
        if mass > 0
        else None
    )
    return WindowLoad(
        start=first,
        end=last,
        total_session_rpe_load=float(sum(daily_series(inside, first, last))),
        sessions=len(inside),
        sessions_with_load=sum(1 for session in inside if session.session_rpe_load is not None),
        confidence=None if confidence is None else min(confidence, 1.0),
        source=_weekly_source(inside),
    )


def _week_total_if_logged(
    sessions: Sequence[SessionLoadInput], week_start: dt.date
) -> float | None:
    """Total load of the week starting `week_start`, or None when no session was logged in it."""
    days = daily_totals(sessions, week_start)
    # nothing logged that week gives None, which is different from a logged week with 0 load
    if not any(day.logged for day in days):
        return None
    return float(sum(day.session_rpe_load for day in days))


def baseline_week_counts(history: Sequence[SessionLoadInput], start: dt.date) -> tuple[int, int]:
    """How many of the `COMPARISON_WEEKS` weeks before `start` stand behind the 4-week averages.

    Returns `(total_weeks, logged_weeks)`: `total_weeks` counts the weeks that enter the weekly
    total's average (logged and a session-RPE total above 0, section 6.7); `logged_weeks` counts
    the weeks that enter the region and serve averages (any session logged, sections 6.9 and
    9.2). Counts only: the same rule `weekly_summary` applies, so a caller can say what a
    "4-week average" is built from. No load value is computed or changed here.
    """
    totals = [
        _week_total_if_logged(history, start - dt.timedelta(days=WEEK_DAYS * k))
        for k in range(1, COMPARISON_WEEKS + 1)
    ]
    logged = [total for total in totals if total is not None]
    return sum(1 for total in logged if total > 0), len(logged)


WHOLE_BODY_REGION = "whole_body"
"""The systemic region: it has its own reference and never sets the mapped regions' one."""


def regional_reference(
    week: Sequence[SessionLoadInput], history: Sequence[SessionLoadInput], start: dt.date
) -> RegionalReference:
    """What region levels and colours are scaled against (docs/LOAD_MODEL.md section 6.15).

    The largest values reached in the week starting `start` (`week`) and in those of the
    `COMPARISON_WEEKS` weeks before it that have a logged session (the "logged" rule of
    `_region_totals_if_logged`), from `history`. Maxima of the stored exposures only: no
    exposure value is computed or changed. `weeks` counts the earlier logged weeks used.
    """
    windows: list[Sequence[SessionLoadInput]] = [week]
    logged_weeks = 0
    # look at the 4 weeks before this one
    for k in range(1, COMPARISON_WEEKS + 1):
        first = start - dt.timedelta(days=WEEK_DAYS * k)
        last = first + dt.timedelta(days=WEEK_DAYS - 1)
        in_week = [s for s in history if first <= s.session_date <= last]
        # only weeks with something logged go in
        if in_week:
            logged_weeks += 1
            windows.append(in_week)

    region = 0.0
    region_day = 0.0
    whole_body = 0.0
    by_type: dict[str, float] = defaultdict(float)
    whole_body_by_type: dict[str, float] = defaultdict(float)
    for sessions in windows:
        totals: dict[str, float] = defaultdict(float)
        days: dict[tuple[str, dt.date], float] = defaultdict(float)
        types: dict[tuple[str, str], float] = defaultdict(float)
        for session in sessions:
            for exposure in session.regional.exposures:
                totals[exposure.region_id] += exposure.value
                days[(exposure.region_id, session.session_date)] += exposure.value
                types[(exposure.region_id, exposure.load_type)] += exposure.value
        # whole_body gets its own max so it doesn't squash the real body parts
        for region_id, total in totals.items():
            if region_id == WHOLE_BODY_REGION:
                whole_body = max(whole_body, total)
            else:
                region = max(region, total)
        for (region_id, _day), total in days.items():
            if region_id != WHOLE_BODY_REGION:
                region_day = max(region_day, total)
        for (region_id, load_type), total in types.items():
            target = whole_body_by_type if region_id == WHOLE_BODY_REGION else by_type
            target[load_type] = max(target[load_type], total)
    return RegionalReference(
        weeks=logged_weeks,
        region=region,
        region_day=region_day,
        whole_body=whole_body,
        by_load_type=dict(sorted(by_type.items())),
        whole_body_by_load_type=dict(sorted(whole_body_by_type.items())),
    )


def _region_totals_if_logged(
    sessions: Sequence[SessionLoadInput], week_start: dt.date
) -> dict[str, float] | None:
    """Per-region exposure totals of the week starting `week_start`, or None when no session
    was logged in it (docs/LOAD_MODEL.md section 6.9).

    "Logged" is the same rule as `_week_total_if_logged`: at least one session dated in the
    week, whatever its session-RPE load or exposures. A region with no exposure in a logged
    week is simply absent from the dict and reads as 0 AU, exactly as a logged week without
    session-RPE load is a 0 term in section 6.7; a session without a session-RPE load still
    contributes its exposures (section 6.12).
    """
    end = week_start + dt.timedelta(days=WEEK_DAYS - 1)
    in_week = [s for s in sessions if week_start <= s.session_date <= end]
    if not in_week:
        return None
    totals: dict[str, float] = defaultdict(float)
    for session in in_week:
        for exposure in session.regional.exposures:
            totals[exposure.region_id] += exposure.value
    return dict(totals)


def _region_load_type_totals_if_logged(
    sessions: Sequence[SessionLoadInput], week_start: dt.date
) -> dict[str, dict[str, float]] | None:
    """region_id -> load_type -> exposure total of the week starting `week_start`, or None when
    no session was logged in it (docs/LOAD_MODEL.md section 6.9, engine 0.3.2).

    The same "logged" rule and the same exposures as `_region_totals_if_logged`, split by load
    type, so each region's inner values sum to its entry there.
    """
    end = week_start + dt.timedelta(days=WEEK_DAYS - 1)
    in_week = [s for s in sessions if week_start <= s.session_date <= end]
    if not in_week:
        return None
    totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for session in in_week:
        for exposure in session.regional.exposures:
            totals[exposure.region_id][exposure.load_type] += exposure.value
    return {region: dict(by_type) for region, by_type in totals.items()}


def load_type_changes(
    current: dict[str, float], previous: dict[str, float] | None
) -> dict[str, float | None]:
    """Per-load-type `change_pct` of one region vs the previous week (LOAD_MODEL.md 6.9).

    Keys: every load type in `current` or `previous`, sorted. `previous` is the region's
    per-load-type totals over the previous week, an empty dict when that week is logged but the
    region had no exposure there, and None when that week has no logged day (every value is
    then None). A load type absent from one side counts as 0 there, so a load type new this week
    is None and one that dropped to zero is -100.0.
    """
    # every load type that shows up on either side
    keys = sorted({*current, *(previous or {})})
    # last week wasn't logged, so there's nothing to compare with. all None
    if previous is None:
        return dict.fromkeys(keys)
    return {key: change_pct(current.get(key, 0.0), previous.get(key, 0.0)) for key in keys}


def _check_inputs(
    week: Sequence[SessionLoadInput],
    history: Sequence[SessionLoadInput],
    start: dt.date,
    end: dt.date,
) -> None:
    # these raise on purpose. if the API asked for the wrong dates I want it to crash, not hand back
    # quietly wrong numbers
    for session in week:
        if not start <= session.session_date <= end:
            raise ValueError(
                f"session {session.session_id} dated {session.session_date} is outside the "
                f"week {start}..{end}"
            )
    for session in history:
        if session.session_date >= start:
            raise ValueError(
                f"history session {session.session_id} dated {session.session_date} is not "
                f"before the week start {start}"
            )
    ids = [session.session_id for session in (*week, *history)]
    if len(set(ids)) != len(ids):
        raise ValueError("the same session_id appears more than once in the inputs")


def _sport_mix(week: Sequence[SessionLoadInput], total: float) -> list[SportShare]:
    if total <= 0:
        return []
    by_sport: dict[Sport, float] = defaultdict(float)
    for session in week:
        by_sport[session.sport] += _load_of(session)
    # share of the week's load per sport, biggest first
    return [
        SportShare(sport=sport, session_rpe_load=load, pct=load / total * 100.0)
        for sport, load in sorted(by_sport.items(), key=lambda item: (-item[1], item[0]))
    ]


def _serve_total_if_logged(sessions: Sequence[SessionLoadInput], week_start: dt.date) -> int | None:
    """Reported serves of the week starting `week_start`, or None when no session was logged in
    it (docs/LOAD_MODEL.md section 9.2; same "logged" rule as `_week_total_if_logged`)."""
    end = week_start + dt.timedelta(days=WEEK_DAYS - 1)
    in_week = [s for s in sessions if week_start <= s.session_date <= end]
    if not in_week:
        return None
    return sum(session.regional.serve_count for session in in_week)


def _serves(
    week: Sequence[SessionLoadInput], past: Sequence[SessionLoadInput], start: dt.date
) -> WeeklyServes:
    """Weekly reported serve totals and their deltas (docs/LOAD_MODEL.md section 9.2).

    A count (unit `serves`), not AU. Confidence is the count-weighted mean of the counted
    activities' parser confidence: each session's `serve_confidence` is already count-weighted
    within the session, so weighting it by the session's `serve_count` gives the same mean over
    all counted activities. Source is the least certain of the sessions' `serve_source`.
    """
    end = start + dt.timedelta(days=WEEK_DAYS - 1)
    per_day: dict[dt.date, int] = defaultdict(int)
    total = 0
    weighted_conf = 0.0
    conf_mass = 0
    sources: list[Source] = []
    for session in week:
        count = session.regional.serve_count
        # sessions without serves don't matter here
        if count <= 0:
            continue
        total += count
        per_day[session.session_date] += count
        if session.regional.serve_confidence is not None:
            weighted_conf += count * session.regional.serve_confidence
            conf_mass += count
        if session.regional.serve_source is not None:
            sources.append(session.regional.serve_source)

    previous = _serve_total_if_logged(past, start - dt.timedelta(days=WEEK_DAYS))
    # serve totals of the last 4 weeks, only the ones that were logged
    logged_totals = [
        week_total
        for k in range(1, COMPARISON_WEEKS + 1)
        if (week_total := _serve_total_if_logged(past, start - dt.timedelta(days=WEEK_DAYS * k)))
        is not None
    ]
    average = fmean(logged_totals) if logged_totals else None
    return WeeklyServes(
        total=total,
        by_day=[ServeDay(date=day, total=per_day[day]) for day in _days(start, end)],
        sessions=sum(1 for session in week if session.regional.serve_count > 0),
        change_vs_previous_week_pct=change_pct(
            float(total), None if previous is None else float(previous)
        ),
        change_vs_4_week_average_pct=change_pct(float(total), average),
        confidence=weighted_conf / conf_mass if total > 0 and conf_mass > 0 else None,
        source=(max(sources, key=SOURCE_CERTAINTY_ORDER.index) if total > 0 and sources else None),
    )


def _regions(
    week: Sequence[SessionLoadInput],
    start: dt.date,
    kb: KnowledgeBase,
    *,
    previous: dict[str, float] | None = None,
    previous_by_type: dict[str, dict[str, float]] | None = None,
    baseline: Sequence[dict[str, float]] = (),
    handedness: Handedness | None = None,
) -> list[RegionSummary]:
    """Per-region weekly totals with load-type, per-day and per-activity breakdowns, plus the
    region's comparison descriptors against `previous` and `baseline`.

    Everything is summed from the sessions' exposures (the region total, its load-type split,
    its daily totals and its contributors are four views of the same contributions), so they
    agree up to float rounding and contributor percentages sum to 100. `by_day` covers
    `start..start+6` gap-free (0.0 on days without exposure), aligned with `WeeklySummary.days`
    (docs/LOAD_MODEL.md section 6.12).

    `previous` is the previous week's per-region totals (None when that week has no logged
    day) and `baseline` the per-region totals of each logged week among the 4 before `start`,
    both from `_region_totals_if_logged`. The two deltas apply section 6.7's `change_pct` to
    the region's totals: a region absent from a logged baseline week counts as 0 there, so a
    previous total of 0 (or no logged week) gives null (docs/LOAD_MODEL.md section 6.9).
    Regions with exposure in the current week are listed, plus (engine 0.3.0) every region with
    a positive total in `previous` and no exposure this week, as a zero-total entry whose deltas
    are -100 % (section 6.9, "Regions that dropped to zero"); zero-total entries sort last.

    `side_split` (engine 0.3.0, section 8) is filled for the upper-limb regions when
    `handedness` is given, from the week's contributions only. `surface_adjusted` (engine
    0.3.1, section 6.9) is true when a contribution's activity has a stored surface multiplier
    other than 1.0 for that exposure's load type.

    `previous_by_type` (engine 0.3.2) is the previous week's per-region, per-load-type totals
    (None when that week has no logged day), from `_region_load_type_totals_if_logged`; it feeds
    `by_load_type_change_vs_previous_week_pct` through `load_type_changes`.
    """
    end = start + dt.timedelta(days=WEEK_DAYS - 1)
    value: dict[str, float] = defaultdict(float)
    weighted_conf: dict[str, float] = defaultdict(float)
    by_type: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_day: dict[str, dict[dt.date, float]] = defaultdict(lambda: defaultdict(float))
    sessions: dict[str, set[UUID]] = defaultdict(set)
    contrib_value: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    contrib_sessions: dict[str, dict[str, set[UUID]]] = defaultdict(lambda: defaultdict(set))
    ai_refs: set[str] = set()
    side_parts: dict[str, list[SidePart]] = defaultdict(list)
    surface_adjusted: set[str] = set()

    # one pass over the week that fills all the dicts together, so the different views can never
    # disagree
    for session in week:
        for region, parts in session_side_parts(session.regional).items():
            side_parts[region].extend(parts)
        multipliers = _surface_multipliers(session.regional)
        for exposure in session.regional.exposures:
            region = exposure.region_id
            # did the surface (clay/grass) change any contribution of this exposure?
            if any(
                multipliers.get(c.activity_index, {}).get(exposure.load_type, 1.0) != 1.0
                for c in exposure.contributions
            ):
                surface_adjusted.add(region)
            value[region] += exposure.value
            weighted_conf[region] += exposure.value * exposure.confidence
            by_type[region][exposure.load_type] += exposure.value
            by_day[region][session.session_date] += exposure.value
            sessions[region].add(session.session_id)
            for contribution in exposure.contributions:
                contrib_value[region][contribution.canonical_id] += contribution.value
                contrib_sessions[region][contribution.canonical_id].add(session.session_id)
                if contribution.provenance == "ai":
                    ai_refs.add(contribution.canonical_id)

    # this week vs last week and vs the 4-week average, for one body part
    def deltas(region: str, total: float) -> tuple[float | None, float | None]:
        # a body part that's missing from a logged week counts as 0 there
        previous_total = None if previous is None else previous.get(region, 0.0)
        baseline_totals = [week_totals.get(region, 0.0) for week_totals in baseline]
        four_week_average = fmean(baseline_totals) if baseline_totals else None
        return change_pct(total, previous_total), change_pct(total, four_week_average)

    def type_deltas(region: str, current: dict[str, float]) -> dict[str, float | None]:
        before = None if previous_by_type is None else previous_by_type.get(region, {})
        return load_type_changes(current, before)

    summaries: list[RegionSummary] = []
    for region, total in value.items():
        if total <= 0:
            continue  # nothing to show or to share out
        # who contributed, biggest first, as a % of the body part's total (adds up to 100)
        contributors = [
            Contributor(
                canonical_id=canonical_id,
                name=(
                    AI_CONTRIBUTOR_NAME
                    if canonical_id in ai_refs
                    else _activity_name(kb, canonical_id)
                ),
                provenance="ai" if canonical_id in ai_refs else "table",
                value=amount,
                pct=amount / total * 100.0,
                sessions=len(contrib_sessions[region][canonical_id]),
            )
            for canonical_id, amount in sorted(
                contrib_value[region].items(), key=lambda item: (-item[1], item[0])
            )
        ]
        vs_previous, vs_average = deltas(region, total)
        summaries.append(
            RegionSummary(
                region_id=region,
                name=_region_name(kb, region),
                total=total,
                confidence=weighted_conf[region] / total,
                change_vs_previous_week_pct=vs_previous,
                change_vs_4_week_average_pct=vs_average,
                by_load_type=dict(sorted(by_type[region].items())),
                by_load_type_change_vs_previous_week_pct=type_deltas(region, by_type[region]),
                top_contributors=contributors,
                sessions=len(sessions[region]),
                by_day=[
                    RegionDay(date=day, total=by_day[region][day]) for day in _days(start, end)
                ],
                side_split=(
                    side_split(side_parts[region], handedness)
                    if region in UPPER_LIMB_REGIONS
                    else None
                ),
                surface_adjusted=region in surface_adjusted,
            )
        )
    # body parts that had load last week and nothing this week still get a row, at -100%
    listed = {summary.region_id for summary in summaries}
    for region, previous_value in (previous or {}).items():
        if previous_value <= 0 or region in listed:
            continue
        vs_previous, vs_average = deltas(region, 0.0)
        summaries.append(
            RegionSummary(
                region_id=region,
                name=_region_name(kb, region),
                total=0.0,
                confidence=None,
                change_vs_previous_week_pct=vs_previous,
                change_vs_4_week_average_pct=vs_average,
                by_load_type={},
                by_load_type_change_vs_previous_week_pct=type_deltas(region, {}),
                top_contributors=[],
                sessions=0,
                by_day=[RegionDay(date=day, total=0.0) for day in _days(start, end)],
                side_split=None,
                surface_adjusted=False,
            )
        )
    # biggest first, the zeros end up last
    summaries.sort(key=lambda summary: (-summary.total, summary.region_id))
    return summaries


def _surface_multipliers(regional: RegionalLoadResult) -> dict[int, dict[str, float]]:
    """activity_index -> the stored surface multipliers (section 7.4) of the activities the
    modifier applied to; activities without factors or without multipliers are absent."""
    return {
        factor.activity_index: factor.surface_multipliers
        for factor in regional.activity_factors
        if factor.surface_multipliers is not None
    }


AI_CONTRIBUTOR_NAME = "Activity estimated by AI"
"""Name of a contributor whose exposure came from an AI profile. Fixed text: the athlete's own
words for the activity never reach an aggregated or shared payload."""


def _activity_name(kb: KnowledgeBase, canonical_id: str) -> str:
    """KB display name; falls back to the id for an activity the current KB no longer has."""
    definition = kb.activities.get(canonical_id)
    return definition.name if definition is not None else canonical_id


def _region_name(kb: KnowledgeBase, region_id: str) -> str:
    entry = kb.body_regions.get(region_id)
    return entry.name if entry is not None else region_id


def _sessions(week: Sequence[SessionLoadInput]) -> list[WeeklySessionRef]:
    """One reference per session of the week, in the caller's (already sorted) order.

    `unmapped` is the session's own count, so the counts sum to `len(WeeklySummary.unmapped)`.
    """
    return [
        WeeklySessionRef(
            session_id=session.session_id,
            session_date=session.session_date,
            sport=session.sport,
            session_rpe_load=session.session_rpe_load,
            confidence=session.confidence,
            source=session.source,
            stale=session.stale,
            unmapped=len(session.regional.unmapped),
            ai_estimated_activities=len(session.regional.ai_estimates),
        )
        for session in week
    ]


def _unmapped(week: Sequence[SessionLoadInput]) -> list[UnmappedActivityRef]:
    return [
        UnmappedActivityRef(
            session_id=session.session_id,
            session_date=session.session_date,
            activity_position=item.activity_index,
            name_raw=item.name_raw,
            reason=item.reason,
            reason_code=item.reason_code,
            ai_state=item.ai_state,
            ai_reason_code=item.ai_reason_code,
        )
        for session in week
        for item in sorted(session.regional.unmapped, key=lambda u: u.activity_index)
    ]


def _weekly_confidence(regions: Sequence[RegionSummary]) -> float | None:
    """Value-weighted mean of the region confidences over the region totals."""
    scored = [r for r in regions if r.confidence is not None]
    mass = sum(r.total for r in scored)
    if mass <= 0:
        return None
    return sum(r.total * r.confidence for r in scored if r.confidence is not None) / mass


def _weekly_source(week: Sequence[SessionLoadInput]) -> Source | None:
    """The least certain source among the week's session estimates, ordered
    reported < wearable < video < ai_estimated (docs/LOAD_MODEL.md section 6.3); None for a
    week without sessions. Only the week's own sessions count: history never influences it."""
    if not week:
        return None
    return max((session.source for session in week), key=SOURCE_CERTAINTY_ORDER.index)


def weekly_summary(
    sessions_in_week: Sequence[SessionLoadInput],
    start: dt.date,
    *,
    history: Sequence[SessionLoadInput] = (),
    kb: KnowledgeBase,
    kb_version: str,
    engine_version: str,
    handedness: Handedness | None = None,
    rest_dates: Collection[dt.date] = (),
    today: dt.date | None = None,
) -> WeeklySummary:
    """Aggregate one week (start..start+6) of per-session estimates. See LOAD_MODEL.md section 6.

    `sessions_in_week` must all fall inside the week; `history` holds the athlete's sessions
    dated before `start` (any amount) and feeds only the EWMA values and the week-over-week
    comparisons. Both are validated (ValueError) rather than silently filtered so that a
    mis-queried caller cannot produce quietly wrong numbers.

    `rest_dates` (the days the athlete marked as rest, any range) and `today` (in the athlete's
    timezone) feed only the rolling averages (engine 0.8.0, section 6.6): a rest day is fed as
    0, a not-logged day is skipped, and no day after `today` is fed. Without them only days with
    a session-RPE load are fed.

    `handedness` (the athlete's, not stored in any estimate) switches on the upper-limb
    `side_split` of section 8 and names the dominant side; None leaves every split null.
    """
    end = start + dt.timedelta(days=WEEK_DAYS - 1)
    # sort both so the order they come in never changes the result
    week = sorted(sessions_in_week, key=_session_key)
    past = sorted(history, key=_session_key)
    _check_inputs(week, past, start, end)

    days = daily_totals(week, start)
    loads = [day.session_rpe_load for day in days]
    total = float(sum(loads))
    days_logged = sum(1 for day in days if day.logged)

    # engine 0.8.0 (section 6.6): the averages advance only on fed days. The series starts at
    # the earliest session or rest mark; days before it do not exist for the average.
    ewma_7: float | None = None
    ewma_28: float | None = None
    ewma_days_fed = 0
    # the series starts at the first session or rest mark I know about
    candidates = [s.session_date for s in (*past, *week)]
    candidates.extend(day for day in rest_dates if day <= end)
    if candidates:
        series = fed_daily_series(
            [*past, *week], min(candidates), end, rest_dates=rest_dates, today=today
        )
        ewma_days_fed = sum(1 for value in series if value is not None)
        # a short one (7 days) and a long one (28 days). I never divide one by the other
        ewma_7 = ewma_skipping(series, EWMA_ACUTE_DAYS)[-1]
        ewma_28 = ewma_skipping(series, EWMA_CHRONIC_DAYS)[-1]

    previous_total = _week_total_if_logged(past, start - dt.timedelta(days=WEEK_DAYS))
    # engine 0.3.2: a logged week whose session-RPE total is 0 (sessions without duration or
    # RPE) is missing data, not rest, so it is excluded from the 4-week mean (LOAD_MODEL 6.7);
    # the previous-week delta is already null for it through change_pct's 0 rule.
    baseline_week_totals = [
        week_total
        for k in range(1, COMPARISON_WEEKS + 1)
        if (week_total := _week_total_if_logged(past, start - dt.timedelta(days=WEEK_DAYS * k)))
        is not None
        and week_total > 0
    ]
    four_week_average = fmean(baseline_week_totals) if baseline_week_totals else None

    # the same windows and "logged" rule, per region (docs/LOAD_MODEL.md section 6.9)
    previous_regions = _region_totals_if_logged(past, start - dt.timedelta(days=WEEK_DAYS))
    baseline_regions = [
        totals
        for k in range(1, COMPARISON_WEEKS + 1)
        if (totals := _region_totals_if_logged(past, start - dt.timedelta(days=WEEK_DAYS * k)))
        is not None
    ]
    previous_region_types = _region_load_type_totals_if_logged(
        past, start - dt.timedelta(days=WEEK_DAYS)
    )
    regions = _regions(
        week,
        start,
        kb,
        previous=previous_regions,
        previous_by_type=previous_region_types,
        baseline=baseline_regions,
        handedness=handedness,
    )

    return WeeklySummary(
        start=start,
        end=end,
        days=days,
        total_session_rpe_load=total,
        days_logged=days_logged,
        completeness=days_logged / WEEK_DAYS,
        monotony=weekly_monotony(loads),
        strain=weekly_strain(loads),
        ewma_7=ewma_7,
        ewma_28=ewma_28,
        change_vs_previous_week_pct=change_pct(total, previous_total),
        change_vs_4_week_average_pct=change_pct(total, four_week_average),
        sport_mix=_sport_mix(week, total),
        regions=regions,
        sessions=_sessions(week),
        unmapped=_unmapped(week),
        stale_estimates=sum(1 for session in week if session.stale),
        kb_version=kb_version,
        engine_version=engine_version,
        confidence=_weekly_confidence(regions),
        source=_weekly_source(week),
        serves=_serves(week, past, start),
        surface_adjusted=any(region.surface_adjusted for region in regions),
        ewma_settling_days=EWMA_SETTLING_DAYS,
        ewma_days_fed=ewma_days_fed,
    )
