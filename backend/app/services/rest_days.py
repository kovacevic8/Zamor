"""Rest days: days the athlete marked as rest (docs/API.md "Rest days", docs/DATA_MODEL.md
"Rest days", docs/LOAD_MODEL.md section 6.16).

A mark is a stated fact with no number. Nothing here computes or changes a load value; the
load service reads the dates to tell a rest day from a not-logged day. Every query is filtered
by the calling athlete's id. Log lines carry ids, dates and counts only.
"""

import logging
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import errors
from app.db.base import utcnow
from app.db.models import Athlete, RestDay
from app.schemas.rest_days import RestDayListResponse, RestDayOut
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

MAX_RANGE_DAYS = 90
"""`GET /rest-days` accepts `end - start` of at most this many days."""


def rest_dates(db: Session, athlete: Athlete, start: date, end: date) -> set[date]:
    """The athlete's rest-day dates in `start..end` inclusive."""
    return set(
        db.scalars(
            select(RestDay.date).where(
                RestDay.athlete_id == athlete.id, RestDay.date >= start, RestDay.date <= end
            )
        ).all()
    )


def _owned(db: Session, athlete: Athlete, day: date) -> RestDay | None:
    return db.scalar(select(RestDay).where(RestDay.athlete_id == athlete.id, RestDay.date == day))


def mark(db: Session, athlete: Athlete, day: date, *, now: datetime | None = None) -> RestDayOut:
    """Mark `day` as a rest day. Idempotent: a day already marked is returned unchanged.

    `day` after today in the athlete's timezone -> 422 `date_in_future`. A day that has a
    session can be marked; the mark is ignored while the session exists (the session wins).
    """
    today = today_in_timezone(athlete.timezone, now if now is not None else utcnow())
    if day > today:
        raise errors.date_in_future()
    created = False
    if _owned(db, athlete, day) is None:
        db.add(RestDay(athlete_id=athlete.id, date=day))
        try:
            db.commit()
            created = True
        except IntegrityError:
            # Lost a race on the unique (athlete_id, date): the day is marked, which is the goal.
            db.rollback()
    logger.info(
        "rest day %s athlete_id=%s date=%s",
        "marked" if created else "already marked",
        athlete.id,
        day.isoformat(),
    )
    return RestDayOut(date=day)


def unmark(db: Session, athlete: Athlete, day: date) -> None:
    """Remove the rest-day mark of `day`; none -> 404."""
    row = _owned(db, athlete, day)
    if row is None:
        raise errors.not_found()
    db.delete(row)
    db.commit()
    logger.info("rest day unmarked athlete_id=%s date=%s", athlete.id, day.isoformat())


def get_range(db: Session, athlete: Athlete, start: date, end: date) -> RestDayListResponse:
    """Rest days in `start..end` (at most `MAX_RANGE_DAYS` days, else 422 `invalid_range`)."""
    if start > end or (end - start).days > MAX_RANGE_DAYS:
        raise errors.invalid_range(MAX_RANGE_DAYS)
    days = sorted(rest_dates(db, athlete, start, end))
    logger.info(
        "rest days range athlete_id=%s start=%s end=%s entries=%d",
        athlete.id,
        start.isoformat(),
        end.isoformat(),
        len(days),
    )
    return RestDayListResponse(items=[RestDayOut(date=day) for day in days], start=start, end=end)
