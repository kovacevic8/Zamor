"""Stored load estimates and the load endpoints' services (docs/API.md "Load endpoints",
docs/LOAD_MODEL.md, docs/DATA_MODEL.md "Phase 2").

Every number comes from the deterministic `app.load_engine` package; this module only turns
rows into engine inputs and engine outputs into rows. An estimate is a pure function of the
session, the knowledge base and the engine version, so it is recomputed after every session
write (`store_estimate`, wired through `app.services.sessions.on_session_changed`) and lazily on
first read for sessions saved before Phase 2 (`ensure_estimate`). A stored row whose
`kb_version` or `engine_version` differs from the current ones is reported as `stale`; reads
never recompute a stale row silently, `recompute` does.

Every query is filtered by the calling athlete's id (a session owned by someone else is a 404,
never a 403). Log lines carry ids, counts and versions only, never athlete text.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.api import errors
from app.db.base import utcnow
from app.db.models import ACTIVITY_FIELD_ORDER, Athlete, LoadEstimateRow, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    COMPARISON_WEEKS,
    estimate_source,
    is_stale,
    session_estimate_confidence,
    weekly_summary,
)
from app.load_engine.explain import FORMULA_TEXT, explain_activities
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_confidence, session_rpe_load
from app.load_engine.side import side_split_for_session
from app.schemas.common import Handedness, Source, Sport, Surface
from app.schemas.load import (
    KBActivitiesResponse,
    KBActivityOut,
    KBMovementPattern,
    KBRegionWeight,
    LoadEstimate,
    PreviousWeek,
    PreviousWeekRegion,
    RecomputeResponse,
    RegionalLoadResult,
    SessionLoadExplanation,
    SessionLoadInput,
    WeeklySessionRef,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedActivity, ParsedSession

logger = logging.getLogger(__name__)

WEEK_DAYS = 7


# --- session row -> engine input -------------------------------------------------------------


def to_parsed_session(session: TrainingSession) -> ParsedSession:
    """The stored session as the `ParsedSession` the engine consumes.

    Activities come back in `position` order with every `ParsedActivity` field (including
    `confidence`, `source` and `assumptions`); `clarification` is never stored, so it is None.
    """
    activities = sorted(session.activities, key=lambda activity: activity.position)
    return ParsedSession(
        sport=Sport(session.sport),
        session_date=session.session_date,
        duration_min=session.duration_min,
        session_rpe=session.session_rpe,
        surface=Surface(session.surface) if session.surface is not None else None,
        activities=[
            ParsedActivity.model_validate(
                {field: getattr(activity, field) for field in ACTIVITY_FIELD_ORDER}
            )
            for activity in activities
        ],
        clarification=None,
        overall_confidence=session.overall_confidence,
        notes=session.notes,
    )


def compute_estimate(
    session: TrainingSession, kb: KnowledgeBase, *, now: datetime | None = None
) -> LoadEstimate:
    """Compute the session's estimate from scratch. Pure apart from `computed_at`.

    `session_rpe_load` = `duration_min x session_rpe` (None when either is missing);
    `regional` = the engine's regional exposure; `confidence` = the value-weighted mean of the
    exposure confidences; `source` = the least certain source among the session and its
    activities. The result carries the current `kb_version` / `engine_version` and is by
    definition not stale.
    """
    parsed = to_parsed_session(session)
    regional = compute_regional_exposure(parsed, kb)
    srpe = (
        session_rpe_load(parsed.duration_min, parsed.session_rpe)
        if parsed.duration_min is not None and parsed.session_rpe is not None
        else None
    )
    return LoadEstimate(
        session_id=session.id,
        session_date=session.session_date,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        session_rpe_load=srpe,
        session_rpe_confidence=session_rpe_confidence(parsed),
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=estimate_source(
            [activity.source for activity in parsed.activities], Source(session.source)
        ),
        computed_at=now if now is not None else utcnow(),
        stale=False,
    )


# --- rows ------------------------------------------------------------------------------------


def _apply_estimate(
    session: TrainingSession, kb: KnowledgeBase, *, now: datetime | None
) -> LoadEstimateRow:
    """Compute the estimate and write it onto the session's single row (creating it); no commit."""
    estimate = compute_estimate(session, kb, now=now)
    row = session.load_estimate
    if row is None:
        row = LoadEstimateRow(session_id=session.id, athlete_id=session.athlete_id)
        session.load_estimate = row
    row.kb_version = estimate.kb_version
    row.engine_version = estimate.engine_version
    row.session_rpe_load = estimate.session_rpe_load
    row.regional = estimate.regional.model_dump(mode="json")
    row.confidence = estimate.confidence
    row.source = estimate.source.value
    row.computed_at = estimate.computed_at
    logger.info(
        "load estimate computed athlete_id=%s session_id=%s kb_version=%s engine_version=%s "
        "mapped=%d unmapped=%d",
        session.athlete_id,
        session.id,
        estimate.kb_version,
        estimate.engine_version,
        len(estimate.regional.activity_factors),
        len(estimate.regional.unmapped),
    )
    return row


def store_estimate(
    db: Session, session: TrainingSession, kb: KnowledgeBase, *, now: datetime | None = None
) -> LoadEstimateRow:
    """Compute the session's estimate and upsert its `load_estimates` row. Commits."""
    row = _apply_estimate(session, kb, now=now)
    db.commit()
    return row


def ensure_estimate(db: Session, session: TrainingSession, kb: KnowledgeBase) -> LoadEstimateRow:
    """The session's stored row, computed and stored first when there is none.

    Sessions saved before Phase 2 get their estimate on first read. A stale row is returned
    as is (the caller reports `stale`); only `recompute` replaces stale rows.
    """
    row = session.load_estimate
    if row is None:
        row = store_estimate(db, session, kb)
    return row


def row_to_estimate(
    row: LoadEstimateRow, session: TrainingSession, kb: KnowledgeBase
) -> LoadEstimate:
    """A stored row as the API's `LoadEstimate`, with `stale` judged against the current
    knowledge base and engine versions.

    `session_rpe_confidence` is not a column: it is the pure engine function
    `session_rpe_confidence` of the stored session (its parse `overall_confidence` when duration
    and session RPE are both present, else null; LOAD_MODEL.md section 6.3), computed at read so
    every stored estimate exposes it. The row is rewritten on every session write, so the
    session and the row describe the same inputs.
    """
    return LoadEstimate(
        session_id=row.session_id,
        session_date=session.session_date,
        kb_version=row.kb_version,
        engine_version=row.engine_version,
        session_rpe_load=row.session_rpe_load,
        session_rpe_confidence=session_rpe_confidence(to_parsed_session(session)),
        regional=RegionalLoadResult.model_validate(row.regional),
        confidence=row.confidence,
        source=Source(row.source),
        computed_at=row.computed_at,
        stale=is_stale(row.kb_version, row.engine_version, kb.version, ENGINE_VERSION),
    )


def _to_input(
    session: TrainingSession, row: LoadEstimateRow, kb: KnowledgeBase
) -> SessionLoadInput:
    estimate = row_to_estimate(row, session, kb)
    return SessionLoadInput(
        session_id=session.id,
        session_date=session.session_date,
        sport=Sport(session.sport),
        session_rpe_load=estimate.session_rpe_load,
        regional=estimate.regional,
        confidence=estimate.confidence,
        source=estimate.source,
        stale=estimate.stale,
    )


def _owned_sessions_query(athlete: Athlete) -> Select[TrainingSession]:
    return (
        select(TrainingSession)
        .where(TrainingSession.athlete_id == athlete.id)
        .options(
            selectinload(TrainingSession.activities),
            selectinload(TrainingSession.load_estimate),
        )
        .order_by(TrainingSession.session_date, TrainingSession.id)
    )


def athlete_handedness(athlete: Athlete) -> Handedness | None:
    """The athlete's handedness as the engine input of LOAD_MODEL.md section 8 (None if unset).

    Not stored in any estimate: it only names the dominant side and switches the split on, so
    changing it never makes an estimate stale.
    """
    return Handedness(athlete.handedness) if athlete.handedness is not None else None


# --- endpoints' services -----------------------------------------------------------------------


FULL_HISTORY_DAYS = WEEK_DAYS * (COMPARISON_WEEKS + 1)
"""Days before a week's `start` read in full for `GET /load/weekly` (hardening H3).

`weekly_summary` looks back at most `WEEK_DAYS * COMPARISON_WEEKS` = 28 days for everything
except the EWMA: the previous-week and 4-week-average deltas (total, per region, per load
type) and the serve deltas use the windows starting `start - 7k`, k = 1..4 (docs/LOAD_MODEL.md
sections 6.7, 6.9, 9.2); monotony, strain, sport mix, side split, completeness and the weekly
confidence and source use the week only. One extra week is the margin: 35 days."""


@dataclass(frozen=True)
class _StoredScalars:
    """The scalar columns of a stored estimate that an EWMA-only input needs (no JSON)."""

    session_rpe_load: float | None
    kb_version: str
    engine_version: str
    confidence: float | None
    source: str

    @classmethod
    def of(cls, row: LoadEstimateRow) -> "_StoredScalars":
        return cls(row.session_rpe_load, row.kb_version, row.engine_version, row.confidence,
                   row.source)  # fmt: skip


def _ewma_only_input(
    session_id: uuid.UUID,
    session_date: date,
    sport: str,
    stored: _StoredScalars,
    kb: KnowledgeBase,
) -> SessionLoadInput:
    """A history session older than `FULL_HISTORY_DAYS` as the engine sees it: only its date
    and stored session-RPE load reach the output (the EWMA series of LOAD_MODEL.md section 6.6,
    seeded at the athlete's earliest logged day). Its exposures are left empty because no
    comparison window reaches that far; the stored confidence, source and staleness are kept.
    """
    return SessionLoadInput(
        session_id=session_id,
        session_date=session_date,
        sport=Sport(sport),
        session_rpe_load=stored.session_rpe_load,
        regional=RegionalLoadResult(
            kb_version=stored.kb_version, exposures=[], region_totals={}, unmapped=[]
        ),
        confidence=stored.confidence,
        source=Source(stored.source),
        stale=is_stale(stored.kb_version, stored.engine_version, kb.version, ENGINE_VERSION),
    )


def _older_history(
    db: Session, athlete: Athlete, before: date, kb: KnowledgeBase
) -> tuple[list[SessionLoadInput], int]:
    """The athlete's sessions dated before `before` as EWMA-only inputs (`_ewma_only_input`),
    reading only the session's id, date and sport and its stored row's scalar columns (no
    activities, no regional JSON). A session without a stored row gets one first, exactly as on
    the full path. Returns the inputs and the number of rows computed (not yet committed)."""
    rows = db.execute(
        select(
            TrainingSession.id,
            TrainingSession.session_date,
            TrainingSession.sport,
            LoadEstimateRow.id,
            LoadEstimateRow.session_rpe_load,
            LoadEstimateRow.kb_version,
            LoadEstimateRow.engine_version,
            LoadEstimateRow.confidence,
            LoadEstimateRow.source,
        )
        .outerjoin(
            LoadEstimateRow,
            (LoadEstimateRow.session_id == TrainingSession.id)
            & (LoadEstimateRow.athlete_id == athlete.id),
        )
        .where(TrainingSession.athlete_id == athlete.id, TrainingSession.session_date < before)
    ).all()
    missing = [row[0] for row in rows if row[3] is None]
    computed: dict[uuid.UUID, _StoredScalars] = {}
    if missing:
        for session in db.scalars(
            _owned_sessions_query(athlete).where(TrainingSession.id.in_(missing))
        ):
            computed[session.id] = _StoredScalars.of(_apply_estimate(session, kb, now=None))
    inputs: list[SessionLoadInput] = []
    for session_id, session_date, sport, row_id, srpe, kb_version, engine, conf, source in rows:
        stored = (
            computed[session_id]
            if row_id is None
            else _StoredScalars(srpe, kb_version, engine, conf, source)
        )
        inputs.append(_ewma_only_input(session_id, session_date, sport, stored, kb))
    return inputs, len(computed)


def _with_canonical_ids(
    refs: list[WeeklySessionRef], week: list[SessionLoadInput]
) -> list[WeeklySessionRef]:
    """Each session reference with the knowledge-base activity ids that contributed exposure in
    that session (the ids `Contributor.canonical_id` names), sorted. No load is computed here."""
    ids = {
        session.session_id: sorted(
            {
                contribution.canonical_id
                for exposure in session.regional.exposures
                for contribution in exposure.contributions
            }
        )
        for session in week
    }
    return [ref.model_copy(update={"canonical_ids": ids.get(ref.session_id, [])}) for ref in refs]


def _previous_week(
    history: list[SessionLoadInput],
    start: date,
    kb: KnowledgeBase,
    handedness: Handedness | None,
) -> PreviousWeek | None:
    """The week `start - 7 .. start - 1` aggregated by the engine (`weekly_summary` over that
    week's sessions, no history: only its totals are kept), for the "vs last week" UI.
    `history` already holds every session of that week in full (`FULL_HISTORY_DAYS`). None only
    at the first accepted starts, where that week's own comparison windows would reach before
    `date.min` (year 1)."""
    if (start - date.min).days < FULL_HISTORY_DAYS:
        return None
    previous_start = start - timedelta(days=WEEK_DAYS)
    in_week = [s for s in history if previous_start <= s.session_date < start]
    summary = weekly_summary(
        in_week,
        previous_start,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=handedness,
    )
    return PreviousWeek(
        start=summary.start,
        end=summary.end,
        logged=bool(in_week),
        total_session_rpe_load=summary.total_session_rpe_load,
        days_logged=summary.days_logged,
        sessions=len(summary.sessions),
        regions=[
            PreviousWeekRegion(
                region_id=region.region_id,
                name=region.name,
                total=region.total,
                by_load_type=region.by_load_type,
            )
            for region in summary.regions
        ],
        confidence=summary.confidence,
        source=summary.source,
    )


def weekly(db: Session, athlete: Athlete, start: date, kb: KnowledgeBase) -> WeeklySummary:
    """`GET /load/weekly`: the athlete's week `start..start+6` aggregated by the engine.

    The week's sessions are the inputs; every session of the athlete dated before `start` is
    the history (EWMA and the week-over-week descriptors). Missing rows are computed and stored
    first; stale rows are used as they are and counted in `stale_estimates`.

    Bounded reads (hardening H3): sessions dated in the `FULL_HISTORY_DAYS` before `start` are
    read in full (activities and stored exposures); older ones only as EWMA-only inputs
    (`_older_history`). The EWMA is seeded at the earliest logged day, so every session still
    counts there and the summary is identical to the one built from full history
    (`tests/test_load_weekly_window.py` compares both).
    """
    end = start + timedelta(days=WEEK_DAYS - 1)
    window_first = start - timedelta(days=min(FULL_HISTORY_DAYS, (start - date.min).days))
    sessions = list(
        db.scalars(
            _owned_sessions_query(athlete).where(
                TrainingSession.session_date >= window_first, TrainingSession.session_date <= end
            )
        )
    )
    week: list[SessionLoadInput] = []
    history, computed = _older_history(db, athlete, window_first, kb)
    for session in sessions:
        row = session.load_estimate
        if row is None:  # saved before Phase 2 (or the hook was skipped): compute on first read
            row = _apply_estimate(session, kb, now=None)
            computed += 1
        (week if session.session_date >= start else history).append(_to_input(session, row, kb))
    if computed:
        db.commit()
    summary = weekly_summary(
        week,
        start,
        history=history,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=athlete_handedness(athlete),
    )
    summary = summary.model_copy(
        update={
            "sessions": _with_canonical_ids(summary.sessions, week),
            "previous_week": _previous_week(history, start, kb, athlete_handedness(athlete)),
        }
    )
    logger.info(
        "weekly load athlete_id=%s start=%s sessions=%d history=%d computed=%d stale=%d",
        athlete.id,
        start,
        len(week),
        len(history),
        computed,
        summary.stale_estimates,
    )
    return summary


def session_load_inputs(
    db: Session, athlete: Athlete, first: date, last: date, kb: KnowledgeBase
) -> list[SessionLoadInput]:
    """The athlete's sessions dated `first..last` as engine inputs (Phase 6 analyses and the Ask
    Zamor fact pack). Missing rows are computed and stored first, as in `weekly`; stale rows are
    used as they are."""
    sessions = list(
        db.scalars(
            _owned_sessions_query(athlete).where(
                TrainingSession.session_date >= first, TrainingSession.session_date <= last
            )
        )
    )
    inputs: list[SessionLoadInput] = []
    computed = 0
    for session in sessions:
        row = session.load_estimate
        if row is None:
            row = _apply_estimate(session, kb, now=None)
            computed += 1
        inputs.append(_to_input(session, row, kb))
    if computed:
        db.commit()
    return inputs


def _owned_session_estimate(
    db: Session, athlete: Athlete, session_id: uuid.UUID, kb: KnowledgeBase
) -> tuple[TrainingSession, LoadEstimate]:
    session = db.scalar(_owned_sessions_query(athlete).where(TrainingSession.id == session_id))
    if session is None:
        raise errors.not_found()
    row = ensure_estimate(db, session, kb)
    return session, row_to_estimate(row, session, kb)


def session_estimate(
    db: Session, athlete: Athlete, session_id: uuid.UUID, kb: KnowledgeBase
) -> LoadEstimate:
    """The stored estimate of the athlete's session (computed and stored first when missing;
    a stale row is returned as is with `stale` true), or 404."""
    return _owned_session_estimate(db, athlete, session_id, kb)[1]


def explain(
    db: Session, athlete: Athlete, session_id: uuid.UUID, kb: KnowledgeBase
) -> SessionLoadExplanation:
    """`GET /load/sessions/{id}`: the stored estimate plus one explanation row per activity."""
    session, estimate = _owned_session_estimate(db, athlete, session_id, kb)
    return SessionLoadExplanation(
        estimate=estimate,
        activities=explain_activities(to_parsed_session(session), estimate.regional, kb),
        formula=FORMULA_TEXT,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        side_split=side_split_for_session(estimate.regional, athlete_handedness(athlete)),
    )


def recompute(
    db: Session,
    athlete: Athlete,
    kb: KnowledgeBase,
    *,
    force: bool = False,
    now: datetime | None = None,
) -> RecomputeResponse:
    """`POST /load/recompute`: recompute the athlete's stale rows (every row with `force`).

    Sessions without a row get one. `skipped` counts the rows left untouched. One commit.
    """
    sessions = list(db.scalars(_owned_sessions_query(athlete)))
    recomputed = 0
    skipped = 0
    for session in sessions:
        row = session.load_estimate
        if (
            row is None
            or force
            or is_stale(row.kb_version, row.engine_version, kb.version, ENGINE_VERSION)
        ):
            _apply_estimate(session, kb, now=now)
            recomputed += 1
        else:
            skipped += 1
    if recomputed:
        db.commit()
    logger.info(
        "load recompute athlete_id=%s force=%s recomputed=%d skipped=%d kb_version=%s "
        "engine_version=%s",
        athlete.id,
        force,
        recomputed,
        skipped,
        kb.version,
        ENGINE_VERSION,
    )
    return RecomputeResponse(
        recomputed=recomputed,
        skipped=skipped,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
    )


def _humanise_id(identifier: str) -> str:
    """`lateral_push_off` -> `Lateral push off`; the fallback for a vocabulary entry without a
    name (the loader cross-validates ids, so this is defensive)."""
    return identifier.replace("_", " ").strip().capitalize()


def _kb_movement_patterns(kb: KnowledgeBase, pattern_ids: list[str]) -> list[KBMovementPattern]:
    """The entry's movement patterns in knowledge-base order, named from the vocabulary."""
    patterns: list[KBMovementPattern] = []
    for pattern_id in pattern_ids:
        entry = kb.movement_patterns.get(pattern_id)
        name = entry.name if entry is not None else _humanise_id(pattern_id)
        patterns.append(KBMovementPattern(id=pattern_id, name=name))
    return patterns


def _kb_region_weights(
    kb: KnowledgeBase, regions: dict[str, dict[str, float]]
) -> list[KBRegionWeight]:
    """One entry per region the activity loads (incl. `whole_body`): `weight` is the maximum of
    the per-load-type weights rounded to 2 decimals; sorted by weight desc then region id."""
    weights: list[KBRegionWeight] = []
    for region_id, by_load_type in regions.items():
        entry = kb.body_regions.get(region_id)
        name = entry.name if entry is not None else _humanise_id(region_id)
        weight = round(max(by_load_type.values()), 2) if by_load_type else 0.0
        weights.append(KBRegionWeight(region_id=region_id, name=name, weight=weight))
    weights.sort(key=lambda item: (-item.weight, item.region_id))
    return weights


def list_kb_activities(kb: KnowledgeBase) -> KBActivitiesResponse:
    """`GET /kb/activities`: every knowledge-base activity, sorted by name then id, for the
    "help us understand this drill" picker and the parse-review chips (movement patterns and
    the strongest relative weight per region; per-load-type weights, aliases and evidence stay
    server-side)."""
    items = [
        KBActivityOut(
            id=definition.id,
            name=definition.name,
            sport=definition.sport,
            kind=definition.kind,
            base_unit=definition.base_unit,
            movement_patterns=_kb_movement_patterns(kb, definition.movement_patterns),
            regions=_kb_region_weights(kb, definition.regions),
        )
        for definition in sorted(kb.activities.values(), key=lambda d: (d.name, d.id))
    ]
    return KBActivitiesResponse(kb_version=kb.version, items=items)
