"""Phase 6 T4, AC6.3 (recovery) and AC6.5 (analyses) at the API.

Recovery: resting HR, HRV and sleep against the athlete's own 28-day baseline, with source and
confidence, fixed descriptive copy that passes the safety checker, owner-only (no shared read,
no grant category, no wearable field in any shared payload). Analyses: the engine catalogue with
n and a minimum sample, fixed non-causal wording, deterministic, owner-only.
"""

import datetime as dt
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.sharing import DataCategory
from app.db.models import RecoveryMetricRow
from app.safety.language import find_violations
from tests.conftest import collect_keys, collect_strings
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    ASSOCIATIONS,
    NOW,
    RECOVERY,
    WORKOUTS,
    berlin,
    clock,
    create_session,
    fixture_bytes,
    imported,
    only_workouts,
    post_batch,
    settings_box,
    upload_dir,
    world,
)
from tests.test_permissions import ENDPOINTS, Person, World, shared_get

TODAY = dt.date(2026, 10, 11)
WEARABLE_KEYS = {
    "avg_hr",
    "max_hr",
    "distance_m",
    "energy_kcal",
    "workout_type",
    "source_app",
    "source_key",
    "linked_session_id",
    "created_session_id",
    "resting_hr",
    "hrv_sdnn",
    "sleep_min",
}


def _days(metric: str, values: list[float], last: dt.date = TODAY) -> list[dict[str, Any]]:
    first = last - dt.timedelta(days=len(values) - 1)
    return [
        {"metric": metric, "date": (first + dt.timedelta(days=i)).isoformat(), "value": v}
        for i, v in enumerate(values)
    ]


def _collect_numbers(node: Any, out: list[float]) -> None:
    if isinstance(node, dict):
        for value in node.values():
            _collect_numbers(value, out)
    elif isinstance(node, list):
        for value in node:
            _collect_numbers(value, out)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        out.append(float(node))


def _metric(body: dict[str, Any], metric: str) -> dict[str, Any]:
    (item,) = [m for m in body["metrics"] if m["metric"] == metric]
    return item


# --- recovery (AC6.3) -------------------------------------------------------------------------


def test_recovery_summaries_against_the_own_28_day_baseline(world: World) -> None:
    ana = berlin(world)
    # 14 baseline days, then the 7 days ending today. Changed 2026-12-04 (impl spec E6): the
    # headline is the 7-day mean against the 10th-90th percentile of the 28 days before it,
    # no longer the latest value against the 25th-75th percentile.
    baseline = [50, 52, 51, 53, 50, 52, 51, 53, 50, 52, 51, 53, 50, 52]
    last_week = [60, 62, 58, 61, 59, 60, 60]  # 420 / 7 = 60
    resting = [*baseline, *last_week]
    assert post_batch(ana, recovery=_days("resting_hr", resting)).status_code == 201
    assert post_batch(ana, recovery=_days("hrv_sdnn", [55, 60, 58])).status_code == 201
    res = ana.client.get(RECOVERY)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["today"] == TODAY.isoformat()
    # Integrations J1: the engine's metrics now include HRV (RMSSD), kept apart from SDNN.
    assert [m["metric"] for m in body["metrics"]] == [
        "resting_hr",
        "hrv_sdnn",
        "hrv_rmssd",
        "sleep_min",
    ]

    rhr = _metric(body, "resting_hr")["summary"]
    assert rhr["latest_value"] == 60 and rhr["latest_date"] == TODAY.isoformat()
    assert rhr["week_mean"] == 60 and rhr["week_n"] == 7 and rhr["min_week_n"] == 3
    assert rhr["as_of"] == TODAY.isoformat()
    assert rhr["week_start"] == (TODAY - dt.timedelta(days=6)).isoformat()
    assert rhr["baseline_end"] == (TODAY - dt.timedelta(days=7)).isoformat()
    assert rhr["baseline_start"] == (TODAY - dt.timedelta(days=34)).isoformat()
    assert rhr["n"] == 14 and rhr["descriptor"] == "above_usual"
    # sorted baseline: 50 x4, 51 x3, 52 x4, 53 x3. Median h = 6.5 -> (51 + 52) / 2 = 51.5;
    # 10th percentile h = 1.3 -> 50; 90th h = 11.7 -> 53.
    assert rhr["baseline_median"] == 51.5
    assert (rhr["usual_low"], rhr["usual_high"]) == (50, 53)
    assert rhr["difference"] == 8.5
    assert rhr["range_label"] == "the range most of your last 28 days fell in"
    assert rhr["precision"] == "standard" and rhr["count_unit"] == "nights"
    assert rhr["source"] == "wearable"
    assert rhr["confidence"] == pytest.approx(0.9)  # min(0.9) x min(1, 14 / 14)
    assert rhr["label"] == "Measured"
    assert rhr["sentence"] == (
        "Over the 7 days to 11 Oct 2026 your resting heart rate averaged 60 bpm (from 7 "
        "nights), above the range most of your last 28 days fell in (50 bpm to 53 bpm)."
    )

    hrv = _metric(body, "hrv_sdnn")["summary"]
    assert hrv["descriptor"] == "not_enough_data" and hrv["baseline_median"] is None
    assert hrv["week_n"] == 3 and hrv["week_mean"] == pytest.approx(173 / 3) and hrv["n"] == 0
    assert hrv["confidence"] == pytest.approx(0.8)  # not enough data: the week's lowest
    # HRV recorded as SDNN is marked less precise, and counted in days
    assert hrv["precision"] == "lower" and hrv["count_unit"] == "days"

    sleep = _metric(body, "sleep_min")
    assert sleep["summary"]["latest_value"] is None and sleep["series"] == []
    assert sleep["summary"]["sentence"] == "No sleep duration values have been imported yet."

    series = _metric(body, "resting_hr")["series"]
    assert len(series) == 21 and series[-1] == {
        "date": TODAY.isoformat(),
        "value": 60.0,
        "source_app": "apple_health",
    }
    texts: list[tuple[str, str]] = []
    collect_strings(body, texts)
    for path, text in texts:
        assert find_violations(text) == [], path


def test_recovery_series_is_the_last_28_days_one_value_per_date(world: World) -> None:
    ana = berlin(world)
    post_batch(ana, recovery=_days("sleep_min", [400.0] * 40))
    post_batch(ana, recovery=_days("sleep_min", [300.0] * 3), source_app="health_connect")
    series = _metric(ana.client.get(RECOVERY).json(), "sleep_min")["series"]
    assert len(series) == 28
    assert series[0]["date"] == (TODAY - dt.timedelta(days=27)).isoformat()
    assert {p["source_app"] for p in series} == {"apple_health"}  # preferred source per date
    assert {p["value"] for p in series} == {400.0}


def test_fixture_import_feeds_the_recovery_view(world: World) -> None:
    ana = berlin(world)
    imported(ana, fixture_bytes())
    body = ana.client.get(RECOVERY).json()
    sleep = _metric(body, "sleep_min")["summary"]
    assert sleep["latest_date"] == "2026-10-10" and sleep["latest_value"] == 440.0
    # Two nights in the 7 days ending today (11 Oct): no 7-day average (2026-12-04, E6).
    assert sleep["descriptor"] == "not_enough_nights"
    assert sleep["week_n"] == 2 and sleep["week_mean"] is None
    assert sleep["sentence"] == (
        "Not enough nights this week for a 7-day average of your sleep duration: 2 of the 7 "
        "days to 11 Oct 2026 have a value; it needs at least 3."
    )
    assert sleep["confidence"] == pytest.approx(0.8)  # no average: the latest value's
    assert sleep["source"] == "wearable"


def test_delete_recovery_by_source_app(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    post_batch(ana, recovery=_days("resting_hr", [50, 51]))
    post_batch(ana, recovery=_days("resting_hr", [55]), source_app="health_connect")
    post_batch(bo, recovery=_days("resting_hr", [60]))
    assert ana.client.delete(RECOVERY, params={"source_app": "health_connect"}).status_code == 204
    with session_factory() as db:
        rows = [(r.athlete_id, r.source_app) for r in db.scalars(select(RecoveryMetricRow))]
    assert sorted(app for _, app in rows) == ["apple_health", "apple_health", "apple_health"]
    assert ana.client.delete(RECOVERY).status_code == 204
    with session_factory() as db:
        assert len(db.scalars(select(RecoveryMetricRow)).all()) == 1  # Bo's row stays
    assert ana.client.delete(RECOVERY, params={"source_app": "fitbit"}).status_code == 422


def test_recovery_is_owner_only(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    post_batch(ana, recovery=_days("resting_hr", [50] * 10))
    bos = bo.client.get(RECOVERY).json()
    assert all(m["series"] == [] for m in bos["metrics"])
    assert all(m["summary"]["n"] == 0 for m in bos["metrics"])


def test_recovery_and_imports_are_not_a_grant_category(world: World) -> None:
    ana = berlin(world)
    coach = berlin(world, "Coach")
    assert {c.value for c in DataCategory} == {
        "training", "load", "wellness", "soreness", "journal", "matches", "cycle",
        "clinical", "restriction_summary",  # Phase 7b record categories
        "nutrition", "mental_health",  # Phase 7b T2b record categories
    }  # fmt: skip
    for category in ("recovery", "wearable", "imports"):
        res = ana.client.post(
            "/api/v1/sharing/grants",
            json={
                "grantee_email": coach.email,
                "role": "coach",
                "categories": [category],
                "purpose": "Training block",
                "ends_at": (NOW + dt.timedelta(days=30)).isoformat(),
            },
        )
        assert res.status_code == 422, category


def test_shared_payloads_never_carry_wearable_fields(world: World) -> None:
    """A coach with every grantable category reads the athlete's sessions (one linked with the
    wearable duration, one added from a workout), weekly load, wellness, soreness and matches:
    no wearable field or value appears; recovery and imports have no shared path at all."""
    ana = berlin(world)
    coach = berlin(world, "Coach")
    linked = create_session(ana, dt.date(2026, 10, 5))
    imported(ana, fixture_bytes())
    items = {i["workout"]["workout_type"]: i["workout"]["id"] for i in only_workouts(ana)}
    res = ana.client.post(
        f"{WORKOUTS}/{items['tennis']}/link",
        json={"session_id": linked, "use_wearable_duration": True},
    )
    assert res.status_code == 200
    assert (
        ana.client.post(f"{WORKOUTS}/{items['running']}/add", json={"session_rpe": 5}).status_code
        == 200
    )
    world.grant(ana, coach, "coach", ["training", "load", "wellness", "soreness", "matches"])
    for category in ENDPOINTS:
        res = shared_get(coach, ana.athlete_id, category)
        assert res.status_code == 200, (category, res.text)
        keys: set[str] = set()
        collect_keys(res.json(), keys)
        assert keys.isdisjoint(WEARABLE_KEYS), category
        numbers: list[float] = []
        _collect_numbers(res.json(), numbers)
        assert {142.0, 178.0, 612.4, 7200.0}.isdisjoint(numbers)  # HR, energy, distance
    base = f"/api/v1/shared/athletes/{ana.athlete_id}"
    for path in ("recovery", "imports/workouts", "insights/associations", "coach-qa/status"):
        assert coach.client.get(f"{base}/{path}").status_code == 404, path
    # Owner endpoints never return another athlete's data, whatever the grant.
    assert coach.client.get(RECOVERY).json()["metrics"][0]["series"] == []
    assert only_workouts(coach) == []


def test_recovery_requires_login(client: Any) -> None:
    assert client.get(RECOVERY).status_code == 401
    assert client.delete(RECOVERY).status_code == 401
    assert client.get(ASSOCIATIONS).status_code == 401


# --- analyses (AC6.5) ---------------------------------------------------------------------------


def test_associations_without_data_are_not_shown_and_carry_n(world: World) -> None:
    ana = berlin(world)
    res = ana.client.get(ASSOCIATIONS)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [i["analysis_id"] for i in body["items"]] == [
        "weekly_load_vs_next_week_soreness",
        "daily_load_vs_next_day_sleep",
        "daily_load_vs_next_day_resting_hr",
        "weekly_load_vs_weekly_fatigue",
    ]
    for item in body["items"]:
        assert item["status"] == "not_enough_data" and item["n"] == 0
        assert item["rho"] is None and item["confidence"] is None
        assert item["min_n"] in (12, 30)
        assert item["caveat"] == "A pattern in your own log, not proof of cause; it may change."
        assert item["source"] in ("reported", "wearable")
    assert body["first_date"] == "2025-10-06" and body["last_date"] == "2026-10-10"


def _seed_daily_load_and_sleep(person: Person, days: int = 32) -> None:
    first = TODAY - dt.timedelta(days=days)
    sleep: list[dict[str, Any]] = []
    for i in range(days):
        day = first + dt.timedelta(days=i)
        rpe = 3 + (i % 5)
        create_session(person, day, duration=60, rpe=rpe)
        # Deterministic, loosely inverse: higher load days are followed by shorter nights.
        sleep.append(
            {
                "metric": "sleep_min",
                "date": (day + dt.timedelta(days=1)).isoformat(),
                "value": 480 - 15 * (i % 5) + (i % 3),
            }
        )
    assert post_batch(person, recovery=sleep).status_code == 201


def test_daily_load_vs_next_night_sleep_is_shown_above_the_minimum_sample(world: World) -> None:
    ana = berlin(world)
    _seed_daily_load_and_sleep(ana)
    first = ana.client.get(ASSOCIATIONS).json()
    assert ana.client.get(ASSOCIATIONS).json() == first  # deterministic
    item = next(i for i in first["items"] if i["analysis_id"] == "daily_load_vs_next_day_sleep")
    assert item["status"] == "shown"
    assert item["n"] == 32 and item["min_n"] == 30
    assert item["rho"] < 0 and item["direction"] == "lower"
    assert item["source"] == "wearable"  # the least certain of reported load and wearable sleep
    assert item["confidence"] is not None and 0 < item["confidence"] <= 1
    assert item["sentence"] == (
        "Across 32 days in your log, heavier days tended to be followed by less sleep that night."
    )
    for text in (item["sentence"], item["caveat"]):
        assert find_violations(text) == []
        for causal in ("causes", "leads to", "because", "results in", "due to", " will "):
            assert causal not in text
    other = next(
        i for i in first["items"] if i["analysis_id"] == "daily_load_vs_next_day_resting_hr"
    )
    assert other["status"] == "not_enough_data" and other["n"] == 0


def test_analyses_are_owner_only(world: World) -> None:
    ana = berlin(world)
    bo = berlin(world, "Bo")
    _seed_daily_load_and_sleep(ana)
    for item in bo.client.get(ASSOCIATIONS).json()["items"]:
        assert item["n"] == 0
