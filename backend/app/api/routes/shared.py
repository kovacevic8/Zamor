"""Grantee-side shared reads (docs/API.md "Shared reads").

Every handler depends on `CurrentUser` first (401 before anything else runs), then the service
passes through `app.core.permissions.authorize`: no grant, a pending, revoked or expired one, a
grant without the category, or (for a minor) one without an active guardian's approval is a
404 identical to an unknown athlete. Every allowed read is written to the owner's access log.
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbDep, KnowledgeBaseDep, NowDep
from app.api.errors import error_responses
from app.api.routes.load import WeeklyStart
from app.schemas.load import WeeklySummary
from app.schemas.sharing import (
    SharedAthletesResponse,
    SharedMatchListResponse,
    SharedSessionListResponse,
)
from app.schemas.soreness import SorenessRangeResponse
from app.schemas.wellness import WellnessRangeResponse
from app.services import shared_reads

router = APIRouter(prefix="/api/v1/shared", tags=["shared"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get("/athletes", response_model=SharedAthletesResponse, responses=error_responses(401))
def shared_athletes(user: CurrentUser, db: DbDep, now: NowDep) -> SharedAthletesResponse:
    """Only athletes who currently grant the caller something, with what they granted."""
    return shared_reads.shared_athletes(db, user, now)


@router.get(
    "/athletes/{athlete_id}/sessions",
    response_model=SharedSessionListResponse,
    responses=error_responses(401, 404),
)
def shared_sessions(
    athlete_id: uuid.UUID,
    user: CurrentUser,
    db: DbDep,
    kb: KnowledgeBaseDep,
    now: NowDep,
    limit: Limit = 20,
    offset: Offset = 0,
) -> SharedSessionListResponse:
    """`training`: sessions with activities, without notes, the athlete's original text or any
    activity text (names are the knowledge-base names; assumptions are empty)."""
    return shared_reads.sessions(db, user, athlete_id, limit=limit, offset=offset, kb=kb, now=now)


@router.get(
    "/athletes/{athlete_id}/load/weekly",
    response_model=WeeklySummary,
    responses=error_responses(401, 404),
)
def shared_weekly_load(
    athlete_id: uuid.UUID,
    user: CurrentUser,
    db: DbDep,
    kb: KnowledgeBaseDep,
    now: NowDep,
    start: WeeklyStart,
) -> WeeklySummary:
    """`load`: the athlete's weekly summary, identical to their own `GET /load/weekly`."""
    return shared_reads.weekly_load(db, user, athlete_id, start, kb, now)


@router.get(
    "/athletes/{athlete_id}/wellness",
    response_model=WellnessRangeResponse,
    responses=error_responses(401, 404, 422),
)
def shared_wellness(
    athlete_id: uuid.UUID,
    user: CurrentUser,
    db: DbDep,
    now: NowDep,
    start: RangeDate,
    end: RangeDate,
) -> WellnessRangeResponse:
    """`wellness`: check-ins in `start..end` (at most 90 days); notes are withheld."""
    return shared_reads.wellness(db, user, athlete_id, start, end, now)


@router.get(
    "/athletes/{athlete_id}/soreness",
    response_model=SorenessRangeResponse,
    responses=error_responses(401, 404, 422),
)
def shared_soreness(
    athlete_id: uuid.UUID,
    user: CurrentUser,
    db: DbDep,
    kb: KnowledgeBaseDep,
    now: NowDep,
    start: RangeDate,
    end: RangeDate,
) -> SorenessRangeResponse:
    """`soreness`: soreness and pain entries in `start..end` (at most 90 days); notes are
    withheld."""
    return shared_reads.soreness(db, user, athlete_id, start, end, kb, now)


@router.get(
    "/athletes/{athlete_id}/matches",
    response_model=SharedMatchListResponse,
    responses=error_responses(401, 404),
)
def shared_matches(
    athlete_id: uuid.UUID,
    user: CurrentUser,
    db: DbDep,
    now: NowDep,
    limit: Limit = 20,
    offset: Offset = 0,
) -> SharedMatchListResponse:
    """`matches`: the athlete's matches, newest first; opponent level is withheld."""
    return shared_reads.matches(db, user, athlete_id, limit=limit, offset=offset, now=now)
