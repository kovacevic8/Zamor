"""Equipment (rackets, strings, shoes) and their dated events (docs/API.md "Equipment",
docs/DATA_MODEL.md "Phase 4"; AC4.4).

Display only (Phase 4 decision 5): no reminders and no wear or injury claims. The one derived
number, `usage_minutes_since_last_event`, is the sum of the athlete's logged tennis minutes
(`logged_minutes`: `duration_min`, else the activities' durations) over sessions dated strictly
after the item's latest `restrung`, `replaced` or `started_using` event; it is null for an
inactive item or one without such an event. Every item is assumed to be in use for every tennis
session (equipment is not linked to sessions). Every query is filtered by the calling athlete's
id (another athlete's item or event is a 404, never a 403). Log lines carry ids only, never a
name, a detail or a note.
"""

import logging
import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, Equipment, EquipmentEvent, TrainingSession
from app.schemas.common import Sport
from app.schemas.tennis import (
    USAGE_RESET_EVENTS,
    EquipmentDetail,
    EquipmentDetails,
    EquipmentEventIn,
    EquipmentEventKind,
    EquipmentEventOut,
    EquipmentIn,
    EquipmentKind,
    EquipmentListResponse,
    EquipmentOut,
    EquipmentPatch,
)
from app.services.auth import today_in_timezone
from app.services.sessions import logged_minutes

logger = logging.getLogger(__name__)

_KIND_ORDER = {kind.value: index for index, kind in enumerate(EquipmentKind)}
_RESET_KINDS = {kind.value for kind in USAGE_RESET_EVENTS}


# --- pure helpers ----------------------------------------------------------------------------


def _event_key(event: EquipmentEvent) -> tuple[date, datetime]:
    return (event.date, event.created_at)


def latest_event(events: Sequence[EquipmentEvent]) -> EquipmentEvent | None:
    """The latest event of any kind (by date, then creation)."""
    return max(events, key=_event_key, default=None)


def usage_anchor(item: Equipment) -> date | None:
    """The date usage counts from: the latest reset event's date, or None (inactive item or no
    reset event)."""
    if not item.active:
        return None
    resets = [event for event in item.events if event.kind in _RESET_KINDS]
    latest = latest_event(resets)
    return None if latest is None else latest.date


def usage_minutes(anchor: date | None, sessions: Sequence[TrainingSession]) -> float | None:
    """Logged tennis minutes of `sessions` dated strictly after `anchor`; None without one."""
    if anchor is None:
        return None
    return float(
        sum(
            logged_minutes(session)
            for session in sessions
            if session.sport == Sport.TENNIS.value and session.session_date > anchor
        )
    )


# --- rows -> DTOs ----------------------------------------------------------------------------


def _event_out(event: EquipmentEvent) -> EquipmentEventOut:
    return EquipmentEventOut(
        id=event.id,
        equipment_id=event.equipment_id,
        kind=EquipmentEventKind(event.kind),
        date=event.date,
        note=event.note,
        created_at=event.created_at,
    )


def _fields(item: Equipment, sessions: Sequence[TrainingSession]) -> dict[str, object]:
    last = latest_event(item.events)
    return {
        "id": item.id,
        "kind": EquipmentKind(item.kind),
        "name": item.name,
        "details": (
            EquipmentDetails.model_validate(item.details) if item.details is not None else None
        ),
        "active": item.active,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "last_event": _event_out(last) if last is not None else None,
        "usage_minutes_since_last_event": usage_minutes(usage_anchor(item), sessions),
    }


def _to_out(item: Equipment, sessions: Sequence[TrainingSession]) -> EquipmentOut:
    return EquipmentOut.model_validate(_fields(item, sessions))


def _to_detail(item: Equipment, sessions: Sequence[TrainingSession]) -> EquipmentDetail:
    events = sorted(item.events, key=_event_key, reverse=True)
    return EquipmentDetail.model_validate(
        {**_fields(item, sessions), "events": [_event_out(event) for event in events]}
    )


# --- queries ---------------------------------------------------------------------------------


def _tennis_sessions_after(
    db: Session, athlete: Athlete, anchors: Sequence[date | None]
) -> list[TrainingSession]:
    """The athlete's tennis sessions dated after the earliest anchor (none without anchors)."""
    known = [anchor for anchor in anchors if anchor is not None]
    if not known:
        return []
    return list(
        db.scalars(
            select(TrainingSession)
            .where(
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.sport == Sport.TENNIS.value,
                TrainingSession.session_date > min(known),
            )
            .options(selectinload(TrainingSession.activities))
        )
    )


def _owned(db: Session, athlete: Athlete, equipment_id: uuid.UUID) -> Equipment:
    item = db.scalar(
        select(Equipment)
        .where(Equipment.id == equipment_id, Equipment.athlete_id == athlete.id)
        .options(selectinload(Equipment.events))
    )
    if item is None:
        raise errors.not_found()
    return item


def _detail(db: Session, athlete: Athlete, item: Equipment) -> EquipmentDetail:
    return _to_detail(item, _tennis_sessions_after(db, athlete, [usage_anchor(item)]))


# --- endpoints' services ---------------------------------------------------------------------


def list_equipment(db: Session, athlete: Athlete) -> EquipmentListResponse:
    items = list(
        db.scalars(
            select(Equipment)
            .where(Equipment.athlete_id == athlete.id)
            .options(selectinload(Equipment.events))
        )
    )
    items.sort(key=lambda item: (not item.active, _KIND_ORDER[item.kind], item.created_at))
    sessions = _tennis_sessions_after(db, athlete, [usage_anchor(item) for item in items])
    return EquipmentListResponse(items=[_to_out(item, sessions) for item in items])


def get(db: Session, athlete: Athlete, equipment_id: uuid.UUID) -> EquipmentDetail:
    return _detail(db, athlete, _owned(db, athlete, equipment_id))


def create(db: Session, athlete: Athlete, payload: EquipmentIn) -> EquipmentDetail:
    item = Equipment(
        athlete_id=athlete.id,
        kind=payload.kind.value,
        name=payload.name,
        details=payload.details.model_dump(mode="json") if payload.details is not None else None,
        active=payload.active,
    )
    db.add(item)
    db.commit()
    logger.info("equipment created athlete_id=%s equipment_id=%s", athlete.id, item.id)
    return get(db, athlete, item.id)


def patch(
    db: Session, athlete: Athlete, equipment_id: uuid.UUID, payload: EquipmentPatch
) -> EquipmentDetail:
    """Apply the keys present (`details` is replaced as a whole; null clears it)."""
    item = _owned(db, athlete, equipment_id)
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        item.name = payload.name
    if "active" in fields and payload.active is not None:
        item.active = payload.active
    if "details" in fields:
        item.details = (
            payload.details.model_dump(mode="json") if payload.details is not None else None
        )
    item.updated_at = utcnow()
    db.commit()
    logger.info(
        "equipment patched athlete_id=%s equipment_id=%s fields=%s",
        athlete.id,
        item.id,
        ",".join(sorted(fields)),
    )
    return get(db, athlete, item.id)


def delete(db: Session, athlete: Athlete, equipment_id: uuid.UUID) -> None:
    """Delete the item and its events."""
    item = _owned(db, athlete, equipment_id)
    db.delete(item)
    db.commit()
    logger.info("equipment deleted athlete_id=%s equipment_id=%s", athlete.id, equipment_id)


def add_event(
    db: Session,
    athlete: Athlete,
    equipment_id: uuid.UUID,
    payload: EquipmentEventIn,
    *,
    now: datetime | None = None,
) -> EquipmentEventOut:
    """Record a dated event (not after today in the athlete's timezone: `422 date_in_future`).
    Recording an event never changes `active`; the athlete does that explicitly."""
    item = _owned(db, athlete, equipment_id)
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if payload.date > today:
        raise errors.date_in_future()
    event = EquipmentEvent(
        athlete_id=athlete.id,
        equipment_id=item.id,
        kind=payload.kind.value,
        date=payload.date,
        note=payload.note,
    )
    db.add(event)
    db.commit()
    logger.info(
        "equipment event created athlete_id=%s equipment_id=%s event_id=%s",
        athlete.id,
        item.id,
        event.id,
    )
    return _event_out(event)


def delete_event(db: Session, athlete: Athlete, event_id: uuid.UUID) -> None:
    event = db.scalar(
        select(EquipmentEvent)
        .join(Equipment, Equipment.id == EquipmentEvent.equipment_id)
        .where(
            EquipmentEvent.id == event_id,
            EquipmentEvent.athlete_id == athlete.id,
            Equipment.athlete_id == athlete.id,
        )
    )
    if event is None:
        raise errors.not_found()
    db.delete(event)
    db.commit()
    logger.info("equipment event deleted athlete_id=%s event_id=%s", athlete.id, event_id)
