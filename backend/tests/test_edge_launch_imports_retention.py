"""L6 adversarial tests: background Apple Health import jobs and the launch-final retention steps
(F-5; docs/API.md "Imports"; docs/DATA_MODEL.md "Retention windows"; app/services/retention.py).

Import jobs: an account deleted while its job waits, a worker killed mid-job (the daily job
fails the job and removes the file), a worker that finishes after the stuck sweep, no upload
file left behind by any outcome, user-facing job messages pass the safety checker.

Retention: unattached-invitation pruning never touches an attached grant (or its access-log
reference) or a live invitation, exact boundaries, dry run, idempotence; auth-token, import-job
and waitlist pruning keep live rows and the imported data itself.
"""

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.uploads import new_temp_path
from app.db.models import (
    AccessLogEntry,
    AuthToken,
    Grant,
    ImportBatch,
    ImportJob,
    RecoveryMetricRow,
    WaitlistSignup,
    WearableWorkout,
)
from app.jobs.daily import STEPS, run_daily
from app.safety.language import find_violations
from app.services import imports as import_service
from app.services.account_deletion import erase_account
from app.services.retention import (
    fail_stuck_import_jobs,
    prune_auth_tokens,
    prune_import_jobs,
    prune_unattached_invitations,
    prune_waitlist_signups,
)
from tests import imports_helpers
from tests.imports_helpers import (
    JOBS,
    NOW,
    SettingsBox,
    berlin,
    fixture_bytes,
    import_failed,
    imported,
    upload,
)
from tests.test_permissions import Person, World

# Shared fixtures (requested by name below).
clock = imports_helpers.clock
settings_box = imports_helpers.settings_box
upload_dir = imports_helpers.upload_dir
world = imports_helpers.world


def _count(factory: sessionmaker[Session], model: type[Any]) -> int:
    with factory() as db:
        return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _stored_rows(factory: sessionmaker[Session]) -> int:
    return sum(_count(factory, m) for m in (ImportBatch, WearableWorkout, RecoveryMetricRow))


def _job(
    factory: sessionmaker[Session], person: Person, *, age: timedelta, status: str = "processing"
) -> uuid.UUID:
    with factory() as db:
        job = ImportJob(
            athlete_id=person.athlete_id,
            source_app="apple_health",
            status=status,
            created_at=NOW - age,
            updated_at=NOW - age,
            finished_at=None if status == "processing" else NOW - age,
            error_code="invalid_import" if status == "failed" else None,
        )
        db.add(job)
        db.commit()
        return job.id


def _upload_file(directory: Path, data: bytes, *, age: timedelta | None = None) -> Path:
    path = new_temp_path(str(directory))
    path.write_bytes(data)
    if age is not None:
        stamp = (NOW - age).timestamp()
        os.utime(path, (stamp, stamp))
    return path


# --- import jobs ---------------------------------------------------------------------------------


def test_a_job_whose_account_was_deleted_meanwhile_stores_nothing_and_removes_the_file(
    world: World,
    session_factory: sessionmaker[Session],
    upload_dir: Path,
) -> None:
    ana = berlin(world)
    job_id = _job(session_factory, ana, age=timedelta(seconds=1))
    path = _upload_file(upload_dir, fixture_bytes())
    with session_factory() as db:
        erase_account(db, ana.user_id, NOW)
        db.commit()
    accepted = import_service.AcceptedUpload(
        job_id=job_id, athlete_id=ana.athlete_id, path=path, kind="xml"
    )
    with session_factory() as db:
        import_service.run_apple_health_job(db, accepted, get_settings(), NOW)  # never raises
    assert not path.exists()
    assert _stored_rows(session_factory) == 0
    assert _count(session_factory, ImportJob) == 0


def test_a_killed_worker_is_cleaned_up_by_the_daily_job(
    world: World,
    session_factory: sessionmaker[Session],
    upload_dir: Path,
) -> None:
    """A worker killed mid-parse leaves its job `processing` and its upload on disk. The daily
    job marks the job failed first, then removes the file (both older than an hour); a fresh
    job and its file are left alone."""
    ana = berlin(world)
    dead = _job(session_factory, ana, age=timedelta(hours=2))
    dead_file = _upload_file(upload_dir, fixture_bytes(), age=timedelta(hours=2))
    alive = _job(session_factory, ana, age=timedelta(minutes=10))
    alive_file = _upload_file(upload_dir, fixture_bytes(), age=timedelta(minutes=10))
    settings = get_settings().model_copy(update={"import_tmp_dir": str(upload_dir)})
    steps = [s for s in STEPS if s.name in {"import_jobs_failed", "upload_temp_files_removed"}]
    result = run_daily(session_factory, settings=settings, clock=lambda: NOW, steps=steps)
    assert result.counts == {"import_jobs_failed": 1, "upload_temp_files_removed": 1}
    assert not dead_file.exists() and alive_file.exists()
    body = ana.client.get(f"{JOBS}/{dead}").json()
    assert (body["status"], body["error_code"], body["counts"]) == ("failed", "import_failed", None)
    assert ana.client.get(f"{JOBS}/{alive}").json()["status"] == "processing"
    again = run_daily(session_factory, settings=settings, clock=lambda: NOW, steps=steps)
    assert again.counts == {"import_jobs_failed": 0, "upload_temp_files_removed": 0}


def test_a_worker_finishing_after_the_stuck_sweep_stores_nothing_and_keeps_the_failure(
    world: World,
    session_factory: sessionmaker[Session],
    upload_dir: Path,
) -> None:
    """The job and the stored rows never disagree. Deliberate rule change (final review, item
    7): once the sweep has marked a job failed (after an hour, and the person was told it
    failed), a slow worker no longer overwrites that record. It checks the job, locked, before
    its rows commit, and discards them; the person can upload again."""
    ana = berlin(world)
    job_id = _job(session_factory, ana, age=timedelta(hours=2))
    with session_factory() as db:
        assert fail_stuck_import_jobs(db, now=NOW) == 1
    path = _upload_file(upload_dir, fixture_bytes())
    accepted = import_service.AcceptedUpload(
        job_id=job_id, athlete_id=ana.athlete_id, path=path, kind="xml"
    )
    with session_factory() as db:
        import_service.run_apple_health_job(db, accepted, get_settings(), NOW)
    body = ana.client.get(f"{JOBS}/{job_id}").json()
    assert body["status"] == "failed" and body["counts"] is None
    assert body["error_code"] == "import_failed"
    assert _stored_rows(session_factory) == 0
    assert not path.exists()


def test_no_outcome_leaves_an_upload_file_behind(
    world: World,
    settings_box: SettingsBox,
    upload_dir: Path,
) -> None:
    ana = berlin(world)
    imported(ana, fixture_bytes())
    import_failed(ana, b"<?xml version='1.0'?><Other/>")
    assert upload(ana, b"plain text", "export.txt").status_code == 415
    assert upload(ana, b"", "export.xml").status_code == 415
    settings_box.update(import_max_upload_bytes=100)
    assert upload(ana, fixture_bytes()).status_code == 413
    settings_box.update(import_max_upload_bytes=512 * 1024 * 1024)
    assert upload(ana, fixture_bytes()).status_code == 429  # 6th file import this hour
    assert list(upload_dir.iterdir()) == []


def test_a_second_athlete_cannot_learn_anything_from_job_ids(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    ana_job = imported(ana, fixture_bytes())["job_id"]
    mine = bo.client.get(f"{JOBS}/{ana_job}")
    random = bo.client.get(f"{JOBS}/{uuid.uuid4()}")
    assert mine.status_code == random.status_code == 404
    assert mine.json() == random.json()
    assert ana_job not in mine.text
    # Neighbouring ids (a guess from one's own) are unrelated random UUIDs.
    own = imported(bo, fixture_bytes())["job_id"]
    assert uuid.UUID(own).version == 4


@pytest.mark.parametrize("code", ["invalid_import", "import_too_large", "import_failed"])
def test_job_error_messages_pass_the_safety_checker(code: str) -> None:
    message = import_service._job_error_message(code, get_settings())
    assert message and find_violations(message) == []


# --- unattached invitations --------------------------------------------------------------------


def _grant(
    world: World,
    owner: Person,
    *,
    grantee: Person | None,
    status: str = "pending_acceptance",
    ends_at: datetime | None = None,
    revoked_at: datetime | None = None,
    declined_at: datetime | None = None,
    accepted_at: datetime | None = None,
) -> uuid.UUID:
    with world.factory() as db:
        grant = Grant(
            owner_athlete_id=owner.athlete_id,
            grantee_user_id=None if grantee is None else grantee.user_id,
            grantee_email_hash=uuid.uuid4().hex * 2,
            grantee_email_hint="x***@example.com",
            role="coach",
            categories=["training"],
            purpose="Block",
            starts_at=NOW - timedelta(days=400),
            ends_at=ends_at or NOW + timedelta(days=30),
            status=status,
            digest=False,
            created_by_user_id=owner.user_id,
            revoked_by_user_id=owner.user_id if revoked_at else None,
            revoked_at=revoked_at,
            declined_at=declined_at,
            accepted_at=accepted_at,
            created_at=NOW - timedelta(days=400),
            updated_at=NOW - timedelta(days=400),
        )
        db.add(grant)
        db.commit()
        return grant.id


def test_invitation_pruning_deletes_only_long_ended_unaccepted_invitations(
    world: World,
    session_factory: sessionmaker[Session],
) -> None:
    owner = world.person("Owner")
    coach = world.person("Coach")
    long_ago = NOW - timedelta(days=31)
    keep = {
        "live, unattached": _grant(world, owner, grantee=None),
        "revoked 29 days ago": _grant(
            world, owner, grantee=None, status="revoked", revoked_at=NOW - timedelta(days=29)
        ),
        "ended exactly 30 days ago": _grant(
            world, owner, grantee=None, ends_at=NOW - timedelta(days=30)
        ),
        "attached, accepted and expired": _grant(
            world,
            owner,
            grantee=coach,
            status="active",
            accepted_at=NOW - timedelta(days=399),
            ends_at=NOW - timedelta(days=200),
        ),
        "attached, accepted, revoked long ago": _grant(
            world,
            owner,
            grantee=coach,
            status="revoked",
            accepted_at=NOW - timedelta(days=399),
            revoked_at=NOW - timedelta(days=300),
        ),
    }
    # Deliberate rule change (final review): the rule is "never accepted and ended 30+ days ago"
    # whatever `grantee_user_id` is. Deciding on the attach let an owner learn, from which of
    # their old invitations disappeared, whether the address had an account.
    drop = {
        "attached, revoked long ago": _grant(
            world, owner, grantee=coach, status="revoked", revoked_at=NOW - timedelta(days=300)
        ),
        "attached, declined long ago": _grant(
            world, owner, grantee=coach, status="declined", declined_at=long_ago
        ),
        "attached, pending and expired": _grant(
            world, owner, grantee=coach, ends_at=NOW - timedelta(days=200)
        ),
        "revoked 31 days ago": _grant(
            world, owner, grantee=None, status="revoked", revoked_at=long_ago
        ),
        "ended 31 days ago": _grant(world, owner, grantee=None, ends_at=long_ago),
        "revoked long ago, period still running": _grant(
            world,
            owner,
            grantee=None,
            status="revoked",
            revoked_at=NOW - timedelta(days=90),
            ends_at=NOW + timedelta(days=100),
        ),
    }
    accepted = keep["attached, accepted and expired"]
    with session_factory() as db:
        db.add(
            AccessLogEntry(
                owner_athlete_id=owner.athlete_id,
                viewer_user_id=coach.user_id,
                grant_id=accepted,
                category="training",
                endpoint="/api/v1/shared/athletes/x/sessions",
            )
        )
        db.commit()
    with session_factory() as db:
        assert prune_unattached_invitations(db, now=NOW, dry_run=True) == len(drop)
    assert _count(session_factory, Grant) == len(keep) + len(drop)
    with session_factory() as db:
        assert prune_unattached_invitations(db, now=NOW) == len(drop)
    with session_factory() as db:
        remaining = set(db.scalars(select(Grant.id)).all())
        assert remaining == set(keep.values()), {
            name for name, gid in {**keep, **drop}.items() if (gid in remaining) != (name in keep)
        }
        log = db.scalars(select(AccessLogEntry)).one()
        assert log.grant_id == accepted
    with session_factory() as db:
        assert prune_unattached_invitations(db, now=NOW) == 0


# --- auth tokens, import jobs, waitlist ---------------------------------------------------------


def test_auth_token_pruning_keeps_every_token_that_could_still_be_used(
    world: World,
    session_factory: sessionmaker[Session],
) -> None:
    ana = world.person("Ana")
    expiries = {
        "valid for a day": NOW + timedelta(hours=24),
        "expired 23 h ago": NOW - timedelta(hours=23),
        "expired exactly a day ago": NOW - timedelta(days=1),
        "expired 25 h ago": NOW - timedelta(hours=25),
    }
    with session_factory() as db:
        for name, expires_at in expiries.items():
            db.add(
                AuthToken(
                    user_id=ana.user_id,
                    purpose="reset_password",
                    token_hash=uuid.uuid4().hex * 2,
                    expires_at=expires_at,
                    used_at=NOW - timedelta(days=2) if "25" in name else None,
                    created_at=NOW - timedelta(days=2),
                    updated_at=NOW - timedelta(days=2),
                )
            )
        db.commit()
    with session_factory() as db:
        assert prune_auth_tokens(db, now=NOW, dry_run=True) == 1
        assert prune_auth_tokens(db, now=NOW) == 1
        assert prune_auth_tokens(db, now=NOW) == 0
        left = sorted(db.scalars(select(AuthToken.expires_at)).all())
    assert len(left) == 3


def test_import_job_pruning_never_touches_the_imported_data(
    world: World,
    session_factory: sessionmaker[Session],
) -> None:
    ana = berlin(world)
    job = imported(ana, fixture_bytes())
    rows_before = _stored_rows(session_factory)
    with session_factory() as db:
        stored = db.get(ImportJob, uuid.UUID(job["job_id"]))
        assert stored is not None
        stored.created_at = NOW - timedelta(days=31)
        db.commit()
    young_failed = _job(session_factory, ana, age=timedelta(days=29), status="failed")
    ancient_processing = _job(session_factory, ana, age=timedelta(days=90))
    with session_factory() as db:
        assert prune_import_jobs(db, now=NOW) == 1
        assert prune_import_jobs(db, now=NOW) == 0
        remaining = set(db.scalars(select(ImportJob.id)).all())
    # A job still `processing` is never pruned here (the stuck sweep fails it first).
    assert remaining == {young_failed, ancient_processing}
    assert _stored_rows(session_factory) == rows_before > 0


def test_stuck_sweep_boundary_and_finished_jobs_unchanged(
    world: World,
    session_factory: sessionmaker[Session],
) -> None:
    ana = berlin(world)
    at_limit = _job(session_factory, ana, age=timedelta(hours=1))
    over = _job(session_factory, ana, age=timedelta(hours=1, seconds=1))
    finished = _job(session_factory, ana, age=timedelta(days=2), status="failed")
    with session_factory() as db:
        assert fail_stuck_import_jobs(db, now=NOW, dry_run=True) == 1
        assert fail_stuck_import_jobs(db, now=NOW) == 1
        assert fail_stuck_import_jobs(db, now=NOW) == 0
    with session_factory() as db:
        jobs = {j.id: j for j in db.scalars(select(ImportJob))}
    assert jobs[at_limit].status == "processing"
    assert (jobs[over].status, jobs[over].error_code) == ("failed", "import_failed")
    assert jobs[finished].error_code == "invalid_import"
    finished_at = jobs[finished].finished_at
    assert finished_at is not None
    assert finished_at.replace(tzinfo=UTC) == NOW - timedelta(days=2)  # not overwritten


def test_waitlist_pruning_boundary_and_bad_window(db_session: Session) -> None:
    for days, email in (
        (181, "old@example.com"),
        (180, "edge@example.com"),
        (1, "new@example.com"),
    ):
        db_session.add(
            WaitlistSignup(
                email=email,
                age_confirmed=True,
                created_at=NOW - timedelta(days=days),
                updated_at=NOW - timedelta(days=days),
            )
        )
    db_session.commit()
    assert prune_waitlist_signups(db_session, now=NOW, retention_days=180) == 1
    assert prune_waitlist_signups(db_session, now=NOW, retention_days=180) == 0
    assert sorted(db_session.scalars(select(WaitlistSignup.email)).all()) == [
        "edge@example.com",
        "new@example.com",
    ]
    for bad in (0, -1):
        with pytest.raises(ValueError):
            prune_waitlist_signups(db_session, now=NOW, retention_days=bad)


def test_retention_rejects_nothing_on_an_empty_database(
    session_factory: sessionmaker[Session],
) -> None:
    now = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
    with session_factory() as db:
        assert prune_unattached_invitations(db, now=now) == 0
        assert prune_auth_tokens(db, now=now) == 0
        assert prune_import_jobs(db, now=now) == 0
        assert fail_stuck_import_jobs(db, now=now) == 0
