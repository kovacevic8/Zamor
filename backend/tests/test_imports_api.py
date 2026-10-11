"""Phase 6 T4, AC6.1: Apple Health file import and the companion-app batch endpoint.

Fixture exports (a realistic `export.xml` with Apple's internal DTD, and zips of it), malformed
and hostile XML, size caps, wrong file types, traversal names, the 180-day window, idempotent
re-imports, the upload never being kept, and no content in rows or logs.
"""

import datetime as dt
import io
import logging
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.db.models import ImportBatch, RecoveryMetricRow, WearableWorkout
from app.services import apple_health
from app.services import imports as import_service
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    APPLE,
    BATCH,
    FIXTURE_COUNTS,
    NOW,
    SettingsBox,
    batch_workout,
    berlin,
    clock,
    export_xml,
    fixture_bytes,
    only_workouts,
    post_batch,
    settings_box,
    upload,
    upload_dir,
    workout_xml,
    world,
    zip_bytes,
)
from tests.test_permissions import World

STORED_TABLES = (WearableWorkout, RecoveryMetricRow, ImportBatch)


def _counts(factory: sessionmaker[Session]) -> dict[str, int]:
    with factory() as db:
        return {
            model.__tablename__: db.scalar(select(func.count()).select_from(model)) or 0
            for model in STORED_TABLES
        }


def _nothing_stored(factory: sessionmaker[Session]) -> None:
    assert _counts(factory) == {"wearable_workouts": 0, "recovery_metrics": 0, "import_batches": 0}


# --- the fixture export ---------------------------------------------------------------------


def test_fixture_xml_import_keeps_only_the_listed_types(
    world: World, session_factory: sessionmaker[Session], upload_dir: Path
) -> None:
    ana = berlin(world)
    res = upload(ana, fixture_bytes())
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["counts"] == FIXTURE_COUNTS
    assert body["source_app"] == "apple_health"
    assert list(upload_dir.iterdir()) == []

    with session_factory() as db:
        workouts = {w.workout_type: w for w in db.scalars(select(WearableWorkout))}
        assert set(workouts) == {"tennis", "traditional_strength_training", "running", "other"}
        tennis = workouts["tennis"]
        assert tennis.family == "tennis"
        assert tennis.start_at == dt.datetime(2026, 10, 5, 15, 0, tzinfo=dt.UTC)
        assert tennis.local_date == dt.date(2026, 10, 5)
        assert tennis.duration_min == 90.0
        assert (tennis.avg_hr, tennis.max_hr, tennis.energy_kcal) == (142.0, 178.0, 612.4)
        assert tennis.source == "wearable" and tennis.confidence == 0.9
        assert tennis.status == "unreviewed" and tennis.linked_session_id is None
        assert len(tennis.source_key) == 64  # content hash: no UUID in this workout
        running = workouts["running"]
        assert running.source_key == "6b1a2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
        assert running.distance_m == 7200.0
        assert workouts["traditional_strength_training"].family == "strength"
        assert workouts["traditional_strength_training"].energy_kcal == 250.0
        assert workouts["other"].family == "other"  # free text in the type is never stored

        values = {
            (row.metric, row.date): (row.value, row.confidence)
            for row in db.scalars(select(RecoveryMetricRow))
        }
        assert values == {
            ("resting_hr", dt.date(2026, 10, 8)): (54.0, 0.9),
            ("resting_hr", dt.date(2026, 10, 9)): (54.0, 0.9),  # median of 52 and 56
            ("resting_hr", dt.date(2026, 10, 10)): (51.0, 0.9),
            ("hrv_sdnn", dt.date(2026, 10, 10)): (55.0, 0.8),  # median of 48.5, 62, 55
            # The night to 10 Oct: asleep stages merged (the iPhone's overlapping record
            # counts once), Awake gap excluded where no device saw sleep: 23:00-03:30 and
            # 03:40-06:30 -> 270 + 170 minutes. In-bed time is not used for that night.
            ("sleep_min", dt.date(2026, 10, 10)): (440.0, 0.8),
            # The night to 9 Oct has only an InBed record: time in bed, lower confidence.
            ("sleep_min", dt.date(2026, 10, 9)): (420.0, 0.6),
        }
        batch = db.scalars(select(ImportBatch)).one()
        assert batch.kind == "file" and batch.counts == FIXTURE_COUNTS


def test_nothing_from_the_file_but_kept_values_is_stored_or_logged(
    world: World, session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    ana = berlin(world)
    with caplog.at_level(logging.DEBUG):
        assert upload(ana, fixture_bytes(), "my-health-export.xml").status_code == 201
    with session_factory() as db:
        for table in Base.metadata.tables.values():
            for row in db.execute(select(table)):
                text = repr(tuple(row))
                assert "SENTINEL" not in text, table.name
                assert "my-health-export" not in text, table.name
    assert "SENTINEL" not in caplog.text
    assert "my-health-export" not in caplog.text


def test_reimport_is_idempotent(world: World, session_factory: sessionmaker[Session]) -> None:
    ana = berlin(world)
    assert upload(ana, fixture_bytes()).status_code == 201
    before = _counts(session_factory)
    with session_factory() as db:
        rows = {w.source_key: (w.id, w.updated_at) for w in db.scalars(select(WearableWorkout))}
    res = upload(ana, zip_bytes({"apple_health_export/export.xml": fixture_bytes()}), "e.zip")
    assert res.status_code == 201, res.text
    assert res.json()["counts"] == {
        "workouts_new": 0,
        "workouts_existing": 4,
        "recovery_days": 0,
        "recovery_existing": 6,
        "skipped": 2,
    }
    after = _counts(session_factory)
    assert after["wearable_workouts"] == before["wearable_workouts"]
    assert after["recovery_metrics"] == before["recovery_metrics"]
    assert after["import_batches"] == before["import_batches"] + 1
    with session_factory() as db:
        again = {w.source_key: (w.id, w.updated_at) for w in db.scalars(select(WearableWorkout))}
    assert again == rows


def test_reimport_never_changes_a_stored_day(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    day = {"metric": "resting_hr", "date": "2026-10-09", "value": 50}
    assert post_batch(ana, recovery=[day]).status_code == 201
    res = post_batch(ana, recovery=[{**day, "value": 70}])
    assert res.json()["counts"]["recovery_existing"] == 1
    with session_factory() as db:
        assert db.scalars(select(RecoveryMetricRow.value)).all() == [50.0]


def test_zip_export_with_the_apple_folder_layout(world: World, upload_dir: Path) -> None:
    ana = berlin(world)
    data = zip_bytes(
        {
            "apple_health_export/export_cda.xml": b"<ClinicalDocument/>",
            "apple_health_export/workout-routes/route_1.gpx": b"<gpx/>",
            "apple_health_export/export.xml": fixture_bytes(),
        }
    )
    res = upload(ana, data, "export.zip")
    assert res.status_code == 201, res.text
    assert res.json()["counts"] == FIXTURE_COUNTS
    assert list(upload_dir.iterdir()) == []


def test_zip_with_a_top_level_export_xml(world: World) -> None:
    ana = berlin(world)
    res = upload(ana, zip_bytes({"export.xml": fixture_bytes()}), "export.zip")
    assert res.status_code == 201, res.text
    assert res.json()["counts"]["workouts_new"] == 4


@pytest.mark.parametrize(
    "members",
    [
        {"apple_health_export/Export.xml": None},  # case differs
        {"apple_health_export/exportación.xml": None},  # localised name
        {"Exportar datos de salud/exportar.xml": None, "Exportar datos de salud/export_cda.xml":
            b"<ClinicalDocument/>", "Exportar datos de salud/workout-routes/r.xml": b"<gpx/>"},
        {"apple_health_export/EXPORT.XML": None, "apple_health_export/other.xml": b"<x/>"},
    ],
)  # fmt: skip
def test_localised_zip_exports_are_accepted(members: dict[str, bytes | None], world: World) -> None:
    ana = berlin(world)
    data = zip_bytes({name: body or fixture_bytes() for name, body in members.items()})
    res = upload(ana, data, "export.zip")
    assert res.status_code == 201, res.text
    assert res.json()["counts"] == FIXTURE_COUNTS


@pytest.mark.parametrize(
    "members",
    [
        {"apple_health_export/a.xml": b"", "apple_health_export/b.xml": b""},  # ambiguous
        {"apple_health_export/export_cda.xml": b"", "apple_health_export/x/export.xml": b""},
        {"apple_health_export/renamed.xml": b"<ClinicalDocument/>"},  # not <HealthData>
    ],
)
def test_zip_without_a_single_health_export_is_422(
    members: dict[str, bytes], world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    res = upload(ana, zip_bytes(members), "export.zip")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"
    _nothing_stored(session_factory)


def test_zip_traversal_names_are_never_opened(
    world: World, session_factory: sessionmaker[Session], tmp_path: Path, upload_dir: Path
) -> None:
    ana = berlin(world)
    data = zip_bytes(
        {
            "../export.xml": fixture_bytes(),
            "/tmp/export.xml": fixture_bytes(),
            "apple_health_export/../../export.xml": fixture_bytes(),
            "../../evil.txt": b"x",
        }
    )
    res = upload(ana, data, "export.zip")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"
    _nothing_stored(session_factory)
    assert list(upload_dir.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["uploads"]  # nothing extracted


def test_zip_member_count_cap(world: World, settings_box: SettingsBox) -> None:
    settings_box.update(import_max_zip_members=2)
    ana = berlin(world)
    data = zip_bytes({"a.txt": b"a", "b.txt": b"b", "export.xml": fixture_bytes()})
    res = upload(ana, data, "export.zip")
    assert res.status_code == 413
    assert res.json()["detail"]["code"] == "import_too_large"


def test_zip_bomb_guard_caps_the_uncompressed_size(
    world: World, settings_box: SettingsBox, session_factory: sessionmaker[Session]
) -> None:
    settings_box.update(import_max_uncompressed_bytes=50_000)
    ana = berlin(world)
    padding = "<!-- " + " " * 2_000_000 + " -->"
    bomb = export_xml(padding)
    data = zip_bytes({"apple_health_export/export.xml": bomb})
    assert len(data) < 20_000  # highly compressible
    res = upload(ana, data, "export.zip")
    assert res.status_code == 413
    _nothing_stored(session_factory)


def test_capped_reader_stops_a_member_that_lies_about_its_size() -> None:
    reader = apple_health._CappedReader(io.BytesIO(b"x" * 100), limit=40)
    assert reader.read(30) == b"x" * 30
    with pytest.raises(apple_health.ExportTooLargeError):
        reader.read(30)


def test_not_a_zip_with_a_zip_magic_is_invalid(world: World) -> None:
    ana = berlin(world)
    res = upload(ana, b"PK\x03\x04 not really a zip", "export.zip")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"


# --- malformed and hostile XML ----------------------------------------------------------------

HOSTILE = {
    "billion_laughs": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData [<!ENTITY lol "lol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
        b'<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>'
        b"<HealthData>&lol3;</HealthData>"
    ),
    "external_entity": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<HealthData>&xxe;</HealthData>"
    ),
    "parameter_entity": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData [<!ENTITY % remote SYSTEM '
        b'"http://example.invalid/x.dtd"> %remote;]><HealthData/>'
    ),
    "external_dtd": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData SYSTEM "http://example.invalid/x.dtd">'
        b"<HealthData/>"
    ),
    "public_dtd": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData PUBLIC "-//X//EN" "http://example.invalid/x">'
        b"<HealthData/>"
    ),
    "quadratic_blowup": (
        b'<?xml version="1.0"?><!DOCTYPE HealthData [<!ENTITY a "' + b"a" * 5000 + b'">]>'
        b"<HealthData>" + b"&a;" * 1000 + b"</HealthData>"
    ),
}


@pytest.mark.parametrize("name", sorted(HOSTILE))
def test_hostile_xml_is_rejected_and_nothing_is_stored(
    name: str, world: World, session_factory: sessionmaker[Session], upload_dir: Path
) -> None:
    ana = berlin(world)
    res = upload(ana, HOSTILE[name])
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "invalid_import"
    assert "passwd" not in res.text and "lol" not in res.text
    _nothing_stored(session_factory)
    assert list(upload_dir.iterdir()) == []


def test_hostile_xml_inside_a_zip_is_rejected(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    data = zip_bytes({"apple_health_export/export.xml": HOSTILE["billion_laughs"]})
    assert upload(ana, data, "export.zip").status_code == 422
    _nothing_stored(session_factory)


def test_malformed_xml_stores_nothing_even_after_valid_items(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """The whole file is one transaction: a parse error after valid workouts keeps nothing."""
    ana = berlin(world)
    good = workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200")
    truncated = export_xml(good * 3).decode().replace("</HealthData>", "<Workout ")
    res = upload(ana, truncated.encode())
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"
    _nothing_stored(session_factory)


@pytest.mark.parametrize(
    "data",
    [
        b"<Other><Workout/></Other>",  # not an Apple Health export
        b"<",
        b"<HealthData>",
    ],
)
def test_malformed_documents_are_422(world: World, data: bytes) -> None:
    ana = berlin(world)
    res = upload(ana, data)
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"


def test_bad_values_inside_a_valid_document_are_skipped_not_fatal(world: World) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            workout_xml("not a date", "2026-10-05 18:00:00 +0200"),
            workout_xml("2026-10-05 18:00:00 +0200", "2026-10-05 17:00:00 +0200"),  # end<start
            workout_xml("2026-10-05 17:00:00 +0200", "2026-10-06 18:00:00 +0200"),  # > 24 h
            '<Record type="HKQuantityTypeIdentifierRestingHeartRate" unit="count/min" '
            'sourceName="W" startDate="2026-10-05 07:00:00 +0200" '
            'endDate="2026-10-05 07:00:00 +0200" value="NaN"/>',
            '<Record type="HKQuantityTypeIdentifierHeartRateVariabilitySDNN" unit="s" '
            'sourceName="W" startDate="2026-10-05 07:00:00 +0200" '
            'endDate="2026-10-05 07:00:00 +0200" value="0.05"/>',
            workout_xml("2026-10-06 17:00:00 +0200", "2026-10-06 18:00:00 +0200", "Yoga"),
        ]
    )
    res = upload(ana, export_xml(body))
    assert res.status_code == 201, res.text
    assert res.json()["counts"] == {
        "workouts_new": 1,
        "workouts_existing": 0,
        "recovery_days": 0,
        "recovery_existing": 0,
        "skipped": 5,
    }


def test_data_older_than_180_days_or_in_the_future_is_excluded(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            workout_xml("2026-04-13 10:00:00 +0200", "2026-04-13 11:00:00 +0200"),  # 181 days
            workout_xml("2026-04-16 10:00:00 +0200", "2026-04-16 11:00:00 +0200"),  # 178 days
            workout_xml("2026-10-20 10:00:00 +0200", "2026-10-20 11:00:00 +0200"),  # future
        ]
    )
    res = upload(ana, export_xml(body))
    assert res.json()["counts"]["workouts_new"] == 1
    assert res.json()["counts"]["skipped"] == 2
    with session_factory() as db:
        assert db.scalars(select(WearableWorkout.local_date)).all() == [dt.date(2026, 4, 16)]


def test_the_window_is_configurable(world: World, settings_box: SettingsBox) -> None:
    settings_box.update(import_max_age_days=3)
    ana = berlin(world)
    res = upload(ana, fixture_bytes())
    # Only data from 8 Oct 12:00 UTC on: running (8 Oct 04:30 UTC) and older are skipped.
    assert res.json()["counts"]["workouts_new"] == 1  # the 9 Oct "other" workout


def test_local_date_uses_the_athletes_timezone(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """23:30 in New York on 4 Oct is 5 Oct in UTC and in Berlin: the athlete's zone decides."""
    ny = world.person("Ny", timezone="America/New_York")
    data = export_xml(workout_xml("2026-10-04 23:30:00 -0400", "2026-10-05 00:30:00 -0400"))
    assert upload(ny, data).status_code == 201
    with session_factory() as db:
        assert db.scalars(select(WearableWorkout.local_date)).one() == dt.date(2026, 10, 4)


# --- size, type, temp file, rate ---------------------------------------------------------------


def test_oversize_upload_is_413_and_nothing_is_kept(
    world: World,
    settings_box: SettingsBox,
    session_factory: sessionmaker[Session],
    upload_dir: Path,
) -> None:
    settings_box.update(import_max_upload_bytes=2_000)
    ana = berlin(world)
    res = upload(ana, fixture_bytes())
    assert res.status_code == 413
    assert res.json()["detail"]["code"] == "import_too_large"
    _nothing_stored(session_factory)
    assert list(upload_dir.iterdir()) == []


def test_declared_content_length_above_the_cap_is_refused_before_reading(
    world: World, settings_box: SettingsBox
) -> None:
    settings_box.update(import_max_upload_bytes=1_000)
    ana = berlin(world)
    res = ana.client.post(
        APPLE,
        content=b"x" * 10,
        headers={
            "content-type": "multipart/form-data; boundary=abc",
            "content-length": str(10_000_000),
        },
    )
    assert res.status_code == 413


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("export.txt", None),  # wrong extension
        ("export", None),  # no extension
        ("export.zip", None),  # XML content named .zip
        ("export.xml", b"\x89PNG\r\n\x1a\n not xml"),  # neither XML nor zip
        ("photo.png", b"\x89PNG\r\n\x1a\n"),
    ],
)
def test_wrong_file_types_are_415(
    filename: str, data: bytes | None, world: World, upload_dir: Path
) -> None:
    ana = berlin(world)
    res = upload(ana, data if data is not None else fixture_bytes(), filename)
    assert res.status_code == 415, res.text
    assert res.json()["detail"]["code"] == "unsupported_import_file"
    assert list(upload_dir.iterdir()) == []


def test_non_multipart_body_is_415(world: World) -> None:
    ana = berlin(world)
    res = ana.client.post(APPLE, content=fixture_bytes(), headers={"content-type": "text/xml"})
    assert res.status_code == 415


def test_missing_file_field_is_422(world: World) -> None:
    ana = berlin(world)
    res = ana.client.post(APPLE, files={"other": ("export.xml", fixture_bytes(), "text/xml")})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_import"


def test_the_upload_is_on_disk_only_while_it_is_parsed(
    world: World, upload_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    real = apple_health.parse_export

    def spy(stream: Any, **kwargs: Any) -> apple_health.ParsedExport:
        seen.append(sorted(p.name for p in upload_dir.iterdir()))
        return real(stream, **kwargs)

    monkeypatch.setattr(apple_health, "parse_export", spy)
    ana = berlin(world)
    assert upload(ana, fixture_bytes()).status_code == 201
    assert len(seen) == 1 and len(seen[0]) == 1 and seen[0][0].startswith("zamor-import-")
    assert list(upload_dir.iterdir()) == []

    def boom(stream: Any, **kwargs: Any) -> apple_health.ParsedExport:
        raise RuntimeError("parser crashed")

    monkeypatch.setattr(apple_health, "parse_export", boom)
    with pytest.raises(RuntimeError):
        upload(ana, fixture_bytes())
    assert list(upload_dir.iterdir()) == []  # deleted in `finally`, even on a crash


def test_file_imports_are_rate_limited_per_user(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    small = export_xml("")
    for _ in range(5):
        assert upload(ana, small).status_code == 201
    res = upload(ana, small)
    assert res.status_code == 429
    assert res.json()["detail"]["code"] == "rate_limited"
    assert int(res.headers["Retry-After"]) >= 1
    assert upload(bo, small).status_code == 201  # per user


def test_import_requires_login(client: Any) -> None:
    res = client.post(APPLE, files={"file": ("export.xml", fixture_bytes(), "text/xml")})
    assert res.status_code == 401


def test_import_service_rejects_mismatched_extension(tmp_path: Path) -> None:
    path = tmp_path / "upload"
    path.write_bytes(fixture_bytes())
    assert apple_health.sniff_kind(path) == "xml"
    path.write_bytes(zip_bytes({"export.xml": b"<HealthData/>"}))
    assert apple_health.sniff_kind(path) == "zip"
    path.write_bytes(b"\xef\xbb\xbf  <HealthData/>")
    assert apple_health.sniff_kind(path) == "xml"
    path.write_bytes(b"hello")
    assert apple_health.sniff_kind(path) is None


# --- batch (companion-app contract) -----------------------------------------------------------


def test_batch_import_stores_and_is_idempotent(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    start = dt.datetime(2026, 10, 6, 16, 0, tzinfo=dt.UTC)
    workouts = [
        {**batch_workout("hc-1", start, 75, "EXERCISE_TYPE_TENNIS"), "avg_hr": 140, "max_hr": 181},
        batch_workout("hc-2", start + dt.timedelta(days=1), 30, "EXERCISE_TYPE_YOGA"),
        batch_workout("hc-3", start + dt.timedelta(days=2), 30, "EXERCISE_TYPE_SKIING_DOWNHILL"),
    ]
    recovery = [
        {"metric": "resting_hr", "date": "2026-10-09", "value": 51},
        {"metric": "hrv_sdnn", "date": "2026-10-09", "value": 61.5},
        {"metric": "sleep_min", "date": "2026-10-10", "value": 452},
    ]
    res = post_batch(ana, workouts, recovery, source_app="health_connect")
    assert res.status_code == 201, res.text
    assert res.json()["counts"] == {
        "workouts_new": 3,
        "workouts_existing": 0,
        "recovery_days": 3,
        "recovery_existing": 0,
        "skipped": 0,
    }
    again = post_batch(ana, workouts, recovery, source_app="health_connect").json()["counts"]
    assert again["workouts_existing"] == 3 and again["recovery_existing"] == 3
    # The same source key from another source app is a different workout.
    other = post_batch(ana, workouts[:1], source_app="apple_health").json()["counts"]
    assert other["workouts_new"] == 1
    with session_factory() as db:
        types = sorted(db.scalars(select(WearableWorkout.workout_type)).all())
        assert types == ["other", "tennis", "tennis", "yoga"]
        assert db.scalar(select(func.count()).select_from(ImportBatch)) == 3
    items = only_workouts(ana)
    assert {i["workout"]["source_app"] for i in items} == {"health_connect", "apple_health"}


def test_batch_skips_old_and_duplicate_items(world: World) -> None:
    ana = berlin(world)
    old = batch_workout("old", NOW - dt.timedelta(days=200))
    recent = batch_workout("new", NOW - dt.timedelta(days=2))
    recovery = [
        {"metric": "resting_hr", "date": "2026-01-01", "value": 50},
        {"metric": "resting_hr", "date": "2026-10-09", "value": 50},
        {"metric": "resting_hr", "date": "2026-10-09", "value": 52},
    ]
    counts = post_batch(ana, [old, recent], recovery).json()["counts"]
    assert counts == {
        "workouts_new": 1,
        "workouts_existing": 0,
        "recovery_days": 1,
        "recovery_existing": 0,
        "skipped": 3,
    }


def _start() -> dt.datetime:
    return dt.datetime(2026, 10, 6, 16, 0, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    "body",
    [
        {"source_app": "fitbit", "workouts": [], "recovery": []},
        {"source_app": "apple_health", "workouts": [], "recovery": [], "extra": 1},
        {
            "source_app": "apple_health",
            "workouts": [{**batch_workout("k", _start()), "end_at": _start().isoformat()}],
        },
        {
            "source_app": "apple_health",
            "workouts": [batch_workout("k", _start(), minutes=25 * 60)],
        },
        {
            "source_app": "apple_health",
            "workouts": [{**batch_workout("k", _start()), "start_at": "2026-10-06T16:00:00"}],
        },
        {"source_app": "apple_health", "workouts": [batch_workout("bad key!", _start())]},
        {"source_app": "apple_health", "workouts": [batch_workout("k" * 65, _start())]},
        {
            "source_app": "apple_health",
            "workouts": [batch_workout("k", _start(), workout_type="Tennis; DROP TABLE")],
        },
        {"source_app": "apple_health", "workouts": [{**batch_workout("k", _start()), "x": 1}]},
        {
            "source_app": "apple_health",
            "workouts": [{**batch_workout("k", _start()), "avg_hr": 400}],
        },
        {"source_app": "apple_health", "recovery": [{"metric": "steps", "date": "2026-10-09",
                                                     "value": 1}]},
        {"source_app": "apple_health", "recovery": [{"metric": "resting_hr",
                                                     "date": "2026-10-09", "value": 5}]},
        {"source_app": "apple_health", "recovery": [{"metric": "sleep_min",
                                                     "date": "2026-10-09", "value": 2000}]},
        {
            "source_app": "apple_health",
            "recovery": [{"metric": "resting_hr", "date": "2026-10-09", "value": 50}] * 2001,
        },
        {
            "source_app": "apple_health",
            "workouts": [batch_workout(f"k{i}", _start()) for i in range(1001)],
            "recovery": [{"metric": "resting_hr", "date": "2026-10-09", "value": 50}] * 1000,
        },
    ],
)  # fmt: skip
def test_batch_validation_is_strict(
    body: dict[str, Any], world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    res = ana.client.post(BATCH, json=body)
    assert res.status_code == 422, res.text
    for entry in res.json()["detail"]:
        assert set(entry) == {"loc", "msg", "type"}  # never echoes the input
    _nothing_stored(session_factory)


def test_batch_imports_are_rate_limited(world: World, settings_box: SettingsBox) -> None:
    ana = berlin(world)
    for _ in range(60):
        assert post_batch(ana).status_code == 201
    assert post_batch(ana).status_code == 429


def test_known_workout_type_never_stores_free_text() -> None:
    assert import_service.known_workout_type("HKWorkoutActivityTypeTableTennis") == "table_tennis"
    assert import_service.known_workout_type("EXERCISE_TYPE_STRENGTH_TRAINING") == (
        "strength_training"
    )
    assert import_service.known_workout_type("My secret diary entry") == "other"
