"""Phase 6 T6 edge tests for AC6.1 (imports): Apple Health XML edge cases (offsets, DST nights,
overlapping sleep from two devices, several HRV values a day, unexpected units, hostile or
missing values, unknown workout types), zip layouts (nested folders, two members, encrypted
members, empty files), file-type spoofing, the batch endpoint's limits and per-field
validation, and cross-athlete isolation of imported data.

Everything runs against SQLite with an injected clock; no network.
"""

import datetime as dt
import io
import json
import struct
import zipfile
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ImportBatch, RecoveryMetricRow, WearableWorkout
from app.services import apple_health
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    APPLE,
    BATCH,
    FIXTURE_COUNTS,
    JOBS,
    NOW,
    RECOVERY,
    SettingsBox,
    batch_workout,
    berlin,
    clock,
    create_session,
    export_xml,
    fixture_bytes,
    import_failed,
    imported,
    only_workouts,
    post_batch,
    settings_box,
    upload,
    upload_dir,
    workout_xml,
    world,
    zip_bytes,
)
from tests.test_permissions import Person, World

RHR = "HKQuantityTypeIdentifierRestingHeartRate"
HRV = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
CORE = "HKCategoryValueSleepAnalysisAsleepCore"
UNSPECIFIED = "HKCategoryValueSleepAnalysisAsleepUnspecified"
IN_BED = "HKCategoryValueSleepAnalysisInBed"


def _record(kind: str, start: str, end: str | None = None, **attrs: str) -> str:
    extra = " ".join(f'{key}="{value}"' for key, value in attrs.items())
    return (
        f'<Record type="{kind}" sourceName="W" startDate="{start}" '
        f'endDate="{end or start}" {extra}/>'
    )


def _rhr(start: str, value: str, unit: str = "count/min") -> str:
    return _record(RHR, start, unit=unit, value=value)


def _hrv(start: str, value: str, unit: str = "ms") -> str:
    return _record(HRV, start, unit=unit, value=value)


def _sleep(start: str, end: str, value: str = CORE, source: str = "Watch") -> str:
    return (
        f'<Record type="{SLEEP}" sourceName="{source}" startDate="{start}" endDate="{end}" '
        f'value="{value}"/>'
    )


def _stored_recovery(
    factory: sessionmaker[Session], person: Person | None = None
) -> dict[tuple[str, dt.date], tuple[float, float]]:
    with factory() as db:
        query = select(RecoveryMetricRow)
        if person is not None:
            query = query.where(RecoveryMetricRow.athlete_id == person.athlete_id)
        return {(r.metric, r.date): (r.value, r.confidence) for r in db.scalars(query)}


def _stored_workouts(
    factory: sessionmaker[Session], person: Person | None = None
) -> list[WearableWorkout]:
    with factory() as db:
        query = select(WearableWorkout).order_by(WearableWorkout.start_at)
        if person is not None:
            query = query.where(WearableWorkout.athlete_id == person.athlete_id)
        rows = list(db.scalars(query))
        db.expunge_all()
        return rows


def _ok(res: Any) -> dict[str, Any]:
    assert res.status_code == 201, res.text
    counts: dict[str, Any] = res.json()["counts"]
    return counts


# --- dates, offsets and timezones ----------------------------------------------------------------


def test_record_offsets_are_honoured_and_local_dates_follow_the_athletes_zone(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """20:00 at +0200 on 1 Oct is 18:00 UTC, which is already 2 Oct 07:00 in Auckland (NZDT,
    +13). The same file gives a Berlin athlete 1 Oct."""
    body = _rhr("2026-10-01 20:00:00 +0200", "50")
    kiwi = world.person("Kiwi", timezone="Pacific/Auckland")
    ana = berlin(world)
    assert imported(kiwi, export_xml(body))["counts"]["recovery_days"] == 1
    assert imported(ana, export_xml(body))["counts"]["recovery_days"] == 1
    assert _stored_recovery(session_factory, kiwi) == {
        ("resting_hr", dt.date(2026, 10, 2)): (50.0, 0.9)
    }
    assert _stored_recovery(session_factory, ana) == {
        ("resting_hr", dt.date(2026, 10, 1)): (50.0, 0.9)
    }


def test_workout_times_keep_their_own_offsets(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """A workout recorded while travelling (-0400) is stored in UTC and dated in the athlete's
    own zone; its duration is end - start whatever the offsets."""
    ana = berlin(world)
    data = export_xml(workout_xml("2026-10-04 21:30:00 -0400", "2026-10-04 23:00:00 -0400"))
    assert imported(ana, data)["counts"]["workouts_new"] == 1
    (row,) = _stored_workouts(session_factory)
    assert row.start_at == dt.datetime(2026, 10, 5, 1, 30, tzinfo=dt.UTC)
    assert row.local_date == dt.date(2026, 10, 5)  # 03:30 in Berlin
    assert row.duration_min == 90.0


def test_workout_whose_offsets_differ_between_start_and_end(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Start written at +0200 and end at +0100 (a DST change mid-workout): 60 real minutes."""
    ana = berlin(world)
    data = export_xml(workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 17:00:00 +0100"))
    assert imported(ana, data)["counts"]["workouts_new"] == 1
    assert _stored_workouts(session_factory)[0].duration_min == 60.0


@pytest.mark.parametrize(
    "start",
    [
        "2026-10-05T17:00:00+02:00",  # ISO 8601, not Apple's format
        "2026-10-05 17:00:00",  # no offset
        "2026-13-05 17:00:00 +0200",  # month 13
        "2026-10-05 17:00:00 +2500",  # impossible offset
        "",
    ],
)
def test_dates_not_in_apples_format_are_skipped(start: str, world: World) -> None:
    ana = berlin(world)
    body = workout_xml(start, "2026-10-05 18:00:00 +0200") + _rhr(start, "50")
    counts = imported(ana, export_xml(body))["counts"]
    assert counts["workouts_new"] == 0 and counts["recovery_days"] == 0
    assert counts["skipped"] == 2


def test_spring_forward_night_counts_real_minutes_asleep(
    world: World, settings_box: SettingsBox, session_factory: sessionmaker[Session]
) -> None:
    """Berlin, night of 28-29 Mar 2026: 23:00 CET to 07:00 CEST is 7 hours, not 8."""
    settings_box.update(import_max_age_days=400)
    ana = berlin(world)
    body = _sleep("2026-03-28 23:00:00 +0100", "2026-03-29 07:00:00 +0200")
    assert imported(ana, export_xml(body))["counts"]["recovery_days"] == 1
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2026, 3, 29)): (420.0, 0.8)}


def test_fall_back_night_counts_real_minutes_asleep(
    world: World, settings_box: SettingsBox, session_factory: sessionmaker[Session]
) -> None:
    """Berlin, night of 25-26 Oct 2025: 23:00 CEST to 07:00 CET is 9 hours."""
    settings_box.update(import_max_age_days=400)
    ana = berlin(world)
    body = _sleep("2025-10-25 23:00:00 +0200", "2025-10-26 07:00:00 +0100")
    assert imported(ana, export_xml(body))["counts"]["recovery_days"] == 1
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2025, 10, 26)): (540.0, 0.8)}


def test_sleep_recorded_abroad_is_dated_by_the_wake_up_in_the_athletes_zone(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Asleep 23:00-07:00 in New York (-0400) is 05:00-13:00 on 10 Oct in Berlin."""
    ana = berlin(world)
    body = _sleep("2026-10-09 23:00:00 -0400", "2026-10-10 07:00:00 -0400")
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2026, 10, 10)): (480.0, 0.8)}


# --- sleep merging -------------------------------------------------------------------------------


def test_overlapping_sleep_from_two_devices_counts_once(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Watch 23:00-07:00 and iPhone 22:30-06:00 overlap: the union 22:30-07:00 is 510 min."""
    ana = berlin(world)
    body = "\n".join(
        [
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 07:00:00 +0200"),
            _sleep("2026-10-09 22:30:00 +0200", "2026-10-10 06:00:00 +0200", UNSPECIFIED,
                   "iPhone"),
            # An exact duplicate (the same record exported twice) adds nothing either.
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 07:00:00 +0200"),
        ]
    )  # fmt: skip
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2026, 10, 10)): (510.0, 0.8)}


def test_nested_sleep_record_inside_another_counts_once(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 07:00:00 +0200"),
            _sleep("2026-10-10 01:00:00 +0200", "2026-10-10 02:00:00 +0200", UNSPECIFIED, "Ring"),
        ]
    )
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory)[("sleep_min", dt.date(2026, 10, 10))][0] == 480.0


def test_in_bed_is_ignored_on_a_night_with_asleep_stages_even_from_another_device(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            _sleep("2026-10-09 21:00:00 +0200", "2026-10-10 08:00:00 +0200", IN_BED, "iPhone"),
            _sleep("2026-10-10 00:00:00 +0200", "2026-10-10 06:00:00 +0200"),
        ]
    )
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2026, 10, 10)): (360.0, 0.8)}


def test_a_nap_adds_to_the_night_ending_the_same_day(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Documented rule: minutes are summed per wake-up date; a nap ending that day adds."""
    ana = berlin(world)
    body = "\n".join(
        [
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 06:00:00 +0200"),
            _sleep("2026-10-10 14:00:00 +0200", "2026-10-10 14:40:00 +0200"),
        ]
    )
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory) == {("sleep_min", dt.date(2026, 10, 10)): (460.0, 0.8)}


def test_awake_and_unknown_sleep_values_are_never_sleep(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 07:00:00 +0200",
                   "HKCategoryValueSleepAnalysisAwake"),
            _sleep("2026-10-09 23:00:00 +0200", "2026-10-10 07:00:00 +0200",
                   "HKCategoryValueSleepAnalysisSomethingNew"),
        ]
    )  # fmt: skip
    counts = imported(ana, export_xml(body))["counts"]
    assert counts["recovery_days"] == 0
    assert _stored_recovery(session_factory) == {}


def test_sleep_with_end_before_start_is_skipped(world: World) -> None:
    ana = berlin(world)
    body = _sleep("2026-10-10 07:00:00 +0200", "2026-10-09 23:00:00 +0200")
    counts = imported(ana, export_xml(body))["counts"]
    assert counts["recovery_days"] == 0 and counts["skipped"] == 1


def test_minutes_by_wake_date_is_order_independent() -> None:
    tz = dt.UTC
    a = (dt.datetime(2026, 10, 9, 22, tzinfo=tz), dt.datetime(2026, 10, 10, 2, tzinfo=tz))
    b = (dt.datetime(2026, 10, 10, 1, tzinfo=tz), dt.datetime(2026, 10, 10, 6, tzinfo=tz))
    c = (dt.datetime(2026, 10, 10, 22, tzinfo=tz), dt.datetime(2026, 10, 11, 5, tzinfo=tz))
    expected = {dt.date(2026, 10, 10): 480.0, dt.date(2026, 10, 11): 420.0}
    assert apple_health.minutes_by_wake_date([a, b, c], tz) == expected
    assert apple_health.minutes_by_wake_date([c, b, a], tz) == expected
    assert apple_health.minutes_by_wake_date([], tz) == {}


# --- quantity records ----------------------------------------------------------------------------


def test_several_hrv_values_a_day_are_the_median_by_local_date(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Berlin: 21:30 UTC and 23:30 UTC on 9 Oct are 23:30 on 9 Oct and 01:30 on 10 Oct."""
    ana = berlin(world)
    body = "\n".join(
        [
            _hrv("2026-10-09 21:30:00 +0000", "70"),
            _hrv("2026-10-09 23:30:00 +0000", "40"),
            _hrv("2026-10-10 08:00:00 +0200", "60"),
            _hrv("2026-10-10 20:00:00 +0200", "45"),
            _hrv("2026-10-10 21:00:00 +0200", "100"),
        ]
    )
    imported(ana, export_xml(body))["counts"]
    assert _stored_recovery(session_factory) == {
        ("hrv_sdnn", dt.date(2026, 10, 9)): (70.0, 0.8),
        ("hrv_sdnn", dt.date(2026, 10, 10)): (52.5, 0.8),  # median of 40, 45, 60, 100
    }


@pytest.mark.parametrize(
    ("record", "why"),
    [
        (_rhr("2026-10-09 08:00:00 +0200", "55", unit="bpm"), "unit other than count/min"),
        (_rhr("2026-10-09 08:00:00 +0200", "0.9", unit="count/s"), "count per second"),
        (_record(RHR, "2026-10-09 08:00:00 +0200", value="55"), "no unit"),
        (_record(RHR, "2026-10-09 08:00:00 +0200", unit="count/min"), "no value"),
        (_rhr("2026-10-09 08:00:00 +0200", "-55"), "negative"),
        (_rhr("2026-10-09 08:00:00 +0200", "1e309"), "overflows to infinity"),
        (_rhr("2026-10-09 08:00:00 +0200", "inf"), "infinity"),
        (_rhr("2026-10-09 08:00:00 +0200", "nan"), "NaN"),
        (_rhr("2026-10-09 08:00:00 +0200", "201"), "above the range"),
        (_rhr("2026-10-09 08:00:00 +0200", "19.99"), "below the range"),
        (_rhr("2026-10-09 08:00:00 +0200", "55 bpm"), "number with text"),
        (_rhr("2026-10-09 08:00:00 +0200", "0x37"), "hex"),
        (_hrv("2026-10-09 08:00:00 +0200", "0.045", unit="s"), "HRV in seconds"),
        (_hrv("2026-10-09 08:00:00 +0200", "0.5"), "HRV below 1 ms"),
        (_hrv("2026-10-09 08:00:00 +0200", "500.01"), "HRV above 500 ms"),
        (_record(HRV, "", unit="ms", value="50"), "no start date"),
    ],
)
def test_implausible_or_unexpected_quantity_records_are_skipped(
    record: str, why: str, world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    counts = imported(ana, export_xml(record))["counts"]
    assert (counts["recovery_days"], counts["skipped"]) == (0, 1), why
    assert _stored_recovery(session_factory) == {}


def test_quantity_range_boundaries_are_kept(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            _rhr("2026-10-08 08:00:00 +0200", "20"),
            _rhr("2026-10-09 08:00:00 +0200", "200"),
            _hrv("2026-10-08 08:00:00 +0200", "1"),
            _hrv("2026-10-09 08:00:00 +0200", "500"),
        ]
    )
    assert imported(ana, export_xml(body))["counts"]["recovery_days"] == 4


def test_records_without_a_type_or_of_other_types_are_ignored_not_counted(world: World) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            '<Record sourceName="W" startDate="2026-10-09 08:00:00 +0200" '
            'endDate="2026-10-09 08:00:00 +0200" value="1"/>',
            _record("HKQuantityTypeIdentifierHeartRate", "2026-10-09 08:00:00 +0200",
                    unit="count/min", value="300"),
            _record("HKQuantityTypeIdentifierRestingHeartRateX", "2026-10-09 08:00:00 +0200",
                    unit="count/min", value="50"),
        ]
    )  # fmt: skip
    counts = imported(ana, export_xml(body))["counts"]
    assert counts == {
        "workouts_new": 0,
        "workouts_existing": 0,
        "recovery_days": 0,
        "recovery_existing": 0,
        "skipped": 0,
    }


def test_records_nested_below_the_top_level_are_not_read(world: World) -> None:
    """Only direct children of <HealthData> are records; a Record inside a Correlation or any
    other element is not a resting heart rate value of its own."""
    ana = berlin(world)
    body = (
        '<Correlation type="HKCorrelationTypeIdentifierBloodPressure" sourceName="W" '
        'startDate="2026-10-09 08:00:00 +0200" endDate="2026-10-09 08:00:00 +0200">'
        + _rhr("2026-10-09 08:00:00 +0200", "50")
        + workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200")
        + "</Correlation>"
    )
    counts = imported(ana, export_xml(body))["counts"]
    assert counts["recovery_days"] == 0 and counts["workouts_new"] == 0


# --- workouts ------------------------------------------------------------------------------------


def test_unknown_or_missing_workout_types_are_stored_as_other(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            workout_xml("2026-10-05 08:00:00 +0200", "2026-10-05 09:00:00 +0200", "Quidditch"),
            workout_xml("2026-10-05 10:00:00 +0200", "2026-10-05 11:00:00 +0200",
                        "Tennis&lt;script&gt;"),
            '<Workout sourceName="W" startDate="2026-10-05 12:00:00 +0200" '
            'endDate="2026-10-05 13:00:00 +0200"/>',
            '<Workout workoutActivityType="" sourceName="W" '
            'startDate="2026-10-05 14:00:00 +0200" endDate="2026-10-05 15:00:00 +0200"/>',
        ]
    )  # fmt: skip
    assert imported(ana, export_xml(body))["counts"]["workouts_new"] == 4
    rows = _stored_workouts(session_factory)
    assert [(r.workout_type, r.family) for r in rows] == [("other", "other")] * 4


def test_workout_values_in_unexpected_units_or_out_of_range_are_dropped_not_the_workout(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    hr_bpm = (
        '<WorkoutStatistics type="HKQuantityTypeIdentifierHeartRate" '
        'startDate="2026-10-05 17:00:00 +0200" endDate="2026-10-05 18:00:00 +0200" '
        'average="140" maximum="180" unit="bpm"/>'
    )
    hr_hostile = (
        '<WorkoutStatistics type="HKQuantityTypeIdentifierHeartRate" '
        'startDate="2026-10-06 17:00:00 +0200" endDate="2026-10-06 18:00:00 +0200" '
        'average="NaN" maximum="900" unit="count/min"/>'
    )
    body = "\n".join(
        [
            workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200",
                        extra='totalDistance="-5" totalDistanceUnit="km" '
                              'totalEnergyBurned="300" totalEnergyBurnedUnit="furlongs"',
                        children=hr_bpm),
            workout_xml("2026-10-06 17:00:00 +0200", "2026-10-06 18:00:00 +0200",
                        extra='totalDistance="2000" totalDistanceUnit="km" '
                              'totalEnergyBurned="inf" totalEnergyBurnedUnit="kcal"',
                        children=hr_hostile),
            workout_xml("2026-10-07 17:00:00 +0200", "2026-10-07 18:00:00 +0200",
                        extra='totalDistance="3" totalDistanceUnit="mi" '
                              'totalEnergyBurned="4184" totalEnergyBurnedUnit="kJ"'),
        ]
    )  # fmt: skip
    assert imported(ana, export_xml(body))["counts"]["workouts_new"] == 3
    first, second, third = _stored_workouts(session_factory)
    assert (first.avg_hr, first.max_hr, first.distance_m) == (None, None, None)
    assert (second.avg_hr, second.max_hr, second.distance_m) == (None, None, None)
    assert third.distance_m == 4828.0  # 3 mi
    # Energy (calories) is never read or stored (data minimisation): there is no column.
    assert not hasattr(third, "energy_kcal")


def test_workout_exactly_24_hours_is_kept_and_a_second_longer_is_skipped(world: World) -> None:
    ana = berlin(world)
    body = "\n".join(
        [
            workout_xml("2026-10-05 06:00:00 +0200", "2026-10-06 06:00:00 +0200"),
            workout_xml("2026-10-07 06:00:00 +0200", "2026-10-08 06:00:01 +0200"),
            workout_xml("2026-10-09 06:00:00 +0200", "2026-10-09 06:00:00 +0200"),  # zero
        ]
    )
    counts = imported(ana, export_xml(body))["counts"]
    assert (counts["workouts_new"], counts["skipped"]) == (1, 2)


def test_uuid_keys_are_case_insensitive_across_imports(world: World) -> None:
    ana = berlin(world)
    uid = "6B1A2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D"
    meta = f'<MetadataEntry key="HKExternalUUID" value="{uid}"/>'
    first = export_xml(workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200",
                                   children=meta))  # fmt: skip
    again = export_xml(workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200",
                                   children=meta.replace(uid, uid.lower())))  # fmt: skip
    assert imported(ana, first)["counts"]["workouts_new"] == 1
    counts = imported(ana, again)["counts"]
    assert (counts["workouts_new"], counts["workouts_existing"]) == (0, 1)


def test_duplicate_workouts_inside_one_file_are_stored_once(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    one = workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200")
    counts = imported(ana, export_xml(one + one))["counts"]
    assert counts["workouts_new"] == 1
    assert len(_stored_workouts(session_factory)) == 1


# --- zip layouts ---------------------------------------------------------------------------------


def test_zip_with_the_export_in_an_extra_parent_folder_is_invalid(
    world: World, session_factory: sessionmaker[Session], upload_dir: Path
) -> None:
    """Documented: only `apple_health_export/export.xml` or a top-level `export.xml`."""
    ana = berlin(world)
    data = zip_bytes({"Downloads/apple_health_export/export.xml": fixture_bytes()})
    assert import_failed(ana, data, "export.zip")["error_code"] == "invalid_import"
    assert _stored_workouts(session_factory) == []
    assert list(upload_dir.iterdir()) == []


def test_zip_with_both_documented_members_reads_the_apple_folder_one(world: World) -> None:
    ana = berlin(world)
    apple = export_xml(workout_xml("2026-10-05 17:00:00 +0200", "2026-10-05 18:00:00 +0200"))
    data = zip_bytes({"export.xml": b"<not-health/>", "apple_health_export/export.xml": apple})
    counts = imported(ana, data, "export.zip")["counts"]
    assert counts["workouts_new"] == 1


def test_zip_whose_export_member_is_a_directory_is_invalid(world: World) -> None:
    ana = berlin(world)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(zipfile.ZipInfo("apple_health_export/"), b"")
        archive.writestr(zipfile.ZipInfo("apple_health_export/export.xml/"), b"")
    job = import_failed(ana, buffer.getvalue(), "export.zip")
    assert job["error_code"] == "invalid_import"


def _encrypted_flag(data: bytes) -> bytes:
    """Set the 'encrypted' general-purpose bit on every local and central header."""
    out = bytearray(data)
    for signature, flag_offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        start = 0
        while (index := out.find(signature, start)) != -1:
            (flags,) = struct.unpack_from("<H", out, index + flag_offset)
            struct.pack_into("<H", out, index + flag_offset, flags | 0x1)
            start = index + 4
    return bytes(out)


def test_encrypted_zip_member_fails_as_invalid_and_nothing_is_stored(
    world: World, session_factory: sessionmaker[Session], upload_dir: Path
) -> None:
    ana = berlin(world)
    data = _encrypted_flag(zip_bytes({"apple_health_export/export.xml": fixture_bytes()}))
    with zipfile.ZipFile(io.BytesIO(data)) as check:
        assert check.infolist()[0].flag_bits & 0x1
    assert import_failed(ana, data, "export.zip")["error_code"] == "invalid_import"
    assert _stored_workouts(session_factory) == []
    assert list(upload_dir.iterdir()) == []


def test_empty_zip_archive_is_rejected(world: World) -> None:
    ana = berlin(world)
    res = upload(ana, zip_bytes({}), "export.zip")
    # An empty archive starts with the end-of-central-directory signature, not a local header:
    # refused before any job exists.
    assert res.status_code == 415, res.text
    assert res.json()["detail"]["code"] == "unsupported_import_file"


@pytest.mark.parametrize("filename", ["export.xml", "export.zip"])
def test_zero_byte_upload_is_415_and_nothing_is_kept(
    filename: str, world: World, session_factory: sessionmaker[Session], upload_dir: Path
) -> None:
    ana = berlin(world)
    res = upload(ana, b"", filename)
    assert res.status_code == 415, res.text
    assert res.json()["detail"]["code"] == "unsupported_import_file"
    assert _stored_workouts(session_factory) == []
    assert list(upload_dir.iterdir()) == []


@pytest.mark.parametrize("data", [b"   \n\t  ", b"\xef\xbb\xbf"])
def test_whitespace_only_xml_is_415(data: bytes, world: World) -> None:
    ana = berlin(world)
    assert upload(ana, data).status_code == 415


# --- file type spoofing --------------------------------------------------------------------------


def test_zip_content_named_xml_is_415_whatever_the_declared_type(world: World) -> None:
    ana = berlin(world)
    data = zip_bytes({"apple_health_export/export.xml": fixture_bytes()})
    res = ana.client.post(APPLE, files={"file": ("export.xml", data, "application/xml")})
    assert res.status_code == 415
    assert res.json()["detail"]["code"] == "unsupported_import_file"


def test_declared_content_type_is_not_trusted(world: World) -> None:
    """A valid export with a misleading part Content-Type is decided by its bytes and name."""
    ana = berlin(world)
    res = ana.client.post(APPLE, files={"file": ("export.xml", fixture_bytes(), "image/png")})
    assert res.status_code == 202, res.text
    res = ana.client.post(APPLE, files={"file": ("photo.png", fixture_bytes(), "application/xml")})
    assert res.status_code == 415


@pytest.mark.parametrize(
    ("filename", "status"),
    [
        ("EXPORT.XML", 202),  # extension is case-insensitive
        ("../../etc/export.xml", 202),  # path parts of the client name are never used
        ("export.zip.xml", 202),
        ("export.xml.zip", 415),  # XML bytes under a .zip extension
        ("export.xml ", 415),
        (".xml", 415),  # a dotfile has no extension
    ],
)
def test_client_file_names(
    filename: str, status: int, world: World, upload_dir: Path, tmp_path: Path
) -> None:
    ana = berlin(world)
    res = ana.client.post(APPLE, files={"file": (filename, fixture_bytes(), "application/xml")})
    assert res.status_code == status, res.text
    assert list(upload_dir.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["uploads"]


def test_only_the_first_file_part_is_read(world: World) -> None:
    ana = berlin(world)
    res = ana.client.post(
        APPLE,
        files=[
            ("file", ("export.xml", fixture_bytes(), "application/xml")),
            ("file", ("evil.xml", b"<!DOCTYPE x SYSTEM 'http://x'><x/>", "application/xml")),
        ],
    )
    assert res.status_code == 202, res.text
    job = ana.client.get(f"{JOBS}/{res.json()['job_id']}").json()
    assert job["counts"] == FIXTURE_COUNTS


def test_multipart_without_a_boundary_is_415(world: World) -> None:
    ana = berlin(world)
    res = ana.client.post(
        APPLE, content=b"--x\r\n", headers={"content-type": "multipart/form-data"}
    )
    assert res.status_code == 415


def test_truncated_multipart_body_is_422(world: World, upload_dir: Path) -> None:
    ana = berlin(world)
    body = (
        b"--BOUND\r\n"
        b'Content-Disposition: form-data; name="file"; filename="export.xml"\r\n'
        b"Content-Type: application/xml\r\n\r\n" + fixture_bytes()[:500]
    )
    res = ana.client.post(
        APPLE, content=body, headers={"content-type": "multipart/form-data; boundary=BOUND"}
    )
    # The part never ends: whatever arrived is not a complete export.
    assert res.status_code in (415, 422), res.text
    assert list(upload_dir.iterdir()) == []


def test_response_never_names_the_file(world: World) -> None:
    ana = berlin(world)
    res = ana.client.post(
        APPLE, files={"file": ("SECRET_NAME_123.xml", fixture_bytes(), "application/xml")}
    )
    assert res.status_code == 202
    assert "SECRET_NAME_123" not in res.text
    assert "SECRET_NAME_123" not in ana.client.get(f"{JOBS}/{res.json()['job_id']}").text
    bad = ana.client.post(
        APPLE, files={"file": ("SECRET_NAME_123.xml", b"<HealthData>", "application/xml")}
    )
    assert bad.status_code == 202 and "SECRET_NAME_123" not in bad.text
    failed = ana.client.get(f"{JOBS}/{bad.json()['job_id']}")
    assert failed.json()["error_code"] == "invalid_import"
    assert "SECRET_NAME_123" not in failed.text


# --- batch limits and per-field validation -------------------------------------------------------


def _start(days_ago: float = 2) -> dt.datetime:
    return NOW - dt.timedelta(days=days_ago)


def test_batch_of_exactly_2000_items_is_accepted(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    workouts = [batch_workout(f"k{i}", _start(1 + i / 100), minutes=30) for i in range(1500)]
    recovery = [
        {"metric": "resting_hr", "date": (dt.date(2026, 10, 10) - dt.timedelta(days=i))
         .isoformat(), "value": 50}
        for i in range(500)
    ]  # fmt: skip
    counts = _ok(post_batch(ana, workouts, recovery))
    assert counts["workouts_new"] == 1500
    # 500 days back reaches past the 180-day window: those days are skipped.
    first_day = (NOW - dt.timedelta(days=180)).astimezone(ZoneInfo("Europe/Berlin")).date()
    in_window = (dt.date(2026, 10, 10) - first_day).days + 1
    assert (counts["recovery_days"], counts["skipped"]) == (in_window, 500 - in_window)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("avg_hr", 19.9),
        ("avg_hr", 250.1),
        ("max_hr", -1),
        ("distance_m", -0.1),
        ("distance_m", 1_000_000.1),
        ("energy_kcal", 300),  # energy is not part of the contract: an unknown field
        ("avg_hr", "fast"),
        ("start_at", "2026-10-09"),  # a date, not a datetime
        ("start_at", "yesterday"),
        ("source_key", ""),
        ("source_key", "ключ"),
        ("source_key", "a/b"),
        ("source_key", "a b"),
        ("workout_type", ""),
        ("workout_type", "Tennis\n"),
        ("workout_type", "x" * 65),
        ("workout_type", "Tennis<script>"),
    ],
)
def test_batch_workout_field_validation(
    field: str, value: Any, world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    item = {**batch_workout("k1", _start()), field: value}
    res = ana.client.post(BATCH, json={"source_app": "apple_health", "workouts": [item]})
    assert res.status_code == 422, (field, value, res.text)
    for entry in res.json()["detail"]:
        assert set(entry) == {"loc", "msg", "type"}
    assert _stored_workouts(session_factory) == []


@pytest.mark.parametrize("field", ["avg_hr", "distance_m", "energy_kcal"])
@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_batch_rejects_nan_and_infinity(
    field: str, literal: str, world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    item = json.dumps(batch_workout("k1", _start()))[:-1] + f', "{field}": {literal}}}'
    body = '{"source_app": "apple_health", "workouts": [' + item + "]}"
    res = ana.client.post(BATCH, content=body, headers={"content-type": "application/json"})
    assert res.status_code == 422, res.text
    assert _stored_workouts(session_factory) == []


@pytest.mark.parametrize("literal", ["NaN", "Infinity"])
def test_batch_recovery_rejects_nan_and_infinity(literal: str, world: World) -> None:
    ana = berlin(world)
    body = (
        '{"source_app": "apple_health", "recovery": '
        '[{"metric": "hrv_sdnn", "date": "2026-10-09", "value": ' + literal + "}]}"
    )
    res = ana.client.post(BATCH, content=body, headers={"content-type": "application/json"})
    assert res.status_code == 422


@pytest.mark.parametrize(
    ("metric", "value", "ok"),
    [
        ("resting_hr", 20, True),
        ("resting_hr", 200, True),
        ("resting_hr", 200.01, False),
        ("hrv_sdnn", 1, True),
        ("hrv_sdnn", 0.99, False),
        ("hrv_sdnn", 500, True),
        ("sleep_min", 1, True),
        ("sleep_min", 0, False),
        ("sleep_min", 1440, True),
        ("sleep_min", 1440.5, False),
        ("sleep_min", -60, False),
    ],
)
def test_batch_recovery_bounds(metric: str, value: float, ok: bool, world: World) -> None:
    ana = berlin(world)
    res = post_batch(ana, recovery=[{"metric": metric, "date": "2026-10-09", "value": value}])
    assert res.status_code == (201 if ok else 422), res.text


@pytest.mark.parametrize("day", ["2026-02-30", "2026-10-9", "10/09/2026", "", None])
def test_batch_recovery_bad_dates_are_422(day: Any, world: World) -> None:
    ana = berlin(world)
    res = post_batch(ana, recovery=[{"metric": "resting_hr", "date": day, "value": 50}])
    assert res.status_code == 422


def test_batch_workout_of_exactly_24_hours_is_accepted(world: World) -> None:
    ana = berlin(world)
    item = batch_workout("k", _start(3), minutes=24 * 60)
    assert _ok(post_batch(ana, [item]))["workouts_new"] == 1


def test_batch_future_tolerance_is_one_day(world: World) -> None:
    ana = berlin(world)
    workouts = [
        batch_workout("soon", NOW + dt.timedelta(hours=23)),
        batch_workout("later", NOW + dt.timedelta(hours=25)),
    ]
    recovery = [
        {"metric": "sleep_min", "date": "2026-10-12", "value": 400},  # tomorrow (Berlin)
        {"metric": "sleep_min", "date": "2026-10-14", "value": 400},
    ]
    counts = _ok(post_batch(ana, workouts, recovery))
    assert (counts["workouts_new"], counts["recovery_days"], counts["skipped"]) == (1, 1, 2)


def test_batch_duplicate_source_keys_inside_one_batch_are_skipped(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """docs/API.md "Imports": `skipped` counts "duplicates inside one batch". The first item
    with a key is stored; a second one with the same key in the same batch is dropped and
    counted as skipped (not as already imported: nothing was stored before this batch)."""
    ana = berlin(world)
    first = batch_workout("dup", _start(2), minutes=60)
    second = batch_workout("dup", _start(1), minutes=30)
    counts = _ok(post_batch(ana, [first, second]))
    assert counts == {
        "workouts_new": 1,
        "workouts_existing": 0,
        "recovery_days": 0,
        "recovery_existing": 0,
        "skipped": 1,
    }
    (row,) = _stored_workouts(session_factory)
    assert row.duration_min == 60.0  # the first one wins


def test_batch_needs_a_json_object(world: World) -> None:
    ana = berlin(world)
    for body in (b"[]", b"null", b"", b"{", b'"x"'):
        res = ana.client.post(BATCH, content=body, headers={"content-type": "application/json"})
        assert res.status_code == 422, body


def test_empty_batch_records_a_batch_with_zero_counts(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    counts = _ok(ana.client.post(BATCH, json={"source_app": "health_connect"}))
    assert counts == dict.fromkeys(counts, 0)
    with session_factory() as db:
        assert db.scalars(select(ImportBatch.source_app)).all() == ["health_connect"]


# --- cross-athlete isolation ---------------------------------------------------------------------


def test_two_athletes_importing_the_same_file_each_get_their_own_rows(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    assert imported(ana, fixture_bytes())["counts"] == FIXTURE_COUNTS
    assert (
        imported(bo, fixture_bytes())["counts"] == FIXTURE_COUNTS
    )  # Ana's rows do not dedupe Bo's
    ana_ids = {i["workout"]["id"] for i in only_workouts(ana)}
    bo_ids = {i["workout"]["id"] for i in only_workouts(bo)}
    assert len(ana_ids) == len(bo_ids) == 4 and ana_ids.isdisjoint(bo_ids)
    assert len(_stored_recovery(session_factory, ana)) == 6
    assert len(_stored_recovery(session_factory, bo)) == 6


def test_batch_source_keys_are_scoped_to_the_athlete(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    item = batch_workout("shared-key", _start())
    assert _ok(post_batch(ana, [item]))["workouts_new"] == 1
    assert _ok(post_batch(bo, [item]))["workouts_new"] == 1


def test_another_athletes_import_never_changes_my_recovery_view_or_suggestions(
    world: World,
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    create_session(bo, dt.date(2026, 10, 5))  # Bo has a session on Ana's workout date
    imported(ana, fixture_bytes())["counts"]
    for item in only_workouts(ana, "unreviewed"):
        assert item["suggestion"] is None  # never Bo's session
    _ok(post_batch(bo, recovery=[{"metric": "resting_hr", "date": "2026-10-10", "value": 99}]))
    series = {m["metric"]: m["series"] for m in ana.client.get(RECOVERY).json()["metrics"]}
    assert 99.0 not in [p["value"] for p in series["resting_hr"]]
    # Bo deleting all his recovery data leaves Ana's untouched.
    assert bo.client.delete(RECOVERY).status_code == 204
    assert ana.client.get(RECOVERY).json()["metrics"][0]["series"]


def test_rate_limits_are_per_user_and_separate_for_file_and_batch(
    world: World,
) -> None:
    ana = berlin(world)
    small = export_xml("")
    for _ in range(5):
        assert upload(ana, small).status_code == 202
    assert upload(ana, small).status_code == 429
    assert post_batch(ana).status_code == 201  # the batch budget is its own
