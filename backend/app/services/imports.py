"""Wearable imports and reconciliation (Phase 6 AC6.1, AC6.2; docs/API.md "Imports",
"Reconciliation"; docs/LOAD_MODEL.md section 11.1).

Imports store workouts and daily recovery values only; **an imported workout never counts toward
load on its own** (the weekly aggregation reads logged sessions only). A workout reaches the load
model only when its owner confirms it:

- link with `use_wearable_duration=true`: the session's duration becomes the workout's
  (`end - start`, the engine's `linked_duration_choice`), its source becomes `wearable`, one
  session-level correction is recorded and the load is recomputed through the normal session
  pipeline (`sessions.on_session_changed`). Linking without it changes nothing on the session.
- add as a session: a new session from the engine's `wearable_session_inputs` (duration from the
  device, the athlete's RPE), one knowledge-base activity, recomputed the same way.

Links are one-to-one: a workout links to one session, a session to one workout (unique
`linked_session_id` / `created_session_id`, plus a check against the other column). Re-imports
are idempotent: an existing (`source_app`, `source_key`) or recovery (metric, date,
`source_app`) is never changed. Every query is filtered by the athlete; another athlete's
workout or session is a 404. Upload files are deleted right after parsing. Log lines carry ids
and counts only.
"""

import datetime as dt
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from starlette.requests import Request

from app.api import errors
from app.core.config import Settings
from app.core.rate_limit import DatabaseRateLimiter
from app.core.uploads import job_temp_path, new_temp_path, receive_file, remove_quietly
from app.db.base import utcnow
from app.db.models import (
    Activity,
    Athlete,
    Correction,
    ImportBatch,
    ImportJob,
    ProviderConnection,
    RecoveryMetricRow,
    TrainingSession,
    WearableWorkout,
)
from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.reconcile import (
    FAMILY_COMPATIBILITY,
    WEARABLE_SESSION_CONFIDENCE,
    WORKOUT_TYPE_FAMILY,
    ImportedWorkout,
    LoggedSessionRef,
    WorkoutFamily,
    activity_family,
    linked_duration_choice,
    local_date_of,
    normalize_workout_type,
    session_families,
    suggest_links,
    wearable_session_inputs,
)
from app.schemas.common import ActivityKind, Source, Sport
from app.schemas.imports import (
    AddAsSessionRequest,
    BatchSourceApp,
    ImportBatchIn,
    ImportCounts,
    ImportJobErrorCode,
    ImportJobOut,
    ImportJobStatus,
    ImportResult,
    LinkRequest,
    LinkSuggestionOut,
    SourceApp,
    SuggestedSession,
    WorkoutListResponse,
    WorkoutOut,
    WorkoutReviewItem,
    WorkoutStatus,
    WorkoutStatusFilter,
)
from app.services import apple_health
from app.services import sessions as sessions_service
from app.services.shared_reads import shared_activity_name

logger = logging.getLogger(__name__)

OnStored = Callable[[Session, ImportBatch, ImportCounts], None]
"""Called by `store_import` inside its transaction, just before the commit."""

WEARABLE = Source.WEARABLE.value
FUTURE_TOLERANCE = dt.timedelta(days=1)
"""Items dated more than a day after "now" are skipped (clock skew allowance)."""
MAX_SESSION_DURATION_MIN = 600.0
"""The longest session duration the session contract accepts (`DurationMin`)."""
KEY_CHUNK = 500

RECOVERY_CONFIDENCE: dict[str, float] = {
    "resting_hr": 0.9,
    "hrv_sdnn": 0.8,
    "hrv_rmssd": 0.8,
    "sleep_min": 0.8,
}
"""Confidence of an imported daily value (expert default, docs/DATA_MODEL.md "Phase 6"): resting
heart rate is a device-computed daily value; HRV (SDNN, Apple; RMSSD, Health Connect through a
companion app) is a short, posture-sensitive reading whose context the batch does not carry;
wrist-based sleep staging has its own uncertainty. (Provider connections set their own: WHOOP's
and Garmin's overnight RMSSD is 0.85, docs/INTEGRATIONS.md section 4.)"""
SLEEP_IN_BED_CONFIDENCE = 0.6
"""Sleep from `InBed` intervals only (no asleep stage that night): time in bed, not asleep."""

GENERIC_ACTIVITY: dict[str, str | None] = {
    "tennis": "tennis_point_play",
    "running": "easy_run",
    "cycling": "easy_bike",
    "mobility": "general_mobility",
    "racket_other": None,
    "strength": None,
    "walking": None,
    "hiit": None,
    "swimming": None,
    "other": None,
}
"""The knowledge-base activity an added workout gets when the athlete picks none. Only
minutes-based entries apply; families without one get an unmapped activity (fixed label)."""
GENERIC_BY_TYPE: dict[str, str] = {"jump_rope": "jump_rope"}
FAMILY_SPORT: dict[str, Sport] = {
    "tennis": Sport.TENNIS,
    "running": Sport.RUNNING,
    "strength": Sport.STRENGTH,
    "swimming": Sport.SWIMMING,
}
FAMILY_KIND: dict[str, ActivityKind] = {
    "tennis": ActivityKind.SPORT_DRILL,
    "racket_other": ActivityKind.SPORT_DRILL,
    "strength": ActivityKind.STRENGTH,
    "mobility": ActivityKind.MOBILITY,
    "other": ActivityKind.OTHER,
}
FAMILY_LABEL: dict[str, str] = {
    "tennis": "Imported tennis workout",
    "racket_other": "Imported racket sport workout",
    "strength": "Imported strength workout",
    "running": "Imported running workout",
    "cycling": "Imported cycling workout",
    "walking": "Imported walking workout",
    "hiit": "Imported interval workout",
    "mobility": "Imported mobility workout",
    "swimming": "Imported swimming workout",
    "other": "Imported workout",
}
ADDED_ASSUMPTION = "Duration from an imported workout"


# --- normalized items -------------------------------------------------------------------------


@dataclass(frozen=True)
class NormalizedWorkout:
    source_key: str
    workout_type: str
    start: dt.datetime
    end: dt.datetime
    avg_hr: float | None
    max_hr: float | None
    distance_m: float | None


@dataclass(frozen=True)
class NormalizedRecovery:
    metric: str
    date: dt.date
    value: float
    confidence: float


def known_workout_type(raw: str) -> str:
    """The engine-normalized type when the engine knows it, else `other` (never free text)."""
    normalized = normalize_workout_type(raw)
    return normalized if normalized in WORKOUT_TYPE_FAMILY else "other"


def family_of(workout_type: str) -> WorkoutFamily:
    return WORKOUT_TYPE_FAMILY.get(workout_type, "other")


def import_window(now: dt.datetime, settings: Settings) -> tuple[dt.datetime, dt.datetime]:
    return now - dt.timedelta(days=settings.import_max_age_days), now + FUTURE_TOLERANCE


# --- storage ----------------------------------------------------------------------------------


def _existing_workouts(
    db: Session, athlete: Athlete, source_app: str, keys: Sequence[str]
) -> dict[str, WearableWorkout]:
    found: dict[str, WearableWorkout] = {}
    for offset in range(0, len(keys), KEY_CHUNK):
        chunk = keys[offset : offset + KEY_CHUNK]
        for row in db.scalars(
            select(WearableWorkout).where(
                WearableWorkout.athlete_id == athlete.id,
                WearableWorkout.source_app == source_app,
                WearableWorkout.source_key.in_(chunk),
            )
        ):
            found[row.source_key] = row
    return found


def _existing_days(
    db: Session, athlete: Athlete, source_app: str
) -> dict[tuple[str, dt.date], RecoveryMetricRow]:
    rows = db.scalars(
        select(RecoveryMetricRow).where(
            RecoveryMetricRow.athlete_id == athlete.id,
            RecoveryMetricRow.source_app == source_app,
        )
    )
    return {(row.metric, row.date): row for row in rows}


@dataclass(frozen=True)
class ProviderStoreOptions:
    """How a provider sync (docs/INTEGRATIONS.md section 4 "Updates") differs from a file or
    batch import, where nothing stored ever changes:

    - `refresh_unreviewed`: an existing workout that is still `unreviewed` takes the new values
      (a linked, added or ignored workout never changes).
    - recovery values replace the stored value of the same metric and date.
    - `replace_window`: the first and last date the fetch fully covered; when `complete`, this
      source's stored recovery values on those dates that the fetch did not report are deleted.
    """

    refresh_unreviewed: bool = True
    replace_window: tuple[dt.date, dt.date] | None = None
    complete: bool = False
    connection_id: uuid.UUID | None = None
    """The provider connection the data came through. The store first locks that row
    (`SELECT ... FOR UPDATE`) and stores only while it exists and is `active`, in the same
    transaction; `disconnect` takes the same lock before deleting, so data fetched while the
    athlete disconnects never reappears afterwards (`ConnectionGoneError`)."""


class ConnectionGoneError(Exception):
    """The provider connection was deleted or is no longer `active`: nothing was stored."""


def _refresh_workout(row: WearableWorkout, item: NormalizedWorkout, tz: ZoneInfo) -> bool:
    """Copy `item`'s values onto an unreviewed `row`; True when anything changed."""
    values = {
        "workout_type": item.workout_type,
        "family": family_of(item.workout_type),
        "start_at": item.start,
        "end_at": item.end,
        "local_date": local_date_of(item.start, tz),
        "duration_min": (item.end - item.start).total_seconds() / 60.0,
        "avg_hr": item.avg_hr,
        "max_hr": item.max_hr,
        "distance_m": item.distance_m,
    }
    changed = False
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed = True
    return changed


def _store_once(
    db: Session,
    athlete: Athlete,
    source_app: SourceApp,
    kind: str,
    workouts: Sequence[NormalizedWorkout],
    recovery: Sequence[NormalizedRecovery],
    skipped: int,
    provider: ProviderStoreOptions | None = None,
    on_stored: OnStored | None = None,
) -> ImportResult:
    if provider is not None and provider.connection_id is not None:
        live = db.scalar(
            select(ProviderConnection.id)
            .where(
                ProviderConnection.id == provider.connection_id,
                ProviderConnection.status == "active",
            )
            .with_for_update()
        )
        if live is None:
            db.rollback()
            logger.info(
                "import skipped connection_id=%s reason=connection_gone", provider.connection_id
            )
            raise ConnectionGoneError()
    tz = ZoneInfo(athlete.timezone)
    batch = ImportBatch(athlete_id=athlete.id, source_app=source_app.value, kind=kind, counts={})
    db.add(batch)
    db.flush()

    existing = _existing_workouts(db, athlete, source_app.value, [w.source_key for w in workouts])
    workouts_new = workouts_existing = 0
    seen: set[str] = set()
    for item in workouts:
        if item.source_key in seen:
            skipped += 1  # a duplicate inside this import: the first one wins
            continue
        seen.add(item.source_key)
        found = existing.get(item.source_key)
        if found is not None:
            workouts_existing += 1
            if (
                provider is not None
                and provider.refresh_unreviewed
                and found.status == WorkoutStatus.UNREVIEWED.value
            ):
                _refresh_workout(found, item, tz)
            continue
        db.add(
            WearableWorkout(
                athlete_id=athlete.id,
                source_app=source_app.value,
                source_key=item.source_key,
                workout_type=item.workout_type,
                family=family_of(item.workout_type),
                start_at=item.start,
                end_at=item.end,
                local_date=local_date_of(item.start, tz),
                duration_min=(item.end - item.start).total_seconds() / 60.0,
                avg_hr=item.avg_hr,
                max_hr=item.max_hr,
                distance_m=item.distance_m,
                source=WEARABLE,
                confidence=WEARABLE_SESSION_CONFIDENCE,
                status=WorkoutStatus.UNREVIEWED.value,
                import_batch_id=batch.id,
            )
        )
        workouts_new += 1

    days = _existing_days(db, athlete, source_app.value)
    recovery_new = recovery_existing = 0
    reported: set[tuple[str, dt.date]] = set()
    for value in recovery:
        key = (value.metric, value.date)
        stored = days.get(key)
        if key in reported:
            recovery_existing += 1  # a repeated metric-day inside one import: the first wins
            continue
        reported.add(key)
        if stored is not None:
            if provider is not None and (
                stored.value != value.value or stored.confidence != value.confidence
            ):
                stored.value = value.value
                stored.confidence = value.confidence
                recovery_new += 1  # replaced by the provider's current value
            else:
                recovery_existing += 1
            continue
        row = RecoveryMetricRow(
            athlete_id=athlete.id,
            metric=value.metric,
            date=value.date,
            value=value.value,
            source_app=source_app.value,
            source=WEARABLE,
            confidence=value.confidence,
            import_batch_id=batch.id,
        )
        db.add(row)
        days[key] = row
        recovery_new += 1

    recovery_removed = 0
    if provider is not None and provider.complete and provider.replace_window is not None:
        first, last = provider.replace_window
        for (metric, day), row in days.items():
            if first <= day <= last and (metric, day) not in reported:
                db.delete(row)
                recovery_removed += 1

    counts = ImportCounts(
        workouts_new=workouts_new,
        workouts_existing=workouts_existing,
        recovery_days=recovery_new,
        recovery_existing=recovery_existing,
        skipped=skipped,
    )
    batch.counts = counts.model_dump()
    if on_stored is not None:
        on_stored(db, batch, counts)
    db.commit()
    logger.info(
        "import stored athlete_id=%s batch_id=%s source_app=%s kind=%s workouts_new=%d "
        "workouts_existing=%d recovery_new=%d recovery_existing=%d recovery_removed=%d "
        "skipped=%d",
        athlete.id,
        batch.id,
        source_app.value,
        kind,
        workouts_new,
        workouts_existing,
        recovery_new,
        recovery_existing,
        recovery_removed,
        skipped,
    )
    return ImportResult(batch_id=batch.id, source_app=source_app, counts=counts)


def store_import(
    db: Session,
    athlete: Athlete,
    source_app: SourceApp,
    kind: str,
    workouts: Sequence[NormalizedWorkout],
    recovery: Sequence[NormalizedRecovery],
    skipped: int,
    provider: ProviderStoreOptions | None = None,
    on_stored: OnStored | None = None,
) -> ImportResult:
    """Store one import in a single transaction (all or nothing). A concurrent import of the
    same items loses the unique-constraint race; it is retried once and then sees them as
    existing. `provider` (provider connections only) enables the update rules of
    `ProviderStoreOptions`; file and batch imports never change a stored row. `on_stored` runs
    in the same transaction just before the commit (the background file import marks its job
    `done` there, so the job and the stored rows commit together)."""
    args = (db, athlete, source_app, kind, workouts, recovery, skipped, provider, on_stored)
    try:
        return _store_once(*args)
    except IntegrityError:
        db.rollback()
        return _store_once(*args)


# --- Apple Health file ------------------------------------------------------------------------


def check_import_rate(db: Session, limiter: DatabaseRateLimiter, user_id: uuid.UUID) -> None:
    """Count one import for `user_id` (any outcome), or raise `429 rate_limited`."""
    retry_after = limiter.consume(db, f"user:{user_id}")
    if retry_after is not None:
        logger.info("import rate limited user_id=%s", user_id)
        raise errors.import_rate_limited(retry_after)


def check_apple_health_file(path: Path, extension: str | None) -> str:
    """The export kind (`zip` or `xml`) of the upload at `path`, decided by its first bytes and
    matching the client's extension, else `415 unsupported_import_file`."""
    kind = apple_health.sniff_kind(path)
    if kind is None or extension not in (".zip", ".xml") or extension != f".{kind}":
        raise errors.unsupported_import_file()
    return kind


def import_apple_health_file(
    db: Session,
    athlete: Athlete,
    path: Path,
    kind: str,
    settings: Settings,
    now: dt.datetime,
    on_stored: OnStored | None = None,
) -> ImportResult:
    """Parse the export at `path` (already on disk, `kind` from `check_apple_health_file`) and
    store what it keeps. `422 invalid_import` / `413 import_too_large` when the content is not
    a readable export or passes a cap; nothing is stored then."""
    not_before, not_after = import_window(now, settings)
    try:
        with apple_health.open_export(
            path,
            kind,
            max_uncompressed=settings.import_max_uncompressed_bytes,
            max_members=settings.import_max_zip_members,
        ) as stream:
            parsed = apple_health.parse_export(
                stream,
                tz=ZoneInfo(athlete.timezone),
                not_before=not_before,
                not_after=not_after,
            )
    except apple_health.InvalidExportError:
        logger.info("apple health import rejected athlete_id=%s reason=invalid", athlete.id)
        raise errors.invalid_import() from None
    except apple_health.ExportTooLargeError:
        logger.info("apple health import rejected athlete_id=%s reason=too_large", athlete.id)
        raise errors.import_too_large(settings.import_max_uncompressed_bytes) from None
    workouts = [
        NormalizedWorkout(
            source_key=w.source_key,
            workout_type=w.workout_type,
            start=w.start,
            end=w.end,
            avg_hr=w.avg_hr,
            max_hr=w.max_hr,
            distance_m=w.distance_m,
        )
        for w in parsed.workouts
    ]
    recovery = [
        NormalizedRecovery(
            metric=v.metric,
            date=v.date,
            value=v.value,
            confidence=SLEEP_IN_BED_CONFIDENCE if v.in_bed_only else RECOVERY_CONFIDENCE[v.metric],
        )
        for v in parsed.recovery
    ]
    return store_import(
        db,
        athlete,
        SourceApp.APPLE_HEALTH,
        "file",
        workouts,
        recovery,
        parsed.skipped,
        on_stored=on_stored,
    )


# --- Apple Health file: background job (launch final L4) --------------------------------------

IMPORT_JOB_MAX_AGE = dt.timedelta(hours=1)
"""A job still `processing` this long after it was accepted belongs to a worker that died (a
restart or a crash): it is reported and stored as `failed` (`import_failed`)."""
IMPORT_JOBS_RETENTION_DAYS = 30
"""Finished jobs (counts and codes only) are deleted this long after they were created; the
import record itself stays in `import_batches`."""
JOB_ERROR_CODES = frozenset({errors.INVALID_IMPORT, errors.IMPORT_TOO_LARGE})
"""Error codes a failed parse keeps; anything else is stored as `import_failed`."""


@dataclass(frozen=True)
class AcceptedUpload:
    """An upload on disk with its job row: the background worker owns (and deletes) `path`."""

    job_id: uuid.UUID
    athlete_id: uuid.UUID
    path: Path
    kind: str


async def accept_apple_health_upload(
    request: Request,
    db: Session,
    athlete: Athlete,
    settings: Settings,
    limiter: DatabaseRateLimiter,
    now: dt.datetime,
) -> AcceptedUpload:
    """`POST /imports/apple-health` up to the `202`: rate limit, stream the upload to a
    temporary file under the size cap, check its type, and record a `processing` job. Every
    refusal (`429`, `413`, `415`, `422`) happens here, before a job exists, and deletes the
    file; on success the caller hands the file to `run_apple_health_job`."""
    check_import_rate(db, limiter, athlete.user_id)
    # Release the pooled connection before the (possibly long) upload: the auth dependency's
    # reads opened a transaction, and holding it while a slow client streams hundreds of MB
    # would pin a connection per upload. The session reconnects for the job row.
    db.commit()
    path = new_temp_path(settings.import_tmp_dir)
    try:
        extension = await receive_file(request, path, settings.import_max_upload_bytes)
        kind = await run_in_threadpool(check_apple_health_file, path, extension)
        job = ImportJob(
            athlete_id=athlete.id,
            source_app=SourceApp.APPLE_HEALTH.value,
            status=ImportJobStatus.PROCESSING.value,
            created_at=now,
            updated_at=now,
        )
        db.add(job)
        db.commit()
    except BaseException:
        remove_quietly(path)
        raise
    # Named for its job, so the daily cleanup never removes it while the job is processing.
    path = job_temp_path(path, job.id.hex)
    logger.info("apple health import accepted athlete_id=%s job_id=%s", athlete.id, job.id)
    return AcceptedUpload(job_id=job.id, athlete_id=athlete.id, path=path, kind=kind)


def _finish_job(
    db: Session, job_id: uuid.UUID, status: ImportJobStatus, error_code: str | None
) -> None:
    # Only a job still `processing`: one the stuck-job sweep (or a status read) already marked
    # failed keeps that record (final review). A deleted account's job matches nothing.
    finished = utcnow()
    db.execute(
        update(ImportJob)
        .where(ImportJob.id == job_id, ImportJob.status == ImportJobStatus.PROCESSING.value)
        .values(
            status=status.value, error_code=error_code, finished_at=finished, updated_at=finished
        )
        .execution_options(synchronize_session=False)
    )
    db.commit()


class JobNoLongerProcessingError(Exception):
    """Raised inside the store transaction when the job was marked failed meanwhile: the
    transaction (the stored rows) is rolled back and the job keeps its `failed` record."""


def run_apple_health_job(
    db: Session, upload: AcceptedUpload, settings: Settings, now: dt.datetime
) -> None:
    """The background half of `POST /imports/apple-health`: parse and store the upload, record
    the outcome on the job (`done` with counts in the same transaction as the stored rows, or
    `failed` with a code) and delete the file, whatever happens. Never raises. Log lines carry
    ids and codes only."""
    try:
        athlete = db.get(Athlete, upload.athlete_id)
        if athlete is None:  # the account was deleted while the job waited
            return

        def mark_done(session: Session, batch: ImportBatch, counts: ImportCounts) -> None:
            # Locked and re-read: the worker checks the job is still `processing` before its
            # rows commit. One the sweep failed after an hour stays failed, and nothing is
            # stored (the person was told it failed and can upload again).
            job = session.get(
                ImportJob, upload.job_id, with_for_update=True, populate_existing=True
            )
            if job is None or job.status != ImportJobStatus.PROCESSING.value:
                raise JobNoLongerProcessingError
            finished = utcnow()
            job.status = ImportJobStatus.DONE.value
            job.counts = counts.model_dump()
            job.batch_id = batch.id
            job.error_code = None
            job.finished_at = finished
            job.updated_at = finished

        try:
            import_apple_health_file(
                db, athlete, upload.path, upload.kind, settings, now, on_stored=mark_done
            )
        except errors.ApiError as exc:
            db.rollback()
            code = exc.code if exc.code in JOB_ERROR_CODES else errors.IMPORT_FAILED
            _finish_job(db, upload.job_id, ImportJobStatus.FAILED, code)
            return
        except JobNoLongerProcessingError:
            db.rollback()
            logger.info(
                "apple health import discarded (job already ended) job_id=%s", upload.job_id
            )
            return
        logger.info("apple health import done job_id=%s", upload.job_id)
    except Exception as exc:
        # Type only: a message could carry data.
        logger.error(
            "apple health import failed job_id=%s error=%s", upload.job_id, type(exc).__name__
        )
        try:
            db.rollback()
            _finish_job(db, upload.job_id, ImportJobStatus.FAILED, errors.IMPORT_FAILED)
        except Exception as inner:
            logger.error(
                "apple health import could not record its failure job_id=%s error=%s",
                upload.job_id,
                type(inner).__name__,
            )
    finally:
        remove_quietly(upload.path)


def _job_error_message(code: str | None, settings: Settings) -> str | None:
    if code is None:
        return None
    if code == errors.INVALID_IMPORT:
        return errors.invalid_import().message
    if code == errors.IMPORT_TOO_LARGE:
        return errors.import_too_large(settings.import_max_uncompressed_bytes).message
    return errors.import_failed().message


def _expire_if_stuck(db: Session, job: ImportJob, now: dt.datetime) -> None:
    if job.status == ImportJobStatus.PROCESSING.value and job.created_at < now - IMPORT_JOB_MAX_AGE:
        job.status = ImportJobStatus.FAILED.value
        job.error_code = errors.IMPORT_FAILED
        job.finished_at = now
        job.updated_at = now
        db.commit()
        logger.info("apple health import timed out job_id=%s", job.id)


def get_job(
    db: Session, athlete: Athlete, job_id: uuid.UUID, settings: Settings, now: dt.datetime
) -> ImportJobOut:
    """`GET /imports/jobs/{id}`: the caller's own job, else `404 not_found` (another athlete's
    job is indistinguishable from a missing one). A job still `processing` after
    `IMPORT_JOB_MAX_AGE` is recorded and answered as `failed` (`import_failed`)."""
    job = db.scalar(
        select(ImportJob).where(ImportJob.id == job_id, ImportJob.athlete_id == athlete.id)
    )
    if job is None:
        raise errors.not_found()
    _expire_if_stuck(db, job, now)
    status = ImportJobStatus(job.status)
    return ImportJobOut(
        job_id=job.id,
        status=status,
        source_app=SourceApp(job.source_app),
        counts=(
            ImportCounts.model_validate(job.counts)
            if status is ImportJobStatus.DONE and job.counts is not None
            else None
        ),
        batch_id=job.batch_id if status is ImportJobStatus.DONE else None,
        error_code=(
            cast(ImportJobErrorCode, job.error_code) if status is ImportJobStatus.FAILED else None
        ),
        error_message=(
            _job_error_message(job.error_code, settings)
            if status is ImportJobStatus.FAILED
            else None
        ),
        created_at=job.created_at,
        finished_at=job.finished_at,
    )


# --- batch ------------------------------------------------------------------------------------


def import_batch(
    db: Session,
    athlete: Athlete,
    payload: ImportBatchIn,
    limiter: DatabaseRateLimiter,
    settings: Settings,
    now: dt.datetime,
) -> ImportResult:
    """`POST /imports/batch`: the companion-app contract, stored exactly like a file import."""
    check_import_rate(db, limiter, athlete.user_id)
    not_before, not_after = import_window(now, settings)
    tz = ZoneInfo(athlete.timezone)
    first_day, last_day = not_before.astimezone(tz).date(), not_after.astimezone(tz).date()
    skipped = 0
    workouts: list[NormalizedWorkout] = []
    for item in payload.workouts:
        if not not_before <= item.start_at <= not_after:
            skipped += 1
            continue
        source_key = item.source_key
        if payload.source_app is BatchSourceApp.APPLE_HEALTH:
            source_key = apple_health.canonical_uuid_key(source_key)
        workouts.append(
            NormalizedWorkout(
                source_key=source_key,
                workout_type=known_workout_type(item.workout_type),
                start=item.start_at,
                end=item.end_at,
                avg_hr=item.avg_hr,
                max_hr=item.max_hr,
                distance_m=item.distance_m,
            )
        )
    recovery: list[NormalizedRecovery] = []
    seen: set[tuple[str, dt.date]] = set()
    for value in payload.recovery:
        key = (value.metric, value.date)
        if key in seen or not first_day <= value.date <= last_day:
            skipped += 1
            continue
        seen.add(key)
        recovery.append(
            NormalizedRecovery(
                metric=value.metric,
                date=value.date,
                value=value.value,
                confidence=RECOVERY_CONFIDENCE[value.metric],
            )
        )
    return store_import(
        db, athlete, SourceApp(payload.source_app.value), "batch", workouts, recovery, skipped
    )


# --- reconciliation ---------------------------------------------------------------------------


def _owned_workout(
    db: Session, athlete: Athlete, workout_id: uuid.UUID, *, lock: bool = False
) -> WearableWorkout:
    """The athlete's workout or 404. `lock=True` takes the row `FOR UPDATE` and refreshes it, so
    a mutating action re-checks the status under the lock: two concurrent requests on one
    workout (a double tap, two tabs) serialise and the second sees the first's result (409)."""
    query = select(WearableWorkout).where(
        WearableWorkout.id == workout_id, WearableWorkout.athlete_id == athlete.id
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    workout = db.scalar(query)
    if workout is None:
        raise errors.not_found()
    return workout


def _imported(workout: WearableWorkout) -> ImportedWorkout:
    return ImportedWorkout(
        workout_id=workout.id,
        start=workout.start_at,
        end=workout.end_at,
        local_date=workout.local_date,
        family=family_of(workout.workout_type),
        already_linked=workout.status != WorkoutStatus.UNREVIEWED.value,
    )


def _taken_session_ids(db: Session, athlete: Athlete) -> set[uuid.UUID]:
    rows = db.execute(
        select(WearableWorkout.linked_session_id, WearableWorkout.created_session_id).where(
            WearableWorkout.athlete_id == athlete.id,
            or_(
                WearableWorkout.linked_session_id.is_not(None),
                WearableWorkout.created_session_id.is_not(None),
            ),
        )
    )
    return {sid for pair in rows for sid in pair if sid is not None}


def _session_minutes(session: TrainingSession) -> float | None:
    minutes = sessions_service.logged_minutes(session)
    return minutes if minutes > 0 else None


def _session_ref(
    session: TrainingSession, kb: KnowledgeBase, taken: set[uuid.UUID]
) -> LoggedSessionRef:
    return LoggedSessionRef(
        session_id=session.id,
        local_date=session.session_date,
        start=None,  # sessions have no start time yet
        duration_min=_session_minutes(session),
        families=session_families(
            Sport(session.sport), [a.canonical_id for a in session.activities], kb
        ),
        already_linked=session.id in taken,
    )


def _suggested_session(session: TrainingSession, kb: KnowledgeBase) -> SuggestedSession:
    activities = sorted(session.activities, key=lambda activity: activity.position)
    return SuggestedSession(
        id=session.id,
        session_date=session.session_date,
        sport=Sport(session.sport),
        activity_names=[shared_activity_name(a.canonical_id, kb) for a in activities],
        duration_min=session.duration_min,
    )


def suggestions(
    db: Session, athlete: Athlete, kb: KnowledgeBase
) -> dict[uuid.UUID, LinkSuggestionOut]:
    """The engine's suggestion for every unreviewed workout (deterministic, one-to-one)."""
    open_workouts = list(
        db.scalars(
            select(WearableWorkout).where(
                WearableWorkout.athlete_id == athlete.id,
                WearableWorkout.status == WorkoutStatus.UNREVIEWED.value,
            )
        )
    )
    if not open_workouts:
        return {}
    dates = {w.local_date for w in open_workouts}
    sessions = list(
        db.scalars(
            select(TrainingSession)
            .where(
                TrainingSession.athlete_id == athlete.id,
                TrainingSession.session_date.in_(dates),
            )
            .options(selectinload(TrainingSession.activities))
        )
    )
    taken = _taken_session_ids(db, athlete)
    by_id = {s.id: s for s in sessions}
    matches = suggest_links(
        [_imported(w) for w in open_workouts], [_session_ref(s, kb, taken) for s in sessions]
    )
    out: dict[uuid.UUID, LinkSuggestionOut] = {}
    for match in matches:
        if match.suggestion is None:
            continue
        out[match.workout_id] = LinkSuggestionOut(
            session=_suggested_session(by_id[match.suggestion.session_id], kb),
            score=match.suggestion.score,
            reasons=list(match.suggestion.reasons),
            start_gap_min=match.suggestion.start_gap_min,
        )
    return out


def list_workouts(
    db: Session,
    athlete: Athlete,
    status: WorkoutStatusFilter,
    limit: int,
    offset: int,
    kb: KnowledgeBase,
) -> WorkoutListResponse:
    base = select(WearableWorkout).where(WearableWorkout.athlete_id == athlete.id)
    if status != "all":
        base = base.where(WearableWorkout.status == status)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = list(
        db.scalars(
            base.order_by(WearableWorkout.start_at.desc(), WearableWorkout.id)
            .limit(limit)
            .offset(offset)
        )
    )
    suggested = (
        suggestions(db, athlete, kb)
        if any(row.status == WorkoutStatus.UNREVIEWED.value for row in rows)
        else {}
    )
    return WorkoutListResponse(
        items=[
            WorkoutReviewItem(
                workout=WorkoutOut.model_validate(row), suggestion=suggested.get(row.id)
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
        engine_version=ENGINE_VERSION,
    )


def _require_unreviewed(workout: WearableWorkout) -> None:
    if workout.status != WorkoutStatus.UNREVIEWED.value:
        raise errors.invalid_workout_state()


def _check_duration(workout: WearableWorkout) -> None:
    if not 0 < workout.duration_min <= MAX_SESSION_DURATION_MIN:
        raise errors.invalid_workout(
            "This workout is longer than a session can be (10 hours), so its duration can't be "
            "used for a session."
        )


def _session_correction(
    athlete: Athlete, session: TrainingSession, before: float | None, after: float | None
) -> Correction:
    return Correction(
        athlete_id=athlete.id,
        session_id=session.id,
        activity_id=None,
        field="duration_min",
        before=before,
        after=after,
    )


def _recompute(db: Session, athlete: Athlete, session_id: uuid.UUID) -> None:
    session = sessions_service.get_session(db, athlete, session_id)
    sessions_service.on_session_changed(db, session)


def link(
    db: Session,
    athlete: Athlete,
    workout_id: uuid.UUID,
    payload: LinkRequest,
    now: dt.datetime,
) -> WorkoutOut:
    workout = _owned_workout(db, athlete, workout_id)
    session = sessions_service.get_session(db, athlete, payload.session_id)
    _require_unreviewed(workout)
    if session.id in _taken_session_ids(db, athlete):
        raise errors.session_already_linked()
    if payload.use_wearable_duration:
        _check_duration(workout)
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    _require_unreviewed(workout)
    replaced = False
    if payload.use_wearable_duration:
        choice = linked_duration_choice(
            session.duration_min,
            session.session_rpe,
            _imported(workout),
            use_wearable_duration=True,
        )
        workout.previous_duration_min = session.duration_min
        workout.previous_session_source = session.source
        workout.duration_replaced = True
        db.add(_session_correction(athlete, session, session.duration_min, choice.duration_min))
        session.duration_min = choice.duration_min
        session.source = WEARABLE
        session.updated_at = now
        replaced = True
    workout.status = WorkoutStatus.LINKED.value
    workout.linked_session_id = session.id
    workout.updated_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise errors.session_already_linked() from None
    logger.info(
        "workout linked athlete_id=%s workout_id=%s session_id=%s wearable_duration=%s",
        athlete.id,
        workout.id,
        session.id,
        replaced,
    )
    if replaced:
        _recompute(db, athlete, session.id)
    return WorkoutOut.model_validate(_owned_workout(db, athlete, workout_id))


def unlink(db: Session, athlete: Athlete, workout_id: uuid.UUID, now: dt.datetime) -> WorkoutOut:
    """Undo a link. A replaced duration is restored (with its previous source) only when the
    session still has the workout's duration; a duration the athlete edited since is kept."""
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    if workout.status != WorkoutStatus.LINKED.value:
        raise errors.invalid_workout_state()
    restored_session: uuid.UUID | None = None
    if workout.duration_replaced and workout.linked_session_id is not None:
        session = sessions_service.get_session(db, athlete, workout.linked_session_id)
        if session.duration_min == workout.duration_min:
            db.add(
                _session_correction(
                    athlete, session, session.duration_min, workout.previous_duration_min
                )
            )
            session.duration_min = workout.previous_duration_min
            session.source = workout.previous_session_source or Source.REPORTED.value
            session.updated_at = now
            restored_session = session.id
    workout.status = WorkoutStatus.UNREVIEWED.value
    workout.linked_session_id = None
    workout.duration_replaced = False
    workout.previous_duration_min = None
    workout.previous_session_source = None
    workout.updated_at = now
    db.commit()
    logger.info(
        "workout unlinked athlete_id=%s workout_id=%s duration_restored=%s",
        athlete.id,
        workout.id,
        restored_session is not None,
    )
    if restored_session is not None:
        _recompute(db, athlete, restored_session)
    return WorkoutOut.model_validate(_owned_workout(db, athlete, workout_id))


def _activity_for(
    workout: WearableWorkout, canonical_id: str | None, kb: KnowledgeBase
) -> ActivityDefinition | None:
    family = family_of(workout.workout_type)
    if canonical_id is None:
        generic = GENERIC_BY_TYPE.get(workout.workout_type, GENERIC_ACTIVITY.get(family))
        return kb.activities.get(generic) if generic is not None else None
    entry = kb.activities.get(canonical_id)
    if (
        entry is None
        or entry.base_unit != "minutes"
        or activity_family(entry) not in FAMILY_COMPATIBILITY[family]
    ):
        raise errors.invalid_activity(
            "Pick a time-based activity that matches this kind of workout."
        )
    return entry


def add_as_session(
    db: Session,
    athlete: Athlete,
    workout_id: uuid.UUID,
    payload: AddAsSessionRequest,
    kb: KnowledgeBase,
    now: dt.datetime,
) -> WorkoutOut:
    """Create a session from the workout: duration from the device (`wearable`), the
    athlete's session RPE (`reported`), load from the engine's `wearable_session_inputs`."""
    workout = _owned_workout(db, athlete, workout_id)
    _require_unreviewed(workout)
    _check_duration(workout)
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    _require_unreviewed(workout)
    entry = _activity_for(workout, payload.canonical_id, kb)
    family = family_of(workout.workout_type)
    inputs = wearable_session_inputs(_imported(workout), payload.session_rpe)
    sport = (
        entry.sport
        if entry is not None and entry.sport is not Sport.OTHER
        else FAMILY_SPORT.get(family, Sport.OTHER)
    )
    kind = entry.kind if entry is not None else FAMILY_KIND.get(family, ActivityKind.CONDITIONING)
    session = TrainingSession(
        athlete_id=athlete.id,
        session_date=inputs.session_date,
        sport=sport.value,
        duration_min=inputs.duration_min,
        session_rpe=inputs.session_rpe,
        rpe_rated_at=now if inputs.session_rpe is not None else None,
        original_text="",
        overall_confidence=inputs.confidence,
        source=inputs.source.value,
    )
    session.activities.append(
        Activity(
            position=0,
            name_raw=entry.name if entry is not None else FAMILY_LABEL[family],
            canonical_id=entry.id if entry is not None else None,
            kind=kind.value,
            duration_min=inputs.duration_min,
            confidence=inputs.confidence,
            source=WEARABLE,
            assumptions=[ADDED_ASSUMPTION],
        )
    )
    db.add(session)
    db.flush()
    workout.status = WorkoutStatus.ADDED.value
    workout.created_session_id = session.id
    workout.updated_at = now
    db.commit()
    logger.info(
        "workout added as session athlete_id=%s workout_id=%s session_id=%s",
        athlete.id,
        workout.id,
        session.id,
    )
    _recompute(db, athlete, session.id)
    return WorkoutOut.model_validate(_owned_workout(db, athlete, workout_id))


def ignore(db: Session, athlete: Athlete, workout_id: uuid.UUID, now: dt.datetime) -> WorkoutOut:
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    _require_unreviewed(workout)
    workout.status = WorkoutStatus.IGNORED.value
    workout.updated_at = now
    db.commit()
    return WorkoutOut.model_validate(workout)


def _orphaned(workout: WearableWorkout) -> bool:
    """Linked or added, but the session it pointed at has been deleted (SET NULL)."""
    return (workout.status == WorkoutStatus.LINKED.value and workout.linked_session_id is None) or (
        workout.status == WorkoutStatus.ADDED.value and workout.created_session_id is None
    )


def restore(db: Session, athlete: Athlete, workout_id: uuid.UUID, now: dt.datetime) -> WorkoutOut:
    """Back to `unreviewed` from `ignored`, or from a link / add whose session was deleted."""
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    if workout.status != WorkoutStatus.IGNORED.value and not _orphaned(workout):
        raise errors.invalid_workout_state()
    workout.status = WorkoutStatus.UNREVIEWED.value
    workout.duration_replaced = False
    workout.previous_duration_min = None
    workout.previous_session_source = None
    workout.updated_at = now
    db.commit()
    return WorkoutOut.model_validate(workout)


def delete_workout(db: Session, athlete: Athlete, workout_id: uuid.UUID) -> None:
    """Delete an imported workout that is not linked to (or added as) an existing session."""
    workout = _owned_workout(db, athlete, workout_id, lock=True)
    if workout.status in (WorkoutStatus.LINKED.value, WorkoutStatus.ADDED.value) and not (
        _orphaned(workout)
    ):
        raise errors.invalid_workout_state()
    db.delete(workout)
    db.commit()
    logger.info("workout deleted athlete_id=%s workout_id=%s", athlete.id, workout_id)
