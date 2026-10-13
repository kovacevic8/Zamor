"""L6 adversarial races for launch final that only Postgres can show (SQLite serialises writers
and ignores FOR UPDATE). Run with `make test-db`; like the other `postgres` tests these FAIL
rather than skip when DATABASE_URL is not Postgres.

- Two invitations from one athlete to one person, accepted at the same moment.
- One reset link used twice at the same moment; one email-change link raced by another account
  moving to the same address.
- The same Apple Health export imported by two background jobs at once.
"""

import shutil
import threading
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.core.config import get_settings
from app.db.models import Grant, ImportJob, User, WearableWorkout
from app.schemas.auth import PasswordResetConfirm
from app.services import account_email
from app.services import imports as import_service
from app.services import sharing as sharing_service
from app.services.account_email import TokenPurpose
from tests import test_hardening_postgres, test_migrations
from tests.imports_helpers import FIXTURE
from tests.test_grant_acceptance_postgres import seen_as_stored
from tests.test_hardening_postgres import NOW, _person, _race

pytestmark = pytest.mark.postgres
pg = test_hardening_postgres.pg  # fixture
postgres_url = test_migrations.postgres_url  # fixture
ROUNDS = 5


def _record(results: list[object], call: Callable[[], Any]) -> None:
    """Like the hardening helper, but any exception is recorded by class (a 500 shows up as
    `IntegrityError` instead of vanishing inside the thread)."""
    try:
        call()
    except ApiError as exc:
        results.append((exc.status_code, exc.code))
        return
    except Exception as exc:
        results.append(type(exc).__name__)
        return
    results.append("ok")


# --- two invitations, one person -------------------------------------------------------------


def _two_invitations(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    """(first, second, owner_athlete_id, coach_user_id): one adult's two coach invitations
    (e.g. typed under two addresses the coach has used) both attached to the same coach."""
    owner_user, owner_id, _ = _person(engine, "Owner", date(1995, 1, 1))
    coach_id, _, _ = _person(engine, "Coach", date(1980, 1, 1))
    ids = []
    with Session(engine) as db:
        for categories in (["training"], ["training", "load", "wellness"]):
            grant = Grant(
                owner_athlete_id=owner_id,
                grantee_user_id=coach_id,
                grantee_email_hash=uuid.uuid4().hex * 2,
                role="coach",
                categories=categories,
                purpose="Block",
                starts_at=NOW - timedelta(hours=1),
                ends_at=NOW + timedelta(days=30),
                status="pending_acceptance",
                digest=False,
                created_by_user_id=owner_user,
                reviewed_at=NOW - timedelta(hours=1),
            )
            db.add(grant)
            db.flush()
            ids.append(grant.id)
        db.commit()
    return ids[0], ids[1], owner_id, coach_id


def test_two_invitations_from_one_athlete_accepted_at_once_leave_one_live_grant(
    pg: Engine,
) -> None:
    """Two invitations from one athlete to one person accepted at the same moment: one is
    accepted, the other is `409 grant_exists`, and one live grant remains. `accept_invitation`
    locks the owner's athlete row (as `create_grant` does) before looking for another accepted
    live grant from that owner (fixed after L6)."""
    for _ in range(ROUNDS):
        first, second, owner_id, coach_id = _two_invitations(pg)
        with Session(pg) as db:
            seen = {gid: seen_as_stored(db, gid) for gid in (first, second)}
        results: list[object] = []

        def accept(
            grant_id: uuid.UUID,
            out: list[object] = results,
            cid: uuid.UUID = coach_id,
            seen: dict[uuid.UUID, Any] = seen,
        ) -> Callable[[], None]:
            def go() -> None:
                with Session(pg) as db:
                    _record(
                        out,
                        lambda: sharing_service.accept_invitation(
                            db,
                            db.get_one(User, cid),
                            grant_id,
                            seen[grant_id],
                            get_settings(),
                            NOW,
                        ),
                    )

            return go

        _race(accept(first), accept(second))
        with Session(pg) as db:
            live = db.scalar(
                select(func.count())
                .select_from(Grant)
                .where(Grant.owner_athlete_id == owner_id, Grant.status == "active")
            )
        assert sorted(map(str, results)) == sorted(["ok", str((409, "grant_exists"))]), results
        assert live == 1


# --- link tokens -------------------------------------------------------------------------------


def test_one_reset_link_used_twice_at_once_resets_once(pg: Engine) -> None:
    for _ in range(ROUNDS):
        user_id, _, _ = _person(pg, "Ana", date(1990, 1, 1))
        with Session(pg) as db:
            token = account_email.issue_token(db, user_id, TokenPurpose.RESET_PASSWORD, NOW)
            db.commit()
        results: list[object] = []

        def confirm(
            password: str, out: list[object] = results, tok: str = token
        ) -> Callable[[], None]:
            def go() -> None:
                with Session(pg) as db:
                    payload = PasswordResetConfirm(token=tok, new_password=password)
                    _record(
                        out,
                        lambda: account_email.confirm_password_reset(
                            db, payload, get_settings(), NOW
                        ),
                    )

            return go

        _race(confirm("first new passphrase"), confirm("second new passphrase"))
        assert sorted(map(str, results)) == sorted(["ok", str((400, "invalid_token"))]), results
        with Session(pg) as db:
            assert db.get_one(User, user_id).token_version == 1


def test_two_accounts_moving_to_one_address_at_once_get_one_204_and_one_409(
    pg: Engine,
) -> None:
    """Two accounts confirming a move to the same address at the same moment: one 204 and one
    `409 email_taken`, never a 500. The whole change (assignment, token updates whose autoflush
    may hit the unique index first, and the commit) runs inside the `IntegrityError` handler
    (fixed after L6)."""
    for _ in range(ROUNDS):
        target = f"shared-{uuid.uuid4().hex[:8]}@example.com"
        tokens = []
        users = []
        for name in ("Ana", "Bo"):
            user_id, _, _ = _person(pg, name, date(1990, 1, 1))
            users.append(user_id)
            with Session(pg) as db:
                tokens.append(
                    account_email.issue_token(
                        db, user_id, TokenPurpose.CHANGE_EMAIL, NOW, new_email=target
                    )
                )
                db.commit()
        results: list[object] = []

        def confirm(tok: str, out: list[object] = results) -> Callable[[], None]:
            def go() -> None:
                with Session(pg) as db:
                    _record(
                        out,
                        lambda: account_email.confirm_email_change(db, tok, get_settings(), NOW),
                    )

            return go

        _race(confirm(tokens[0]), confirm(tokens[1]))
        assert sorted(map(str, results)) == sorted(["ok", str((409, "email_taken"))]), results
        with Session(pg) as db:
            owners = db.scalars(select(User.id).where(User.email == target)).all()
        assert len(owners) == 1 and owners[0] in users


# --- concurrent imports ------------------------------------------------------------------------


def test_the_same_export_imported_by_two_jobs_at_once_is_stored_once(
    pg: Engine,
    tmp_path: Path,
) -> None:
    _, athlete_id, _ = _person(pg, "Ana", date(1990, 1, 1))
    uploads = []
    with Session(pg) as db:
        for n in range(2):
            job = ImportJob(athlete_id=athlete_id, source_app="apple_health", status="processing")
            db.add(job)
            db.flush()
            path = tmp_path / f"zamor-import-race{n}.upload"
            shutil.copyfile(FIXTURE, path)
            uploads.append(
                import_service.AcceptedUpload(
                    job_id=job.id, athlete_id=athlete_id, path=path, kind="xml"
                )
            )
        db.commit()
    barrier = threading.Barrier(2)

    def run(upload: import_service.AcceptedUpload) -> None:
        barrier.wait(timeout=10)
        with Session(pg) as db:
            import_service.run_apple_health_job(db, upload, get_settings(), NOW)

    threads = [threading.Thread(target=run, args=(u,)) for u in uploads]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
        assert not thread.is_alive()
    with Session(pg) as db:
        jobs = db.scalars(select(ImportJob).where(ImportJob.athlete_id == athlete_id)).all()
        stored = (
            db.scalar(
                select(func.count())
                .select_from(WearableWorkout)
                .where(WearableWorkout.athlete_id == athlete_id)
            )
            or 0
        )
    assert {job.status for job in jobs} == {"done"}, [(j.status, j.error_code) for j in jobs]
    new = [job.counts["workouts_new"] for job in jobs if job.counts]
    existing = [job.counts["workouts_existing"] for job in jobs if job.counts]
    assert stored == sum(new) > 0
    assert sum(new) + sum(existing) == 2 * stored
    for upload in uploads:
        assert not upload.path.exists()
