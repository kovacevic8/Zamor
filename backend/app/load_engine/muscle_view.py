"""The muscle view: per region, the `muscular` exposure only (engine 0.8.0, docs/LOAD_MODEL.md
section 6.17).

Pure functions: no I/O, clock or database. Every value is read from the stored exposures of
load type `muscular`; nothing is recomputed and no exposure changes. Joint, tendon, impact,
deceleration and neuromuscular exposure are left out on purpose: the expert-set weights for
those were never an estimate of what a tendon, joint or bone received
(docs/research/medical-biomechanics-review.md 3.1). `whole_body` is never part of the view.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from app.knowledge.models import KnowledgeBase
from app.load_engine.aggregate import (
    COMPARISON_WEEKS,
    SOURCE_CERTAINTY_ORDER,
    WEEK_DAYS,
    WHOLE_BODY_REGION,
)
from app.schemas.common import Source
from app.schemas.load import (
    MUSCLE_LOAD_TYPE,
    MuscleReference,
    MuscleRegion,
    MuscleView,
    RegionalLoadResult,
    RegionDay,
    SessionLoadInput,
    SessionMuscleRegion,
    SessionMuscleView,
)


def muscular_totals(results: Sequence[RegionalLoadResult]) -> dict[str, float]:
    """region_id -> sum of the `muscular` exposures over `results` (`whole_body` left out)."""
    totals: dict[str, float] = defaultdict(float)
    for regional in results:
        for exposure in regional.exposures:
            # muscle load only. whole_body isn't a muscle group so it's left out
            if exposure.load_type == MUSCLE_LOAD_TYPE and exposure.region_id != WHOLE_BODY_REGION:
                totals[exposure.region_id] += exposure.value
    return dict(totals)


def muscle_reference(
    week: Sequence[SessionLoadInput], history: Sequence[SessionLoadInput], start: dt.date
) -> MuscleReference:
    """What muscle-view levels are scaled against: the largest weekly (and single-day) muscular
    value of any single region in the week starting `start` and in those of the
    `COMPARISON_WEEKS` weeks before it that have a logged session. Built like
    `regional_reference` (section 6.15), from muscular exposures only, so it is the view's own
    reference and never the all-types one. `weeks` counts the earlier logged weeks used."""
    # this week plus up to 4 earlier weeks, but only the weeks I actually logged in
    windows: list[Sequence[SessionLoadInput]] = [week]
    logged_weeks = 0
    for k in range(1, COMPARISON_WEEKS + 1):
        first = start - dt.timedelta(days=WEEK_DAYS * k)
        last = first + dt.timedelta(days=WEEK_DAYS - 1)
        in_week = [s for s in history if first <= s.session_date <= last]
        # an empty week doesn't count, otherwise a week I forgot would shrink the scale
        if in_week:
            logged_weeks += 1
            windows.append(in_week)
    # now find the biggest value any one body part reached, per week and per single day
    region = 0.0
    region_day = 0.0
    for sessions in windows:
        totals = muscular_totals([s.regional for s in sessions])
        region = max(region, max(totals.values(), default=0.0))
        # group the sessions by day
        by_date: dict[dt.date, list[RegionalLoadResult]] = defaultdict(list)
        for session in sessions:
            by_date[session.session_date].append(session.regional)
        for results in by_date.values():
            region_day = max(region_day, max(muscular_totals(results).values(), default=0.0))
    return MuscleReference(weeks=logged_weeks, region=region, region_day=region_day)


def _region_name(kb: KnowledgeBase, region_id: str) -> str:
    entry = kb.body_regions.get(region_id)
    return entry.name if entry is not None else region_id


def _view(
    parts: Sequence[tuple[UUID | None, dt.date | None, RegionalLoadResult]],
    kb: KnowledgeBase,
    *,
    reference: MuscleReference | None,
    source: Source | None,
    week_start: dt.date | None,
) -> MuscleView | SessionMuscleView:
    value: dict[str, float] = defaultdict(float)
    weighted: dict[str, float] = defaultdict(float)
    sessions: dict[str, set[UUID | None]] = defaultdict(set)
    by_day: dict[str, dict[dt.date, float]] = defaultdict(lambda: defaultdict(float))
    for session_id, day, regional in parts:
        for exposure in regional.exposures:
            # same filter as in muscular_totals
            if exposure.load_type != MUSCLE_LOAD_TYPE or exposure.region_id == WHOLE_BODY_REGION:
                continue
            value[exposure.region_id] += exposure.value
            # value times confidence, so I can do a weighted average after
            weighted[exposure.region_id] += exposure.value * exposure.confidence
            sessions[exposure.region_id].add(session_id)
            if day is not None:
                by_day[exposure.region_id][day] += exposure.value
    # one row per body part that has load. confidence is that weighted average
    rows = [
        SessionMuscleRegion(
            region_id=region_id,
            name=_region_name(kb, region_id),
            value=total,
            confidence=min(weighted[region_id] / total, 1.0),
            sessions=len(sessions[region_id]),
        )
        for region_id, total in value.items()
        if total > 0
    ]
    # biggest first, id breaks ties so the order never changes
    rows.sort(key=lambda region: (-region.value, region.region_id))
    mass = sum(region.value for region in rows)
    # overall confidence, weighted by value again
    confidence = min(sum(r.value * r.confidence for r in rows) / mass, 1.0) if mass > 0 else None
    # no week start means this is one session, so there's no day-by-day part
    if week_start is None:
        return SessionMuscleView(
            regions=rows,
            reference=reference,
            confidence=confidence,
            source=source if rows else None,
        )
    # for a week I also fill in all 7 days (0 on the days with nothing)
    return MuscleView(
        regions=[
            MuscleRegion(
                **row.model_dump(),
                by_day=[
                    RegionDay(
                        date=week_start + dt.timedelta(days=offset),
                        total=by_day[row.region_id][week_start + dt.timedelta(days=offset)],
                    )
                    for offset in range(WEEK_DAYS)
                ],
            )
            for row in rows
        ],
        reference=reference,
        confidence=confidence,
        source=source if rows else None,
    )


def weekly_muscle_view(
    week: Sequence[SessionLoadInput],
    history: Sequence[SessionLoadInput],
    start: dt.date,
    kb: KnowledgeBase,
) -> MuscleView:
    """The week's muscle view: one row per region with muscular exposure this week (value
    desc, then id), each with its 7 daily values, and the view's own reference. `source` is
    the least certain source among the week's sessions; `confidence` the value-weighted mean of
    the rows' confidences."""
    ordered = sorted(week, key=lambda s: (s.session_date, s.session_id))
    # the week is only as certain as its least certain session
    source = max((s.source for s in ordered), key=SOURCE_CERTAINTY_ORDER.index) if ordered else None
    view = _view(
        [(s.session_id, s.session_date, s.regional) for s in ordered],
        kb,
        reference=muscle_reference(week, history, start),
        source=source,
        week_start=start,
    )
    # this just tells mypy which of the two types came back
    assert not isinstance(view, SessionMuscleView)
    return view


def session_muscle_view(
    regional: RegionalLoadResult,
    kb: KnowledgeBase,
    *,
    source: Source,
    reference: MuscleReference | None,
) -> SessionMuscleView:
    """One session's muscle view: its muscular exposures per region, with the reference of the
    week that holds the session (passed in; None when that week cannot be read)."""
    # same code as the weekly one, with one session and no days
    view = _view([(None, None, regional)], kb, reference=reference, source=source, week_start=None)
    assert isinstance(view, SessionMuscleView)
    return view
