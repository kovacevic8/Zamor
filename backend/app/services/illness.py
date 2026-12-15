"""Illness notes (docs/API.md "Illness notes", docs/DATA_MODEL.md "Health log"; medical and
biomechanics review 2026-12-04, package H).

A note records symptoms the athlete ticked, never a cause. `evaluate_guidance` is
deterministic and reads one note only: when `fever`, `chest_symptoms` or `breathless_at_rest`
is ticked it shows the pain log's fixed sentence (`app.services.soreness.GUIDANCE_MESSAGE`)
with the tick as the reason. Every query is filtered by the calling athlete's id; another
athlete's note is a 404. No shared read path exists. Log lines carry ids, dates and counts
only: never a symptom or the note.
"""

import logging
import uuid
from collections.abc import Iterable
from datetime import date, datetime
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, IllnessNote
from app.schemas.illness import (
    ILLNESS_SYMPTOMS,
    SYMPTOM_LABELS,
    TRAINED_LABELS,
    TRAINED_VALUES,
    IllnessNoteIn,
    IllnessNoteListResponse,
    IllnessNoteOut,
    IllnessOptionsResponse,
    IllnessSymptom,
    Trained,
)
from app.schemas.soreness import Guidance, GuidanceReasonOut, OptionOut
from app.services.auth import today_in_timezone
from app.services.soreness import GUIDANCE_MESSAGE
from app.services.wellness import check_range

logger = logging.getLogger(__name__)

MAX_RANGE_DAYS = 90
"""`GET /illness-log` accepts `end - start` of at most this many days."""

GUIDANCE_SYMPTOMS: tuple[IllnessSymptom, ...] = ("fever", "chest_symptoms", "breathless_at_rest")
"""The ticks that show the fixed sentence."""

SYMPTOM_REASON_TEXT: dict[IllnessSymptom, str] = {
    "fever": "You ticked: fever.",
    "chest_symptoms": "You ticked: chest symptoms.",
    "breathless_at_rest": "You ticked: breathless at rest.",
}
"""Fixed copy per tick in `GUIDANCE_SYMPTOMS`; each repeats the athlete's own tick."""


def evaluate_guidance(symptoms: Iterable[str]) -> Guidance:
    """The guidance for one note's ticks: a reason `symptom:<id>` per tick in
    `GUIDANCE_SYMPTOMS`, in that order."""
    ticked = set(symptoms)
    reasons = [
        GuidanceReasonOut(code=f"symptom:{symptom}", text=SYMPTOM_REASON_TEXT[symptom])
        for symptom in GUIDANCE_SYMPTOMS
        if symptom in ticked
    ]
    return Guidance(
        show=bool(reasons),
        reasons=[reason.code for reason in reasons],
        reason_details=reasons,
        message=GUIDANCE_MESSAGE if reasons else None,
    )


def to_out(row: IllnessNote) -> IllnessNoteOut:
    symptoms = [symptom for symptom in ILLNESS_SYMPTOMS if symptom in (row.symptoms or ())]
    return IllnessNoteOut(
        id=row.id,
        date=row.date,
        symptoms=symptoms,
        trained=cast(Trained, row.trained),
        note=row.note,
        guidance=evaluate_guidance(symptoms),
    )


def options() -> IllnessOptionsResponse:
    return IllnessOptionsResponse(
        symptoms=[OptionOut(id=s, label=SYMPTOM_LABELS[s]) for s in ILLNESS_SYMPTOMS],
        trained=[OptionOut(id=t, label=TRAINED_LABELS[t]) for t in TRAINED_VALUES],
    )


def _check_date(athlete: Athlete, day: date, now: datetime | None) -> None:
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if day > today:
        raise errors.date_in_future()


def _owned(db: Session, athlete: Athlete, note_id: uuid.UUID) -> IllnessNote:
    row = db.scalar(
        select(IllnessNote).where(IllnessNote.id == note_id, IllnessNote.athlete_id == athlete.id)
    )
    if row is None:
        raise errors.not_found()
    return row


def _apply(row: IllnessNote, payload: IllnessNoteIn) -> IllnessNote:
    row.date = payload.date
    row.symptoms = list(payload.symptoms)
    row.trained = payload.trained
    row.note = payload.note
    return row


def create(
    db: Session, athlete: Athlete, payload: IllnessNoteIn, *, now: datetime | None = None
) -> IllnessNoteOut:
    """Store one note. `date` after today in the athlete's timezone -> 422 `date_in_future`."""
    _check_date(athlete, payload.date, now)
    row = _apply(IllnessNote(athlete_id=athlete.id), payload)
    db.add(row)
    db.commit()
    logger.info(
        "illness note created athlete_id=%s note_id=%s date=%s",
        athlete.id,
        row.id,
        payload.date.isoformat(),
    )
    return to_out(row)


def replace(
    db: Session,
    athlete: Athlete,
    note_id: uuid.UUID,
    payload: IllnessNoteIn,
    *,
    now: datetime | None = None,
) -> IllnessNoteOut:
    """Replace one owned note; unknown or not owned -> 404."""
    row = _owned(db, athlete, note_id)
    _check_date(athlete, payload.date, now)
    _apply(row, payload)
    db.commit()
    logger.info("illness note updated athlete_id=%s note_id=%s", athlete.id, note_id)
    return to_out(row)


def get_range(db: Session, athlete: Athlete, start: date, end: date) -> IllnessNoteListResponse:
    """Notes in `start..end` (at most `MAX_RANGE_DAYS` days, else 422 `invalid_range`), oldest
    first, plus the distinct days that have one."""
    check_range(start, end, MAX_RANGE_DAYS)
    rows = db.scalars(
        select(IllnessNote)
        .where(
            IllnessNote.athlete_id == athlete.id,
            IllnessNote.date >= start,
            IllnessNote.date <= end,
        )
        .order_by(IllnessNote.date, IllnessNote.created_at, IllnessNote.id)
    ).all()
    logger.info(
        "illness notes range athlete_id=%s start=%s end=%s entries=%d",
        athlete.id,
        start.isoformat(),
        end.isoformat(),
        len(rows),
    )
    return IllnessNoteListResponse(
        items=[to_out(row) for row in rows],
        dates=sorted({row.date for row in rows}),
        start=start,
        end=end,
    )


def delete_note(db: Session, athlete: Athlete, note_id: uuid.UUID) -> None:
    """Delete one owned note; unknown or not owned -> 404."""
    row = _owned(db, athlete, note_id)
    db.delete(row)
    db.commit()
    logger.info("illness note deleted athlete_id=%s note_id=%s", athlete.id, note_id)
