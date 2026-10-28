"""The daily job: every retention and cleanup step in one entry point (docs/ARCHITECTURE.md
"Scheduled jobs", docs/DATA_MODEL.md "Retention windows").

    python -m app.jobs.daily [--dry-run]        (make jobs-daily JOBS_ARGS=--dry-run)

Steps, in order, each in its own database session and transaction with its own error handling:

1. `parse_runs_scrubbed`: scrub the text of parse runs no session references, once
   `PARSE_RUN_RETENTION_DAYS` (30) old. This includes runs that never led to a saved session.
2. `rate_limit_events_pruned`: delete rate-limit rows older than the longest window.
3. `import_jobs_failed`: background Apple Health import jobs still `processing` an hour after
   they were accepted (a worker that died) become `failed` (`import_failed`). Runs before the
   temp-file step, which removes their upload files (every one is older than an hour).
4. `upload_temp_files_removed`: delete upload temp files (`zamor-import-*.upload`) older than
   one hour in `IMPORT_TMP_DIR` (or the system temporary directory), except the upload of a job
   still `processing` (named `zamor-import-job_<id>.upload` once its job exists).
5. `coach_qa_pending_released`: Ask Zamor audit rows stuck `pending` for over an hour become
   `unavailable`.
6. `job_runs_pruned`: delete this job's own `job_runs` markers older than 90 days.
7. `account_deletions_pruned`: delete deletion-ledger rows older than 35 days (longer than the
   14-day backup window; docs/DEPLOYMENT.md "Restore").
8. `oauth_states_pruned`: delete expired provider OAuth states (docs/INTEGRATIONS.md).
9. `auth_tokens_pruned`: delete emailed link tokens (hashes) a day after they expired.
10. `waitlist_signups_pruned`: delete waitlist rows older than `WAITLIST_RETENTION_DAYS` (180).
11. `unattached_invitations_pruned`: delete grant invitations never accepted (whether or not
   they reached an account) 30 days after they ended (revoked, declined or past `ends_at`).
12. `import_jobs_pruned`: delete finished import jobs 30 days after they were created.
13. `membership_invitations_pruned`: delete team invitations never accepted 30 days after they
   ended (declined, withdrawn or past their 14-day expiry; Phase 7b).
14. `provider_connections_synced`: the reconciliation pull of the last 3 days for every `active`
   connection of an enabled provider (missed webhooks; refreshes tokens; a failing connection
   records its error code and the others still run). The dry run counts them, no network.

A failing step is logged (exception type only) and the remaining steps still run; the exit code
is 1 when any step (or the run marker) failed, else 0. Every step is idempotent: a second run
changes nothing. Log and stdout lines carry counts only, never content.

A real run takes a Postgres advisory lock first, so two runs (two schedulers, a scheduler and
an operator) never overlap: the second one logs `status=skipped` and exits 0 without doing
anything. It records itself in `job_runs` (the scheduler's "last run" marker). `--dry-run`
takes no lock, writes nothing and prints the counts that a real run would affect.
"""

import argparse
import logging
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import prune_rate_limit_events
from app.core.uploads import remove_stale_temp_files, temp_dir
from app.db.base import utcnow
from app.db.models import ImportJob, JobRun
from app.integrations.registry import ProviderRegistry, build_providers
from app.schemas.imports import ImportJobStatus
from app.services.connections import prune_oauth_states, reconcile_connections
from app.services.retention import (
    fail_stuck_import_jobs,
    prune_account_deletions,
    prune_auth_tokens,
    prune_import_jobs,
    prune_job_runs,
    prune_membership_invitations,
    prune_unattached_invitations,
    prune_waitlist_signups,
    release_stale_coach_qa_reservations,
    scrub_stale_parse_runs,
)

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]
Clock = Callable[[], datetime]

JOB_NAME = "daily"
LOCK_NAMESPACE = 0x4A4F42
"""First key of the two-key advisory lock (`pg_try_advisory_lock(int4, int4)`). Two-key locks
never collide with the one-key locks of the rate limiter (`app.core.rate_limit`)."""
UPLOAD_TEMP_MAX_AGE = timedelta(hours=1)

STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"


@dataclass(frozen=True)
class StepContext:
    session_factory: SessionFactory
    now: datetime
    settings: Settings
    dry_run: bool
    providers: ProviderRegistry | None = None
    """The provider adapters for the reconciliation step; None builds them from `settings`."""


@dataclass(frozen=True)
class Step:
    name: str
    run: Callable[[StepContext], int]


@dataclass
class DailyResult:
    status: str
    dry_run: bool
    counts: dict[str, int] = field(default_factory=dict)
    failed: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 1 if self.status == STATUS_FAILED else 0

    def summary(self) -> str:
        """One line, counts only (`-1` marks a failed step)."""
        parts = [f"status={self.status}", f"dry_run={self.dry_run}"]
        parts += [f"{name}={count}" for name, count in self.counts.items()]
        if self.failed:
            parts.append(f"failed_steps={','.join(self.failed)}")
        return " ".join(parts)


def _scrub_parse_runs(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return scrub_stale_parse_runs(
            db,
            now=ctx.now,
            retention_days=ctx.settings.parse_run_retention_days,
            dry_run=ctx.dry_run,
        )


def _prune_rate_limit_events(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_rate_limit_events(db, ctx.now, ctx.settings, dry_run=ctx.dry_run)


def _remove_upload_temp_files(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        processing = frozenset(
            job_id.hex
            for job_id in db.scalars(
                select(ImportJob.id).where(ImportJob.status == ImportJobStatus.PROCESSING.value)
            )
        )
    return remove_stale_temp_files(
        temp_dir(ctx.settings.import_tmp_dir),
        now_timestamp=ctx.now.timestamp(),
        max_age_seconds=UPLOAD_TEMP_MAX_AGE.total_seconds(),
        dry_run=ctx.dry_run,
        keep_jobs=processing,
    )


def _release_coach_qa_pending(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return release_stale_coach_qa_reservations(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_job_runs(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_job_runs(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_account_deletions(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_account_deletions(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_oauth_states(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_oauth_states(db, ctx.now, dry_run=ctx.dry_run)


def _prune_auth_tokens(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_auth_tokens(db, now=ctx.now, dry_run=ctx.dry_run)


def _fail_stuck_import_jobs(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return fail_stuck_import_jobs(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_waitlist_signups(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_waitlist_signups(
            db,
            now=ctx.now,
            retention_days=ctx.settings.waitlist_retention_days,
            dry_run=ctx.dry_run,
        )


def _prune_unattached_invitations(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_unattached_invitations(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_import_jobs(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_import_jobs(db, now=ctx.now, dry_run=ctx.dry_run)


def _prune_membership_invitations(ctx: StepContext) -> int:
    with ctx.session_factory() as db:
        return prune_membership_invitations(db, now=ctx.now, dry_run=ctx.dry_run)


def _sync_provider_connections(ctx: StepContext) -> int:
    providers = ctx.providers or build_providers(ctx.settings)
    try:
        return reconcile_connections(
            ctx.session_factory, providers, ctx.settings, ctx.now, dry_run=ctx.dry_run
        )
    finally:
        if ctx.providers is None:
            providers.close()


STEPS: tuple[Step, ...] = (
    Step("parse_runs_scrubbed", _scrub_parse_runs),
    Step("rate_limit_events_pruned", _prune_rate_limit_events),
    Step("import_jobs_failed", _fail_stuck_import_jobs),
    Step("upload_temp_files_removed", _remove_upload_temp_files),
    Step("coach_qa_pending_released", _release_coach_qa_pending),
    Step("job_runs_pruned", _prune_job_runs),
    Step("account_deletions_pruned", _prune_account_deletions),
    Step("oauth_states_pruned", _prune_oauth_states),
    Step("auth_tokens_pruned", _prune_auth_tokens),
    Step("waitlist_signups_pruned", _prune_waitlist_signups),
    Step("unattached_invitations_pruned", _prune_unattached_invitations),
    Step("import_jobs_pruned", _prune_import_jobs),
    Step("membership_invitations_pruned", _prune_membership_invitations),
    Step("provider_connections_synced", _sync_provider_connections),
)


@contextmanager
def exclusive_run(session_factory: SessionFactory, name: str = JOB_NAME) -> Iterator[bool]:
    """Yield True when this process may run job `name` now. On Postgres a session-level
    advisory lock on a dedicated autocommit connection is held for the block (False when
    another process holds it). Other databases (SQLite tests and local dev, one process) have
    no cross-process lock and always yield True."""
    with session_factory() as probe:
        bind = probe.get_bind()
    if bind.dialect.name != "postgresql":
        yield True
        return
    params = {"ns": LOCK_NAMESPACE, "name": name}
    with bind.engine.connect() as conn:
        conn.execution_options(isolation_level="AUTOCOMMIT")
        acquired = bool(
            conn.execute(
                text("SELECT pg_try_advisory_lock(:ns, hashtext(:name))"), params
            ).scalar_one()
        )
        try:
            yield acquired
        finally:
            if acquired:
                try:
                    conn.execute(text("SELECT pg_advisory_unlock(:ns, hashtext(:name))"), params)
                except Exception:
                    # Never return a connection that may still hold the lock to the pool.
                    conn.invalidate()
                    raise


def _start_marker(session_factory: SessionFactory, started_at: datetime) -> uuid.UUID | None:
    try:
        with session_factory() as db:
            run_id = uuid.uuid4()
            db.add(JobRun(id=run_id, name=JOB_NAME, started_at=started_at, status=STATUS_RUNNING))
            db.commit()
            return run_id
    except Exception as exc:
        logger.error("daily job could not record its start error=%s", type(exc).__name__)
        return None


def _finish_marker(
    session_factory: SessionFactory, run_id: uuid.UUID, result: DailyResult, finished_at: datetime
) -> bool:
    try:
        with session_factory() as db:
            stored = db.get(JobRun, run_id)
            if stored is None:
                raise LookupError("job run row is gone")
            stored.finished_at = finished_at
            stored.status = result.status
            stored.counts = dict(result.counts)
            db.commit()
        return True
    except Exception as exc:
        logger.error("daily job could not record its outcome error=%s", type(exc).__name__)
        return False


def _run_steps(steps: Sequence[Step], ctx: StepContext, result: DailyResult) -> None:
    for step in steps:
        try:
            count = step.run(ctx)
        except Exception as exc:
            # Type only: a message could carry data. Each step owns its session, so the failed
            # transaction is already rolled back when the `with` block closed it.
            logger.error("daily job step=%s failed error=%s", step.name, type(exc).__name__)
            result.counts[step.name] = -1
            result.failed.append(step.name)
            continue
        result.counts[step.name] = count
        logger.info("daily job step=%s count=%d dry_run=%s", step.name, count, ctx.dry_run)


def run_daily(
    session_factory: SessionFactory,
    *,
    settings: Settings | None = None,
    clock: Clock = utcnow,
    dry_run: bool = False,
    steps: Sequence[Step] = STEPS,
    providers: ProviderRegistry | None = None,
) -> DailyResult:
    """Run every step once (see the module docstring) and return the outcome. Never raises for
    a failing step; the result's status is `failed` when one did."""
    settings = settings or get_settings()
    if dry_run:
        result = DailyResult(status=STATUS_SUCCESS, dry_run=True)
        _run_steps(steps, StepContext(session_factory, clock(), settings, True, providers), result)
        if result.failed:
            result.status = STATUS_FAILED
        logger.info("daily job finished %s", result.summary())
        return result

    with exclusive_run(session_factory) as acquired:
        if not acquired:
            result = DailyResult(status=STATUS_SKIPPED, dry_run=False)
            logger.info("daily job finished %s (another run holds the lock)", result.summary())
            return result
        now = clock()
        marker = _start_marker(session_factory, now)
        result = DailyResult(status=STATUS_SUCCESS, dry_run=False)
        _run_steps(steps, StepContext(session_factory, now, settings, False, providers), result)
        if result.failed:
            result.status = STATUS_FAILED
        if marker is None or not _finish_marker(session_factory, marker, result, clock()):
            result.status = STATUS_FAILED
            if "job_run_marker" not in result.failed:
                result.failed.append("job_run_marker")
    logger.info("daily job finished %s", result.summary())
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.daily",
        description="Run the daily retention and cleanup steps once.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what each step would affect (counts only) without changing anything",
    )
    return parser


def main(
    argv: list[str] | None = None,
    *,
    session_factory: SessionFactory | None = None,
    clock: Clock = utcnow,
    settings: Settings | None = None,
) -> int:
    """Entry point; `session_factory`, `clock` and `settings` are injectable for tests."""
    args = build_parser().parse_args(argv)
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    result = run_daily(session_factory, settings=settings, clock=clock, dry_run=args.dry_run)
    print(result.summary())
    return result.exit_code


if __name__ == "__main__":  # pragma: no cover - exercised through `main()` in tests
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5.5s [%(name)s] %(message)s")
    raise SystemExit(main())
