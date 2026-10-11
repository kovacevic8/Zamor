"""A small long-running scheduler for the daily job (docs/ARCHITECTURE.md "Scheduled jobs").

    python -m app.jobs.scheduler

Runs `app.jobs.daily` every day at `JOBS_DAILY_HOUR_UTC`:00 UTC (default 3), sleeping in
between (in slices of at most `MAX_SLEEP_SECONDS`, so a suspended host or a clock change is
noticed). At start it also runs the job once when the last successful run recorded in
`job_runs` started 24 hours or more ago (or there is none). A failed or crashed run is logged
and the loop goes on. Two schedulers (or a scheduler and an operator) never run the job at once:
the job itself takes a Postgres advisory lock, and the loser skips. SIGTERM / SIGINT stop it
between runs. Log lines carry counts only.
"""

import logging
import signal
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from types import FrameType

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models import JobRun
from app.jobs.daily import JOB_NAME, STATUS_SUCCESS, DailyResult, SessionFactory, run_daily

logger = logging.getLogger(__name__)

MAX_SLEEP_SECONDS = 300.0
CATCH_UP_AFTER = timedelta(hours=24)

Clock = Callable[[], datetime]
Wait = Callable[[float], bool]
"""Sleep up to the given seconds; return True when the scheduler should stop."""
RunJob = Callable[[], DailyResult]


def next_run_at(now: datetime, hour_utc: int) -> datetime:
    """The first `hour_utc`:00:00 UTC strictly after `now`."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if not 0 <= hour_utc <= 23:
        raise ValueError("hour_utc must be 0-23")
    candidate = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def last_successful_run(session_factory: SessionFactory, name: str = JOB_NAME) -> datetime | None:
    """`started_at` of the latest `success` run of job `name`, or None."""
    with session_factory() as db:
        return db.scalar(
            select(JobRun.started_at)
            .where(JobRun.name == name, JobRun.status == STATUS_SUCCESS)
            .order_by(JobRun.started_at.desc())
            .limit(1)
        )


def due_at_start(last_success: datetime | None, now: datetime) -> bool:
    return last_success is None or now - last_success >= CATCH_UP_AFTER


def _run_safely(run_job: RunJob) -> None:
    try:
        result = run_job()
    except Exception as exc:
        logger.error("scheduler daily job crashed error=%s", type(exc).__name__)
        return
    logger.info("scheduler daily job %s", result.summary())


def run_forever(
    *,
    session_factory: SessionFactory,
    hour_utc: int,
    run_job: RunJob,
    clock: Clock = utcnow,
    wait: Wait,
) -> None:
    """The loop. Returns when `wait` reports a stop request."""
    try:
        last = last_successful_run(session_factory)
    except Exception as exc:
        # No marker readable (e.g. the database is still starting): running is the safe side,
        # the job is idempotent.
        logger.error("scheduler could not read the last run error=%s", type(exc).__name__)
        last = None
    if due_at_start(last, clock()):
        logger.info("scheduler catch-up run at start")
        _run_safely(run_job)
    while True:
        target = next_run_at(clock(), hour_utc)
        logger.info("scheduler next run at %s", target.isoformat())
        while (remaining := (target - clock()).total_seconds()) > 0:
            if wait(min(remaining, MAX_SLEEP_SECONDS)):
                logger.info("scheduler stopping")
                return
        _run_safely(run_job)


def main(
    *,
    session_factory: SessionFactory | None = None,
    settings: Settings | None = None,
) -> int:  # pragma: no cover - the loop is tested through `run_forever`
    settings = settings or get_settings()
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    factory = session_factory
    stop = threading.Event()

    def _stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    run_forever(
        session_factory=factory,
        hour_utc=settings.jobs_daily_hour_utc,
        run_job=lambda: run_daily(factory, settings=settings),
        wait=stop.wait,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5.5s [%(name)s] %(message)s")
    raise SystemExit(main())
