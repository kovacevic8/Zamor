"""Re-apply account deletions after a backup restore (docs/DEPLOYMENT.md "Restore").

    python -m app.jobs.reapply_deletions [--dry-run]        (make reapply-deletions)

A restored dump can hold accounts that were deleted after it was taken. Every deletion writes
the user's id to the `account_deletions` ledger (`app.services.account_deletion`); this command
erases again, with the same `erase_account`, every listed user the database still holds. Run it
after `alembic upgrade head` and after loading the newest ledger, before reopening traffic.

Idempotent (a second run erases nobody). Output and log lines carry counts only, never ids or
other data. `--dry-run` prints how many users would be erased and changes nothing.
"""

import argparse
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.services.account_deletion import reapply_deletions

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.jobs.reapply_deletions",
        description="Erase again every account in the deletion ledger (after a restore).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print how many accounts would be erased without changing anything",
    )
    return parser


def main(
    argv: list[str] | None = None,
    *,
    session_factory: Callable[[], Session] | None = None,
) -> int:
    """Entry point; `session_factory` is injectable for tests. Exit code 1 on failure."""
    args = build_parser().parse_args(argv)
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    try:
        with session_factory() as db:
            erased = reapply_deletions(db, utcnow(), dry_run=args.dry_run)
    except Exception as exc:
        # Type only: a message could carry data.
        logger.error("reapply deletions failed error=%s", type(exc).__name__)
        print(f"status=failed dry_run={args.dry_run}")
        return 1
    logger.info("reapply deletions erased=%d dry_run=%s", erased, args.dry_run)
    print(f"status=success dry_run={args.dry_run} accounts_erased={erased}")
    return 0


if __name__ == "__main__":  # pragma: no cover - exercised through `main()` in tests
    logging.basicConfig(level=logging.INFO, format="%(levelname)-5.5s [%(name)s] %(message)s")
    raise SystemExit(main())
