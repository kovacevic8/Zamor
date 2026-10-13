"""Shared helpers for the Phase 6 T4 suites (imports, reconciliation, recovery, analyses, Ask
Zamor): a frozen clock, people from `tests.test_permissions.World`, the Apple Health fixture and
small builders for exports, zips and companion-app batches."""

import io
import zipfile
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_now, get_settings_dep
from app.core.config import Settings, get_settings
from tests.conftest import BACKEND_DIR
from tests.test_permissions import Clock, Person, World

NOW = datetime(2026, 10, 11, 12, 0, tzinfo=UTC)
"""A Sunday; the current week starts Monday 2026-10-05 (ISO week 41)."""
WEEK = date(2026, 10, 5)
FIXTURE = BACKEND_DIR / "tests" / "fixtures" / "apple_health" / "export.xml"
APPLE = "/api/v1/imports/apple-health"
JOBS = "/api/v1/imports/jobs"
BATCH = "/api/v1/imports/batch"
WORKOUTS = "/api/v1/imports/workouts"
RECOVERY = "/api/v1/recovery"
ASSOCIATIONS = "/api/v1/insights/associations"
WEEKLY = "/api/v1/load/weekly"
SESSIONS = "/api/v1/sessions"

FIXTURE_COUNTS = {
    "workouts_new": 4,
    "workouts_existing": 0,
    "recovery_days": 6,
    "recovery_existing": 0,
    "skipped": 2,
}
"""What the fixture export holds inside the 180-day window at NOW (athlete in Europe/Berlin)."""

APPLE_HEADER = FIXTURE.read_text(encoding="utf-8").split("<HealthData", 1)[0]
"""The fixture's XML declaration and Apple's internal DTD (ELEMENT / ATTLIST only)."""


class SettingsBox:
    """`get_settings_dep` override whose values a test can change."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def __call__(self) -> Settings:
        return self.settings

    def update(self, **values: Any) -> None:
        self.settings = self.settings.model_copy(update=values)


@pytest.fixture()
def upload_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "uploads"
    directory.mkdir()
    return directory


@pytest.fixture()
def settings_box(fastapi_app: FastAPI, upload_dir: Path) -> SettingsBox:
    box = SettingsBox(get_settings().model_copy(update={"import_tmp_dir": str(upload_dir)}))
    fastapi_app.dependency_overrides[get_settings_dep] = box
    return box


@pytest.fixture()
def clock(fastapi_app: FastAPI) -> Clock:
    instance = Clock(NOW)
    fastapi_app.dependency_overrides[get_now] = instance
    return instance


@pytest.fixture()
def world(
    fastapi_app: FastAPI,
    session_factory: sessionmaker[Session],
    clock: Clock,
    settings_box: SettingsBox,
) -> Iterator[World]:
    instance = World(fastapi_app, session_factory)
    try:
        yield instance
    finally:
        instance.close()


def berlin(world: World, name: str = "Ana") -> Person:
    return world.person(name, timezone="Europe/Berlin")


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def export_xml(body: str, header: str = APPLE_HEADER) -> bytes:
    return (header + '<HealthData locale="en_GB">\n' + body + "\n</HealthData>\n").encode()


def zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def upload(person: Person, data: bytes, filename: str = "export.xml") -> Any:
    """The raw `POST /imports/apple-health` response (`202` with a job, or a synchronous
    refusal: `413`, `415`, `422` for the multipart body, `429`)."""
    content_type = "application/zip" if filename.endswith(".zip") else "application/xml"
    return person.client.post(APPLE, files={"file": (filename, data, content_type)})


def import_job(person: Person, data: bytes, filename: str = "export.xml") -> dict[str, Any]:
    """Upload (expects `202 {job_id, status: "processing"}`) and return the job's
    `GET /imports/jobs/{id}` body. The TestClient runs the background task before `post`
    returns, so the job is already finished."""
    res = upload(person, data, filename)
    assert res.status_code == 202, res.text
    accepted = res.json()
    assert set(accepted) == {"job_id", "status"} and accepted["status"] == "processing"
    job = person.client.get(f"{JOBS}/{accepted['job_id']}")
    assert job.status_code == 200, job.text
    body: dict[str, Any] = job.json()
    assert body["job_id"] == accepted["job_id"]
    return body


def imported(person: Person, data: bytes, filename: str = "export.xml") -> dict[str, Any]:
    """`import_job` that must have succeeded (`done`, with counts)."""
    job = import_job(person, data, filename)
    assert job["status"] == "done", job
    assert job["error_code"] is None and job["error_message"] is None
    return job


def import_failed(person: Person, data: bytes, filename: str = "export.xml") -> dict[str, Any]:
    """`import_job` that must have failed (`failed`, with an error code, no counts)."""
    job = import_job(person, data, filename)
    assert job["status"] == "failed", job
    assert job["counts"] is None and job["batch_id"] is None
    assert job["error_code"] is not None and job["error_message"]
    return job


def workout_xml(
    start: str, end: str, kind: str = "Tennis", extra: str = "", children: str = ""
) -> str:
    return (
        f'<Workout workoutActivityType="HKWorkoutActivityType{kind}" duration="1" '
        f'durationUnit="min" sourceName="Watch" startDate="{start}" endDate="{end}" {extra}>'
        f"{children}</Workout>"
    )


def iso(value: datetime) -> str:
    return value.isoformat()


def batch_workout(
    key: str,
    start: datetime,
    minutes: float = 60,
    workout_type: str = "HKWorkoutActivityTypeTennis",
) -> dict[str, Any]:
    return {
        "source_key": key,
        "workout_type": workout_type,
        "start_at": iso(start),
        "end_at": iso(start + timedelta(minutes=minutes)),
    }


def post_batch(
    person: Person,
    workouts: list[dict[str, Any]] | None = None,
    recovery: list[dict[str, Any]] | None = None,
    source_app: str = "apple_health",
) -> Any:
    return person.client.post(
        BATCH,
        json={"source_app": source_app, "workouts": workouts or [], "recovery": recovery or []},
    )


def create_session(
    person: Person,
    day: date,
    *,
    sport: str = "tennis",
    duration: float | None = 60,
    rpe: float | None = 6,
    canonical_id: str | None = "tennis_side_to_side_drill",
    kind: str = "sport_drill",
    notes: str | None = None,
    original_text: str = "an hour of drills",
    name_raw: str = "side to side hitting",
) -> str:
    activity: dict[str, Any] = {
        "name_raw": name_raw,
        "canonical_id": canonical_id,
        "kind": kind,
        "duration_min": 45,
        "confidence": 0.8,
    }
    session: dict[str, Any] = {
        "sport": sport,
        "session_date": day.isoformat(),
        "duration_min": duration,
        "session_rpe": rpe,
        "activities": [activity],
        "overall_confidence": 0.8,
        "notes": notes,
    }
    res = person.client.post(
        SESSIONS, json={"session": session, "original_text": original_text, "parse_run_id": None}
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


def only_workouts(person: Person, status: str = "all") -> list[dict[str, Any]]:
    res = person.client.get(WORKOUTS, params={"status": status, "limit": 200})
    assert res.status_code == 200, res.text
    return list(res.json()["items"])
