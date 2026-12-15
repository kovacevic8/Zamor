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
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.api import errors
from app.core.config import get_settings
from app.db.base import utcnow
from app.db.models import ACTIVITY_FIELD_ORDER, Athlete, LoadEstimateRow, Match, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    COMPARISON_WEEKS,
    baseline_week_counts,
    estimate_source,
    is_stale,
    regional_reference,
    session_estimate_confidence,
    weekly_summary,
)
from app.load_engine.coverage import BASELINE_DAYS, day_state, week_coverage
from app.load_engine.explain import AI_FORMULA_TEXT, FORMULA_TEXT, explain_activities
from app.load_engine.logged import LoggedSession
from app.load_engine.muscle_view import session_muscle_view, weekly_muscle_view
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_confidence, session_rpe_load
from app.load_engine.session_types import by_session_type, hard_days
from app.load_engine.side import side_split_for_session
from app.load_engine.sites import weekly_sites
from app.load_engine.strength_dose import weekly_strength
from app.load_engine.structures import structure_reference, weekly_structures
from app.load_engine.tennis_counts import TennisSession, weekly_tennis_counts
from app.parser.estimator.client import EstimatorClient
from app.schemas.common import Handedness, Source, Sport, Surface
from app.schemas.load import (
    KBActivitiesResponse,
    KBActivityOut,
    KBMovementPattern,
    KBRegionWeight,
    KBStructureOut,
    KBStructuresResponse,
    LoadEstimate,
    PreviousWeek,
    PreviousWeekRegion,
    RecomputeResponse,
    RegionalLoadResult,
    SessionLoadExplanation,
    SessionLoadInput,
    WeeklySessionRef,
    WeeklySummary,
    WeeklyTennisCounts,
)
from app.schemas.parsed_session import ParsedActivity, ParsedSession
from app.services import ai_estimates
from app.services import rest_days as rest_day_service
from app.services.auth import today_in_timezone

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


def current_estimator_version() -> str:
    """What a stored row's `estimator_version` is compared with (LOAD_MODEL.md section 14.9):
    the estimator's rulebook, prompt and schema versions while `AI_ESTIMATE_POLICY` is
    `unmatched`, and `off` otherwise, so that switching the policy off marks every row with AI
    parts stale (Recompute then rebuilds it from the table alone). Rows without AI parts carry
    no estimator version and are never stale through it."""
    return ai_estimates.estimator_version() if ai_estimates.policy_enabled() else "off"


def _row_is_stale(
    kb_version: str, engine_version: str, estimator_version: str | None, kb: KnowledgeBase
) -> bool:
    return is_stale(
        kb_version,
        engine_version,
        kb.version,
        ENGINE_VERSION,
        estimator_version=estimator_version,
        current_estimator=current_estimator_version(),
    )


def compute_estimate(
    session: TrainingSession,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
    attachment: ai_estimates.AiAttachment | None = None,
) -> LoadEstimate:
    """Compute the session's estimate from scratch. Pure apart from `computed_at`.

    `session_rpe_load` = `duration_min x session_rpe` (None when either is missing);
    `regional` = the engine's regional exposure; `confidence` = the value-weighted mean of the
    exposure confidences; `source` = the least certain source among the session and its
    activities. The result carries the current `kb_version` / `engine_version` and is by
    definition not stale.

    `attachment` (ADR 0003; `app.services.ai_estimates.attach`) carries the stored AI profiles
    and AI states of the activities the knowledge base does not know. The engine computes every
    number from them; without it the estimate is what the table alone gives.
    """
    parsed = to_parsed_session(session)
    regional = compute_regional_exposure(
        parsed,
        kb,
        ai_profiles=attachment.profiles if attachment is not None else None,
        ai_states=attachment.states if attachment is not None else None,
    )
    adjustments = [
        factors.ai_adjustment
        for factors in regional.activity_factors
        if factors.ai_adjustment is not None
    ]
    ai_models = sorted(
        {estimate.model for estimate in regional.ai_estimates} | {a.model for a in adjustments}
    )
    has_ai_parts = bool(regional.ai_estimates or adjustments)
    ai_changed_numbers = bool(regional.ai_estimates or any(a.changed for a in adjustments))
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
            [
                *(activity.source for activity in parsed.activities),
                # An estimate with AI parts is at most as certain as its least certain input
                # (CLAUDE.md rule 3, D8): `ai_estimated`.
                *([Source.AI_ESTIMATED] if ai_changed_numbers else []),
            ],
            Source(session.source),
        ),
        computed_at=now if now is not None else utcnow(),
        stale=False,
        estimator_version=ai_estimates.estimator_version() if has_ai_parts else None,
        estimator_model=",".join(ai_models)[:64] if ai_models else None,
    )


# --- rows ------------------------------------------------------------------------------------


def _apply_with_ai(
    db: Session,
    session: TrainingSession,
    kb: KnowledgeBase,
    *,
    now: datetime | None,
    request: bool,
) -> tuple[LoadEstimateRow, ai_estimates.AiAttachment]:
    """Compute the estimate and write it onto the session's single row (creating it); no commit.

    Stored AI profiles of the session's unmatched activities are attached first. `request`
    true (a session write or Recompute) also schedules the missing ones as pending rows within
    the daily cap; a read never schedules. No model call is made here (D6).
    """
    attachment = ai_estimates.attach(
        db, session.athlete_id, to_parsed_session(session), kb, request=request, now=now
    )
    estimate = compute_estimate(session, kb, now=now, attachment=attachment)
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
    row.estimator_version = estimate.estimator_version
    row.estimator_model = estimate.estimator_model
    logger.info(
        "load estimate computed athlete_id=%s session_id=%s kb_version=%s engine_version=%s "
        "mapped=%d unmapped=%d ai_estimated=%d ai_scheduled=%d",
        session.athlete_id,
        session.id,
        estimate.kb_version,
        estimate.engine_version,
        len(estimate.regional.activity_factors),
        len(estimate.regional.unmapped),
        len(estimate.regional.ai_estimates),
        len(attachment.scheduled),
    )
    return row, attachment


def _apply_estimate(
    db: Session,
    session: TrainingSession,
    kb: KnowledgeBase,
    *,
    now: datetime | None,
    request: bool = False,
) -> LoadEstimateRow:
    return _apply_with_ai(db, session, kb, now=now, request=request)[0]


def store_estimate(
    db: Session,
    session: TrainingSession,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
    request: bool = False,
) -> LoadEstimateRow:
    """Compute the session's estimate and upsert its `load_estimates` row. Commits.

    `request` true (session writes) schedules an AI estimate for each activity the knowledge
    base does not know and no stored profile covers, when `AI_ESTIMATE_POLICY` allows it; the
    estimate itself runs after the response (`run_ai_estimates`)."""
    row = _apply_estimate(db, session, kb, now=now, request=request)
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

    An unmatched activity stored as `pending` whose row is older than the estimator's pending
    timeout is reported as not estimated (`provider_failed`): the background run did not come
    back. The stored row is left as it is; the next session write or Recompute schedules again.
    """
    regional = RegionalLoadResult.model_validate(row.regional)
    if any(item.ai_state == "pending" for item in regional.unmapped):
        timeout = timedelta(seconds=get_settings().estimator_pending_timeout_seconds)
        if utcnow() - row.computed_at > timeout:
            regional = regional.model_copy(
                update={
                    "unmapped": [
                        item.model_copy(
                            update={
                                "ai_state": "not_estimated",
                                "ai_reason_code": "provider_failed",
                            }
                        )
                        if item.ai_state == "pending"
                        else item
                        for item in regional.unmapped
                    ]
                }
            )
    return LoadEstimate(
        session_id=row.session_id,
        session_date=session.session_date,
        kb_version=row.kb_version,
        engine_version=row.engine_version,
        session_rpe_load=row.session_rpe_load,
        session_rpe_confidence=session_rpe_confidence(to_parsed_session(session)),
        regional=regional,
        confidence=row.confidence,
        source=Source(row.source),
        computed_at=row.computed_at,
        stale=_row_is_stale(row.kb_version, row.engine_version, row.estimator_version, kb),
        estimator_version=row.estimator_version,
        estimator_model=row.estimator_model,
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
    estimator_version: str | None = None

    @classmethod
    def of(cls, row: LoadEstimateRow) -> "_StoredScalars":
        return cls(row.session_rpe_load, row.kb_version, row.engine_version, row.confidence,
                   row.source, row.estimator_version)  # fmt: skip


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
        stale=_row_is_stale(stored.kb_version, stored.engine_version, stored.estimator_version, kb),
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
            LoadEstimateRow.estimator_version,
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
            computed[session.id] = _StoredScalars.of(_apply_estimate(db, session, kb, now=None))
    inputs: list[SessionLoadInput] = []
    for found in rows:
        session_id, session_date, sport, row_id = found[0], found[1], found[2], found[3]
        srpe, kb_version, engine, conf, source, estimator = found[4:10]
        stored = (
            computed[session_id]
            if row_id is None
            else _StoredScalars(srpe, kb_version, engine, conf, source, estimator)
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
    # 2026-12-02: how many activities stand behind the region estimates ("N of M activities
    # matched"). Stored estimates carry one `activity_factors` entry per matched activity; an
    # old row with exposures but no factors cannot say, so it reads null.
    matched: dict[uuid.UUID, int | None] = {
        session.session_id: (
            None
            if session.regional.exposures and not session.regional.activity_factors
            else len(session.regional.activity_factors)
        )
        for session in week
    }
    return [
        ref.model_copy(
            update={
                "canonical_ids": ids.get(ref.session_id, []),
                "matched_activities": matched.get(ref.session_id),
            }
        )
        for ref in refs
    ]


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


def _with_coverage(
    db: Session,
    athlete: Athlete,
    summary: WeeklySummary,
    session_dates: set[date],
    today: date,
) -> WeeklySummary:
    """`summary` with each day's state and the week's `coverage` (LOAD_MODEL.md section 6.16):
    which days have a session, which the athlete marked as rest, which were not logged and
    which are still to come. Counts only; every total and average is left as the engine made
    it."""
    rest = rest_day_service.rest_dates(
        db, athlete, summary.start - timedelta(days=BASELINE_DAYS), summary.end
    )
    return summary.model_copy(
        update={
            "days": [
                day.model_copy(
                    update={
                        "state": day_state(
                            day.date,
                            has_session=day.date in session_dates,
                            is_rest_day=day.date in rest,
                            today=today,
                        )
                    }
                )
                for day in summary.days
            ],
            "coverage": week_coverage(
                summary.start,
                session_dates=session_dates,
                rest_dates=rest,
                today=today,
                since=summary.first_session_date,
            ),
        }
    )


def _tennis_counts(db: Session, sessions: list[TrainingSession], start: date) -> WeeklyTennisCounts:
    """The week's sets, match minutes and sets-based serve estimate (LOAD_MODEL.md section 9.4),
    with the previous week's sets and minutes and the games the athlete entered on the matches
    (migration 0030). `sessions` holds the athlete's sessions of both weeks with their
    activities; the match scores and entered games are read here in one query."""
    previous_start = start - timedelta(days=WEEK_DAYS)
    in_scope = [s for s in sessions if s.session_date >= previous_start]
    scores: dict[uuid.UUID, list[str | None]] = {}
    games: dict[uuid.UUID, list[int | None]] = {}
    if in_scope:
        for session_id, score, games_played in db.execute(
            select(Match.session_id, Match.score, Match.games_played)
            .where(Match.session_id.in_([s.id for s in in_scope]))
            .order_by(Match.session_id, Match.position)
        ):
            scores.setdefault(session_id, []).append(score)
            games.setdefault(session_id, []).append(games_played)

    def as_tennis(session: TrainingSession) -> TennisSession:
        return TennisSession(
            activities=to_parsed_session(session).activities,
            match_scores=scores.get(session.id, []),
            match_games=games.get(session.id, []),
        )

    week = [as_tennis(s) for s in in_scope if s.session_date >= start]
    previous = [as_tennis(s) for s in in_scope if s.session_date < start]
    return weekly_tennis_counts(week, previous or None)


def _match_scores(
    db: Session, sessions: list[TrainingSession]
) -> dict[uuid.UUID, list[str | None]]:
    """session id -> the scores of its matches in position order (None: no score entered)."""
    scores: dict[uuid.UUID, list[str | None]] = {}
    if sessions:
        for session_id, score in db.execute(
            select(Match.session_id, Match.score)
            .where(Match.session_id.in_([s.id for s in sessions]))
            .order_by(Match.session_id, Match.position)
        ):
            scores.setdefault(session_id, []).append(score)
    return scores


def _logged_session(session: TrainingSession, scores: list[str | None]) -> LoggedSession:
    """A stored session as the count-based weekly blocks read it (`app.load_engine.logged`)."""
    ordered = sorted(session.activities, key=lambda activity: activity.position)
    row = session.load_estimate
    return LoggedSession(
        session_date=session.session_date,
        sport=Sport(session.sport),
        activities=to_parsed_session(session).activities,
        duration_min=session.duration_min,
        session_rpe=session.session_rpe,
        session_rpe_load=row.session_rpe_load if row is not None else None,
        surface=Surface(session.surface) if session.surface is not None else None,
        distances_m=[activity.reported_distance_m for activity in ordered],
        match_scores=scores,
    )


def _with_logged_counts(
    db: Session,
    athlete: Athlete,
    summary: WeeklySummary,
    sessions: list[TrainingSession],
    kb: KnowledgeBase,
) -> WeeklySummary:
    """`summary` with the count-based blocks of engine 0.8.0 for the athlete's own view: load,
    minutes and sessions per session type, hard days, rest days, the strength dose per lift and
    the site counts (LOAD_MODEL.md sections 6.18, 15 and 16). `sessions` holds this week's and
    the previous week's sessions with their activities. No stored estimate is read or changed
    except each session's own session-RPE load."""
    start = summary.start
    previous_start = start - timedelta(days=WEEK_DAYS)
    in_scope = [s for s in sessions if s.session_date >= previous_start]
    scores = _match_scores(db, in_scope)
    logged = [(s.session_date, _logged_session(s, scores.get(s.id, []))) for s in in_scope]
    week = [item for day, item in logged if day >= start]
    previous = [item for day, item in logged if day < start]
    profile = {
        "handedness": athlete.handedness,
        # Added by a later migration (session and profile fields); absent until then.
        "backhand": getattr(athlete, "backhand", None),
    }
    return summary.model_copy(
        update={
            "by_session_type": by_session_type(week),
            "hard_days": hard_days(week),
            "rest_days": summary.coverage.rest_days if summary.coverage is not None else None,
            "strength": weekly_strength(week, previous or None, kb),
            "sites": weekly_sites(week, previous or None, kb, profile=profile),
        }
    )


def weekly(
    db: Session, athlete: Athlete, start: date, kb: KnowledgeBase, *, today: date | None = None
) -> WeeklySummary:
    """`GET /load/weekly`: the athlete's week `start..start+6` aggregated by the engine.

    With `today` (the athlete's own view; today in their timezone) the summary also carries
    each day's state, the week's `coverage` and the tennis counts (`tennis`). Shared views,
    reports and the fact pack call without it and get none of them.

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
            row = _apply_estimate(db, session, kb, now=None)
            computed += 1
        (week if session.session_date >= start else history).append(_to_input(session, row, kb))
    if computed:
        db.commit()
    # Engine 0.8.0 (LOAD_MODEL.md section 6.6): the rolling averages advance only on days with
    # a session-RPE load or a rest mark and never on a day after today, in every view (the
    # athlete's own, shared, reports), so they need the rest marks of the whole history.
    summary = weekly_summary(
        week,
        start,
        history=history,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=athlete_handedness(athlete),
        rest_dates=rest_day_service.rest_dates(db, athlete, date.min, end),
        today=today if today is not None else today_in_timezone(athlete.timezone, utcnow()),
    )
    # Disclosure fields (2026-12-02, docs/research/app-data-audit.md B1, B3, C1): counts and a
    # date that say what the week's numbers rest on. No load value is computed or changed.
    total_weeks, logged_weeks = baseline_week_counts(history, start)
    summary = summary.model_copy(
        update={
            "sessions": _with_canonical_ids(summary.sessions, week),
            "previous_week": _previous_week(history, start, kb, athlete_handedness(athlete)),
            "regional_reference": regional_reference(week, history, start),
            # Engine 0.6.0 (LOAD_MODEL.md section 13): each region's total shared out between
            # its structures, derived here from the stored exposures. No region value changes.
            "structures": weekly_structures(week, kb),
            "structure_reference": structure_reference(week, history, start, kb),
            # Engine 0.8.0 (section 6.17): the muscular exposures only, with their own reference.
            "muscle_view": weekly_muscle_view(week, history, start, kb),
            "sessions_without_load": sum(1 for s in summary.sessions if s.session_rpe_load is None),
            "four_week_baseline_weeks": total_weeks,
            "four_week_logged_weeks": logged_weeks,
            "first_session_date": min((s.session_date for s in (*history, *week)), default=None),
        }
    )
    if today is not None:
        session_dates = {s.session_date for s in (*history, *week)}
        summary = _with_coverage(db, athlete, summary, session_dates, today)
        summary = summary.model_copy(update={"tennis": _tennis_counts(db, sessions, start)})
        summary = _with_logged_counts(db, athlete, summary, sessions, kb)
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
            row = _apply_estimate(db, session, kb, now=None)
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
    # The reference of the session's own Monday-to-Sunday week, so its region values are scaled
    # the same way as on the weekly screens (LOAD_MODEL.md section 6.15).
    week_start = session.session_date - timedelta(days=session.session_date.weekday())
    week = (
        weekly(db, athlete, week_start, kb)
        if date.min + timedelta(days=FULL_HISTORY_DAYS)
        <= week_start
        <= date.max - timedelta(days=WEEK_DAYS)
        else None
    )
    reference = week.regional_reference if week is not None else None
    return SessionLoadExplanation(
        regional_reference=reference,
        muscle_view=session_muscle_view(
            estimate.regional,
            kb,
            source=estimate.source,
            reference=(
                week.muscle_view.reference
                if week is not None and week.muscle_view is not None
                else None
            ),
        ),
        estimate=estimate,
        activities=explain_activities(to_parsed_session(session), estimate.regional, kb),
        formula=FORMULA_TEXT
        + (
            AI_FORMULA_TEXT
            if estimate.regional.ai_estimates
            or any(f.ai_adjustment is not None for f in estimate.regional.activity_factors)
            else ""
        ),
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        side_split=side_split_for_session(estimate.regional, athlete_handedness(athlete)),
    )


def _awaits_ai_estimate(row: LoadEstimateRow) -> bool:
    """True when the stored row lists an activity the knowledge base does not know (`no_match`,
    `unknown_id`): under policy `unmatched` Recompute looks for an AI estimate for it (D4)."""
    regional = row.regional if isinstance(row.regional, dict) else {}
    unmapped = regional.get("unmapped")
    if isinstance(unmapped, list) and any(
        isinstance(item, dict) and item.get("reason_code") in ("no_match", "unknown_id")
        for item in unmapped
    ):
        return True
    # Policy `always`: a table activity that no profile has been applied to yet.
    factors = regional.get("activity_factors")
    return (
        ai_estimates.covers_table_activities()
        and isinstance(factors, list)
        and any(isinstance(item, dict) and item.get("ai_adjustment") is None for item in factors)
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

    Under `AI_ESTIMATE_POLICY=unmatched` or `always` (ADR 0003, D4) a current row that still
    lists a table activity no profile was applied to (`always` only), or an
    activity the knowledge base does not know is recomputed too, and an AI estimate is scheduled
    for each such activity without a stored profile, most recent sessions first, within the
    athlete's daily cap. Nothing is estimated during the request: the scheduled estimates run
    after the response and the affected sessions are then recomputed (`run_ai_estimates`).
    """
    sessions = list(db.scalars(_owned_sessions_query(athlete)))
    ai_enabled = ai_estimates.policy_enabled()
    recomputed = 0
    skipped = 0
    scheduled: set[str] = set()
    deferred: set[str] = set()
    for session in sorted(sessions, key=lambda s: (s.session_date, str(s.id)), reverse=True):
        row = session.load_estimate
        if (
            row is None
            or force
            or _row_is_stale(row.kb_version, row.engine_version, row.estimator_version, kb)
            or (ai_enabled and _awaits_ai_estimate(row))
        ):
            _, attachment = _apply_with_ai(db, session, kb, now=now, request=True)
            scheduled |= attachment.scheduled
            deferred |= attachment.deferred
            recomputed += 1
        else:
            skipped += 1
    if recomputed:
        db.commit()
    logger.info(
        "load recompute athlete_id=%s force=%s recomputed=%d skipped=%d kb_version=%s "
        "engine_version=%s ai_scheduled=%d ai_deferred=%d",
        athlete.id,
        force,
        recomputed,
        skipped,
        kb.version,
        ENGINE_VERSION,
        len(scheduled),
        len(deferred - scheduled),
    )
    return RecomputeResponse(
        recomputed=recomputed,
        skipped=skipped,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        ai_estimates_scheduled=len(scheduled),
        ai_estimates_deferred=len(deferred - scheduled),
    )


def refresh_ai_estimates(
    db: Session, athlete_id: uuid.UUID, kb: KnowledgeBase, keys: Collection[str]
) -> int:
    """Recompute the athlete's sessions that hold an unmatched activity whose profile key is in
    `keys` (the profiles a background run just finished), so a new profile reaches every
    session that describes the activity the same way. Never schedules. One commit. Returns the
    number of rows rewritten."""
    if not keys:
        return 0
    settings = get_settings()
    wanted = set(keys)
    refreshed = 0
    sessions = db.scalars(
        select(TrainingSession)
        .where(TrainingSession.athlete_id == athlete_id)
        .options(
            selectinload(TrainingSession.activities),
            selectinload(TrainingSession.load_estimate),
        )
    )
    for session in sessions:
        found = ai_estimates.activity_keys(to_parsed_session(session), kb, settings)
        if wanted.intersection(found.values()):
            _apply_estimate(db, session, kb, now=None)
            refreshed += 1
    if refreshed:
        db.commit()
    logger.info("ai estimates refreshed athlete_id=%s sessions=%d", athlete_id, refreshed)
    return refreshed


def run_ai_estimates(
    db: Session, athlete_id: uuid.UUID, kb: KnowledgeBase, client: EstimatorClient
) -> int:
    """The background step after a session write or Recompute (D6): run the estimator for the
    athlete's scheduled activities and recompute the sessions they belong to. Returns the number
    of estimates run. A no-op when the policy is off or nothing is scheduled."""
    if not ai_estimates.policy_enabled() or not ai_estimates.has_pending(db, athlete_id):
        return 0
    processed = ai_estimates.run_pending(db, athlete_id, kb, client)
    refresh_ai_estimates(db, athlete_id, kb, processed)
    return len(processed)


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


def list_kb_structures(kb: KnowledgeBase) -> KBStructuresResponse:
    """`GET /kb/structures`: every muscle, tendon, fascia and ligament of the knowledge base
    (id, name, kind, region), in knowledge-base order (grouped by region). Shares, volumes and
    evidence notes stay server-side."""
    items = [
        KBStructureOut(
            id=structure.id,
            name=structure.name,
            kind=structure.kind,
            region_id=structure.region,
        )
        for structure in kb.structures.values()
    ]
    return KBStructuresResponse(kb_version=kb.version, items=items)
