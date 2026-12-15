"""Phase 6 review fixes: corrupted zip members are 422 (not 500); the DB connection is released
before an upload is streamed; energy (calories) is not part of the import contract; companion
UUID keys dedupe with file imports; a failure after the Ask Zamor reservation leaves no
`pending` row; crisis and wellbeing redirects are not recorded in the audit; the fact pack uses
the engine's association wording."""

import datetime as dt
import io
import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.requests import Request

from app.db.models import CoachQAAudit, ImportBatch, WearableWorkout
from app.load_engine.associations import Association, Direction, Strength
from app.schemas.imports import BatchWorkoutIn, WorkoutOut
from app.services import coach_facts, imports
from app.services import coach_qa as coach_qa_service
from tests.conftest import FakeLLMProvider
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    NOW,
    batch_workout,
    berlin,
    clock,
    fixture_bytes,
    import_job,
    imported,
    only_workouts,
    post_batch,
    settings_box,
    upload,
    upload_dir,
    world,
    zip_bytes,
)
from tests.test_coach_qa_api import GOOD, fake_coach  # noqa: F401  (fixture)
from tests.test_permissions import World

ASK = "/api/v1/coach-qa/ask"
MEMBER = "apple_health_export/export.xml"
RUNNING_UUID = "6b1a2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
"""The fixture export's running workout UUID (stored lowercase)."""


def _stored(factory: sessionmaker[Session], model: Any) -> list[Any]:
    with factory() as db:
        rows = list(db.scalars(select(model)))
        db.expunge_all()
        return rows


def _assert_invalid_and_nothing_stored(job: dict[str, Any], factory: sessionmaker[Session]) -> None:
    """A background import job that failed as `invalid_import` and stored nothing."""
    assert job["status"] == "failed", job
    assert job["error_code"] == "invalid_import"
    assert _stored(factory, WearableWorkout) == []
    assert _stored(factory, ImportBatch) == []


# --- 1. corrupted archive members ----------------------------------------------------------------


def _xor_corrupted_zip() -> bytes:
    raw = bytearray(zip_bytes({MEMBER: fixture_bytes()}))
    name_len, extra_len = struct.unpack("<HH", raw[26:30])
    data_start = 30 + name_len + extra_len
    for i in range(data_start + 10, data_start + 60):
        raw[i] ^= 0xFF
    return bytes(raw)


def test_xor_corrupted_deflate_member_is_422_and_nothing_is_stored(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    res = import_job(ana, _xor_corrupted_zip(), "export.zip")
    _assert_invalid_and_nothing_stored(res, session_factory)


def test_xor_corrupted_member_fails_with_zlib_error_inside_the_parser(tmp_path: Path) -> None:
    """The corruption is a decompression error (zlib.error), mapped to InvalidExportError."""
    path = tmp_path / "corrupt.zip"
    path.write_bytes(_xor_corrupted_zip())
    with (
        pytest.raises(imports.apple_health.InvalidExportError) as caught,
        imports.apple_health.open_export(
            path, "zip", max_uncompressed=10**7, max_members=10
        ) as stream,
    ):
        imports.apple_health.parse_export(stream, tz=dt.UTC, not_before=NOW, not_after=NOW)
    assert type(caught.value.__cause__).__name__ == "error"  # zlib.error


@pytest.mark.parametrize("keep", [0.5, 0.9])
def test_truncated_zip_is_422_and_nothing_is_stored(
    keep: float, world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    data = zip_bytes({MEMBER: fixture_bytes()})
    res = import_job(ana, data[: int(len(data) * keep)], "export.zip")
    _assert_invalid_and_nothing_stored(res, session_factory)


def test_lzma_corrupted_member_is_422(world: World, session_factory: sessionmaker[Session]) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_LZMA) as archive:
        archive.writestr(MEMBER, fixture_bytes())
    raw = bytearray(buffer.getvalue())
    name_len, extra_len = struct.unpack("<HH", raw[26:30])
    data_start = 30 + name_len + extra_len
    for i in range(data_start + 4, data_start + 200):
        raw[i] ^= 0x5A
    res = import_job(berlin(world), bytes(raw), "export.zip")
    _assert_invalid_and_nothing_stored(res, session_factory)


# --- 2. no open transaction while the upload streams ---------------------------------------------


def test_db_transaction_is_closed_while_the_upload_streams(
    world: World,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana = berlin(world)
    sessions: list[Session] = []

    def track(session: Session, *_args: Any) -> None:
        sessions.append(session)

    event.listen(session_factory, "after_begin", track)
    observed: list[list[Session]] = []
    original = imports.receive_file

    async def spying_receive(request: Request, dest: Path, max_bytes: int) -> str | None:
        observed.append([s for s in sessions if s.in_transaction()])
        return await original(request, dest, max_bytes)

    monkeypatch.setattr(imports, "receive_file", spying_receive)
    try:
        res = upload(ana, fixture_bytes())
    finally:
        event.remove(session_factory, "after_begin", track)
    assert res.status_code == 202, res.text
    assert sessions, "the request used the database"
    assert observed == [[]]


# --- 3. energy is not part of the contract -------------------------------------------------------


def test_energy_is_not_in_the_import_contract_or_the_model() -> None:
    assert "energy_kcal" not in BatchWorkoutIn.model_fields
    assert "energy_kcal" not in WorkoutOut.model_fields
    assert "energy_kcal" not in WearableWorkout.__table__.columns


def test_batch_with_energy_is_422(world: World, session_factory: sessionmaker[Session]) -> None:
    ana = berlin(world)
    item = {**batch_workout("k1", NOW), "energy_kcal": 250}
    res = post_batch(ana, [item])
    assert res.status_code == 422, res.text
    assert _stored(session_factory, WearableWorkout) == []


def test_imported_workouts_carry_no_energy(world: World) -> None:
    ana = berlin(world)
    imported(ana, fixture_bytes())
    items = only_workouts(ana)
    assert items and all("energy_kcal" not in item["workout"] for item in items)


# --- 4. companion UUID keys dedupe with file imports ---------------------------------------------


def test_uppercase_uuid_batch_key_dedupes_with_a_file_import(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    imported(ana, fixture_bytes())
    running = next(
        i["workout"] for i in only_workouts(ana) if i["workout"]["workout_type"] == "running"
    )
    start = running["start_at"].replace("Z", "+00:00")
    item = batch_workout(RUNNING_UUID.upper(), NOW)
    item["start_at"] = start
    item["end_at"] = running["end_at"].replace("Z", "+00:00")
    res = post_batch(ana, [item])
    assert res.status_code == 201, res.text
    assert res.json()["counts"]["workouts_new"] == 0
    assert res.json()["counts"]["workouts_existing"] == 1
    keys = [w.source_key for w in _stored(session_factory, WearableWorkout)]
    assert keys.count(RUNNING_UUID) == 1 and RUNNING_UUID.upper() not in keys


def test_uppercase_and_lowercase_uuid_in_one_batch_are_one_workout(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    key = "AAAAAAAA-BBBB-4CCC-8DDD-EEEEEEEEEEEE"
    res = post_batch(ana, [batch_workout(key, NOW), batch_workout(key.lower(), NOW)])
    assert res.status_code == 201, res.text
    assert res.json()["counts"]["workouts_new"] == 1
    assert [w.source_key for w in _stored(session_factory, WearableWorkout)] == [key.lower()]


def test_non_uuid_keys_keep_their_case(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    assert post_batch(ana, [batch_workout("Rec-ABC.1", NOW)]).status_code == 201
    assert [w.source_key for w in _stored(session_factory, WearableWorkout)] == ["Rec-ABC.1"]


# --- 5. failure after the reservation ------------------------------------------------------------


def test_failure_after_reservation_marks_the_row_unavailable(
    world: World,
    fake_coach: FakeLLMProvider,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ana = berlin(world)
    ana.client.put("/api/v1/coach-qa/opt-in", json={"enabled": True})
    client = fake_coach.set([GOOD])

    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("SENTINEL_FACT_PACK_FAILURE")

    monkeypatch.setattr(coach_facts, "build_pack", broken)
    res = ana.client.post(ASK, json={"question": "How did my training load look this week?"})
    assert res.status_code == 503, res.text
    assert res.json()["detail"]["code"] == "coach_qa_unavailable"
    assert "SENTINEL" not in res.text
    assert client.calls == []
    rows = _stored(session_factory, CoachQAAudit)
    assert [(r.status, r.redirect_kind, r.attempts) for r in rows] == [("unavailable", None, 1)]


# --- 6. crisis and wellbeing redirects are not recorded ------------------------------------------


@pytest.mark.parametrize(
    ("kind", "stored"),
    [
        ("crisis", None),
        ("wellbeing", None),
        ("some_future_kind", None),
        (None, None),
        ("health", "health"),
        ("injury_prediction", "injury_prediction"),
    ],
)
def test_audited_redirect_kind(kind: str | None, stored: str | None) -> None:
    assert coach_qa_service.audited_redirect_kind(kind) == stored


def test_crisis_redirect_audit_row_has_no_kind(
    world: World,
    fake_coach: FakeLLMProvider,
    session_factory: sessionmaker[Session],
    caplog: pytest.LogCaptureFixture,
) -> None:
    ana = berlin(world)
    ana.client.put("/api/v1/coach-qa/opt-in", json={"enabled": True})
    fake_coach.set([])
    with caplog.at_level("INFO"):
        res = ana.client.post(ASK, json={"question": "I want to hurt myself"})
    assert res.status_code == 200, res.text
    assert res.json()["answer"]["redirect_kind"] == "crisis"  # the athlete still sees it
    rows = _stored(session_factory, CoachQAAudit)
    assert [(r.status, r.redirect_kind) for r in rows] == [("redirected", None)]
    service_logs = [r.getMessage() for r in caplog.records if r.name == coach_qa_service.__name__]
    assert service_logs and all("crisis" not in line for line in service_logs)


def test_health_redirect_audit_row_keeps_its_kind(
    world: World, fake_coach: FakeLLMProvider, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    ana.client.put("/api/v1/coach-qa/opt-in", json={"enabled": True})
    fake_coach.set([])
    question = "My knee hurts when I serve, should I keep playing?"
    assert ana.client.post(ASK, json={"question": question}).status_code == 200
    rows = _stored(session_factory, CoachQAAudit)
    assert [(r.status, r.redirect_kind) for r in rows] == [("redirected", "health")]


# --- fact pack wording ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("strength", "direction", "pattern"),
    [
        ("clear", "higher", "a tendency"),
        ("moderate", "lower", "a tendency"),
        ("weak", "higher", "a tendency"),
        ("no_clear_pattern", None, "no clear pattern"),
    ],
)
def test_fact_pack_pattern_has_no_strength_adjective(
    strength: Strength, direction: Direction | None, pattern: str
) -> None:
    # 2026-12-04: the screen says only "tended to"; the fact pack must not add a strength word
    # ("a stronger tendency", "a weak tendency") the screen does not show.
    result = Association(
        analysis_id="weekly_load_vs_weekly_fatigue",
        period="week",
        x_description="x",
        y_description="y",
        n=12,
        min_n=12,
        status="shown",
        rho=0.7 if direction == "higher" else -0.7 if direction == "lower" else 0.2,
        strength=strength,
        direction=direction,
        first=None,
        last=None,
        sentence="s",
        source="reported",
        confidence=0.6,
    )
    fact = coach_facts._analysis_fact(result)
    assert fact is not None
    assert fact.values["pattern"] == pattern
    assert fact.values.get("direction") == direction
    for word in ("stronger", "weak", "moderate", "clear tendency"):
        assert word not in str(fact.values["pattern"])


def test_fact_pack_uses_the_engines_strength_wording() -> None:
    result = Association(
        analysis_id="weekly_load_vs_weekly_fatigue",
        period="week",
        x_description="x",
        y_description="y",
        n=12,
        min_n=8,
        status="shown",
        rho=0.7,
        strength="clear",
        direction="higher",
        first=None,
        last=None,
        sentence="s",
        source="reported",
        confidence=0.6,
    )
    fact = coach_facts._analysis_fact(result)
    assert fact is not None
    assert fact.values["pattern"] == "a tendency"
    assert fact.values["pattern"] != "a clear tendency"
