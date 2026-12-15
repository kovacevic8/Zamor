"""Health-problem records and measurements the athlete keeps about themselves (docs/API.md
"Health problems", "Measurements"; docs/DATA_MODEL.md "Health log").

Plain owner-only CRUD. Nothing here interprets a value: a health problem has no cause field
and its only derived value is the band of the days missed; a measurement is returned exactly
as entered. Every query is filtered by the calling athlete's id; another athlete's row is a
404. No shared read path exists. Log lines carry ids and counts only.
"""

import logging
import uuid
from datetime import date, datetime
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, HealthProblem, Measurement
from app.knowledge.models import KnowledgeBase
from app.schemas.health_records import (
    MEASUREMENT_DEFAULT_UNIT,
    MEASUREMENT_KIND_LABELS,
    MEASUREMENT_KINDS,
    HealthProblemIn,
    HealthProblemListResponse,
    HealthProblemOut,
    MeasurementIn,
    MeasurementKind,
    MeasurementKindOut,
    MeasurementKindsResponse,
    MeasurementListResponse,
    MeasurementOut,
    days_missed_band,
)
from app.schemas.soreness import Side
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

MAX_LIST = 500
"""Most rows one list call returns (newest health problems, or oldest measurements, first)."""


def _today(athlete: Athlete, now: datetime | None) -> date:
    return today_in_timezone(athlete.timezone, now if now is not None else utcnow())


# --- health problems --------------------------------------------------------------------------


def problem_out(row: HealthProblem, kb: KnowledgeBase) -> HealthProblemOut:
    area = kb.body_areas.get(row.area)
    return HealthProblemOut(
        id=row.id,
        onset_date=row.onset_date,
        area=row.area,
        area_name=area.name if area is not None else row.area,
        side=cast(Side | None, row.side),
        sudden_onset=row.sudden_onset,
        days_missed=row.days_missed,
        days_missed_band=days_missed_band(row.days_missed),
        end_date=row.end_date,
        note=row.note,
    )


def _check_problem(
    athlete: Athlete, payload: HealthProblemIn, kb: KnowledgeBase, now: datetime | None
) -> None:
    if payload.area not in kb.body_areas:
        raise errors.unknown_area()
    today = _today(athlete, now)
    if payload.onset_date > today or (payload.end_date is not None and payload.end_date > today):
        raise errors.date_in_future()


def _apply_problem(row: HealthProblem, payload: HealthProblemIn) -> HealthProblem:
    row.onset_date = payload.onset_date
    row.area = payload.area
    row.side = payload.side
    row.sudden_onset = payload.sudden_onset
    row.days_missed = payload.days_missed
    row.end_date = payload.end_date
    row.note = payload.note
    return row


def _owned_problem(db: Session, athlete: Athlete, problem_id: uuid.UUID) -> HealthProblem:
    row = db.scalar(
        select(HealthProblem).where(
            HealthProblem.id == problem_id, HealthProblem.athlete_id == athlete.id
        )
    )
    if row is None:
        raise errors.not_found()
    return row


def create_problem(
    db: Session,
    athlete: Athlete,
    payload: HealthProblemIn,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> HealthProblemOut:
    """Store one record. Unknown `area` -> 422 `unknown_area`; `onset_date` or `end_date` after
    today in the athlete's timezone -> 422 `date_in_future`."""
    _check_problem(athlete, payload, kb, now)
    row = _apply_problem(HealthProblem(athlete_id=athlete.id), payload)
    db.add(row)
    db.commit()
    logger.info("health problem created athlete_id=%s record_id=%s", athlete.id, row.id)
    return problem_out(row, kb)


def replace_problem(
    db: Session,
    athlete: Athlete,
    problem_id: uuid.UUID,
    payload: HealthProblemIn,
    kb: KnowledgeBase,
    *,
    now: datetime | None = None,
) -> HealthProblemOut:
    """Replace one owned record; unknown or not owned -> 404."""
    row = _owned_problem(db, athlete, problem_id)
    _check_problem(athlete, payload, kb, now)
    _apply_problem(row, payload)
    db.commit()
    logger.info("health problem updated athlete_id=%s record_id=%s", athlete.id, problem_id)
    return problem_out(row, kb)


def get_problem(
    db: Session, athlete: Athlete, problem_id: uuid.UUID, kb: KnowledgeBase
) -> HealthProblemOut:
    return problem_out(_owned_problem(db, athlete, problem_id), kb)


def list_problems(db: Session, athlete: Athlete, kb: KnowledgeBase) -> HealthProblemListResponse:
    """The athlete's records, newest `onset_date` first (at most `MAX_LIST`)."""
    owned = HealthProblem.athlete_id == athlete.id
    total = db.scalar(select(func.count()).select_from(HealthProblem).where(owned)) or 0
    rows = db.scalars(
        select(HealthProblem)
        .where(owned)
        .order_by(
            HealthProblem.onset_date.desc(), HealthProblem.created_at.desc(), HealthProblem.id
        )
        .limit(MAX_LIST)
    ).all()
    logger.info("health problems listed athlete_id=%s entries=%d", athlete.id, len(rows))
    return HealthProblemListResponse(items=[problem_out(row, kb) for row in rows], total=total)


def delete_problem(db: Session, athlete: Athlete, problem_id: uuid.UUID) -> None:
    row = _owned_problem(db, athlete, problem_id)
    db.delete(row)
    db.commit()
    logger.info("health problem deleted athlete_id=%s record_id=%s", athlete.id, problem_id)


# --- measurements -----------------------------------------------------------------------------


def measurement_out(row: Measurement) -> MeasurementOut:
    kind: MeasurementKind = "other"
    for known in MEASUREMENT_KINDS:
        if known == row.kind:
            kind = known
    return MeasurementOut(
        id=row.id,
        date=row.date,
        measured_by=row.measured_by,
        kind=kind,
        kind_label=MEASUREMENT_KIND_LABELS[kind],
        left_value=row.left_value,
        right_value=row.right_value,
        unit=row.unit,
        note=row.note,
    )


def measurement_kinds() -> MeasurementKindsResponse:
    return MeasurementKindsResponse(
        kinds=[
            MeasurementKindOut(
                id=kind,
                label=MEASUREMENT_KIND_LABELS[kind],
                default_unit=MEASUREMENT_DEFAULT_UNIT[kind],
            )
            for kind in MEASUREMENT_KINDS
        ]
    )


def _apply_measurement(row: Measurement, payload: MeasurementIn) -> Measurement:
    row.date = payload.date
    row.measured_by = payload.measured_by
    row.kind = payload.kind
    row.left_value = payload.left_value
    row.right_value = payload.right_value
    row.unit = payload.unit
    row.note = payload.note
    return row


def _owned_measurement(db: Session, athlete: Athlete, measurement_id: uuid.UUID) -> Measurement:
    row = db.scalar(
        select(Measurement).where(
            Measurement.id == measurement_id, Measurement.athlete_id == athlete.id
        )
    )
    if row is None:
        raise errors.not_found()
    return row


def create_measurement(
    db: Session, athlete: Athlete, payload: MeasurementIn, *, now: datetime | None = None
) -> MeasurementOut:
    """Store one measurement. `date` after today in the athlete's timezone -> 422
    `date_in_future`."""
    if payload.date > _today(athlete, now):
        raise errors.date_in_future()
    row = _apply_measurement(Measurement(athlete_id=athlete.id), payload)
    db.add(row)
    db.commit()
    logger.info("measurement created athlete_id=%s record_id=%s", athlete.id, row.id)
    return measurement_out(row)


def replace_measurement(
    db: Session,
    athlete: Athlete,
    measurement_id: uuid.UUID,
    payload: MeasurementIn,
    *,
    now: datetime | None = None,
) -> MeasurementOut:
    """Replace one owned measurement; unknown or not owned -> 404."""
    row = _owned_measurement(db, athlete, measurement_id)
    if payload.date > _today(athlete, now):
        raise errors.date_in_future()
    _apply_measurement(row, payload)
    db.commit()
    logger.info("measurement updated athlete_id=%s record_id=%s", athlete.id, measurement_id)
    return measurement_out(row)


def list_measurements(
    db: Session, athlete: Athlete, kind: MeasurementKind | None = None
) -> MeasurementListResponse:
    """The athlete's measurements, oldest `date` first (at most `MAX_LIST`), optionally of one
    kind."""
    where = [Measurement.athlete_id == athlete.id]
    if kind is not None:
        where.append(Measurement.kind == kind)
    total = db.scalar(select(func.count()).select_from(Measurement).where(*where)) or 0
    rows = db.scalars(
        select(Measurement)
        .where(*where)
        .order_by(Measurement.date, Measurement.created_at, Measurement.id)
        .limit(MAX_LIST)
    ).all()
    logger.info("measurements listed athlete_id=%s entries=%d", athlete.id, len(rows))
    return MeasurementListResponse(items=[measurement_out(row) for row in rows], total=total)


def delete_measurement(db: Session, athlete: Athlete, measurement_id: uuid.UUID) -> None:
    row = _owned_measurement(db, athlete, measurement_id)
    db.delete(row)
    db.commit()
    logger.info("measurement deleted athlete_id=%s record_id=%s", athlete.id, measurement_id)
