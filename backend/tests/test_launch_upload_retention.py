"""L6 decision (f): the daily temp-file step never deletes the upload of an import job that is
still `processing` (docs/ARCHITECTURE.md "Scheduled jobs"; app/jobs/daily.py step 4).

Once its job row exists an upload is renamed `zamor-import-job_<job id>.upload`; the step skips
such a file while that job is `processing`, whatever its age (a long upload can be older than
the hour by the time its job starts). The stuck-job sweep (step 3) fails jobs older than an
hour first, so a dead worker's file still goes on the same run.
"""

import os
import uuid
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.uploads import JOB_NAME_PATTERN, job_temp_path, new_temp_path
from app.db.models import ImportJob
from app.jobs.daily import STEPS, run_daily
from tests.test_permissions import NOW, Person, World

STEP_NAMES = {"import_jobs_failed", "upload_temp_files_removed"}


@pytest.fixture()
def world(fastapi_app: FastAPI, session_factory: sessionmaker[Session]) -> Iterator[World]:
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


def _job(world: World, person: Person, *, age: timedelta, status: str) -> uuid.UUID:
    with world.factory() as db:
        job = ImportJob(
            athlete_id=person.athlete_id,
            source_app="apple_health",
            status=status,
            created_at=NOW - age,
            updated_at=NOW - age,
            finished_at=None if status == "processing" else NOW - age,
        )
        db.add(job)
        db.commit()
        return job.id


def _file(directory: Path, *, age: timedelta, job_id: uuid.UUID | None = None) -> Path:
    path = new_temp_path(str(directory))
    path.write_bytes(b"<HealthData/>")
    if job_id is not None:
        path = job_temp_path(path, job_id.hex)
    stamp = (NOW - age).timestamp()
    os.utime(path, (stamp, stamp))
    return path


def _run(world: World, directory: Path) -> dict[str, int]:
    settings = get_settings().model_copy(update={"import_tmp_dir": str(directory)})
    steps = [step for step in STEPS if step.name in STEP_NAMES]
    return run_daily(world.factory, settings=settings, clock=lambda: NOW, steps=steps).counts


def test_a_processing_jobs_upload_is_kept_whatever_its_age(world: World, tmp_path: Path) -> None:
    ana = world.person("Ana")
    running = _job(world, ana, age=timedelta(minutes=59), status="processing")
    running_file = _file(tmp_path, age=timedelta(minutes=75), job_id=running)
    finished = _job(world, ana, age=timedelta(hours=3), status="done")
    finished_file = _file(tmp_path, age=timedelta(hours=3), job_id=finished)
    orphan = _file(tmp_path, age=timedelta(hours=2))
    young = _file(tmp_path, age=timedelta(minutes=5))
    assert JOB_NAME_PATTERN.fullmatch(running_file.name) is not None

    assert _run(world, tmp_path) == {"import_jobs_failed": 0, "upload_temp_files_removed": 2}
    assert running_file.exists() and young.exists()
    assert not finished_file.exists() and not orphan.exists()


def test_a_stuck_jobs_upload_goes_once_the_sweep_failed_it(world: World, tmp_path: Path) -> None:
    ana = world.person("Ana")
    stuck = _job(world, ana, age=timedelta(hours=2), status="processing")
    stuck_file = _file(tmp_path, age=timedelta(hours=2), job_id=stuck)
    assert _run(world, tmp_path) == {"import_jobs_failed": 1, "upload_temp_files_removed": 1}
    assert not stuck_file.exists()


def test_the_api_names_an_accepted_upload_for_its_job(tmp_path: Path) -> None:
    path = new_temp_path(str(tmp_path))
    job_id = uuid.uuid4()
    renamed = job_temp_path(path, job_id.hex)
    assert renamed.parent == tmp_path and not path.exists() and renamed.exists()
    match = JOB_NAME_PATTERN.fullmatch(renamed.name)
    assert match is not None and match.group(1) == job_id.hex


def test_a_late_worker_failure_does_not_overwrite_the_sweeps_record(
    world: World, tmp_path: Path
) -> None:
    """Final review item 7: a job's final write only applies while it is still `processing`."""
    from app.services import imports as import_service

    ana = world.person("Ana")
    job_id = _job(world, ana, age=timedelta(hours=2), status="processing")
    assert _run(world, tmp_path)["import_jobs_failed"] == 1
    path = _file(tmp_path, age=timedelta(minutes=1), job_id=job_id)
    path.write_bytes(b"<?xml version='1.0'?><Other/>")  # not an export: invalid_import
    accepted = import_service.AcceptedUpload(
        job_id=job_id, athlete_id=ana.athlete_id, path=path, kind="xml"
    )
    with world.factory() as db:
        import_service.run_apple_health_job(db, accepted, get_settings(), NOW)
    with world.factory() as db:
        job = db.get(ImportJob, job_id)
        assert job is not None
        assert (job.status, job.error_code) == ("failed", "import_failed")
    assert not path.exists()
