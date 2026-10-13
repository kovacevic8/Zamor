"""Operator CLI for support requests (launch-final default 8; docs/DEPLOYMENT.md "Support
requests").

    python -m app.cli export-account --email X --format json --out PATH   (make account-export)
    python -m app.cli delete-account --email X --confirm                  (make account-delete)
    python -m app.cli resend-verification --email X                       (make account-resend)
    python -m app.cli list-account-status --email X                       (make account-status)

Run it only for a request that came from the account's own email address (or its guardian, per
the safeguarding process), after checking who is asking. Output and log lines carry counts and
yes/no flags only: never the email address, a name, any athlete data, a token or a link.

- `export-account` writes the same export the athlete can download (`--format json` or `csv`,
  the zip of CSV files) to `--out` with mode 0600, refusing to overwrite an existing file unless
  `--force`. Not rate limited.
- `delete-account` erases the account exactly like `POST /account/delete` (provider connections
  revoked first, best effort; the deletion ledger row written), only with `--confirm`.
- `resend-verification` sends a new verification link now (exit 1 if the mail server refused).
- `list-account-status` prints whether the account exists, is active, verified and a minor, and
  how many rows it has in the main tables.

Exit codes: 0 done, 1 failed or no such account, 2 usage error (argparse, missing `--confirm`).
"""

import argparse
import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.email import EmailSender, build_email_sender, deliver
from app.db.base import utcnow
from app.db.models import (
    Athlete,
    Grant,
    GuardianLink,
    ProviderConnection,
    RecoveryMetricRow,
    SorenessEntry,
    TrainingSession,
    User,
    WearableWorkout,
    WellnessCheckin,
)
from app.integrations.registry import ProviderRegistry, build_providers
from app.schemas.account import ExportFormat
from app.schemas.common import NormalisedEmail
from app.services import account_email, account_export
from app.services.account_deletion import erase_account
from app.services.connections import revoke_all_for_athlete

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli", description="Zamor operator commands for support requests."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    export = commands.add_parser("export-account", help="write an account's export to a file")
    export.add_argument("--email", required=True)
    export.add_argument("--format", choices=["json", "csv"], default="json")
    export.add_argument("--out", required=True, help="output file (created with mode 0600)")
    export.add_argument("--force", action="store_true", help="overwrite an existing file")

    delete = commands.add_parser("delete-account", help="erase an account (irreversible)")
    delete.add_argument("--email", required=True)
    delete.add_argument("--confirm", action="store_true", help="required: really delete")

    resend = commands.add_parser("resend-verification", help="send a new verification link")
    resend.add_argument("--email", required=True)

    status = commands.add_parser("list-account-status", help="flags and row counts only")
    status.add_argument("--email", required=True)
    return parser


_EMAIL: TypeAdapter[str] = TypeAdapter(NormalisedEmail)


def _find(db: Session, email: str) -> tuple[User, Athlete] | None:
    """`email` is already normalised (`main`)."""
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        return None
    athlete = db.scalar(select(Athlete).where(Athlete.user_id == user.id))
    if athlete is None:
        return None
    return user, athlete


def write_private_file(path: Path, content: bytes, *, force: bool) -> None:
    """Write `content` to `path` readable by the owner only (0600). Without `force` an existing
    file is never overwritten (`FileExistsError`)."""
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if force else os.O_EXCL)
    descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)  # an existing file overwritten with --force
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(content)
    finally:
        if descriptor != -1:
            os.close(descriptor)


def _export(db: Session, args: argparse.Namespace) -> int:
    found = _find(db, args.email)
    if found is None:
        print("status=not_found")
        return 1
    user, athlete = found
    from app.knowledge.loader import load_knowledge_base

    snapshot = account_export.collect(db, user, athlete, load_knowledge_base(), utcnow())
    export_format = ExportFormat(args.format)
    content = (
        account_export.to_json(snapshot)
        if export_format is ExportFormat.JSON
        else account_export.to_csv_zip(snapshot)
    )
    try:
        write_private_file(Path(args.out), content, force=args.force)
    except FileExistsError:
        print("status=failed reason=file_exists (use --force to overwrite)")
        return 1
    rows = sum(len(table) for table in snapshot.tables.values())
    logger.info(
        "operator export tables=%d rows=%d bytes=%d", len(snapshot.tables), rows, len(content)
    )
    print(
        f"status=success format={export_format.value} tables={len(snapshot.tables)} "
        f"rows={rows} bytes={len(content)}"
    )
    return 0


def _delete(
    db: Session, args: argparse.Namespace, providers: Callable[[], ProviderRegistry]
) -> int:
    if not args.confirm:
        print("status=refused reason=confirm_required (add --confirm; deletion is irreversible)")
        return 2
    found = _find(db, args.email)
    if found is None:
        print("status=not_found")
        return 1
    user, athlete = found
    now = utcnow()
    registry = providers()
    try:
        revoked = revoke_all_for_athlete(db, athlete.id, registry, now)
    finally:
        registry.close()
    erase_account(db, user.id, now)
    db.commit()
    logger.info("operator delete accounts=1 connections_revoked=%d", revoked)
    print(f"status=success accounts_deleted=1 connections_revoked={revoked}")
    return 0


def _resend(db: Session, args: argparse.Namespace, settings: Settings, sender: EmailSender) -> int:
    found = _find(db, args.email)
    if found is None:
        print("status=not_found")
        return 1
    user, _ = found
    if user.email_verified_at is not None:
        print("status=already_verified sent=0")
        return 0
    message = account_email.verification_message(db, user, settings, utcnow())
    db.commit()
    if not deliver(sender, [message]):
        print("status=failed sent=0")
        return 1
    logger.info("operator resend verification sent=1")
    print("status=success sent=1")
    return 0


def _rows(db: Session, where: ColumnElement[bool]) -> int:
    return int(db.scalar(select(func.count()).where(where)) or 0)


def _status(db: Session, args: argparse.Namespace) -> int:
    found = _find(db, args.email)
    if found is None:
        print("status=not_found")
        return 1
    user, athlete = found
    counts = {
        "sessions": _rows(db, TrainingSession.athlete_id == athlete.id),
        "wellness_checkins": _rows(db, WellnessCheckin.athlete_id == athlete.id),
        "soreness_entries": _rows(db, SorenessEntry.athlete_id == athlete.id),
        "wearable_workouts": _rows(db, WearableWorkout.athlete_id == athlete.id),
        "recovery_metrics": _rows(db, RecoveryMetricRow.athlete_id == athlete.id),
        "provider_connections": _rows(db, ProviderConnection.athlete_id == athlete.id),
        "grants_made": _rows(db, Grant.owner_athlete_id == athlete.id),
        "grants_received": _rows(db, Grant.grantee_user_id == user.id),
        "guardian_links": _rows(
            db,
            or_(
                GuardianLink.minor_athlete_id == athlete.id,
                GuardianLink.guardian_user_id == user.id,
            ),
        ),
    }
    flags = (
        f"active={str(user.is_active).lower()} "
        f"verified={str(user.email_verified_at is not None).lower()} "
        f"minor={str(athlete.is_minor).lower()} "
        f"terms_accepted={str(user.terms_accepted_at is not None).lower()}"
    )
    print(f"status=found {flags} " + " ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


def main(
    argv: list[str] | None = None,
    *,
    session_factory: SessionFactory | None = None,
    settings: Settings | None = None,
    sender: EmailSender | None = None,
    providers: Callable[[], ProviderRegistry] | None = None,
) -> int:
    """Entry point; everything is injectable for tests."""
    args = build_parser().parse_args(argv)
    try:
        # The same normalisation as every request schema (IDNA domain to Unicode, NFKC, lower
        # case), so an address copied from raw mail headers or with a decomposed accent finds
        # the account (L6).
        args.email = _EMAIL.validate_python(args.email)
    except ValidationError:
        print("status=not_found")  # not an address, so no account has it
        return 1
    settings = settings or get_settings()
    if session_factory is None:
        from app.db.session import get_session_factory

        session_factory = get_session_factory()
    provider_factory = providers or (lambda: build_providers(settings))
    try:
        with session_factory() as db:
            if args.command == "export-account":
                return _export(db, args)
            if args.command == "delete-account":
                return _delete(db, args, provider_factory)
            if args.command == "resend-verification":
                return _resend(db, args, settings, sender or build_email_sender(settings))
            return _status(db, args)
    except Exception as exc:
        # Type only: a message could carry data.
        logger.error(
            "operator command failed command=%s error=%s", args.command, type(exc).__name__
        )
        print("status=failed")
        return 1


if __name__ == "__main__":  # pragma: no cover
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    sys.exit(main())
