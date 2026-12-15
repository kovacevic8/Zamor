"""`/api/v1/wellness` (docs/API.md "Wellness", docs/DATA_MODEL.md "Phase 3"; AC3.3).

One check-in per athlete and day, four 1-7 ratings, an optional private note, and "vs your
usual" descriptors against the athlete's own 28 days before the date. Since the medical and
biomechanics review (2026-12-04, package H) a value is "above" / "below your usual" only at one
standard deviation or more from the mean with at least 14 logged days (it was +-0.5 from the
mean with 3); `sleep_hours` and the `comparison` object are in `test_health_log_wellness.py`.
Clocks are injected through `app.services.wellness.utcnow`; no test depends on the wall clock.
Athlete-scoped: 401 without a cookie, and another athlete's rows are invisible. The note is
never logged.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Athlete, WeeklyReport, WellnessCheckin
from app.schemas.wellness import WELLNESS_METRICS, WellnessIn
from app.services import reports as report_service
from app.services import wellness as wellness_service
from tests.conftest import (
    WELLNESS_URL,
    api_get_wellness,
    api_put_wellness,
    athlete_id_of,
    make_client,
    make_wellness,
    signup,
)

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
OUT_KEYS = {
    "date",
    "sleep_quality",
    "fatigue",
    "stress",
    "soreness",
    "sleep_hours",
    "note",
    "vs_usual",
    "comparison",
    "sleep",
    "baselines",
}
DAY = date(2026, 10, 10)
SECRET_NOTE = "XYZZY-6160 pickled kumquat slept badly"
D = timedelta


def _count(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(WellnessCheckin)) or 0)


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """`clock[0]` is the wellness service's "now" (UTC); replace it to move time."""
    holder = [datetime(2026, 10, 10, 12, 0, tzinfo=UTC)]
    monkeypatch.setattr("app.services.wellness.utcnow", lambda: holder[0])
    return holder


# --- pure baseline functions ---------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    date: date
    sleep_quality: int = 4
    fatigue: int = 4
    stress: int = 4
    soreness: int = 4


def test_baseline_needs_three_logged_days() -> None:
    assert wellness_service.baseline([], "sleep_quality") == (None, 0)
    two = [Entry(DAY - D(days=1), sleep_quality=6), Entry(DAY - D(days=2), sleep_quality=2)]
    assert wellness_service.baseline(two, "sleep_quality") == (None, 2)
    three = [*two, Entry(DAY - D(days=5), sleep_quality=4)]
    assert wellness_service.baseline(three, "sleep_quality") == (4.0, 3)
    assert wellness_service.baseline(three, "fatigue") == (4.0, 3)


def test_baseline_window_excludes_the_date_itself_and_anything_older_than_28_days() -> None:
    entries = [
        Entry(DAY),  # the day itself: excluded
        Entry(DAY - D(days=1)),  # in
        Entry(DAY - D(days=28)),  # 28 days before: in (the window is 28 days long)
        Entry(DAY - D(days=29)),  # out
        Entry(DAY + D(days=1)),  # later: out
    ]
    window = wellness_service.baseline_window(entries, DAY)
    assert [entry.date for entry in window] == [DAY - D(days=1), DAY - D(days=28)]
    assert wellness_service.baseline_window(entries, date.min) == []  # no overflow near the start


EXACT_SD_2 = [8.0, 0.0, 6.0, 2.0, 6.0, 2.0, 5.0, 3.0, 5.0, 3.0, 4.0, 4.0, 4.0, 4.0]
SEVEN_3_SEVEN_5 = [3.0] * 7 + [5.0] * 7  # mean 4, sample SD sqrt(14 / 13) = 1.0377


@pytest.mark.parametrize(
    ("value", "usual", "expected"),
    [
        # Changed by the review: fewer than 14 logged days -> no descriptor at all.
        (4, [], None),
        (7, [4.0] * 13, None),
        # 14 days, mean 4, SD 1.0377: "above" / "below" only at one SD or more.
        (4, SEVEN_3_SEVEN_5, "about your usual"),
        (5, SEVEN_3_SEVEN_5, "about your usual"),  # 1.0 away: inside one SD
        (3, SEVEN_3_SEVEN_5, "about your usual"),
        (6, SEVEN_3_SEVEN_5, "above your usual"),
        (2, SEVEN_3_SEVEN_5, "below your usual"),
        # week means (floats) from the weekly narrative facts, same rule
        (5.03, SEVEN_3_SEVEN_5, "about your usual"),
        (5.04, SEVEN_3_SEVEN_5, "above your usual"),
        (2.96, SEVEN_3_SEVEN_5, "below your usual"),
        # A standard deviation of 0: any different value counts, the same value does not.
        (4, [4.0] * 14, "about your usual"),
        (5, [4.0] * 14, "above your usual"),
        (3.9, [4.0] * 14, "below your usual"),
        # Exactly one SD away counts. 14 values with mean 4 and squared deviations summing to
        # 52 (16 + 16 + 4 * 4 + 1 * 4): sample SD sqrt(52 / 13) = 2 exactly.
        (6, EXACT_SD_2, "above your usual"),
        (2, EXACT_SD_2, "below your usual"),
        (5.9, EXACT_SD_2, "about your usual"),
    ],
)
def test_describe_vs_usual(value: float, usual: list[float], expected: str | None) -> None:
    assert wellness_service.describe_vs_usual(value, usual) == expected


# --- upsert -----------------------------------------------------------------------------------


def test_put_creates_then_updates_the_same_day_as_one_row(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    res = api_put_wellness(auth_client, DAY, note="  tired  ")
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == OUT_KEYS
    assert body["date"] == "2026-10-10"
    assert (body["sleep_quality"], body["fatigue"], body["stress"], body["soreness"]) == (
        5,
        3,
        2,
        4,
    )
    assert body["note"] == "tired"
    assert body["vs_usual"] == dict.fromkeys(WELLNESS_METRICS)  # no history yet
    assert body["baselines"] == [
        {"metric": metric, "mean_28d": None, "days_logged": 0, "sd_28d": None}
        for metric in WELLNESS_METRICS
    ]
    assert _count(db_session) == 1

    res = api_put_wellness(auth_client, DAY, sleep_quality=1, fatigue=7, note=None)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["sleep_quality"], body["fatigue"], body["note"]) == (1, 7, None)
    assert _count(db_session) == 1
    (row,) = db_session.scalars(select(WellnessCheckin)).all()
    assert str(row.athlete_id) == athlete_id_of(auth_client)
    assert (row.date, row.sleep_quality, row.fatigue, row.note) == (DAY, 1, 7, None)


@pytest.mark.parametrize("metric", WELLNESS_METRICS)
@pytest.mark.parametrize("value", [0, 8, -1, 3.5, "five", None])
def test_ratings_outside_1_to_7_are_422(
    auth_client: TestClient, db_session: Session, clock: list[datetime], metric: str, value: Any
) -> None:
    res = api_put_wellness(auth_client, DAY, **{metric: value})
    assert res.status_code == 422, res.text
    detail = res.json()["detail"]
    assert isinstance(detail, list)
    assert detail[0]["loc"] == ["body", metric]
    assert _count(db_session) == 0


@pytest.mark.parametrize("value", [1, 7])
def test_ratings_at_the_bounds_are_accepted(
    auth_client: TestClient, clock: list[datetime], value: int
) -> None:
    res = api_put_wellness(auth_client, DAY, **dict.fromkeys(WELLNESS_METRICS, value))
    assert res.status_code == 200, res.text
    assert all(res.json()[metric] == value for metric in WELLNESS_METRICS)


def test_note_501_is_422_and_500_is_accepted_and_blank_is_null(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    assert api_put_wellness(auth_client, DAY, note="n" * 501).status_code == 422
    res = api_put_wellness(auth_client, DAY, note="n" * 500)
    assert res.status_code == 200, res.text
    assert res.json()["note"] == "n" * 500
    assert api_put_wellness(auth_client, DAY, note="   ").json()["note"] is None
    assert api_put_wellness(auth_client, DAY).json()["note"] is None


def test_missing_metric_or_unknown_key_is_422(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    body = make_wellness()
    del body["stress"]
    assert auth_client.put(f"{WELLNESS_URL}/{DAY}", json=body).status_code == 422
    assert auth_client.put(f"{WELLNESS_URL}/{DAY}", json=make_wellness(mood=5)).status_code == 422
    assert auth_client.put(f"{WELLNESS_URL}/not-a-date", json=make_wellness()).status_code == 422


def test_future_date_is_422_in_the_athletes_timezone(
    fastapi_app: FastAPI, db_session: Session, clock: list[datetime]
) -> None:
    """At 23:30Z on 2026-10-10 it is already 2026-10-11 in Auckland: that day is "today" for
    an Auckland athlete (accepted) and tomorrow for a UTC athlete (422); 2026-10-12 is in the
    future for both."""
    clock[0] = datetime(2026, 10, 10, 23, 30, tzinfo=UTC)
    with make_client(fastapi_app) as auckland, make_client(fastapi_app) as utc:
        assert (
            signup(auckland, email="nz@example.com", timezone="Pacific/Auckland").status_code == 201
        )
        assert signup(utc, email="utc@example.com", timezone="UTC").status_code == 201

        assert api_put_wellness(auckland, "2026-10-11").status_code == 200
        res = api_put_wellness(utc, "2026-10-11")
        assert res.status_code == 422, res.text
        assert res.json()["detail"] == {
            "code": "date_in_future",
            "message": "That date hasn't happened yet.",
        }
        assert api_put_wellness(utc, "2026-10-10").status_code == 200
        for client in (auckland, utc):
            assert api_put_wellness(client, "2026-10-12").status_code == 422
        assert api_put_wellness(auckland, "2020-01-01").status_code == 200  # the past is fine
    assert _count(db_session) == 3


# --- vs_usual and baselines ----------------------------------------------------------------------


def _log_days(client: TestClient, values: dict[date, int], metric: str = "sleep_quality") -> None:
    for day, value in values.items():
        assert api_put_wellness(client, day, **{metric: value}).status_code == 200


def test_vs_usual_is_null_under_14_prior_days_then_needs_one_standard_deviation(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """Changed by the review (was: 3 prior days, +-0.5 from the mean). Hand-computed: sleep 3
    on seven prior days and 5 on seven -> mean 4.0, sample SD sqrt(14 / 13) = 1.04. Today's 4
    and 5 are "about" (5 is 1.0 away, inside one SD), 6 is "above", 2 is "below". The window
    excludes today and anything older than 28 days. The mean alone still shows from 3 days."""
    _log_days(auth_client, {DAY - D(days=1): 6, DAY - D(days=2): 2})
    res = api_put_wellness(auth_client, DAY, sleep_quality=5)
    assert res.json()["vs_usual"]["sleep_quality"] is None  # only 2 prior days
    assert res.json()["baselines"][0] == {
        "metric": "sleep_quality",
        "mean_28d": None,
        "days_logged": 2,
        "sd_28d": None,
    }
    _log_days(auth_client, {DAY - D(days=3): 4})
    body = api_put_wellness(auth_client, DAY, sleep_quality=7).json()
    assert body["baselines"][0] == {
        "metric": "sleep_quality",
        "mean_28d": 4.0,
        "days_logged": 3,
        "sd_28d": None,
    }
    assert body["vs_usual"]["sleep_quality"] is None  # 3 days: a mean, but no descriptor yet

    # 13 prior days: still nothing, however far from the mean today's value is.
    _log_days(auth_client, {DAY - D(days=i): 3 if i % 2 else 5 for i in range(1, 14)})
    body = api_put_wellness(auth_client, DAY, sleep_quality=7).json()
    assert body["baselines"][0]["days_logged"] == 13
    assert body["vs_usual"] == dict.fromkeys(WELLNESS_METRICS)

    # The 14th prior day: seven 3s (odd days 1..13) and seven 5s (even days 2..14).
    _log_days(auth_client, {DAY - D(days=14): 5})
    for value, expected in (
        (4, "about your usual"),
        (5, "about your usual"),
        (3, "about your usual"),
        (6, "above your usual"),
        (2, "below your usual"),
    ):
        body = api_put_wellness(auth_client, DAY, sleep_quality=value).json()
        assert body["vs_usual"]["sleep_quality"] == expected, value
        assert body["baselines"][0] == {
            "metric": "sleep_quality",
            "mean_28d": 4.0,
            "days_logged": 14,
            "sd_28d": 1.04,
        }
        # The other metrics were logged at the default 3/2/4 on every prior day: SD 0.
        assert body["vs_usual"]["fatigue"] == "about your usual"
        assert body["baselines"][1] == {
            "metric": "fatigue",
            "mean_28d": 3.0,
            "days_logged": 14,
            "sd_28d": 0.0,
        }
    # With a standard deviation of 0 any different value counts.
    body = api_put_wellness(auth_client, DAY, fatigue=4, stress=1).json()
    assert body["vs_usual"]["fatigue"] == "above your usual"
    assert body["vs_usual"]["stress"] == "below your usual"

    # A 29-day-old value (sleep 7) is outside the window; a 28-day-old one (sleep 1) is inside:
    # the mean becomes (7 * 3 + 7 * 5 + 1) / 15 = 3.8.
    _log_days(auth_client, {DAY - D(days=29): 7})
    body = api_put_wellness(auth_client, DAY, sleep_quality=4).json()
    assert body["baselines"][0]["mean_28d"] == 4.0 and body["baselines"][0]["days_logged"] == 14
    _log_days(auth_client, {DAY - D(days=28): 1})
    body = api_put_wellness(auth_client, DAY, sleep_quality=4).json()
    assert body["baselines"][0]["mean_28d"] == 3.8 and body["baselines"][0]["days_logged"] == 15
    # Today's own value never feeds its baseline (logging 1 today leaves the mean at 3.8).
    body = api_put_wellness(auth_client, DAY, sleep_quality=1).json()
    assert body["baselines"][0]["mean_28d"] == 3.8
    assert body["vs_usual"]["sleep_quality"] == "below your usual"


def test_mean_is_rounded_to_two_decimals_and_compared_unrounded(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    """14 prior days: 4 once and 5 thirteen times -> mean 4.928.., SD 0.267... Today's 5 is
    0.07 from the unrounded mean (inside one SD: "about"); against the rounded 4.93 it would
    be the same, so the 4 is the telling case: 0.93 away, "below"."""
    _log_days(auth_client, {DAY - D(days=i): 5 for i in range(2, 15)} | {DAY - D(days=1): 4})
    body = api_put_wellness(auth_client, DAY, sleep_quality=5).json()
    assert body["baselines"][0]["mean_28d"] == 4.93
    assert body["baselines"][0]["sd_28d"] == 0.27
    assert body["vs_usual"]["sleep_quality"] == "about your usual"
    body = api_put_wellness(auth_client, DAY, sleep_quality=4).json()
    assert body["vs_usual"]["sleep_quality"] == "below your usual"


def test_vs_usual_only_uses_the_callers_history(
    auth_client: TestClient, other_client: TestClient, clock: list[datetime]
) -> None:
    _log_days(other_client, {DAY - D(days=i): 7 for i in (1, 2, 3)})
    body = api_put_wellness(auth_client, DAY, sleep_quality=1).json()
    assert body["vs_usual"]["sleep_quality"] is None
    assert body["baselines"][0]["days_logged"] == 0


# --- range ----------------------------------------------------------------------------------------


def test_range_returns_items_in_date_order_with_baselines_as_of_end(
    auth_client: TestClient, clock: list[datetime]
) -> None:
    start, end = DAY - D(days=9), DAY
    _log_days(auth_client, {DAY - D(days=i): 2 for i in (12, 11, 10)})  # before start, in window
    _log_days(auth_client, {DAY - D(days=5): 6, DAY - D(days=1): 5, DAY - D(days=8): 2})
    res = api_get_wellness(auth_client, start, end)
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"items", "baselines", "sleep", "start", "end"}
    assert (body["start"], body["end"]) == (start.isoformat(), end.isoformat())
    assert [item["date"] for item in body["items"]] == [
        (DAY - D(days=8)).isoformat(),
        (DAY - D(days=5)).isoformat(),
        (DAY - D(days=1)).isoformat(),
    ]
    assert all(set(item) == OUT_KEYS for item in body["items"])
    # Each item's baseline is its own prior 28 days: day -8 sees 2, 2, 2; day -5 sees four 2s;
    # day -1 (5) sees mean (2*4 + 6) / 5 = 2.8. Changed by the review: with fewer than 14
    # logged days no item is called above or below its usual (they were with 3).
    assert [item["vs_usual"]["sleep_quality"] for item in body["items"]] == [None, None, None]
    assert [item["baselines"][0]["mean_28d"] for item in body["items"]] == [2.0, 2.0, 2.8]
    assert body["items"][2]["baselines"][0] == {
        "metric": "sleep_quality",
        "mean_28d": 2.8,
        "days_logged": 5,
        "sd_28d": None,
    }
    # The range baselines are as of `end` (the 28 days before it, excluding it): 6 days,
    # sleep 2, 2, 2, 2, 6, 5 -> 19 / 6.
    (sleep,) = [b for b in body["baselines"] if b["metric"] == "sleep_quality"]
    assert sleep == {
        "metric": "sleep_quality",
        "mean_28d": round(19 / 6, 2),
        "days_logged": 6,
        "sd_28d": None,
    }
    assert [b["metric"] for b in body["baselines"]] == list(WELLNESS_METRICS)


def test_range_bounds(auth_client: TestClient) -> None:
    ok = api_get_wellness(auth_client, DAY - D(days=90), DAY)
    assert ok.status_code == 200, ok.text
    assert ok.json()["items"] == []
    assert api_get_wellness(auth_client, DAY, DAY).status_code == 200

    too_long = api_get_wellness(auth_client, DAY - D(days=91), DAY)
    assert too_long.status_code == 422, too_long.text
    assert too_long.json()["detail"]["code"] == "invalid_range"
    backwards = api_get_wellness(auth_client, DAY, DAY - D(days=1))
    assert backwards.status_code == 422
    assert backwards.json()["detail"] == {
        "code": "invalid_range",
        "message": "The date range must run forwards and cover at most 90 days.",
    }
    assert auth_client.get(WELLNESS_URL).status_code == 422  # start and end are required
    assert auth_client.get(WELLNESS_URL, params={"start": str(DAY)}).status_code == 422
    assert api_get_wellness(auth_client, "nope", DAY).status_code == 422
    assert api_get_wellness(auth_client, "0001-01-01", "0001-01-05").status_code == 200


def test_range_is_empty_when_the_history_is_someone_elses(
    auth_client: TestClient, other_client: TestClient, clock: list[datetime]
) -> None:
    _log_days(other_client, {DAY: 7})
    body = api_get_wellness(auth_client, DAY - D(days=7), DAY).json()
    assert body["items"] == []
    assert all(b["days_logged"] == 0 and b["mean_28d"] is None for b in body["baselines"])


# --- delete -------------------------------------------------------------------------------------


def test_delete_is_204_then_404(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    assert api_put_wellness(auth_client, DAY).status_code == 200
    res = auth_client.delete(f"{WELLNESS_URL}/{DAY}")
    assert res.status_code == 204
    assert res.content == b""
    assert _count(db_session) == 0
    res = auth_client.delete(f"{WELLNESS_URL}/{DAY}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert auth_client.delete(f"{WELLNESS_URL}/not-a-date").status_code == 422


def test_upsert_that_loses_the_insert_race_updates_the_winning_row(
    auth_client: TestClient,
    db_session: Session,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A concurrent PUT inserts the day's row between our lookup and our commit: the unique
    (athlete_id, date) raises IntegrityError, and the service rolls back, re-selects and
    updates that row instead of answering 500."""
    assert api_put_wellness(auth_client, DAY, fatigue=2).status_code == 200  # the "winner"
    athlete = db_session.get(Athlete, uuid.UUID(athlete_id_of(auth_client)))
    assert athlete is not None
    real_owned = wellness_service._owned
    calls = {"n": 0}

    def owned_misses_once(db: Session, who: Athlete, day: date) -> WellnessCheckin | None:
        calls["n"] += 1
        return None if calls["n"] == 1 else real_owned(db, who, day)

    monkeypatch.setattr(wellness_service, "_owned", owned_misses_once)
    out = wellness_service.upsert(
        db_session, athlete, DAY, WellnessIn.model_validate(make_wellness(fatigue=6, note="x"))
    )
    assert calls["n"] == 2  # the miss, then the re-select after the rollback
    assert out.fatigue == 6 and out.note == "x"
    assert _count(db_session) == 1
    [row] = db_session.scalars(select(WellnessCheckin)).all()
    assert row.fatigue == 6 and row.note == "x"


def _report_row(athlete_id: uuid.UUID, week_start: date) -> WeeklyReport:
    return WeeklyReport(
        athlete_id=athlete_id,
        week_start=week_start,
        inputs_hash="0" * 64,
        content={},
        model="stub",
        prompt_version="1.1.0",
        status="ok",
    )


def test_delete_drops_every_stored_weekly_report_whose_week_or_baseline_contains_the_date(
    auth_client: TestClient, other_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    assert api_put_wellness(auth_client, DAY).status_code == 200
    mine = uuid.UUID(athlete_id_of(auth_client))
    theirs = uuid.UUID(athlete_id_of(other_client))
    # week_start = DAY + offset: -6..0 contain DAY; 1..28 have DAY in their 28-day baseline
    offsets = (-7, -6, -3, 0, 1, 28, 29)
    db_session.add_all([_report_row(mine, DAY + timedelta(days=o)) for o in offsets])
    db_session.add(_report_row(theirs, DAY))  # another athlete's week: untouched
    db_session.commit()

    assert wellness_service.REPORT_WEEK_DAYS == report_service.WEEK_DAYS
    assert wellness_service.BASELINE_DAYS == 28
    assert auth_client.delete(f"{WELLNESS_URL}/{DAY}").status_code == 204
    db_session.expire_all()
    left = {(r.athlete_id, r.week_start) for r in db_session.scalars(select(WeeklyReport))}
    assert left == {
        (mine, DAY - timedelta(days=7)),
        (mine, DAY + timedelta(days=29)),
        (theirs, DAY),
    }


def test_a_404_delete_keeps_the_reports(
    auth_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    mine = uuid.UUID(athlete_id_of(auth_client))
    db_session.add(_report_row(mine, DAY))
    db_session.commit()
    assert auth_client.delete(f"{WELLNESS_URL}/{DAY}").status_code == 404
    db_session.expire_all()
    assert len(db_session.scalars(select(WeeklyReport)).all()) == 1


# --- authorization -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "params", "body"),
    [
        ("PUT", f"{WELLNESS_URL}/2026-10-10", {}, make_wellness()),
        ("PUT", f"{WELLNESS_URL}/2026-10-10", {}, {"sleep_quality": 99}),  # 401 before 422
        ("PUT", f"{WELLNESS_URL}/not-a-date", {}, make_wellness()),  # 401 before 422
        ("GET", WELLNESS_URL, {"start": "2026-10-01", "end": "2026-10-10"}, None),
        ("GET", WELLNESS_URL, {}, None),  # 401 before the missing-params 422
        ("DELETE", f"{WELLNESS_URL}/2026-10-10", {}, None),
    ],
)
def test_401_without_cookie(
    client: TestClient,
    method: str,
    path: str,
    params: dict[str, str],
    body: dict[str, Any] | None,
) -> None:
    res = client.request(method, path, params=params, json=body)
    assert res.status_code == 401, res.text
    assert res.json() == NOT_AUTHENTICATED


def test_checkins_are_scoped_to_the_owner(
    auth_client: TestClient, other_client: TestClient, db_session: Session, clock: list[datetime]
) -> None:
    """The authz matrix: another athlete cannot read, overwrite or delete a check-in; the same
    day for two athletes is two rows."""
    assert api_put_wellness(auth_client, DAY, note=SECRET_NOTE).status_code == 200
    assert api_get_wellness(other_client, DAY, DAY).json()["items"] == []
    res = other_client.delete(f"{WELLNESS_URL}/{DAY}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert _count(db_session) == 1

    assert api_put_wellness(other_client, DAY, sleep_quality=1).status_code == 200
    assert _count(db_session) == 2
    mine = api_get_wellness(auth_client, DAY, DAY).json()["items"]
    assert [(i["sleep_quality"], i["note"]) for i in mine] == [(5, SECRET_NOTE)]
    theirs = api_get_wellness(other_client, DAY, DAY).json()["items"]
    assert [(i["sleep_quality"], i["note"]) for i in theirs] == [(1, None)]
    assert (
        SECRET_NOTE
        not in other_client.get(WELLNESS_URL, params={"start": str(DAY), "end": str(DAY)}).text
    )


def test_minor_checkins_are_scoped_the_same_way(
    fastapi_app: FastAPI, other_client: TestClient, clock: list[datetime]
) -> None:
    """A 13-17 year-old's check-ins are visible to nobody else either (no guardian feature
    exists yet; docs/SAFETY_AND_LANGUAGE.md "Minors")."""
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", date_of_birth="2011-06-01")
        assert res.status_code == 201 and res.json()["athlete"]["is_minor"] is True
        assert api_put_wellness(minor, DAY, note=SECRET_NOTE).status_code == 200
        assert api_get_wellness(other_client, DAY - D(days=30), DAY).json()["items"] == []
        assert other_client.delete(f"{WELLNESS_URL}/{DAY}").status_code == 404
        assert api_get_wellness(minor, DAY, DAY).json()["items"][0]["note"] == SECRET_NOTE


# --- logging --------------------------------------------------------------------------------------


def test_logs_never_contain_the_note_or_the_ratings_text(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture, clock: list[datetime]
) -> None:
    with caplog.at_level(logging.DEBUG):
        assert api_put_wellness(auth_client, DAY, note=SECRET_NOTE).status_code == 200
        assert (
            api_put_wellness(auth_client, DAY, note=SECRET_NOTE, sleep_quality=1).status_code == 200
        )
        assert api_get_wellness(auth_client, DAY - D(days=7), DAY).status_code == 200
        assert auth_client.delete(f"{WELLNESS_URL}/{DAY}").status_code == 204
        assert api_put_wellness(auth_client, DAY, note="n" * 501).status_code == 422
        assert api_put_wellness(auth_client, "2999-01-01", note=SECRET_NOTE).status_code == 422
    assert any("wellness checkin created" in r.getMessage() for r in caplog.records)
    assert any("wellness checkin updated" in r.getMessage() for r in caplog.records)
    assert any("wellness checkin deleted" in r.getMessage() for r in caplog.records)
    assert any("wellness range" in r.getMessage() for r in caplog.records)
    assert SECRET_NOTE not in caplog.text
    assert "kumquat" not in caplog.text
    assert "n" * 501 not in caplog.text


def test_openapi_documents_the_wellness_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    put = spec["paths"][f"{WELLNESS_URL}/{{date}}"]["put"]
    assert put["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/WellnessOut"
    )
    assert {"401", "422"} <= set(put["responses"])
    get = spec["paths"][WELLNESS_URL]["get"]
    assert {p["name"] for p in get["parameters"] if p["required"]} == {"start", "end"}
    assert get["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/WellnessRangeResponse"
    )
    assert "204" in spec["paths"][f"{WELLNESS_URL}/{{date}}"]["delete"]["responses"]
    schema = spec["components"]["schemas"]["WellnessIn"]["properties"]
    for metric in WELLNESS_METRICS:
        assert (schema[metric]["minimum"], schema[metric]["maximum"]) == (1, 7)
    assert spec["components"]["schemas"]["WellnessIn"]["additionalProperties"] is False
