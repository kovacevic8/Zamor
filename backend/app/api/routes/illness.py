"""Illness note endpoints (docs/API.md "Illness notes").

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete and another athlete's note is a 404, never a
403. Illness notes are owner-only: no grant exposes them and no shared route reads the table.
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep
from app.api.errors import error_responses
from app.schemas.illness import (
    IllnessNoteIn,
    IllnessNoteListResponse,
    IllnessNoteOut,
    IllnessOptionsResponse,
)
from app.services import illness as illness_service

router = APIRouter(prefix="/api/v1/illness-log", tags=["illness-log"])

RangeDate = Annotated[dt.date, Query(description="YYYY-MM-DD, inclusive.")]


@router.get("/options", response_model=IllnessOptionsResponse, responses=error_responses(401))
def illness_options(_athlete: CurrentAthlete) -> IllnessOptionsResponse:
    """The symptoms and the "did you train?" answers with their labels, in display order."""
    return illness_service.options()


@router.post(
    "", status_code=201, response_model=IllnessNoteOut, responses=error_responses(401, 422)
)
def create_illness_note(
    payload: IllnessNoteIn, athlete: CurrentAthlete, db: DbDep
) -> IllnessNoteOut:
    """Log the symptoms of one day (not after today in the athlete's timezone) and whether the
    athlete trained. Returns the note with its guidance."""
    return illness_service.create(db, athlete, payload)


@router.get("", response_model=IllnessNoteListResponse, responses=error_responses(401, 422))
def list_illness_notes(
    athlete: CurrentAthlete, db: DbDep, start: RangeDate, end: RangeDate
) -> IllnessNoteListResponse:
    """Notes in `start..end` (at most 90 days), oldest first, plus the days that have one."""
    return illness_service.get_range(db, athlete, start, end)


@router.put("/{entry_id}", response_model=IllnessNoteOut, responses=error_responses(401, 404, 422))
def replace_illness_note(
    entry_id: uuid.UUID, payload: IllnessNoteIn, athlete: CurrentAthlete, db: DbDep
) -> IllnessNoteOut:
    """Replace one note. Unknown or not owned -> 404."""
    return illness_service.replace(db, athlete, entry_id, payload)


@router.delete(
    "/{entry_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_illness_note(entry_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one note. Unknown or not owned -> 404."""
    illness_service.delete_note(db, athlete, entry_id)
