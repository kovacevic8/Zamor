"""Equipment endpoints (docs/API.md "Equipment"; AC4.4).

Every handler depends on `CurrentAthlete` first (401 before anything else runs); the service
filters every query by that athlete (another athlete's item or event is a 404, never a 403).
Display only: usage minutes are derived from logged tennis minutes and say nothing about wear.
Data category `training`.
"""

import uuid

from fastapi import APIRouter, Response

from app.api.deps import CurrentAthlete, DbDep
from app.api.errors import error_responses
from app.schemas.tennis import (
    EquipmentDetail,
    EquipmentEventIn,
    EquipmentEventOut,
    EquipmentIn,
    EquipmentListResponse,
    EquipmentPatch,
)
from app.services import equipment as equipment_service

router = APIRouter(prefix="/api/v1/equipment", tags=["equipment"])


@router.post(
    "", status_code=201, response_model=EquipmentDetail, responses=error_responses(401, 422)
)
def create_equipment(payload: EquipmentIn, athlete: CurrentAthlete, db: DbDep) -> EquipmentDetail:
    return equipment_service.create(db, athlete, payload)


@router.get("", response_model=EquipmentListResponse, responses=error_responses(401))
def list_equipment(athlete: CurrentAthlete, db: DbDep) -> EquipmentListResponse:
    """Own items: active first, then racket, strings, shoes, then oldest first."""
    return equipment_service.list_equipment(db, athlete)


@router.delete(
    "/events/{event_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_equipment_event(event_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one event. Unknown or not owned -> 404."""
    equipment_service.delete_event(db, athlete, event_id)


@router.get("/{equipment_id}", response_model=EquipmentDetail, responses=error_responses(401, 404))
def get_equipment(equipment_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> EquipmentDetail:
    """The item with its events, newest first."""
    return equipment_service.get(db, athlete, equipment_id)


@router.patch(
    "/{equipment_id}", response_model=EquipmentDetail, responses=error_responses(401, 404, 422)
)
def patch_equipment(
    equipment_id: uuid.UUID, payload: EquipmentPatch, athlete: CurrentAthlete, db: DbDep
) -> EquipmentDetail:
    """Only keys present are applied; `details` is replaced as a whole (null clears it)."""
    return equipment_service.patch(db, athlete, equipment_id, payload)


@router.delete(
    "/{equipment_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_equipment(equipment_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete the item and its events."""
    equipment_service.delete(db, athlete, equipment_id)


@router.post(
    "/{equipment_id}/events",
    status_code=201,
    response_model=EquipmentEventOut,
    responses=error_responses(401, 404, 422),
)
def create_equipment_event(
    equipment_id: uuid.UUID, payload: EquipmentEventIn, athlete: CurrentAthlete, db: DbDep
) -> EquipmentEventOut:
    """Record a dated event (`restrung`, `replaced`, `started_using`, `retired`); not after
    today in the athlete's timezone (`422 date_in_future`)."""
    return equipment_service.add_event(db, athlete, equipment_id, payload)
