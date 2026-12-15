"""Health-problem records and measurements (docs/API.md "Health problems", "Measurements").

Every handler depends on `CurrentAthlete` first (401 before any validation or service runs);
the service filters every query by that athlete and another athlete's row is a 404, never a
403. Both record types are owner-only: no grant exposes them and no shared route reads them.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentAthlete, DbDep, KnowledgeBaseDep
from app.api.errors import error_responses
from app.schemas.health_records import (
    HealthProblemIn,
    HealthProblemListResponse,
    HealthProblemOut,
    MeasurementIn,
    MeasurementKind,
    MeasurementKindsResponse,
    MeasurementListResponse,
    MeasurementOut,
)
from app.services import health_records as service

problems_router = APIRouter(prefix="/api/v1/health-problems", tags=["health-problems"])
measurements_router = APIRouter(prefix="/api/v1/measurements", tags=["measurements"])


@problems_router.post(
    "", status_code=201, response_model=HealthProblemOut, responses=error_responses(401, 422)
)
def create_health_problem(
    payload: HealthProblemIn, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> HealthProblemOut:
    """Record a health problem: when it started, the body area and side, and the days of
    training or competition missed. The athlete's own record, private to them."""
    return service.create_problem(db, athlete, payload, kb)


@problems_router.get("", response_model=HealthProblemListResponse, responses=error_responses(401))
def list_health_problems(
    athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> HealthProblemListResponse:
    """The athlete's health-problem records, newest start date first."""
    return service.list_problems(db, athlete, kb)


@problems_router.get(
    "/{problem_id}", response_model=HealthProblemOut, responses=error_responses(401, 404)
)
def get_health_problem(
    problem_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep, kb: KnowledgeBaseDep
) -> HealthProblemOut:
    """One record. Unknown or not owned -> 404."""
    return service.get_problem(db, athlete, problem_id, kb)


@problems_router.put(
    "/{problem_id}", response_model=HealthProblemOut, responses=error_responses(401, 404, 422)
)
def replace_health_problem(
    problem_id: uuid.UUID,
    payload: HealthProblemIn,
    athlete: CurrentAthlete,
    db: DbDep,
    kb: KnowledgeBaseDep,
) -> HealthProblemOut:
    """Replace one record (for example to add the end date). Unknown or not owned -> 404."""
    return service.replace_problem(db, athlete, problem_id, payload, kb)


@problems_router.delete(
    "/{problem_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_health_problem(problem_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one record. Unknown or not owned -> 404."""
    service.delete_problem(db, athlete, problem_id)


@measurements_router.get(
    "/kinds", response_model=MeasurementKindsResponse, responses=error_responses(401)
)
def list_measurement_kinds(_athlete: CurrentAthlete) -> MeasurementKindsResponse:
    """The measurement kinds with their labels and usual unit, in display order."""
    return service.measurement_kinds()


@measurements_router.post(
    "", status_code=201, response_model=MeasurementOut, responses=error_responses(401, 422)
)
def create_measurement(
    payload: MeasurementIn, athlete: CurrentAthlete, db: DbDep
) -> MeasurementOut:
    """Record one measurement a professional took: the date, who measured, the kind, the left
    and right values and the unit. Stored and returned as entered."""
    return service.create_measurement(db, athlete, payload)


@measurements_router.get(
    "", response_model=MeasurementListResponse, responses=error_responses(401, 422)
)
def list_measurements(
    athlete: CurrentAthlete,
    db: DbDep,
    kind: Annotated[MeasurementKind | None, Query(description="Only this kind.")] = None,
) -> MeasurementListResponse:
    """The athlete's measurements, oldest first, optionally of one kind."""
    return service.list_measurements(db, athlete, kind)


@measurements_router.put(
    "/{measurement_id}",
    response_model=MeasurementOut,
    responses=error_responses(401, 404, 422),
)
def replace_measurement(
    measurement_id: uuid.UUID, payload: MeasurementIn, athlete: CurrentAthlete, db: DbDep
) -> MeasurementOut:
    """Replace one measurement. Unknown or not owned -> 404."""
    return service.replace_measurement(db, athlete, measurement_id, payload)


@measurements_router.delete(
    "/{measurement_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(401, 404),
)
def delete_measurement(measurement_id: uuid.UUID, athlete: CurrentAthlete, db: DbDep) -> None:
    """Delete one measurement. Unknown or not owned -> 404."""
    service.delete_measurement(db, athlete, measurement_id)
