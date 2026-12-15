"""Session CRUD, activity corrections and session-level corrections (docs/API.md "Session
endpoints").

Every query is filtered by the calling athlete's id. A row owned by someone else is
indistinguishable from a missing one (404, never 403). No load numbers are computed here.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api import errors
from app.db.base import utcnow
from app.db.models import (
    ACTIVITY_FIELD_ORDER,
    ACTIVITY_MANUAL_FIELDS,
    SESSION_FIELD_ORDER,
    SESSION_MANUAL_FIELDS,
    Activity,
    Athlete,
    Correction,
    LoadEstimateRow,
    ParseRun,
    TrainingSession,
    field_rank,
)
from app.knowledge.loader import get_knowledge_base
from app.schemas.common import Source, Sport, Surface
from app.schemas.parsed_session import ParsedActivity
from app.schemas.session import (
    ActivityOut,
    ActivityPatch,
    CorrectionOut,
    SessionCreateRequest,
    SessionDetail,
    SessionListResponse,
    SessionPatch,
    SessionSummary,
)
from app.schemas.tennis import HumidityBand, TemperatureBand
from app.services import load as load_service
from app.services import matches as match_service
from app.services import session_context
from app.services.auth import today_in_timezone

logger = logging.getLogger(__name__)

PARSE_RUN_SUCCESS = "success"
"""`parse_runs.status` of a run that produced a draft; only these can back a saved session."""


def on_session_changed(db: Session, session: TrainingSession) -> None:
    """Hook called after `create_session`, `patch_activity` and `patch_session` have committed.

    Recomputes and stores the session's load estimate (`app.services.load.store_estimate`,
    docs/LOAD_MODEL.md): the estimate is a pure function of the session, the knowledge base and
    the engine version, so every committed write replaces the one row. `session` is freshly
    reloaded (activities and corrections attached, owner-checked) and `db` has no pending
    changes; the hook commits its own. Tests may monkeypatch this name to observe or skip it.

    The session write is already committed, so a failure here never fails the request: the
    estimate is deferred. The hook rolls back, drops the session's previous row (if any) so an
    estimate of the session as it was before this write is never served as current, logs ids
    and the exception class (never its message, which may quote athlete text) and returns; the
    next read computes the row lazily (docs/API.md "Load endpoints", "Lazy computation").
    """
    session_id, athlete_id = session.id, session.athlete_id
    try:
        load_service.store_estimate(db, session, get_knowledge_base(), request=True)
    except Exception as exc:
        db.rollback()
        logger.warning(
            "load estimate deferred athlete_id=%s session_id=%s error=%s",
            athlete_id,
            session_id,
            type(exc).__name__,
        )
        _discard_estimate(db, session_id, athlete_id)


def _discard_estimate(db: Session, session_id: uuid.UUID, athlete_id: uuid.UUID) -> None:
    """Delete the session's stored estimate (if any) after a failed recompute: no row is better
    than one computed from the session before this write, and the lazy path recomputes it."""
    try:
        row = db.scalar(
            select(LoadEstimateRow).where(
                LoadEstimateRow.session_id == session_id, LoadEstimateRow.athlete_id == athlete_id
            )
        )
        if row is not None:
            db.delete(row)
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(
            "load estimate discard failed athlete_id=%s session_id=%s error=%s",
            athlete_id,
            session_id,
            type(exc).__name__,
        )


def _owned_session_query(athlete: Athlete, session_id: uuid.UUID) -> Select[TrainingSession]:
    return (
        select(TrainingSession)
        .where(TrainingSession.id == session_id, TrainingSession.athlete_id == athlete.id)
        .options(
            selectinload(TrainingSession.activities),
            selectinload(TrainingSession.corrections),
            selectinload(TrainingSession.matches),
            selectinload(TrainingSession.linked_workout),
            selectinload(TrainingSession.origin_workout),
        )
    )


def _get_owned_session(db: Session, athlete: Athlete, session_id: uuid.UUID) -> TrainingSession:
    session = db.scalar(_owned_session_query(athlete, session_id))
    if session is None:
        raise errors.not_found()
    return session


def _activity_row(parsed: ParsedActivity, position: int) -> Activity:
    values = parsed.model_dump(mode="json")
    return Activity(position=position, **values)


def _activity_as_dict(activity: Activity) -> dict[str, Any]:
    return {field: getattr(activity, field) for field in ACTIVITY_FIELD_ORDER}


def _validation_summary(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        message = str(err.get("msg", "invalid value"))
        message = message.removeprefix("Value error, ")
        loc = ".".join(str(item) for item in err.get("loc", ()))
        parts.append(f"{loc}: {message}" if loc else message)
    return "; ".join(parts) or "invalid activity"


def _parse_run_in_use(db: Session, parse_run_id: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(TrainingSession.id).where(TrainingSession.parse_run_id == parse_run_id).limit(1)
        )
        is not None
    )


def _check_parse_run_usable(db: Session, athlete: Athlete, parse_run_id: uuid.UUID) -> None:
    """A save may reference a parse run only when it is the caller's (else 404), succeeded
    (else 422 `parse_run_failed`) and no session references it yet (else 409
    `parse_run_already_used`): one parse run, at most one session, so a repeated save never
    counts the same training twice. The unique index on `sessions.parse_run_id` (migration
    0015) enforces the last rule under concurrency; `create_session` maps its violation to the
    same 409."""
    status = db.scalar(
        select(ParseRun.status).where(
            ParseRun.id == parse_run_id, ParseRun.athlete_id == athlete.id
        )
    )
    if status is None:
        raise errors.parse_run_not_found()
    if status != PARSE_RUN_SUCCESS:
        raise errors.parse_run_failed()
    if _parse_run_in_use(db, parse_run_id):
        raise errors.parse_run_already_used()


def create_session(
    db: Session,
    athlete: Athlete,
    payload: SessionCreateRequest,
    now: datetime | None = None,
    before_commit: Callable[[TrainingSession], None] | None = None,
) -> TrainingSession:
    """Persist a confirmed draft. `clarification` is ignored; `source` is always `reported`.

    A `parse_run_id` must pass `_check_parse_run_usable` (owned, succeeded, not used yet).

    `before_commit`, when given, is called with the flushed session (its id assigned) inside the
    same transaction, so a caller can write a row that references it atomically (accepting a
    planned session links it here)."""
    if payload.parse_run_id is not None:
        _check_parse_run_usable(db, athlete, payload.parse_run_id)

    extras = payload.extras
    if extras is not None:
        match_service.check_tournaments_owned(
            db, athlete, [match.tournament_id for match in extras.matches]
        )

    parsed = payload.session
    timestamp = now if now is not None else utcnow()
    session_date = (
        parsed.session_date
        if parsed.session_date is not None
        else today_in_timezone(athlete.timezone, timestamp)
    )
    session = TrainingSession(
        athlete_id=athlete.id,
        session_date=session_date,
        sport=parsed.sport.value,
        duration_min=parsed.duration_min,
        session_rpe=parsed.session_rpe,
        surface=parsed.surface.value if parsed.surface is not None else None,
        notes=parsed.notes,
        original_text=payload.original_text,
        parse_run_id=payload.parse_run_id,
        overall_confidence=parsed.overall_confidence,
        source=Source.REPORTED.value,
        start_time=payload.start_time,
        # Set by the server only: the time the effort rating was given.
        rpe_rated_at=timestamp if parsed.session_rpe is not None else None,
        effort_legs=payload.effort_legs,
        effort_upper_body=payload.effort_upper_body,
        effort_breathing=payload.effort_breathing,
    )
    distances = {
        item.position: item.reported_distance_m for item in payload.activity_distances or []
    }
    for position, activity in enumerate(parsed.activities):
        row = _activity_row(activity, position)
        row.reported_distance_m = distances.get(position)
        session.activities.append(row)
    if extras is not None:
        session.temperature_band = _json_value(extras.temperature_band)
        session.humidity_band = _json_value(extras.humidity_band)
        session.indoor = extras.indoor
        details = {item.position: item for item in payload.match_details or []}
        for position, match in enumerate(extras.matches):
            session.matches.append(
                match_service.match_row(athlete, match, position, details.get(position))
            )
    db.add(session)
    try:
        if before_commit is not None:
            db.flush()
            before_commit(session)
        db.commit()
    except IntegrityError:
        # A concurrent save of the same draft committed first: the unique index on
        # `sessions.parse_run_id` refused this one (the check above could not see it yet).
        db.rollback()
        if payload.parse_run_id is not None and _parse_run_in_use(db, payload.parse_run_id):
            logger.info(
                "session save refused (parse run already used) athlete_id=%s parse_run_id=%s",
                athlete.id,
                payload.parse_run_id,
            )
            raise errors.parse_run_already_used() from None
        raise
    logger.info(
        "session created athlete_id=%s session_id=%s activities=%d matches=%d parse_run_id=%s",
        athlete.id,
        session.id,
        len(parsed.activities),
        len(session.matches),
        payload.parse_run_id,
    )
    session = _get_owned_session(db, athlete, session.id)
    on_session_changed(db, session)
    return session


MAX_LIST_RANGE_DAYS = 366
"""`GET /sessions?from&to`: the longest date range, in days, both ends inclusive."""


def check_list_range(first: date | None, last: date | None) -> None:
    """With both bounds: `from <= to` and at most `MAX_LIST_RANGE_DAYS` days inclusive, else 422
    `invalid_range`. A single bound is an open-ended filter (paging still bounds the page)."""
    if first is None or last is None:
        return
    if first > last or (last - first).days + 1 > MAX_LIST_RANGE_DAYS:
        raise errors.invalid_range(MAX_LIST_RANGE_DAYS)


def list_sessions(
    db: Session,
    athlete: Athlete,
    limit: int,
    offset: int,
    *,
    first: date | None = None,
    last: date | None = None,
) -> SessionListResponse:
    """The athlete's sessions, newest first, optionally only those dated `first..last`
    (inclusive local dates; `check_list_range`). `total` counts the filtered sessions."""
    check_list_range(first, last)
    base = select(TrainingSession).where(TrainingSession.athlete_id == athlete.id)
    if first is not None:
        base = base.where(TrainingSession.session_date >= first)
    if last is not None:
        base = base.where(TrainingSession.session_date <= last)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.options(
            selectinload(TrainingSession.activities),
            selectinload(TrainingSession.matches),
            selectinload(TrainingSession.linked_workout),
            selectinload(TrainingSession.origin_workout),
        )
        .order_by(TrainingSession.session_date.desc(), TrainingSession.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return SessionListResponse(
        items=[to_summary(row) for row in rows], total=total, limit=limit, offset=offset
    )


def get_session(db: Session, athlete: Athlete, session_id: uuid.UUID) -> TrainingSession:
    return _get_owned_session(db, athlete, session_id)


def patch_activity(
    db: Session,
    athlete: Athlete,
    session_id: uuid.UUID,
    position: int,
    patch: ActivityPatch,
    now: datetime | None = None,
) -> TrainingSession:
    """Apply the fields present in `patch`, re-validate, and record one correction per change."""
    session = _get_owned_session(db, athlete, session_id)
    activity = next((a for a in session.activities if a.position == position), None)
    if activity is None:
        raise errors.not_found()

    current = _activity_as_dict(activity)
    changes = {
        field: getattr(patch, field)
        for field in patch.model_fields_set
        if field not in ACTIVITY_MANUAL_FIELDS
    }
    # Hand-entered columns that are not `ParsedActivity` fields (`reported_distance_m`):
    # validated by `ActivityPatch` itself, applied after the parsed fields, one correction each.
    manual = {
        field: getattr(patch, field)
        for field in ACTIVITY_MANUAL_FIELDS
        if field in patch.model_fields_set
    }
    try:
        merged = ParsedActivity.model_validate({**current, **changes})
    except ValidationError as exc:
        raise errors.invalid_activity(_validation_summary(exc)) from None

    before_values = ParsedActivity.model_validate(current).model_dump(mode="json")
    after_values = merged.model_dump(mode="json")
    timestamp = now if now is not None else utcnow()
    changed: list[str] = []
    for field in ACTIVITY_FIELD_ORDER:
        if field not in changes or before_values[field] == after_values[field]:
            continue
        setattr(activity, field, after_values[field])
        db.add(
            Correction(
                athlete_id=athlete.id,
                session_id=session.id,
                activity_id=activity.id,
                field=field,
                before=before_values[field],
                after=after_values[field],
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        changed.append(field)
    for field, after in manual.items():
        before = getattr(activity, field)
        if before == after:
            continue
        setattr(activity, field, after)
        db.add(
            Correction(
                athlete_id=athlete.id,
                session_id=session.id,
                activity_id=activity.id,
                field=field,
                before=before,
                after=after,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        changed.append(field)
    if changed:
        activity.updated_at = timestamp
    session.updated_at = timestamp
    db.commit()
    logger.info(
        "activity patched athlete_id=%s session_id=%s position=%d fields=%s",
        athlete.id,
        session.id,
        position,
        ",".join(changed),
    )
    session = _get_owned_session(db, athlete, session.id)
    on_session_changed(db, session)
    return session


def _json_value(value: Any) -> Any:
    """A patch value as the JSON value a correction stores (an enum as its string, a time of
    day as `HH:MM:SS`)."""
    if isinstance(value, time):
        return value.isoformat()
    return value.value if isinstance(value, StrEnum) else value


def patch_session(
    db: Session,
    athlete: Athlete,
    session_id: uuid.UUID,
    patch: SessionPatch,
    *,
    now: datetime | None = None,
) -> SessionDetail:
    """Apply the session-level fields present in `patch` and record one correction per change.

    Only `SESSION_FIELD_ORDER` fields are touched, in that order (Phase 4 adds the weather
    context: `temperature_band`, `humidity_band`, `indoor`), then the hand-entered
    `SESSION_MANUAL_FIELDS` (`start_time` and the three `effort_*` ratings, migration 0030);
    activities and matches are untouched. Each changed field writes a `corrections` row with
    `activity_id = null`. A changed `session_rpe` also sets `rpe_rated_at` (the patch time, or
    null when the rating is cleared); sending the stored rating leaves it alone. No load number
    is computed here (`on_session_changed`).
    """
    session = _get_owned_session(db, athlete, session_id)
    timestamp = now if now is not None else utcnow()
    changes = {field: _json_value(getattr(patch, field)) for field in patch.model_fields_set}
    changed: list[str] = []
    for field in (*SESSION_FIELD_ORDER, *SESSION_MANUAL_FIELDS):
        if field not in changes:
            continue
        before = _json_value(getattr(session, field))
        after = changes[field]
        if before == after:
            continue
        setattr(session, field, getattr(patch, field) if field == "start_time" else after)
        if field == "session_rpe":
            session.rpe_rated_at = timestamp if after is not None else None
        db.add(
            Correction(
                athlete_id=athlete.id,
                session_id=session.id,
                activity_id=None,
                field=field,
                before=before,
                after=after,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
        changed.append(field)
    session.updated_at = timestamp
    db.commit()
    logger.info(
        "session patched athlete_id=%s session_id=%s fields=%s",
        athlete.id,
        session.id,
        ",".join(changed),
    )
    session = _get_owned_session(db, athlete, session.id)
    on_session_changed(db, session)
    return to_detail(db, athlete, session)


def delete_session(
    db: Session,
    athlete: Athlete,
    session_id: uuid.UUID,
    now: datetime | None = None,
) -> None:
    """Hard-delete the session (activities, corrections and matches cascade); scrub its parse
    run. A parse run backs at most one session (`_check_parse_run_usable`, unique index), so
    the scrub never touches a run another session still uses."""
    session = _get_owned_session(db, athlete, session_id)
    if session.parse_run_id is not None:
        run = db.scalar(
            select(ParseRun).where(
                ParseRun.id == session.parse_run_id, ParseRun.athlete_id == athlete.id
            )
        )
        if run is not None:
            run.input_text = None
            run.raw_output = None
            run.errors = None
            run.scrubbed_at = now if now is not None else utcnow()
    db.delete(session)
    db.commit()
    logger.info("session deleted athlete_id=%s session_id=%s", athlete.id, session_id)


def logged_minutes(session: TrainingSession) -> float:
    """The session's logged minutes: `duration_min`, else the sum of its activities' durations
    (0 when neither is logged). Used for equipment usage and surface exposure (Phase 4)."""
    if session.duration_min is not None:
        return session.duration_min
    return sum(
        activity.duration_min
        for activity in session.activities
        if activity.duration_min is not None
    )


def to_summary(session: TrainingSession) -> SessionSummary:
    return SessionSummary.model_validate(session)


def to_detail(db: Session, athlete: Athlete, session: TrainingSession) -> SessionDetail:
    """The owner's view of one of `athlete`'s own sessions, with the derived timing and heart
    rate context of `app.services.session_context` (never part of a shared payload)."""
    end = session_context.session_end(
        session.session_date, session.start_time, session.duration_min, athlete.timezone
    )
    rated_at = session.rpe_rated_at if session.session_rpe is not None else None
    workout = session.linked_workout or session.origin_workout
    activities = sorted(session.activities, key=lambda a: a.position)
    position_of: dict[uuid.UUID, int] = {activity.id: activity.position for activity in activities}

    def _position(correction: Correction) -> int | None:
        return None if correction.activity_id is None else position_of.get(correction.activity_id)

    # Activity-level and session-level rows together, oldest first. Rows written by one PATCH
    # share a `created_at`, so the field's rank breaks the tie: `ACTIVITY_FIELD_ORDER` for
    # activity rows, then `SESSION_FIELD_ORDER` for session rows (the DB relationship orders the
    # same way; sorting here keeps the API order independent of the backend). Activity
    # `position` is the last key so equal ranks are deterministic too.
    corrections = sorted(
        ((_position(correction), correction) for correction in session.corrections),
        key=lambda item: (
            item[1].created_at,
            field_rank(item[1].field, session_level=item[1].activity_id is None),
            -1 if item[0] is None else item[0],
        ),
    )
    return SessionDetail(
        id=session.id,
        session_date=session.session_date,
        sport=Sport(session.sport),
        duration_min=session.duration_min,
        session_rpe=session.session_rpe,
        surface=Surface(session.surface) if session.surface is not None else None,
        activity_count=len(activities),
        match_count=len(session.matches),
        overall_confidence=session.overall_confidence,
        source=Source(session.source),
        created_at=session.created_at,
        wearable_linked=session.wearable_linked,
        updated_at=session.updated_at,
        matches=[match_service.to_out(match, session.session_date) for match in session.matches],
        temperature_band=(
            TemperatureBand(session.temperature_band) if session.temperature_band else None
        ),
        humidity_band=HumidityBand(session.humidity_band) if session.humidity_band else None,
        indoor=session.indoor,
        start_time=session.start_time,
        rpe_rated_at=rated_at,
        effort_legs=session.effort_legs,
        effort_upper_body=session.effort_upper_body,
        effort_breathing=session.effort_breathing,
        hours_since_previous_session=session_context.hours_since_previous_session(
            db, athlete, session
        ),
        rating_delay_hours=session_context.rating_delay_hours(end, rated_at),
        rating_recalled=session_context.rating_recalled(
            session.session_date, end, rated_at, athlete.timezone
        ),
        avg_hr_pct_of_max=session_context.avg_hr_pct_of_max(
            workout.avg_hr if workout is not None else None, athlete.max_heart_rate
        ),
        notes=session.notes,
        original_text=session.original_text,
        parse_run_id=session.parse_run_id,
        activities=[ActivityOut.model_validate(activity) for activity in activities],
        corrections=[
            CorrectionOut(
                id=correction.id,
                session_id=correction.session_id,
                activity_id=correction.activity_id,
                activity_position=position,
                field=correction.field,
                before=correction.before,
                after=correction.after,
                created_at=correction.created_at,
            )
            for position, correction in corrections
        ],
    )
