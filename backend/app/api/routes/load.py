"""Load endpoints (docs/API.md "Load endpoints (Phase 2)").

`POST /load/preview` is unauthenticated and stateless (Phase 0). The Phase 2 endpoints depend
on `CurrentAthlete` first (401 before anything else runs) and the service filters every query
by that athlete; another athlete's session is a 404, never a 403. Every number returned is a
relative estimate in AU with its confidence, `kb_version` and `engine_version`; none is an
injury-risk indicator.
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AfterValidator

from app.api.ai_estimates import RunsAiEstimates
from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep, NowDep
from app.api.errors import error_responses
from app.load_engine.aggregate import COMPARISON_WEEKS, WEEK_DAYS
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_load
from app.schemas.load import (
    RecomputeResponse,
    SessionLoadExplanation,
    SessionLoadPreview,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedSession
from app.services import load as load_service
from app.services.auth import today_in_timezone

router = APIRouter(prefix="/api/v1/load", tags=["load"])

# `GET /load/weekly` accepts `start` only where every date the engine derives from it is a
# valid `datetime.date`. The week reaches forward to `start + 6`; the comparison baselines
# (the previous week and the 4-week average, windows starting at `start - 7 * k` for
# k = 1..COMPARISON_WEEKS) reach back to `start - 28`, and every window is walked forward from
# its first day. Outside this range Python's date arithmetic raises OverflowError, which would
# surface as a 500 instead of one of the two documented error shapes (docs/API.md "Errors").
# The bounds are derived from the engine constants so they track the engine; they are the
# tightest ones, so every `start` the engine can handle is accepted (0001-01-29 .. 9999-12-25).
WEEKLY_START_MIN = dt.date.min + dt.timedelta(days=WEEK_DAYS * COMPARISON_WEEKS)
WEEKLY_START_MAX = dt.date.max - dt.timedelta(days=WEEK_DAYS - 1)


def _check_weekly_start(start: dt.date) -> dt.date:
    """Pydantic after-validator: a `ValueError` renders as a request-validation `422`
    (`loc == ["query", "start"]`, `type == "value_error"`); the input is not echoed."""
    if not WEEKLY_START_MIN <= start <= WEEKLY_START_MAX:
        raise ValueError(
            f"start must be between {WEEKLY_START_MIN.isoformat()} and "
            f"{WEEKLY_START_MAX.isoformat()}"
        )
    return start


WeeklyStart = Annotated[
    dt.date,
    AfterValidator(_check_weekly_start),
    Query(
        description=(
            "First day of the 7-day window (YYYY-MM-DD); the week is start..start+6. "
            f"Accepted range {WEEKLY_START_MIN.isoformat()} .. {WEEKLY_START_MAX.isoformat()}; "
            "any other value is a 422."
        )
    ),
]


@router.post("/preview", response_model=SessionLoadPreview)
def preview_session_load(session: ParsedSession, kb: KnowledgeBaseDep) -> SessionLoadPreview:
    """Compute load estimates for a parsed session without saving it."""
    srpe = (
        session_rpe_load(session.duration_min, session.session_rpe)
        if session.duration_min is not None and session.session_rpe is not None
        else None
    )
    return SessionLoadPreview(
        session_rpe_load=srpe, regional=compute_regional_exposure(session, kb)
    )


@router.get("/weekly", response_model=WeeklySummary, responses=error_responses(401))
def weekly_load(
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    start: WeeklyStart,
    now: NowDep,
) -> WeeklySummary:
    """The athlete's week of stored estimates aggregated: daily totals, monotony, strain, EWMA,
    sport mix, per-region totals with contributors, unmapped activities, completeness and
    which days are logged, rest days, not logged or still to come."""
    today = today_in_timezone(athlete.timezone, now)
    return load_service.weekly(db, athlete, start, kb, today=today)


@router.get(
    "/sessions/{session_id}",
    response_model=SessionLoadExplanation,
    responses=error_responses(401, 404),
)
def explain_session_load(
    session_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> SessionLoadExplanation:
    """ "How was this calculated?": the session's stored estimate plus one row per activity with
    the factors the engine used (or why the activity is unmapped) and the formula text."""
    return load_service.explain(db, athlete, session_id, kb)


@router.post(
    "/recompute",
    response_model=RecomputeResponse,
    responses=error_responses(401),
    dependencies=[RunsAiEstimates],
)
def recompute_load(
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    force: Annotated[
        bool, Query(description="Recompute every estimate, not only the stale ones.")
    ] = False,
) -> RecomputeResponse:
    """Recompute the athlete's stale estimates (knowledge base, engine or estimator version
    changed); sessions without an estimate get one. Under `AI_ESTIMATE_POLICY=unmatched` it also
    schedules AI estimates for activities the knowledge base does not know; they run after the
    response."""
    return load_service.recompute(db, athlete, kb, force=force)
