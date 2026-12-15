"""Soreness and pain entry endpoints (docs/API.md "Soreness and pain").

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete and another athlete's entry is a 404, never a
403. Entries are private by default: Phase 5 sharing needs an explicit `soreness` grant
(`app.core.sharing`). The `guidance` in every response comes from deterministic rules, one
fixed sentence and fixed reason texts (`app.services.soreness`).
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep
from app.api.errors import error_responses
from app.schemas.soreness import (
    BodyAreasResponse,
    SorenessCreateResponse,
    SorenessIn,
    SorenessRangeResponse,
)
from app.services import soreness as soreness_service

router = APIRouter(prefix="/api/v1/soreness", tags=["soreness"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]


@router.post(
    "",
    status_code=201,
    response_model=SorenessCreateResponse,
    responses=error_responses(401, 422),
)
def create_soreness(
    payload: SorenessIn, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> SorenessCreateResponse:
    """Log soreness or pain for one body area (or load region) on one day (not after today in
    the athlete's timezone). Returns the entry with its area's guidance as of that day
    (`guidance`) and as of today (`guidance_today`)."""
    return soreness_service.create(db, athlete, payload, kb)


@router.get("/areas", response_model=BodyAreasResponse, responses=error_responses(401))
def list_body_areas(_athlete: CurrentAthlete, kb: KnowledgeBaseDep) -> BodyAreasResponse:
    """The fixed lists the pain log is entered from: the 18 body areas with display names, the
    area each load region shows under, and the labels of the sides, the training answers and
    the optional ticks. Static per deployment."""
    return soreness_service.body_areas(kb)


@router.get("", response_model=SorenessRangeResponse, responses=error_responses(401, 422))
def list_soreness(
    athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep, start: RangeDate, end: RangeDate
) -> SorenessRangeResponse:
    """Entries in `start..end` (at most 90 days), oldest first, each with its guidance, plus
    `guidance_by_area` (and, for older clients, `guidance_by_region`) as of `end`."""
    return soreness_service.get_range(db, athlete, start, end, kb)


@router.delete(
    "/{entry_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_soreness(entry_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one entry. Unknown or not owned -> 404."""
    soreness_service.delete_entry(db, athlete, entry_id)
