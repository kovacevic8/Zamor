"""Wearable imports and reconciliation (docs/API.md "Imports", "Reconciliation"; Phase 6
AC6.1, AC6.2).

Handlers validate, call `app.services.imports` and return. Every route depends on
`CurrentAthlete` (401 first) and acts on the caller's own rows only; another athlete's workout
or session is a 404.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep, NowDep, SettingsDep
from app.api.errors import error_responses
from app.core.rate_limit import SlidingWindowRateLimiter
from app.schemas.imports import (
    AddAsSessionRequest,
    ImportBatchIn,
    ImportResult,
    LinkRequest,
    WorkoutListResponse,
    WorkoutOut,
    WorkoutStatusFilter,
)
from app.services import imports as import_service

router = APIRouter(prefix="/api/v1/imports", tags=["imports"])


def get_import_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    limiter: SlidingWindowRateLimiter = request.app.state.import_rate_limiter
    return limiter


def get_batch_import_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    limiter: SlidingWindowRateLimiter = request.app.state.batch_import_rate_limiter
    return limiter


ImportRateLimiterDep = Annotated[SlidingWindowRateLimiter, Depends(get_import_rate_limiter)]
BatchImportRateLimiterDep = Annotated[
    SlidingWindowRateLimiter, Depends(get_batch_import_rate_limiter)
]

_UPLOAD_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": "The Health app's export zip, or its export.xml.",
                        }
                    },
                }
            }
        },
    }
}


@router.post(
    "/apple-health",
    response_model=ImportResult,
    status_code=201,
    responses=error_responses(401, 413, 415, 422, 429),
    openapi_extra=_UPLOAD_BODY,
)
async def import_apple_health(
    request: Request,
    athlete: CurrentAthlete,
    db: DbDep,
    settings: SettingsDep,
    limiter: ImportRateLimiterDep,
    now: NowDep,
) -> ImportResult:
    """Import an Apple Health export (`.zip` or `export.xml`, multipart field `file`). Keeps
    workouts, resting heart rate, HRV (SDNN) and sleep duration from the last 180 days; the
    upload is deleted right after parsing. Re-importing the same export adds nothing."""
    return await import_service.import_apple_health_upload(
        request, db, athlete, settings, limiter, now
    )


@router.post(
    "/batch",
    response_model=ImportResult,
    status_code=201,
    responses=error_responses(401, 422, 429),
)
def import_batch(
    payload: ImportBatchIn,
    athlete: CurrentAthlete,
    db: DbDep,
    settings: SettingsDep,
    limiter: BatchImportRateLimiterDep,
    now: NowDep,
) -> ImportResult:
    """The normalized import contract for a native companion app (HealthKit, Health Connect)."""
    return import_service.import_batch(db, athlete, payload, limiter, settings, now)


@router.get("/workouts", response_model=WorkoutListResponse, responses=error_responses(401))
def list_workouts(
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    status: WorkoutStatusFilter = "unreviewed",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> WorkoutListResponse:
    """Imported workouts, newest first, each unreviewed one with the engine's suggested session."""
    return import_service.list_workouts(db, athlete, status, limit, offset, kb)


@router.post(
    "/workouts/{workout_id}/link",
    response_model=WorkoutOut,
    responses=error_responses(401, 404, 409, 422),
)
def link_workout(
    workout_id: uuid.UUID,
    payload: LinkRequest,
    athlete: CurrentAthlete,
    db: DbDep,
    now: NowDep,
) -> WorkoutOut:
    """Confirm that the workout is the given logged session (one-to-one)."""
    return import_service.link(db, athlete, workout_id, payload, now)


@router.post(
    "/workouts/{workout_id}/unlink",
    response_model=WorkoutOut,
    responses=error_responses(401, 404, 409),
)
def unlink_workout(
    workout_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> WorkoutOut:
    return import_service.unlink(db, athlete, workout_id, now)


@router.post(
    "/workouts/{workout_id}/add",
    response_model=WorkoutOut,
    responses=error_responses(401, 404, 409, 422),
)
def add_workout_as_session(
    workout_id: uuid.UUID,
    payload: AddAsSessionRequest,
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
    now: NowDep,
) -> WorkoutOut:
    """Log the workout as a new session (duration from the device, the athlete's session RPE)."""
    return import_service.add_as_session(db, athlete, workout_id, payload, kb, now)


@router.post(
    "/workouts/{workout_id}/ignore",
    response_model=WorkoutOut,
    responses=error_responses(401, 404, 409),
)
def ignore_workout(
    workout_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> WorkoutOut:
    return import_service.ignore(db, athlete, workout_id, now)


@router.post(
    "/workouts/{workout_id}/restore",
    response_model=WorkoutOut,
    responses=error_responses(401, 404, 409),
)
def restore_workout(
    workout_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, now: NowDep
) -> WorkoutOut:
    return import_service.restore(db, athlete, workout_id, now)


@router.delete(
    "/workouts/{workout_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404, 409),
)
def delete_workout(workout_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete an imported workout that is not linked to or added as an existing session."""
    import_service.delete_workout(db, athlete, workout_id)
