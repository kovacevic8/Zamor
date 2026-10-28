"""Retention and cleanup steps of the daily job (`app.jobs.daily`; docs/DATA_MODEL.md
"Retention windows").

Parse runs:

A `parse_runs` row keeps the athlete's text (`input_text`) and the model's raw output
(`raw_output`, `errors`) for parser review. Rows that no saved session references (abandoned
drafts, the superseded runs of a clarification re-parse) lose that purpose after a while, so
once they are `retention_days` old their text columns are scrubbed and `scrubbed_at` is set.
`model`, `prompt_version`, `kb_version`, `status`, `latency_ms` and `attempts` are kept for
parser-quality metrics, exactly as on session deletion.

Rows a session references are never touched here: they are scrubbed when the session is deleted
(`app.services.sessions.delete_session`). The job is global (every athlete) and idempotent.
Log lines carry counts only, never text.

This one scrub is also the retention window for parse runs that never led to a saved session
(abandoned drafts, failed parses, the earlier run of a clarification re-parse): "referenced by no
session" is exactly that set plus runs whose session was deleted, which are already scrubbed.

Ask Zamor reservations: a `coach_qa_audit` row is written `pending` before the model call and
filled in afterwards; a worker that dies in between leaves it `pending`. After
`PENDING_COACH_QA_MAX_AGE` it is marked `unavailable` (its one attempt still counts toward the
daily limit, like a provider error). Only `status` and `updated_at` change.

Job runs: `job_runs` rows (the daily job's own marker) older than `JOB_RUNS_RETENTION_DAYS`
are deleted.

Emailed link tokens: `auth_tokens` rows (hashes only) are deleted once a day has passed since
they expired (`AUTH_TOKENS_GRACE`); every token expires within 24 hours of being issued.

Waitlist: `waitlist_signups` rows created more than `WAITLIST_RETENTION_DAYS` (default 180) ago
are deleted (launch final L4); the beta invitations go out well before that.

Grant invitations never attached to an account (`grants.grantee_user_id` NULL: nobody with a
verified matching email ever signed up) are deleted `UNATTACHED_INVITATION_RETENTION_DAYS` (30)
after they ended: revoked, declined, or past `ends_at`, whichever came first. They never allowed
a read, so no access-log row points at them. Attached grants are never deleted here (the access
log keeps its reference).

Background import jobs (`import_jobs`, launch final L4): a job still `processing` an hour after
it was accepted belongs to a worker that died and is marked `failed` (`import_failed`); its
upload temp file is older than an hour too and is removed by the temp-file step that runs next.
Finished jobs are deleted `IMPORT_JOBS_RETENTION_DAYS` (30) after they were created.

Team invitations (Phase 7b): `memberships` rows that were never accepted (`accepted_at` NULL)
are deleted `MEMBERSHIP_INVITATION_RETENTION_DAYS` (30) after they ended: declined, withdrawn
(`valid_to`) or past `invite_expires_at`, whichever came first. Accepted memberships (ended
ones included: roster history) are never deleted here.

Deletion ledger: `account_deletions` rows older than `ACCOUNT_DELETIONS_RETENTION_DAYS` (35,
longer than the 14-day backup window, so every backup that could still be restored predates no
pruned row) are deleted.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, exists, func, null, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.api.errors import IMPORT_FAILED
from app.db.models import (
    AccountDeletion,
    AuthToken,
    CoachQAAudit,
    Grant,
    ImportJob,
    JobRun,
    Membership,
    ParseRun,
    TrainingSession,
    WaitlistSignup,
)
from app.schemas.imports import ImportJobStatus
from app.services.coach_qa import STATUS_PENDING, STATUS_UNAVAILABLE
from app.services.imports import IMPORT_JOB_MAX_AGE, IMPORT_JOBS_RETENTION_DAYS

logger = logging.getLogger(__name__)

PENDING_COACH_QA_MAX_AGE = timedelta(hours=1)
"""An Ask Zamor reservation still `pending` after this long belongs to a request that died."""
JOB_RUNS_RETENTION_DAYS = 90
"""`job_runs` rows (counts only) are kept this long for operations."""


def _stale_unlinked(cutoff: datetime) -> ColumnElement[bool]:
    """Created at or before `cutoff`, not yet scrubbed, referenced by no session."""
    linked = select(TrainingSession.id).where(TrainingSession.parse_run_id == ParseRun.id)
    return and_(
        ParseRun.created_at <= cutoff,
        ParseRun.scrubbed_at.is_(None),
        ~exists(linked),
    )


def scrub_stale_parse_runs(
    db: Session,
    *,
    now: datetime,
    retention_days: int,
    dry_run: bool = False,
) -> int:
    """Scrub every unlinked, unscrubbed parse run created `retention_days` or more days before
    `now` (a run created exactly `now - retention_days` is scrubbed). Returns the number of
    rows affected (or, with `dry_run`, the number that would be). Commits unless `dry_run`.
    """
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    cutoff = now - timedelta(days=retention_days)
    criteria = _stale_unlinked(cutoff)
    if dry_run:
        count = int(db.scalar(select(func.count()).select_from(ParseRun).where(criteria)) or 0)
    else:
        result = db.execute(
            update(ParseRun)
            .where(criteria)
            .values(
                # `input_text` is Text, so Python None can only mean SQL NULL. `raw_output` and
                # `errors` are JSON columns, where None is ambiguous (SQL NULL or the JSON
                # literal `null`, decided by the type's `none_as_null` flag); `null()` names
                # SQL NULL explicitly so the scrub does not depend on that flag and a scrubbed
                # row reads back as None.
                input_text=None,
                raw_output=null(),
                errors=null(),
                scrubbed_at=now,
                updated_at=now,
            )
        )
        if not isinstance(result, CursorResult):  # pragma: no cover - UPDATE always yields one
            raise TypeError("expected a CursorResult from the UPDATE statement")
        count = int(result.rowcount)
        db.commit()
    logger.info(
        "parse runs scrubbed count=%d retention_days=%d dry_run=%s",
        count,
        retention_days,
        dry_run,
    )
    return count


def _rowcount(result: object) -> int:
    if not isinstance(result, CursorResult):  # pragma: no cover - UPDATE/DELETE always yield one
        raise TypeError("expected a CursorResult")
    return int(result.rowcount)


def release_stale_coach_qa_reservations(
    db: Session,
    *,
    now: datetime,
    max_age: timedelta = PENDING_COACH_QA_MAX_AGE,
    dry_run: bool = False,
) -> int:
    """Mark every `coach_qa_audit` row still `pending` and created more than `max_age` before
    `now` as `unavailable` (status and `updated_at` only; nothing else is read or written).
    Returns the number of rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    criteria = and_(
        CoachQAAudit.status == STATUS_PENDING,
        CoachQAAudit.created_at < now - max_age,
    )
    if dry_run:
        count = int(db.scalar(select(func.count()).select_from(CoachQAAudit).where(criteria)) or 0)
    else:
        count = _rowcount(
            db.execute(
                update(CoachQAAudit)
                .where(criteria)
                .values(status=STATUS_UNAVAILABLE, updated_at=now)
                .execution_options(synchronize_session=False)
            )
        )
        db.commit()
    logger.info("coach qa reservations released count=%d dry_run=%s", count, dry_run)
    return count


def prune_job_runs(
    db: Session,
    *,
    now: datetime,
    retention_days: int = JOB_RUNS_RETENTION_DAYS,
    dry_run: bool = False,
) -> int:
    """Delete `job_runs` rows started more than `retention_days` before `now`. Returns the
    number of rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    criteria = JobRun.started_at < now - timedelta(days=retention_days)
    if dry_run:
        return int(db.scalar(select(func.count()).select_from(JobRun).where(criteria)) or 0)
    count = _rowcount(db.execute(delete(JobRun).where(criteria)))
    db.commit()
    return count


ACCOUNT_DELETIONS_RETENTION_DAYS = 35
"""Days a deletion-ledger row is kept: longer than the 14-day backup retention
(docs/DEPLOYMENT.md "Backups"), so a restore of any kept backup can be re-applied."""


def prune_account_deletions(
    db: Session,
    *,
    now: datetime,
    retention_days: int = ACCOUNT_DELETIONS_RETENTION_DAYS,
    dry_run: bool = False,
) -> int:
    """Delete `account_deletions` rows recorded more than `retention_days` before `now`.
    Returns the number of rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    criteria = AccountDeletion.deleted_at < now - timedelta(days=retention_days)
    if dry_run:
        return int(
            db.scalar(select(func.count()).select_from(AccountDeletion).where(criteria)) or 0
        )
    count = _rowcount(db.execute(delete(AccountDeletion).where(criteria)))
    db.commit()
    return count


AUTH_TOKENS_GRACE = timedelta(days=1)
"""Expired `auth_tokens` rows are kept this long (a late click still gets `invalid_token` from a
known row rather than an unknown one; both answers are identical anyway), then deleted."""


def prune_auth_tokens(db: Session, *, now: datetime, dry_run: bool = False) -> int:
    """Delete `auth_tokens` rows that expired more than `AUTH_TOKENS_GRACE` before `now`, used or
    not. Returns the number of rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    criteria = AuthToken.expires_at < now - AUTH_TOKENS_GRACE
    if dry_run:
        return int(db.scalar(select(func.count()).select_from(AuthToken).where(criteria)) or 0)
    count = _rowcount(db.execute(delete(AuthToken).where(criteria)))
    db.commit()
    return count


def _count_or_delete(
    db: Session, model: type[object], criteria: ColumnElement[bool], dry_run: bool
) -> int:
    if dry_run:
        return int(db.scalar(select(func.count()).select_from(model).where(criteria)) or 0)
    count = _rowcount(
        db.execute(delete(model).where(criteria).execution_options(synchronize_session=False))
    )
    db.commit()
    return count


def prune_waitlist_signups(
    db: Session, *, now: datetime, retention_days: int, dry_run: bool = False
) -> int:
    """Delete `waitlist_signups` rows created more than `retention_days` before `now`. Returns
    the number of rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    criteria = WaitlistSignup.created_at < now - timedelta(days=retention_days)
    count = _count_or_delete(db, WaitlistSignup, criteria, dry_run)
    logger.info("waitlist signups pruned count=%d dry_run=%s", count, dry_run)
    return count


UNATTACHED_INVITATION_RETENTION_DAYS = 30
"""Days an ended grant invitation that was never accepted is kept (the owner still sees it as
revoked / declined / expired in their list for a while), then deleted."""


def prune_unattached_invitations(
    db: Session,
    *,
    now: datetime,
    retention_days: int = UNATTACHED_INVITATION_RETENTION_DAYS,
    dry_run: bool = False,
) -> int:
    """Delete grants never accepted (`accepted_at` NULL) that ended more than `retention_days`
    before `now`: revoked, declined or past `ends_at`, whichever came first. The rule ignores
    `grantee_user_id` on purpose (final review): deciding on whether the invitation reached an
    account would let the owner learn that from which of their old invitations disappear. A
    live invitation is never touched, nor is any grant that was accepted (its access-log rows
    keep their reference). Returns the number of rows (with `dry_run`, that would be). Commits
    unless `dry_run`."""
    cutoff = now - timedelta(days=retention_days)
    criteria = and_(
        Grant.accepted_at.is_(None),
        or_(
            Grant.ends_at < cutoff,
            and_(Grant.revoked_at.is_not(None), Grant.revoked_at < cutoff),
            and_(Grant.declined_at.is_not(None), Grant.declined_at < cutoff),
        ),
    )
    count = _count_or_delete(db, Grant, criteria, dry_run)
    logger.info("unattached invitations pruned count=%d dry_run=%s", count, dry_run)
    return count


MEMBERSHIP_INVITATION_RETENTION_DAYS = 30
"""Days an unaccepted team invitation is kept after it ended, then deleted (docs/DATA_MODEL.md
"Phase 7b" retention)."""


def prune_membership_invitations(
    db: Session,
    *,
    now: datetime,
    retention_days: int = MEMBERSHIP_INVITATION_RETENTION_DAYS,
    dry_run: bool = False,
) -> int:
    """Delete team invitations never accepted that ended more than `retention_days` before
    `now` (declined, withdrawn or expired). Like grant invitations, the rule ignores `user_id`,
    so the inviting side cannot learn from what disappears whether an invitation reached an
    account. Returns the number of rows (with `dry_run`, that would be). Commits unless
    `dry_run`."""
    cutoff = now - timedelta(days=retention_days)
    criteria = and_(
        Membership.accepted_at.is_(None),
        or_(
            and_(Membership.invite_expires_at.is_not(None), Membership.invite_expires_at < cutoff),
            and_(Membership.valid_to.is_not(None), Membership.valid_to < cutoff),
        ),
    )
    count = _count_or_delete(db, Membership, criteria, dry_run)
    logger.info("membership invitations pruned count=%d dry_run=%s", count, dry_run)
    return count


def fail_stuck_import_jobs(db: Session, *, now: datetime, dry_run: bool = False) -> int:
    """Mark every `import_jobs` row still `processing` and created more than
    `IMPORT_JOB_MAX_AGE` before `now` as `failed` with `import_failed`. Returns the number of
    rows (with `dry_run`, that would be). Commits unless `dry_run`."""
    criteria = and_(
        ImportJob.status == ImportJobStatus.PROCESSING.value,
        ImportJob.created_at < now - IMPORT_JOB_MAX_AGE,
    )
    if dry_run:
        return int(db.scalar(select(func.count()).select_from(ImportJob).where(criteria)) or 0)
    count = _rowcount(
        db.execute(
            update(ImportJob)
            .where(criteria)
            .values(
                status=ImportJobStatus.FAILED.value,
                error_code=IMPORT_FAILED,
                finished_at=now,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )
    )
    db.commit()
    logger.info("stuck import jobs failed count=%d", count)
    return count


def prune_import_jobs(
    db: Session,
    *,
    now: datetime,
    retention_days: int = IMPORT_JOBS_RETENTION_DAYS,
    dry_run: bool = False,
) -> int:
    """Delete finished (`done` or `failed`) `import_jobs` rows created more than
    `retention_days` before `now`. Commits unless `dry_run`."""
    criteria = and_(
        ImportJob.status != ImportJobStatus.PROCESSING.value,
        ImportJob.created_at < now - timedelta(days=retention_days),
    )
    return _count_or_delete(db, ImportJob, criteria, dry_run)
