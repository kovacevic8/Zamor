"""Rest-day endpoints (docs/API.md "Rest days").

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete. Rest days are private by default: no other
route returns them, and their sharing category is `training` (`app.core.sharing`).
"""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep, NowDep
from app.api.errors import error_responses
from app.schemas.rest_days import RestDayListResponse, RestDayOut
from app.services import rest_days as rest_day_service

router = APIRouter(prefix="/api/v1/rest-days", tags=["rest-days"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]


@router.put("/{date}", response_model=RestDayOut, responses=error_responses(401, 422))
def mark_rest_day(date: dt.date, athlete: CurrentAthlete, db: DbDep, now: NowDep) -> RestDayOut:
    """Mark `date` as a rest day (idempotent; not after today in the athlete's timezone)."""
    return rest_day_service.mark(db, athlete, date, now=now)


@router.get("", response_model=RestDayListResponse, responses=error_responses(401, 422))
def list_rest_days(
    athlete: CurrentAthlete, db: DbDep, start: RangeDate, end: RangeDate
) -> RestDayListResponse:
    """Rest days in `start..end` (at most 90 days), oldest first."""
    return rest_day_service.get_range(db, athlete, start, end)


@router.delete(
    "/{date}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def unmark_rest_day(date: dt.date, athlete: CurrentAthlete, db: DbDep) -> None:
    """Remove the rest-day mark of `date`. None -> 404."""
    rest_day_service.unmark(db, athlete, date)
