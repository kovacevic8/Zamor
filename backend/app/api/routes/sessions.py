"""Session endpoints (docs/API.md).

Every handler depends on `CurrentAthlete` first, so an unauthenticated call is a 401 before any
other dependency (including the LLM client) or service runs; the services filter every query by
that athlete.
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.ai_estimates import RunsAiEstimates
from app.api.deps import (
    CurrentAthlete,
    DbDep,
    KnowledgeBaseDep,
    LLMClientDep,
    RateLimitersDep,
    SettingsDep,
)
from app.api.errors import error_responses
from app.schemas.session import (
    ActivityPatch,
    ParseRequest,
    ParseResponse,
    SessionCreateRequest,
    SessionDetail,
    SessionListResponse,
    SessionPatch,
)
from app.services import parse as parse_service
from app.services import sessions as session_service

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


@router.post("/parse", response_model=ParseResponse, responses=error_responses(401, 429, 503))
def parse_session_text(
    payload: ParseRequest,
    athlete: CurrentAthlete,
    db: DbDep,
    client: LLMClientDep,
    kb: KnowledgeBaseDep,
    settings: SettingsDep,
    limiters: RateLimitersDep,
) -> ParseResponse:
    """Turn free text into a draft. Saves nothing except a `parse_runs` row. Rate limited per
    athlete per hour and per day, every request (`429 rate_limited`)."""
    return parse_service.parse_text(
        db, athlete, payload, client, kb, settings, limiter=limiters.parse
    )


@router.post(
    "",
    status_code=201,
    response_model=SessionDetail,
    responses=error_responses(401, 404, 409, 422),
    dependencies=[RunsAiEstimates],
)
def create_session(
    payload: SessionCreateRequest, athlete: CurrentAthlete, db: DbDep
) -> SessionDetail:
    """Save a confirmed (possibly edited) draft with the athlete's original text. A
    `parse_run_id` backs at most one session (`409 parse_run_already_used` on a repeated save)
    and must be a successful parse (`422 parse_run_failed`)."""
    session = session_service.create_session(db, athlete, payload)
    return session_service.to_detail(db, athlete, session)


@router.get("", response_model=SessionListResponse, responses=error_responses(401, 422))
def list_sessions(
    athlete: CurrentAthlete,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_: Annotated[
        dt.date | None,
        Query(alias="from", description="YYYY-MM-DD, inclusive: sessions dated on or after."),
    ] = None,
    to: Annotated[
        dt.date | None,
        Query(description="YYYY-MM-DD, inclusive: sessions dated on or before."),
    ] = None,
) -> SessionListResponse:
    """Own sessions, newest `session_date` first, optionally dated `from..to` (both inclusive;
    with both, `to >= from` and at most 366 days, else `422 invalid_range`). Each item says
    whether an imported wearable workout is linked to it (`wearable_linked`)."""
    return session_service.list_sessions(
        db, athlete, limit=limit, offset=offset, first=from_, last=to
    )


@router.get("/{session_id}", response_model=SessionDetail, responses=error_responses(401, 404))
def get_session(session_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> SessionDetail:
    session = session_service.get_session(db, athlete, session_id)
    return session_service.to_detail(db, athlete, session)


@router.patch(
    "/{session_id}/activities/{position}",
    response_model=SessionDetail,
    responses=error_responses(401, 404, 422),
    dependencies=[RunsAiEstimates],
)
def patch_activity(
    session_id: uuid.UUID,
    position: int,
    patch: ActivityPatch,
    athlete: CurrentAthlete,
    db: DbDep,
) -> SessionDetail:
    """Correct one activity; every changed field is recorded as a `corrections` row."""
    session = session_service.patch_activity(db, athlete, session_id, position, patch)
    return session_service.to_detail(db, athlete, session)


@router.patch(
    "/{session_id}",
    response_model=SessionDetail,
    responses=error_responses(401, 404, 422),
    dependencies=[RunsAiEstimates],
)
def patch_session(
    session_id: uuid.UUID,
    patch: SessionPatch,
    athlete: CurrentAthlete,
    db: DbDep,
) -> SessionDetail:
    """Correct session-level fields (`session_rpe`, `duration_min`, `surface`, `notes`, the
    weather context, `start_time` and the three private `effort_*` ratings); every
    changed field is recorded as a `corrections` row with `activity_id = null`."""
    return session_service.patch_session(db, athlete, session_id, patch)


@router.delete(
    "/{session_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_session(session_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Hard-delete the session and its activities/corrections; scrub the linked parse run."""
    session_service.delete_session(db, athlete, session_id)
