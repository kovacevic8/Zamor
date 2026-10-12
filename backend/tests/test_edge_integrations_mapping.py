"""J6 adversarial tests: provider data mapping and source selection (docs/INTEGRATIONS.md
sections 4, 12.2, 13; AC I-2, I-3).

DST and `timezone_offset` edges for the WHOOP wake-up date, naps and overlapping sleeps, huge /
negative / NaN / wrongly typed values, missing scores and other `score_state`s, unknown sport
types, Garmin updates of a reviewed workout, overlapping sleeps across providers, and the source
rule when sources switch mid-window, tie, or go stale. Hand-computed expectations; no network.
"""

# ruff: noqa: F811  (shared fixtures are imported and requested by name, as in
# tests/test_connections_*.py, which pyproject.toml exempts the same way)

import datetime as dt
import math
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import RecoveryMetricRow, WearableWorkout
from app.integrations import garmin, whoop
from app.integrations.fake_garmin import FakeGarmin
from app.integrations.registry import ProviderRegistry
from tests import garmin_helpers as gh
from tests.conftest import api_create_session, athlete_id_of
from tests.garmin_helpers import (  # noqa: F401  (fixtures)
    GARMIN_USER,
    fake_garmin,
    garmin_providers,
)
from tests.whoop_helpers import NOW, MutableClock, clock  # noqa: F401  (fixtures)

WORKOUTS = "/api/v1/imports/workouts"
RECOVERY = "/api/v1/recovery"
BERLIN = ZoneInfo("Europe/Berlin")
NOT_BEFORE = NOW - dt.timedelta(days=365)
NOT_AFTER = NOW + dt.timedelta(days=1)


def _rows(db: Session, model: Any) -> list[Any]:
    db.expire_all()
    return list(db.scalars(select(model)))


def _workout(**changes: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": "ecfc6a15-4661-442f-a9a4-f160dd7afae8",
        "start": "2026-10-09T15:00:00.000Z",
        "end": "2026-10-09T16:30:00.000Z",
        "sport_name": "tennis",
        "score_state": "SCORED",
        "score": {"average_heart_rate": 142, "max_heart_rate": 178, "distance_meter": 1200.5},
    }
    score = changes.pop("score", None)
    record.update(changes)
    if score is not None:
        record["score"] = {**record["score"], **score}
    return record


def _sleep(end: str, offset: str | None, minutes: float = 360, **changes: Any) -> dict[str, Any]:
    third = minutes * 60_000 / 3
    record: dict[str, Any] = {
        "id": "aa11bb22-cc33-4d44-8e55-ff6677889900",
        "end": end,
        "score_state": "SCORED",
        "score": {
            "stage_summary": {
                "total_light_sleep_time_milli": third,
                "total_slow_wave_sleep_time_milli": third,
                "total_rem_sleep_time_milli": third,
            }
        },
    }
    if offset is not None:
        record["timezone_offset"] = offset
    record.update(changes)
    return record


def _map(record: dict[str, Any]) -> Any:
    return whoop.map_workout(record, not_before=NOT_BEFORE, not_after=NOT_AFTER)


# === WHOOP wake-up dates =========================================================================


@pytest.mark.parametrize(
    ("end", "offset", "expected"),
    [
        # Berlin DST ends 2026-10-25 03:00 CEST -> 02:00 CET. Without an offset the athlete's
        # profile timezone decides, with the DST rule of that instant.
        ("2026-10-24T21:59:00Z", None, "2026-10-24"),  # 23:59 CEST
        ("2026-10-24T22:00:00Z", None, "2026-10-25"),  # 00:00 CEST
        ("2026-10-24T23:30:00Z", None, "2026-10-25"),  # 01:30 CEST
        ("2026-10-25T00:30:00Z", None, "2026-10-25"),  # 02:30 CEST (first pass)
        ("2026-10-25T01:30:00Z", None, "2026-10-25"),  # 02:30 CET (second pass)
        ("2026-10-25T22:59:00Z", None, "2026-10-25"),  # 23:59 CET
        ("2026-10-25T23:00:00Z", None, "2026-10-26"),  # 00:00 CET
        # Spring forward 2026-03-29 02:00 CET -> 03:00 CEST.
        ("2026-03-28T22:59:00Z", None, "2026-03-28"),
        ("2026-03-28T23:00:00Z", None, "2026-03-29"),
        # The sleep's own offset wins over the profile timezone (travel).
        ("2026-10-10T23:30:00Z", "-05:00", "2026-10-10"),
        ("2026-10-10T10:30:00Z", "+14:00", "2026-10-11"),  # Kiribati
        ("2026-10-10T11:59:00Z", "-12:00", "2026-10-09"),
        ("2026-10-10T18:20:00Z", "+05:45", "2026-10-11"),  # Nepal: 00:05
        ("2026-10-10T18:20:00Z", "+0545", "2026-10-11"),
        # Unreadable or out-of-range offsets fall back to the profile timezone (CEST, +02:00).
        ("2026-10-10T22:30:00Z", "+14:01", "2026-10-11"),
        ("2026-10-10T22:30:00Z", "Z", "2026-10-11"),
        ("2026-10-10T22:30:00Z", "+5:30", "2026-10-11"),
        ("2026-10-10T22:30:00Z", "", "2026-10-11"),
        ("2026-10-10T22:30:00Z", "+99:00", "2026-10-11"),
        ("2026-10-10T22:30:00Z", "Europe/Paris", "2026-10-11"),
    ],
)
def test_wake_date_across_dst_and_offsets(end: str, offset: str | None, expected: str) -> None:
    assert whoop.sleep_wake_date(_sleep(end, offset), BERLIN) == dt.date.fromisoformat(expected)


@pytest.mark.parametrize("offset", [5, 5.5, ["+01:00"], {"h": 1}, True])
def test_a_non_string_offset_falls_back_to_the_profile_timezone(offset: Any) -> None:
    record = _sleep("2026-10-10T22:30:00Z", None)
    record["timezone_offset"] = offset
    assert whoop.sleep_wake_date(record, BERLIN) == dt.date(2026, 10, 11)


@pytest.mark.parametrize("end", [None, "", "2026-10-10T22:30:00", "yesterday", 1_791_561_600])
def test_a_sleep_without_a_readable_end_has_no_wake_date(end: Any) -> None:
    record = _sleep("2026-10-10T05:00:00Z", "+00:00")
    record["end"] = end
    assert whoop.sleep_wake_date(record, BERLIN) is None


def test_naps_after_midnight_belong_to_the_next_wake_date_and_overlaps_are_summed() -> None:
    sleeps = [
        _sleep("2026-10-10T05:00:00Z", "+02:00", 360, id="main"),  # wake 10-10 07:00
        _sleep("2026-10-10T13:30:00Z", "+02:00", 30, id="nap"),  # wake 10-10 15:30
        _sleep("2026-10-10T22:30:00Z", "+02:00", 20, id="late-nap"),  # wake 10-11 00:30
        _sleep("2026-10-11T05:00:00Z", "+02:00", 400, id="next"),  # wake 10-11 07:00
    ]
    values, dropped = whoop.sleep_values(
        sleeps, fallback=BERLIN, first=dt.date(2026, 10, 10), last=dt.date(2026, 10, 11)
    )
    assert dropped == 0
    assert {v.date.isoformat(): v.value for v in values} == {
        "2026-10-10": 390.0,
        "2026-10-11": 420.0,
    }


def test_overlapping_duplicate_sleeps_above_a_day_drop_that_day() -> None:
    """Two re-scored copies of one long sleep that both stay in the collection sum above the
    1440-minute bound: the day is dropped (counted as skipped), never stored as 1600 min."""
    sleeps = [
        _sleep("2026-10-10T05:00:00Z", "+02:00", 800, id="a"),
        _sleep("2026-10-10T05:00:00Z", "+02:00", 800, id="b"),
    ]
    day = dt.date(2026, 10, 10)
    values, dropped = whoop.sleep_values(sleeps, fallback=BERLIN, first=day, last=day)
    assert (values, dropped) == ([], 1)


@pytest.mark.parametrize(
    "stages",
    [
        {"total_light_sleep_time_milli": -1},
        {"total_rem_sleep_time_milli": float("nan")},
        {"total_slow_wave_sleep_time_milli": float("inf")},
        {"total_light_sleep_time_milli": "3600000"},
        {"total_light_sleep_time_milli": True},
        {"total_light_sleep_time_milli": None},
    ],
)
def test_unreadable_sleep_stages_drop_the_sleep(stages: dict[str, Any]) -> None:
    record = _sleep("2026-10-10T05:00:00Z", "+02:00", 360)
    record["score"]["stage_summary"].update(stages)
    assert whoop.sleep_minutes(record) is None
    values, dropped = whoop.sleep_values(
        [record], fallback=BERLIN, first=dt.date(2026, 10, 10), last=dt.date(2026, 10, 10)
    )
    assert (values, dropped) == ([], 1)


def test_huge_but_finite_stages_overflow_to_a_dropped_day_not_inf() -> None:
    record = _sleep("2026-10-10T05:00:00Z", "+02:00", 360)
    for name in whoop.SLEEP_STAGE_FIELDS:
        record["score"]["stage_summary"][name] = 1e308
    day = dt.date(2026, 10, 10)
    values, dropped = whoop.sleep_values([record], fallback=BERLIN, first=day, last=day)
    assert values == [] and dropped == 1


# === WHOOP records: values, scores, sports ======================================================


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ({"average_heart_rate": float("nan")}, (None, 178.0, 1200.5)),
        ({"max_heart_rate": float("inf")}, (142.0, None, 1200.5)),
        ({"distance_meter": -0.1}, (142.0, 178.0, None)),
        ({"distance_meter": 1e308}, (142.0, 178.0, None)),
        ({"average_heart_rate": True}, (None, 178.0, 1200.5)),
        ({"average_heart_rate": "142"}, (None, 178.0, 1200.5)),
        ({"average_heart_rate": 19.999}, (None, 178.0, 1200.5)),
        ({"max_heart_rate": 250.0}, (142.0, 250.0, 1200.5)),
        ({"max_heart_rate": 250.001}, (142.0, None, 1200.5)),
        ({"distance_meter": 0}, (142.0, 178.0, 0.0)),
        ({"distance_meter": 1_000_000}, (142.0, 178.0, 1_000_000.0)),
    ],
)
def test_workout_values_outside_bounds_are_dropped_not_the_workout(
    score: dict[str, Any], expected: tuple[float | None, float | None, float | None]
) -> None:
    mapped = _map(_workout(score=score))
    assert mapped is not None
    assert (mapped.avg_hr, mapped.max_hr, mapped.distance_m) == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"score_state": "PENDING_SCORE"},
        {"score_state": "UNSCORABLE"},
        {"score_state": "scored"},
        {"score_state": None},
        {"score": None},
        {"score_state": "SCORED", "score": "n/a"},
        {"id": "ecfc6a15/../../x"},
        {"id": "a" * 65},
        {"id": 12345},
        {"start": "2026-10-09T15:00:00"},  # no timezone
        {"end": "2026-10-09T15:00:00.000Z"},  # zero length
        {"end": "2026-10-09T14:00:00.000Z"},  # ends before it starts
        {"end": "2026-10-10T15:00:00.001Z"},  # 24 h + 1 ms
        {"start": "2025-01-01T00:00:00.000Z", "end": "2025-01-01T01:00:00.000Z"},  # too old
        {"start": "2026-10-13T00:00:00.000Z", "end": "2026-10-13T01:00:00.000Z"},  # future
    ],
)
def test_workouts_that_cannot_be_kept_are_skipped(changes: dict[str, Any]) -> None:
    record = _workout()
    if "score" in changes and changes["score"] is None:
        del record["score"]
        changes = {k: v for k, v in changes.items() if k != "score"}
    record.update(changes)
    assert _map(record) is None


def test_a_workout_of_exactly_24_hours_is_kept_and_ids_are_lowercased() -> None:
    mapped = _map(
        _workout(id="ECFC6A15-4661-442F-A9A4-F160DD7AFAE8", end="2026-10-10T15:00:00.000Z")
    )
    assert mapped is not None
    assert mapped.source_key == "ecfc6a15-4661-442f-a9a4-f160dd7afae8"
    assert mapped.end - mapped.start == dt.timedelta(hours=24)


@pytest.mark.parametrize(
    ("sport", "expected"),
    [
        ("underwater basket weaving", "other"),
        ("", "other"),
        (None, "other"),
        (42, "other"),
        ("TENNIS", "tennis"),
        ("tennis", "tennis"),
    ],
)
def test_unknown_or_unreadable_sports_are_other(sport: Any, expected: str) -> None:
    mapped = _map(_workout(sport_name=sport))
    assert mapped is not None and mapped.workout_type == expected


@pytest.mark.parametrize(
    ("score", "kept"),
    [
        (
            {"resting_heart_rate": 50, "hrv_rmssd_milli": 65.04},
            {"resting_hr": 50, "hrv_rmssd": 65.0},
        ),
        ({"resting_heart_rate": float("nan"), "hrv_rmssd_milli": 65}, {"hrv_rmssd": 65.0}),
        ({"resting_heart_rate": 50, "hrv_rmssd_milli": 1e308}, {"resting_hr": 50}),
        ({"resting_heart_rate": -50, "hrv_rmssd_milli": -1}, {}),
        ({"resting_heart_rate": 19.9, "hrv_rmssd_milli": 0.94}, {}),  # 0.94 rounds to 0.9 < 1
        (
            {"resting_heart_rate": 200, "hrv_rmssd_milli": 500.04},
            {"resting_hr": 200, "hrv_rmssd": 500.0},
        ),
        ({}, {}),
    ],
)
def test_recovery_values_are_bounded_after_rounding(
    score: dict[str, Any], kept: dict[str, float]
) -> None:
    record = {"score_state": "SCORED", "score": score}
    values, dropped = whoop.recovery_values(record, dt.date(2026, 10, 10))
    assert {v.metric: v.value for v in values} == kept
    assert dropped == 2 - len(kept)


@pytest.mark.parametrize("state", ["PENDING_SCORE", "UNSCORABLE", None])
def test_a_recovery_that_is_not_scored_stores_nothing(state: str | None) -> None:
    record = {"score_state": state, "score": {"resting_heart_rate": 50, "hrv_rmssd_milli": 60}}
    assert whoop.recovery_values(record, dt.date(2026, 10, 10)) == ([], 1)


# === Garmin records ===========================================================================


def _activity(**changes: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "summaryId": "5001968355",
        "activityType": "TENNIS",
        "startTimeInSeconds": int(dt.datetime(2026, 10, 9, 15, tzinfo=dt.UTC).timestamp()),
        "durationInSeconds": 5400,
        "averageHeartRateInBeatsPerMinute": 142,
        "maxHeartRateInBeatsPerMinute": 178,
        "distanceInMeters": 0,
    }
    record.update(changes)
    return record


def _garmin(record: dict[str, Any]) -> Any:
    return garmin.map_activity(record, not_before=NOT_BEFORE, not_after=NOT_AFTER)


@pytest.mark.parametrize(
    "changes",
    [
        {"startTimeInSeconds": 1e20},
        {"startTimeInSeconds": -1e20},
        {"startTimeInSeconds": float("nan")},
        {"startTimeInSeconds": "1791561600"},
        {"startTimeInSeconds": True},
        {"startTimeInSeconds": -1},
        {"durationInSeconds": 0},
        {"durationInSeconds": -60},
        {"durationInSeconds": 86_400.001},
        {"durationInSeconds": float("inf")},
        {"durationInSeconds": 1e308},
        {"summaryId": "a/b"},
        {"summaryId": "a b"},
        {"summaryId": ""},
        {"summaryId": "x" * 65},
        {"summaryId": 5001968355},
        {"summaryId": "١٢"},
    ],
)
def test_garmin_activities_that_cannot_be_kept_are_skipped(changes: dict[str, Any]) -> None:
    assert _garmin(_activity(**changes)) is None


def test_a_garmin_activity_of_exactly_a_day_with_fractional_seconds_is_kept() -> None:
    mapped = _garmin(_activity(durationInSeconds=86_400, startTimeInSeconds=1_791_561_600.5))
    assert mapped is not None
    assert mapped.end - mapped.start == dt.timedelta(days=1)


@pytest.mark.parametrize(
    ("activity_type", "expected"),
    [("UNDERWATER_HOCKEY", "other"), ("", "other"), ("   ", "other"), (7, "other")],
)
def test_unknown_garmin_activity_types_are_other(activity_type: Any, expected: str) -> None:
    mapped = _garmin(_activity(activityType=activity_type))
    assert mapped is not None and mapped.workout_type == expected


@pytest.mark.parametrize(
    "calendar_date",
    [
        "2026-02-30",
        "2026-10-10T00:00:00",
        "10/10/2026",
        "２０２６-10-10",  # noqa: RUF001 (intentional look-alike) fullwidth digits
        "٢٠٢٦-10-10",  # Arabic-Indic digits
        20261010,
        None,
    ],
)
def test_unreadable_calendar_dates_are_skipped(calendar_date: Any) -> None:
    day = dt.date(2026, 10, 10)
    mapped = garmin.map_summaries(
        "dailies",
        [{"calendarDate": calendar_date, "restingHeartRateInBeatsPerMinute": 50}],
        not_before=NOT_BEFORE,
        not_after=NOT_AFTER,
        first=day - dt.timedelta(days=30),
        last=day,
    )
    assert (mapped.recovery, mapped.skipped) == ([], 1)


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ({"deepSleepDurationInSeconds": 3600, "lightSleepDurationInSeconds": 14400}, 300.0),
        (
            {
                "deepSleepDurationInSeconds": 3600,
                "lightSleepDurationInSeconds": 14400,
                "remSleepInSeconds": None,
            },
            300.0,
        ),
        (
            {
                "deepSleepDurationInSeconds": 3600,
                "lightSleepDurationInSeconds": 14400,
                "remSleepInSeconds": -1,
            },
            None,
        ),
        ({"deepSleepDurationInSeconds": 0, "lightSleepDurationInSeconds": 0}, None),  # 0 min
        ({"deepSleepDurationInSeconds": 3600}, None),  # light missing
        ({"deepSleepDurationInSeconds": 1e308, "lightSleepDurationInSeconds": 1e308}, None),
        ({"deepSleepDurationInSeconds": 50_000, "lightSleepDurationInSeconds": 40_000}, None),
    ],
)
def test_garmin_sleep_minutes_and_bounds(record: dict[str, Any], expected: float | None) -> None:
    day = dt.date(2026, 10, 10)
    mapped = garmin.map_summaries(
        "sleeps",
        [{"calendarDate": "2026-10-10", **record}],
        not_before=NOT_BEFORE,
        not_after=NOT_AFTER,
        first=day,
        last=day,
    )
    values = [v.value for v in mapped.recovery]
    assert values == ([expected] if expected is not None else [])
    assert all(math.isfinite(v) for v in values)


def test_within_one_delivery_the_last_summary_of_a_day_wins() -> None:
    day = dt.date(2026, 10, 10)
    mapped = garmin.map_summaries(
        "hrv",
        [
            {"calendarDate": "2026-10-10", "lastNightAvg": 60},
            {"calendarDate": "2026-10-10", "lastNightAvg": 9999},  # implausible: skipped
            {"calendarDate": "2026-10-10", "lastNightAvg": 64.04},
        ],
        not_before=NOT_BEFORE,
        not_after=NOT_AFTER,
        first=day,
        last=day,
    )
    assert [(v.metric, v.value) for v in mapped.recovery] == [("hrv_rmssd", 64.0)]
    assert mapped.skipped == 1


# === Garmin updates of a reviewed workout (API) ===============================================


def _push(client: TestClient, record: dict[str, Any]) -> None:
    body = {"activities": [{**record, "userId": GARMIN_USER}]}
    assert gh.post_notification(client, body).status_code == 200


def test_garmin_updates_refresh_unreviewed_workouts_only(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    ids = ["g-unreviewed", "g-ignored", "g-linked", "g-added"]
    start = int(dt.datetime(2026, 10, 9, 8, tzinfo=dt.UTC).timestamp())
    for index, key in enumerate(ids):
        _push(auth_client, _activity(summaryId=key, startTimeInSeconds=start + index * 7200))
    rows = {w.source_key: w for w in _rows(db_session, WearableWorkout)}
    assert set(rows) == set(ids)
    session = api_create_session(auth_client, session_date="2026-10-09", duration_min=90)
    assert auth_client.post(f"{WORKOUTS}/{rows['g-ignored'].id}/ignore").status_code == 200
    linked = auth_client.post(
        f"{WORKOUTS}/{rows['g-linked'].id}/link", json={"session_id": session["id"]}
    )
    assert linked.status_code == 200, linked.text
    added = auth_client.post(f"{WORKOUTS}/{rows['g-added'].id}/add", json={"session_rpe": 5})
    assert added.status_code == 200, added.text

    for index, key in enumerate(ids):
        _push(
            auth_client,
            _activity(
                summaryId=key,
                startTimeInSeconds=start + index * 7200 + 600,
                durationInSeconds=600,
                averageHeartRateInBeatsPerMinute=99,
                activityType="RUNNING",
            ),
        )
    after = {w.source_key: w for w in _rows(db_session, WearableWorkout)}
    assert (after["g-unreviewed"].avg_hr, after["g-unreviewed"].duration_min) == (99.0, 10.0)
    assert after["g-unreviewed"].workout_type == "running"
    for key, status in (("g-ignored", "ignored"), ("g-linked", "linked"), ("g-added", "added")):
        row = after[key]
        assert (row.status, row.avg_hr, row.duration_min, row.workout_type) == (
            status,
            142.0,
            90.0,
            "tennis",
        ), key


def test_a_garmin_activity_moving_across_local_midnight_moves_its_local_date(
    auth_client: TestClient,
    garmin_providers: ProviderRegistry,
    fake_garmin: FakeGarmin,
    clock: MutableClock,
    db_session: Session,
) -> None:
    """The athlete's profile timezone is UTC here; an unreviewed workout re-sent with another
    start takes the new local date (a reviewed one never moves)."""
    gh.connect(auth_client, fake_garmin, deliver=False)
    fake_garmin.drain()
    late = int(dt.datetime(2026, 10, 9, 23, 30, tzinfo=dt.UTC).timestamp())
    _push(auth_client, _activity(summaryId="g-move", startTimeInSeconds=late))
    [row] = _rows(db_session, WearableWorkout)
    assert row.local_date == dt.date(2026, 10, 9)
    _push(auth_client, _activity(summaryId="g-move", startTimeInSeconds=late + 3600))
    [row] = _rows(db_session, WearableWorkout)
    assert row.local_date == dt.date(2026, 10, 10)


# === Overlapping sleeps across providers and the source rule (API) ============================

TODAY = dt.date(2026, 10, 11)


def _store(db: Session, athlete_id: str, source_app: str, metric: str, days: list[int]) -> None:
    import uuid

    for offset in days:
        db.add(
            RecoveryMetricRow(
                athlete_id=uuid.UUID(athlete_id),
                metric=metric,
                date=TODAY - dt.timedelta(days=offset),
                value=400.0 + offset if source_app == "whoop" else 300.0 + offset,
                source_app=source_app,
                source="wearable",
                confidence=0.8,
            )
        )
    db.commit()


def _metric(client: TestClient, metric: str) -> dict[str, Any]:
    res = client.get(RECOVERY)
    assert res.status_code == 200, res.text
    [item] = [m for m in res.json()["metrics"] if m["metric"] == metric]
    return item


def test_overlapping_sleeps_from_two_providers_are_never_mixed_or_summed(
    auth_client: TestClient, clock: MutableClock, db_session: Session
) -> None:
    athlete = athlete_id_of(auth_client)
    _store(db_session, athlete, "whoop", "sleep_min", list(range(10)))
    _store(db_session, athlete, "garmin", "sleep_min", list(range(10)))  # the same nights
    sleep = _metric(auth_client, "sleep_min")
    assert sleep["source_app"] == "whoop" and sleep["selection_reason"] == "tie_break_order"
    assert sleep["other_sources"] == ["garmin"]
    assert {p["source_app"] for p in sleep["series"]} == {"whoop"}
    assert all(p["value"] >= 400 for p in sleep["series"])  # no garmin value, no sum
    assert sleep["summary"]["latest_value"] == 400.0


def test_switching_sources_mid_window_uses_the_one_with_more_days(
    auth_client: TestClient, clock: MutableClock, db_session: Session
) -> None:
    """WHOOP for the older 12 days of the window, Garmin for the newest 16: Garmin's series is
    used for every day (WHOOP's days are not spliced in), and its newest value is the latest."""
    athlete = athlete_id_of(auth_client)
    _store(db_session, athlete, "whoop", "sleep_min", list(range(16, 28)))
    _store(db_session, athlete, "garmin", "sleep_min", list(range(16)))
    sleep = _metric(auth_client, "sleep_min")
    assert (sleep["source_app"], sleep["selection_reason"]) == ("garmin", "most_days")
    assert {p["source_app"] for p in sleep["series"]} == {"garmin"}
    assert sleep["summary"]["latest_value"] == 300.0


def test_one_more_day_flips_the_selection(
    auth_client: TestClient, clock: MutableClock, db_session: Session
) -> None:
    athlete = athlete_id_of(auth_client)
    _store(db_session, athlete, "whoop", "hrv_rmssd", list(range(14)))
    _store(db_session, athlete, "garmin", "hrv_rmssd", list(range(14)))
    assert _metric(auth_client, "hrv_rmssd")["source_app"] == "whoop"  # tie: fixed order
    _store(db_session, athlete, "garmin", "hrv_rmssd", [20])
    assert _metric(auth_client, "hrv_rmssd")["source_app"] == "garmin"


def test_days_outside_the_28_day_window_and_future_days_do_not_count(
    auth_client: TestClient, clock: MutableClock, db_session: Session
) -> None:
    """A stale source (60 days of WHOOP that ended 30 days ago) loses to 2 recent Garmin days;
    future-dated values never count either."""
    athlete = athlete_id_of(auth_client)
    _store(db_session, athlete, "whoop", "resting_hr", list(range(28, 88)))
    _store(db_session, athlete, "whoop", "resting_hr", [-1, -2, -3])  # tomorrow and later
    _store(db_session, athlete, "garmin", "resting_hr", [0, 1])
    rhr = _metric(auth_client, "resting_hr")
    assert (rhr["source_app"], rhr["selection_reason"]) == ("garmin", "most_days")
    assert rhr["other_sources"] == ["whoop"]


def test_a_stale_source_with_more_days_in_the_window_still_wins(
    auth_client: TestClient, clock: MutableClock, db_session: Session
) -> None:
    """Per default 3 the rule counts days, not recency: 20 WHOOP days that stopped a week ago
    beat 5 fresh Garmin days (documented behaviour; recorded as a gap in the J6 report)."""
    athlete = athlete_id_of(auth_client)
    _store(db_session, athlete, "whoop", "resting_hr", list(range(7, 27)))
    _store(db_session, athlete, "garmin", "resting_hr", list(range(5)))
    rhr = _metric(auth_client, "resting_hr")
    assert (rhr["source_app"], rhr["selection_reason"]) == ("whoop", "most_days")
    assert {p["source_app"] for p in rhr["series"]} == {"whoop"}
