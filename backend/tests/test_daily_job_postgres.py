"""Launch readiness LR2 on Postgres (`make test-db`): the daily job's advisory lock (two runners,
one runs), a full run with JSONB counts, and the scheduler's marker.

Like `test_migrations.py`, these FAIL rather than skip when DATABASE_URL is not Postgres. Each
test starts from a freshly migrated, empty database.
"""

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.config import Settings
from app.db.models import CoachQAAudit, JobRun, ParseRun, RateLimitEvent
from app.jobs import daily
from app.jobs.daily import STEPS, DailyResult, Step, run_daily
from app.jobs.scheduler import last_successful_run
from tests.test_daily_job import NOW, SECRET, fixed_clock, seed_temp_files, seed_world
from tests.test_migrations import alembic_config, postgres_url  # noqa: F401 (fixture)

pytestmark = pytest.mark.postgres


@pytest.fixture()
def pg(postgres_url: str) -> Iterator[Engine]:  # noqa: F811
    cfg = alembic_config(postgres_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    engine = create_engine(postgres_url, pool_size=10, max_overflow=5)
    try:
        yield engine
    finally:
        engine.dispose()
        command.downgrade(cfg, "base")


@pytest.fixture()
def factory(pg: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=pg)


def _settings(tmp_path: Path) -> Settings:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(exist_ok=True)
    return Settings(import_tmp_dir=str(upload_dir))


def test_full_run_on_postgres_and_idempotent(
    factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = _settings(tmp_path)
    with factory() as db:
        world = seed_world(db)
    seed_temp_files(Path(str(settings.import_tmp_dir)))

    first = run_daily(factory, settings=settings, clock=fixed_clock)
    second = run_daily(factory, settings=settings, clock=fixed_clock)

    assert first.status == "success"
    assert first.counts == {
        "parse_runs_scrubbed": 2,
        "rate_limit_events_pruned": 2,
        "upload_temp_files_removed": 1,
        "coach_qa_pending_released": 1,
        "job_runs_pruned": 1,
        "account_deletions_pruned": 1,
        "oauth_states_pruned": 1,
        "auth_tokens_pruned": 1,
        "provider_connections_synced": 0,
    }
    assert second.status == "success"
    assert set(second.counts.values()) == {0}
    with factory() as db:
        run = db.get(ParseRun, world.old_unlinked_run)
        assert run is not None and run.input_text is None and run.raw_output is None
        pending = db.get(CoachQAAudit, world.old_pending)
        assert pending is not None and pending.status == "unavailable"
        assert len(db.scalars(select(RateLimitEvent)).all()) == 1
        markers = db.scalars(
            select(JobRun).where(JobRun.started_at == NOW).order_by(JobRun.finished_at)
        ).all()
        assert [m.counts for m in markers] == [first.counts, second.counts]  # JSONB round trip
        assert all(m.status == "success" for m in markers)
        jsonb = db.execute(
            text(
                "select data_type from information_schema.columns "
                "where table_name = 'job_runs' and column_name = 'counts'"
            )
        ).scalar_one()
        assert jsonb == "jsonb"
        # No athlete text reached the marker table.
        dump = db.execute(text("select string_agg(job_runs::text, ' ') from job_runs")).scalar()
        assert SECRET not in str(dump)
    assert last_successful_run(factory) == NOW


def test_a_second_runner_skips_while_the_first_holds_the_lock(
    factory: sessionmaker[Session], tmp_path: Path
) -> None:
    """Deterministic: a step of the first run starts a second run, which must skip without
    running any step or writing a marker."""
    settings = _settings(tmp_path)
    inner: list[DailyResult] = []
    inner_steps_ran: list[str] = []

    def nested(_ctx: daily.StepContext) -> int:
        probe = (Step("probe", lambda _c: inner_steps_ran.append("ran") or 0),)
        inner.append(run_daily(factory, settings=settings, clock=fixed_clock, steps=probe))
        return 0

    outer = run_daily(
        factory, settings=settings, clock=fixed_clock, steps=(Step("nested", nested), *STEPS)
    )

    assert outer.status == "success"
    assert [r.status for r in inner] == ["skipped"]
    assert inner[0].exit_code == 0
    assert inner_steps_ran == []
    with factory() as db:
        assert len(db.scalars(select(JobRun)).all()) == 1  # only the outer run's marker
    # The lock is released afterwards: the next run goes ahead.
    assert run_daily(factory, settings=settings, clock=fixed_clock).status == "success"


def test_two_concurrent_runners_one_runs(factory: sessionmaker[Session], tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    executed: list[int] = []
    lock = threading.Lock()

    def slow(_ctx: daily.StepContext) -> int:
        with lock:
            executed.append(1)
        time.sleep(0.5)
        return 0

    barrier = threading.Barrier(2, timeout=10)
    results: list[DailyResult | None] = [None, None]

    def runner(index: int) -> None:
        barrier.wait()
        results[index] = run_daily(
            factory, settings=settings, clock=fixed_clock, steps=(Step("slow", slow),)
        )

    threads = [threading.Thread(target=runner, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads)

    assert sorted(r.status for r in results if r is not None) == ["skipped", "success"]
    assert executed == [1]


def test_the_lock_is_released_when_a_step_fails(
    factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = _settings(tmp_path)

    def boom(_ctx: daily.StepContext) -> int:
        raise RuntimeError("boom")

    failed = run_daily(factory, settings=settings, clock=fixed_clock, steps=(Step("x", boom),))
    assert failed.status == "failed"
    with daily.exclusive_run(factory) as acquired:
        assert acquired
    with factory() as db:
        held = db.execute(
            text("select count(*) from pg_locks where locktype = 'advisory' and granted")
        ).scalar_one()
    assert held == 0


def test_dry_run_takes_no_lock_and_writes_no_marker(
    factory: sessionmaker[Session], tmp_path: Path
) -> None:
    settings = _settings(tmp_path)
    with daily.exclusive_run(factory) as acquired:
        assert acquired
        result = run_daily(factory, settings=settings, clock=fixed_clock, dry_run=True)
    assert result.status == "success"
    with factory() as db:
        assert db.scalars(select(JobRun)).all() == []
    assert last_successful_run(factory) is None
