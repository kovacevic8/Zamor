"""Parse-run retention job (docs/DATA_MODEL.md "Deletion and retention"; Phase 2 pre-plan 1).

`now` is injected everywhere (`scrub_stale_parse_runs(now=...)`, `main(now=...)`), so no test
depends on the wall clock. Rows are seeded through `seed_parse_run` and aged by writing
`created_at` directly.
"""

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.models import ParseRun
from app.jobs.scrub_parse_runs import main
from app.services.retention import scrub_stale_parse_runs
from tests.conftest import api_create_session, athlete_id_of, seed_parse_run

NOW = datetime(2026, 10, 9, 12, 0, 0, tzinfo=UTC)
SECRET = "XYZZY-9001 pickled kumquat"
WINDOW = timedelta(days=30)


def seed_aged_run(
    db: Session,
    athlete_id: str,
    *,
    age: timedelta,
    text: str = SECRET,
    scrubbed_at: datetime | None = None,
    **seed_kwargs: Any,
) -> uuid.UUID:
    """A parse run created `age` before `NOW` (optionally already scrubbed at `scrubbed_at`)."""
    run_id = uuid.UUID(seed_parse_run(db, athlete_id, text, **seed_kwargs))
    run = db.get(ParseRun, run_id)
    assert run is not None
    run.created_at = NOW - age
    run.updated_at = NOW - age
    if scrubbed_at is not None:
        run.input_text = None
        run.raw_output = None
        run.errors = None
        run.scrubbed_at = scrubbed_at
    db.commit()
    return run_id


def fetch(db: Session, run_id: uuid.UUID) -> ParseRun:
    db.expire_all()
    run = db.get(ParseRun, run_id)
    assert run is not None
    return run


def assert_scrubbed(run: ParseRun) -> None:
    assert run.input_text is None
    assert run.raw_output is None
    assert run.errors is None
    assert run.scrubbed_at == NOW
    assert run.updated_at == NOW


def assert_untouched(run: ParseRun, text: str = SECRET) -> None:
    assert run.input_text == text
    assert run.raw_output == {"sport": "tennis", "echo": text}
    assert run.scrubbed_at is None
    assert run.updated_at == run.created_at


# --- the window boundary ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("age", "expect_scrubbed"),
    [
        (timedelta(days=29), False),
        (WINDOW - timedelta(seconds=1), False),
        (WINDOW, True),  # exactly `now - 30 days` counts as stale
        (timedelta(days=31), True),
    ],
    ids=["29d", "30d-minus-1s", "30d-exactly", "31d"],
)
def test_retention_boundary(
    auth_client: TestClient, db_session: Session, age: timedelta, expect_scrubbed: bool
) -> None:
    run_id = seed_aged_run(db_session, athlete_id_of(auth_client), age=age)
    count = scrub_stale_parse_runs(db_session, now=NOW, retention_days=30)
    assert count == int(expect_scrubbed)
    run = fetch(db_session, run_id)
    if expect_scrubbed:
        assert_scrubbed(run)
    else:
        assert_untouched(run)


def test_window_is_configurable(auth_client: TestClient, db_session: Session) -> None:
    run_id = seed_aged_run(db_session, athlete_id_of(auth_client), age=timedelta(days=10))
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=11) == 0
    assert_untouched(fetch(db_session, run_id))
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=7) == 1
    assert_scrubbed(fetch(db_session, run_id))


# --- what is never touched -------------------------------------------------------------------


def test_linked_run_is_never_scrubbed_however_old(
    auth_client: TestClient, db_session: Session
) -> None:
    athlete_id = athlete_id_of(auth_client)
    linked = seed_aged_run(db_session, athlete_id, age=timedelta(days=90), text=f"linked {SECRET}")
    api_create_session(auth_client, parse_run_id=str(linked))
    unlinked = seed_aged_run(db_session, athlete_id, age=timedelta(days=90))

    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 1
    assert_untouched(fetch(db_session, linked), f"linked {SECRET}")
    assert_scrubbed(fetch(db_session, unlinked))


def test_superseded_run_of_a_reparse_is_scrubbed_but_the_saved_one_is_kept(
    auth_client: TestClient, db_session: Session
) -> None:
    """A clarification re-parse leaves the first run unlinked; only the run the athlete saved
    is referenced by the session."""
    athlete_id = athlete_id_of(auth_client)
    first = seed_aged_run(db_session, athlete_id, age=timedelta(days=40), text=f"first {SECRET}")
    second = seed_aged_run(db_session, athlete_id, age=timedelta(days=40), text=f"second {SECRET}")
    api_create_session(auth_client, parse_run_id=str(second))

    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 1
    assert_scrubbed(fetch(db_session, first))
    assert_untouched(fetch(db_session, second), f"second {SECRET}")


def test_already_scrubbed_run_keeps_its_scrubbed_at(
    auth_client: TestClient, db_session: Session
) -> None:
    earlier = NOW - timedelta(days=10)
    run_id = seed_aged_run(
        db_session, athlete_id_of(auth_client), age=timedelta(days=60), scrubbed_at=earlier
    )
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 0
    run = fetch(db_session, run_id)
    assert run.scrubbed_at == earlier
    assert run.updated_at == NOW - timedelta(days=60)
    assert run.input_text is None and run.raw_output is None and run.errors is None


def test_dry_run_counts_and_changes_nothing(auth_client: TestClient, db_session: Session) -> None:
    athlete_id = athlete_id_of(auth_client)
    stale = [seed_aged_run(db_session, athlete_id, age=timedelta(days=d)) for d in (30, 45)]
    fresh = seed_aged_run(db_session, athlete_id, age=timedelta(days=5))

    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30, dry_run=True) == 2
    for run_id in [*stale, fresh]:
        assert_untouched(fetch(db_session, run_id))

    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 2
    for run_id in stale:
        assert_scrubbed(fetch(db_session, run_id))
    assert_untouched(fetch(db_session, fresh))
    # Idempotent: a second pass finds nothing.
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 0
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30, dry_run=True) == 0


# --- what a scrubbed row keeps ---------------------------------------------------------------


def test_scrubbed_row_keeps_parser_metadata_and_no_text_survives(
    auth_client: TestClient, db_session: Session
) -> None:
    athlete_id = athlete_id_of(auth_client)
    run_id = seed_aged_run(
        db_session,
        athlete_id,
        age=timedelta(days=31),
        status="failure",
        errors=[f"activities: {SECRET}"],
    )
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 1
    run = fetch(db_session, run_id)
    assert_scrubbed(run)
    metadata = (run.model, run.prompt_version, run.kb_version, run.status)
    assert metadata == ("fake", "1.0.0", "0.1.0", "failure")
    assert (run.latency_ms, run.attempts) == (12, 1)
    assert str(run.athlete_id) == athlete_id
    assert run.created_at == NOW - timedelta(days=31)
    for column, value in db_session.execute(select(ParseRun.__table__)).mappings().one().items():
        assert SECRET not in str(value), f"parse_runs.{column} still holds athlete text"


def test_job_is_global_across_athletes(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    ana = seed_aged_run(
        db_session, athlete_id_of(auth_client), age=timedelta(days=40), text=f"ana {SECRET}"
    )
    bo = seed_aged_run(
        db_session, athlete_id_of(other_client), age=timedelta(days=40), text=f"bo {SECRET}"
    )
    bo_fresh = seed_aged_run(
        db_session, athlete_id_of(other_client), age=timedelta(days=1), text="bo fresh"
    )
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 2
    assert_scrubbed(fetch(db_session, ana))
    assert_scrubbed(fetch(db_session, bo))
    assert_untouched(fetch(db_session, bo_fresh), "bo fresh")


def test_logs_carry_the_count_only_never_text(
    auth_client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    seed_aged_run(db_session, athlete_id_of(auth_client), age=timedelta(days=40))
    with caplog.at_level(logging.DEBUG):
        scrub_stale_parse_runs(db_session, now=NOW, retention_days=30)
    assert "count=1 retention_days=30 dry_run=False" in caplog.text
    assert SECRET not in caplog.text


def test_rejects_a_zero_window_and_a_naive_clock(db_session: Session) -> None:
    with pytest.raises(ValueError, match=">= 1"):
        scrub_stale_parse_runs(db_session, now=NOW, retention_days=0)
    with pytest.raises(ValueError, match="timezone-aware"):
        scrub_stale_parse_runs(db_session, now=NOW.replace(tzinfo=None), retention_days=30)


# --- the setting -----------------------------------------------------------------------------


def test_setting_defaults_to_30_days_and_rejects_below_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings().parse_run_retention_days == 30
    assert Settings(parse_run_retention_days=7).parse_run_retention_days == 7
    with pytest.raises(ValidationError):
        Settings(parse_run_retention_days=0)
    monkeypatch.setenv("PARSE_RUN_RETENTION_DAYS", "45")
    assert Settings().parse_run_retention_days == 45
    monkeypatch.setenv("PARSE_RUN_RETENTION_DAYS", "0")
    with pytest.raises(ValidationError):
        Settings()


# --- the CLI entry point (`python -m app.jobs.scrub_parse_runs`) -----------------------------


def test_main_scrubs_prints_the_summary_line_and_returns_zero(
    auth_client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    athlete_id = athlete_id_of(auth_client)
    stale = seed_aged_run(db_session, athlete_id, age=timedelta(days=31))
    fresh = seed_aged_run(db_session, athlete_id, age=timedelta(days=3), text="fresh")

    assert main([], session_factory=session_factory, now=NOW) == 0
    assert capsys.readouterr().out.strip() == "scrubbed=1 dry_run=False retention_days=30"
    assert_scrubbed(fetch(db_session, stale))
    assert_untouched(fetch(db_session, fresh), "fresh")


def test_main_parses_dry_run_and_days(
    auth_client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_id = seed_aged_run(db_session, athlete_id_of(auth_client), age=timedelta(days=20))

    assert main(["--dry-run", "--days", "15"], session_factory=session_factory, now=NOW) == 0
    assert capsys.readouterr().out.strip() == "scrubbed=1 dry_run=True retention_days=15"
    assert_untouched(fetch(db_session, run_id))

    assert main(["--days", "25"], session_factory=session_factory, now=NOW) == 0
    assert capsys.readouterr().out.strip() == "scrubbed=0 dry_run=False retention_days=25"
    assert_untouched(fetch(db_session, run_id))

    assert main(["--days=15"], session_factory=session_factory, now=NOW) == 0
    assert capsys.readouterr().out.strip() == "scrubbed=1 dry_run=False retention_days=15"
    assert_scrubbed(fetch(db_session, run_id))


def test_main_rejects_days_below_one(
    session_factory: sessionmaker[Session], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["--days", "0"], session_factory=session_factory, now=NOW)
    assert excinfo.value.code == 2
    assert "--days must be >= 1" in capsys.readouterr().err


@pytest.fixture()
def retention_days_45(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`PARSE_RUN_RETENTION_DAYS=45` for one test; the settings cache is cleared on both sides
    of the environment change so no other test sees it."""
    monkeypatch.setenv("PARSE_RUN_RETENTION_DAYS", "45")
    get_settings.cache_clear()
    try:
        yield
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_main_default_days_comes_from_settings(
    retention_days_45: None,
    auth_client: TestClient,
    db_session: Session,
    session_factory: sessionmaker[Session],
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_id = seed_aged_run(db_session, athlete_id_of(auth_client), age=timedelta(days=40))
    assert main([], session_factory=session_factory, now=NOW) == 0
    assert capsys.readouterr().out.strip() == "scrubbed=0 dry_run=False retention_days=45"
    assert_untouched(fetch(db_session, run_id))
