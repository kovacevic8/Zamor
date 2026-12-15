"""Integrations J4 (AC I-3): recovery, analyses and Ask Zamor read the engine-selected source.

One series per metric (default 3): the source app with the most days in the 28 days ending
today (ties: whoop, garmin, apple_health, health_connect); other sources stay stored and are
listed as `other_sources`. WHOOP / Garmin HRV is `hrv_rmssd`, never mixed with Apple's
`hrv_sdnn` (default 2). Regression: an `hrv_rmssd` value used to break the Ask Zamor pack
(`KeyError` in `coach_facts`).
"""

import datetime as dt
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Athlete, RecoveryMetricRow
from app.knowledge.models import KnowledgeBase
from app.schemas.coach_qa import FactPack
from app.services import coach_facts
from tests.imports_helpers import (  # noqa: F401  (fixtures)
    ASSOCIATIONS,
    NOW,
    RECOVERY,
    berlin,
    clock,
    create_session,
    post_batch,
    settings_box,
    upload_dir,
    world,
)
from tests.test_permissions import Person, World

TODAY = dt.date(2026, 10, 11)


def _store(
    factory: sessionmaker[Session],
    person: Person,
    metric: str,
    source_app: str,
    values: dict[dt.date, float],
    confidence: float = 0.85,
) -> None:
    with factory() as db:
        db.add_all(
            RecoveryMetricRow(
                athlete_id=person.athlete_id,
                metric=metric,
                date=day,
                value=value,
                source_app=source_app,
                source="wearable",
                confidence=confidence,
            )
            for day, value in values.items()
        )
        db.commit()


def _days(count: int, values: list[float], last: dt.date = TODAY) -> dict[dt.date, float]:
    first = last - dt.timedelta(days=count - 1)
    return {first + dt.timedelta(days=i): values[i % len(values)] for i in range(count)}


def _metric(body: dict[str, Any], metric: str) -> dict[str, Any]:
    (item,) = [m for m in body["metrics"] if m["metric"] == metric]
    return item


def _pack(factory: sessionmaker[Session], person: Person, kb: KnowledgeBase) -> FactPack:
    with factory() as db:
        athlete = db.get(Athlete, person.athlete_id)
        assert athlete is not None
        return coach_facts.build_pack(db, athlete, kb, NOW)


def test_whoop_rmssd_reaches_recovery_and_the_ask_zamor_pack(
    world: World, session_factory: sessionmaker[Session], kb: KnowledgeBase
) -> None:
    ana = berlin(world)
    _store(session_factory, ana, "hrv_rmssd", "whoop", _days(15, [60, 62, 64, 66, 61, 63, 80]))
    body = ana.client.get(RECOVERY).json()
    rmssd = _metric(body, "hrv_rmssd")
    assert rmssd["source_app"] == "whoop"
    assert rmssd["selection_reason"] == "only_source" and rmssd["other_sources"] == []
    assert rmssd["summary"]["latest_value"] == 60  # day 15 -> values[14 % 7]
    # 15 days ending today: 7 in the 7-day window, 8 before it (2026-12-04, impl spec E6:
    # the headline is the 7-day mean). Last 7 values: 63 80 60 62 64 66 61, then 60 -> the
    # window holds values[8..14] = 62 64 66 61 63 80 60 = 456 / 7.
    assert rmssd["summary"]["week_n"] == 7 and rmssd["summary"]["n"] == 8
    assert rmssd["summary"]["week_mean"] == pytest.approx(456 / 7)
    assert rmssd["summary"]["precision"] == "standard"
    assert rmssd["summary"]["sentence"].startswith(
        "Over the 7 days to 11 Oct 2026 your heart rate variability (RMSSD) averaged 65 ms"
    )
    assert {p["source_app"] for p in rmssd["series"]} == {"whoop"}
    sdnn = _metric(body, "hrv_sdnn")
    assert sdnn["source_app"] is None and sdnn["series"] == [] and sdnn["other_sources"] == []
    assert sdnn["selected_source"] is None

    pack = _pack(session_factory, ana, kb)  # used to raise KeyError('hrv_rmssd')
    fact = pack.by_id()["r.hrv_rmssd"]
    assert fact.kind == "recovery" and fact.date == TODAY
    # 8 values in the 28 days before the 7-day window (was 14 in the 28 days before today)
    assert fact.values["latest_ms"] == 60 and fact.values["values_in_28_days"] == 8
    assert fact.values["mean_7d_ms"] == 65 and fact.values["values_in_7_days"] == 7  # 65.14
    assert "precision" not in fact.values
    assert fact.label.endswith("7-day average vs the range most of your last 28 days fell in")
    assert "RMSSD" in fact.label and fact.source.value == "wearable"
    assert "r.hrv_sdnn" not in pack.by_id()


def test_sdnn_and_rmssd_are_separate_metrics_never_mixed(
    world: World, session_factory: sessionmaker[Session], kb: KnowledgeBase
) -> None:
    ana = berlin(world)
    _store(session_factory, ana, "hrv_sdnn", "apple_health", _days(10, [40.0]), 0.8)
    _store(session_factory, ana, "hrv_rmssd", "whoop", _days(3, [90.0]))
    body = ana.client.get(RECOVERY).json()
    sdnn, rmssd = _metric(body, "hrv_sdnn"), _metric(body, "hrv_rmssd")
    assert sdnn["source_app"] == "apple_health" and sdnn["other_sources"] == []
    assert {p["value"] for p in sdnn["series"]} == {40.0}
    assert rmssd["source_app"] == "whoop" and rmssd["other_sources"] == []
    assert {p["value"] for p in rmssd["series"]} == {90.0}
    by_id = _pack(session_factory, ana, kb).by_id()
    assert by_id["r.hrv_sdnn"].values["latest_ms"] == 40
    assert by_id["r.hrv_rmssd"].values["latest_ms"] == 90
    # only SDNN carries the lower-precision words (impl spec E6)
    assert by_id["r.hrv_sdnn"].values["precision"] == "less precise; trend only"
    assert "precision" not in by_id["r.hrv_rmssd"].values


def test_the_source_with_most_days_is_used_and_others_are_listed(
    world: World, session_factory: sessionmaker[Session], kb: KnowledgeBase
) -> None:
    ana = berlin(world)
    # Apple has today's value (70) but only 5 days; WHOOP has 20 days ending yesterday.
    yesterday = TODAY - dt.timedelta(days=1)
    _store(session_factory, ana, "resting_hr", "apple_health", _days(5, [70.0]), 0.9)
    _store(session_factory, ana, "resting_hr", "whoop", _days(20, [50.0], last=yesterday), 0.9)
    body = ana.client.get(RECOVERY).json()
    rhr = _metric(body, "resting_hr")
    assert rhr["source_app"] == "whoop" and rhr["selection_reason"] == "most_days"
    assert rhr["other_sources"] == ["apple_health"]
    selected = rhr["selected_source"]
    assert selected["source_app"] == "whoop" and selected["reason"] == "most_days"
    assert selected["days"] == 20 and selected["other_sources"] == ["apple_health"]
    assert selected["window_start"] == (TODAY - dt.timedelta(days=27)).isoformat()
    assert selected["window_end"] == TODAY.isoformat()
    assert rhr["summary"]["latest_value"] == 50 and rhr["summary"]["latest_date"] == (
        yesterday.isoformat()
    )
    assert len(rhr["series"]) == 20 and {p["source_app"] for p in rhr["series"]} == {"whoop"}

    fact = _pack(session_factory, ana, kb).by_id()["r.resting_hr"]
    assert fact.values["latest_bpm"] == 50 and fact.date == yesterday  # never Apple's 70


def test_tie_on_days_uses_the_fixed_order(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    _store(session_factory, ana, "sleep_min", "apple_health", _days(6, [400.0]), 0.8)
    _store(session_factory, ana, "sleep_min", "garmin", _days(6, [420.0]), 0.8)
    _store(session_factory, ana, "sleep_min", "health_connect", _days(6, [380.0]), 0.8)
    sleep = _metric(ana.client.get(RECOVERY).json(), "sleep_min")
    assert sleep["source_app"] == "garmin" and sleep["selection_reason"] == "tie_break_order"
    assert sleep["other_sources"] == ["apple_health", "health_connect"]
    assert {p["value"] for p in sleep["series"]} == {420.0}


def test_analyses_use_the_selected_sleep_series_only(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    """Same load and the same WHOOP sleep for two athletes; one also has a constant Apple sleep
    series on the same nights (a tie: WHOOP wins). Their analyses are identical; a mixed or
    Apple series would differ (a constant series is never shown). 32 days: the daily analyses
    need at least 30 pairs (docs/LOAD_MODEL.md section 11.3)."""
    results = []
    for name, with_apple in (("Ana", False), ("Bo", True)):
        person = berlin(world, name)
        first = TODAY - dt.timedelta(days=32)
        whoop: dict[dt.date, float] = {}
        for i in range(32):
            day = first + dt.timedelta(days=i)
            create_session(person, day, duration=60, rpe=3 + (i % 5))
            whoop[day + dt.timedelta(days=1)] = 480 - 15 * (i % 5) + (i % 3)
        _store(session_factory, person, "sleep_min", "whoop", whoop, 0.8)
        if with_apple:
            constant = dict.fromkeys(whoop, 400.0)
            _store(session_factory, person, "sleep_min", "apple_health", constant)
        body = person.client.get(ASSOCIATIONS).json()
        item = next(i for i in body["items"] if i["analysis_id"] == "daily_load_vs_next_day_sleep")
        results.append(item)
    assert results[0]["status"] == "shown" and results[0]["n"] == 32
    assert results[1] == results[0]


def test_batch_accepts_rmssd_from_health_connect_only(
    world: World, session_factory: sessionmaker[Session]
) -> None:
    ana = berlin(world)
    value = [{"metric": "hrv_rmssd", "date": "2026-10-10", "value": 55.5}]
    assert post_batch(ana, recovery=value, source_app="apple_health").status_code == 422
    res = post_batch(ana, recovery=value, source_app="health_connect")
    assert res.status_code == 201, res.text
    assert res.json()["counts"]["recovery_days"] == 1
    with session_factory() as db:
        (row,) = db.scalars(
            select(RecoveryMetricRow).where(RecoveryMetricRow.athlete_id == ana.athlete_id)
        )
        assert (row.metric, row.source_app, row.value) == ("hrv_rmssd", "health_connect", 55.5)
        assert row.confidence == 0.8
    out_of_range = [{"metric": "hrv_rmssd", "date": "2026-10-10", "value": 900}]
    assert post_batch(ana, recovery=out_of_range, source_app="health_connect").status_code == 422
    rmssd = _metric(ana.client.get(RECOVERY).json(), "hrv_rmssd")
    assert rmssd["source_app"] == "health_connect"
