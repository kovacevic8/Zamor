"""Daily wellness check-in endpoints (docs/API.md "Wellness").

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete. Check-ins are private by default: no other
route reads this table, and Phase 5 sharing needs an explicit `wellness` grant
(`app.core.sharing`).
"""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep
from app.api.errors import error_responses
from app.schemas.wellness import WellnessIn, WellnessOut, WellnessRangeResponse
from app.services import wellness as wellness_service

router = APIRouter(prefix="/api/v1/wellness", tags=["wellness"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]


@router.put("/{date}", response_model=WellnessOut, responses=error_responses(401, 422))
def upsert_wellness(
    date: dt.date, payload: WellnessIn, athlete: CurrentAthlete, db: DbDep
) -> WellnessOut:
    """Create or replace the check-in for `date` (one per day; not after today in the
    athlete's timezone). Returns it with "vs your usual" descriptors and the 28-day means."""
    return wellness_service.upsert(db, athlete, date, payload)


@router.get("", response_model=WellnessRangeResponse, responses=error_responses(401, 422))
def list_wellness(
    athlete: CurrentAthlete, db: DbDep, start: RangeDate, end: RangeDate
) -> WellnessRangeResponse:
    """Check-ins in `start..end` (at most 90 days), oldest first, plus the baselines as of
    `end`."""
    return wellness_service.get_range(db, athlete, start, end)


@router.delete(
    "/{date}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_wellness(date: dt.date, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete the check-in for `date`. None -> 404."""
    wellness_service.delete_checkin(db, athlete, date)
