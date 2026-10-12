"""Scrub the text columns of stale, unlinked parse runs (docs/DATA_MODEL.md "Deletion and
retention").

    python -m app.jobs.scrub_parse_runs [--days N] [--dry-run]

`--days` defaults to `PARSE_RUN_RETENTION_DAYS` (30). Prints one summary line
(`scrubbed=<n> dry_run=<bool> retention_days=<n>`) and exits 0. Run it from `make
scrub-parse-runs`. This is step 1 of the daily job (`python -m app.jobs.daily`), which is what
gets scheduled; this entry point runs the step alone (e.g. with another `--days`).
"""

import argparse
import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.services.retention import scrub_stale_parse_runs

SessionFactory = Callable[[], Session]


def build_parser(default_days: int) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.scrub_parse_runs",
        description="Scrub input_text/raw_output/errors of parse runs older than the retention "
        "window that no saved session references.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=default_days,
        help=f"retention window in days, >= 1 (default: PARSE_RUN_RETENTION_DAYS={default_days})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="count the rows that would be scrubbed without changing anything",
    )
    return parser


def main(
    argv: list[str] | None = None,
    *,
    session_factory: SessionFactory | None = None,
    now: datetime | None = None,
) -> int:
    """Entry point. `session_factory` and `now` are injectable for tests; the defaults are the
    configured database and the current UTC time."""
    settings = get_settings()
    parser = build_parser(settings.parse_run_retention_days)
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error("--days must be >= 1")
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    instant = now if now is not None else utcnow()
    with session_factory() as db:
        count = scrub_stale_parse_runs(
            db, now=instant, retention_days=args.days, dry_run=args.dry_run
        )
    print(f"scrubbed={count} dry_run={args.dry_run} retention_days={args.days}")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through `main()` in tests
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5.5s [%(name)s] %(message)s")
    raise SystemExit(main())
