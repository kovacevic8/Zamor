"""Engine 0.3.2 (Phase 5 T0, decisions of 2026-10-11): per-load-type region deltas
(LOAD_MODEL.md 6.9), zero-load weeks excluded from the week-level 4-week baseline (6.7) and the
session-RPE load confidence (6.3). Expected values are hand-computed in comments.

Fixture week: Monday 2026-10-05 .. Sunday 2026-10-11; history weeks are the 4 before it.
"""

import datetime as dt
from typing import Any
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    load_type_changes,
    session_estimate_confidence,
    weekly_summary,
)
from app.load_engine.session_rpe import session_rpe_confidence
from app.schemas.common import Source, Sport
from app.schemas.load import (
    Contribution,
    LoadEstimate,
    RegionalLoadResult,
    RegionExposure,
    RegionSummary,
    SessionLoadInput,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_session

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta


def _input(
    n: int,
    day: dt.date,
    exposures: dict[tuple[str, str], float],
    *,
    load: float | None = 100.0,
) -> SessionLoadInput:
    """A session with hand-set (region, load_type) exposures at confidence 0.5, one
    contribution each from the pseudo-activity `hand_drill`."""
    items = [
        RegionExposure(
            region_id=region,
            load_type=load_type,
            value=value,
            confidence=0.5,
            contributions=[Contribution(activity_index=0, canonical_id="hand_drill", value=value)],
        )
        for (region, load_type), value in sorted(exposures.items())
    ]
    totals: dict[str, float] = {}
    for (region, _), value in exposures.items():
        totals[region] = totals.get(region, 0.0) + value
    regional = RegionalLoadResult(
        kb_version="0.2.0", exposures=items, region_totals=totals, unmapped=[]
    )
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=Source.REPORTED,
        stale=False,
    )


def _summary(
    kb: KnowledgeBase, week: list[SessionLoadInput], history: list[SessionLoadInput]
) -> WeeklySummary:
    return weekly_summary(
        week,
        MONDAY,
        history=history,
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
    )


def _region(summary: WeeklySummary, region_id: str) -> RegionSummary:
    matches = [r for r in summary.regions if r.region_id == region_id]
    assert len(matches) == 1
    return matches[0]


def test_engine_version_is_0_7_0() -> None:
    # 0.7.0 when this test was named; 0.8.0 since the medical and biomechanics review changes.
    assert ENGINE_VERSION == "0.8.0"


# === item 3: per-load-type region deltas (LOAD_MODEL.md 6.9) =================================


def test_per_load_type_deltas_hand_computed(kb: KnowledgeBase) -> None:
    # previous week (start-7..start-1): shoulder muscular 40, tendon 20, impact 10
    # this week: shoulder muscular 60, tendon 20, joint 5 (impact gone, joint new)
    previous = _input(
        1,
        MONDAY - D(days=3),
        {
            ("shoulder", "muscular"): 40.0,
            ("shoulder", "tendon"): 20.0,
            ("shoulder", "impact"): 10.0,
        },
    )
    current = _input(
        2,
        MONDAY,
        {("shoulder", "muscular"): 60.0, ("shoulder", "tendon"): 20.0, ("shoulder", "joint"): 5.0},
    )
    shoulder = _region(_summary(kb, [current], [previous]), "shoulder")
    deltas = shoulder.by_load_type_change_vs_previous_week_pct
    # keys: union of this week's and last week's load types, sorted
    assert list(deltas) == ["impact", "joint", "muscular", "tendon"]
    assert deltas["muscular"] == pytest.approx(50.0)  # (60 - 40) / 40 x 100
    assert deltas["tendon"] == pytest.approx(0.0)  # (20 - 20) / 20 x 100
    assert deltas["impact"] == pytest.approx(-100.0)  # (0 - 10) / 10 x 100
    assert deltas["joint"] is None  # previous 0 -> null (first loaded this week)
    # the region-level delta is unchanged: (85 - 70) / 70 x 100
    assert shoulder.change_vs_previous_week_pct == pytest.approx(15 / 70 * 100)


def test_per_load_type_deltas_all_null_when_previous_week_unlogged(kb: KnowledgeBase) -> None:
    # only a session two weeks back: the previous week has no logged day
    older = _input(1, MONDAY - D(days=10), {("shoulder", "muscular"): 40.0})
    current = _input(2, MONDAY, {("shoulder", "muscular"): 60.0, ("shoulder", "tendon"): 10.0})
    shoulder = _region(_summary(kb, [current], [older]), "shoulder")
    assert shoulder.by_load_type_change_vs_previous_week_pct == {
        "muscular": None,
        "tendon": None,
    }


def test_per_load_type_deltas_null_for_a_region_absent_from_a_logged_previous_week(
    kb: KnowledgeBase,
) -> None:
    previous = _input(1, MONDAY - D(days=1), {("hip", "muscular"): 30.0})
    current = _input(2, MONDAY, {("shoulder", "muscular"): 60.0})
    shoulder = _region(_summary(kb, [current], [previous]), "shoulder")
    assert shoulder.by_load_type_change_vs_previous_week_pct == {"muscular": None}


def test_per_load_type_deltas_of_a_region_that_dropped_to_zero(kb: KnowledgeBase) -> None:
    # hip had muscular 30 + impact 10 last week and nothing this week -> both -100
    previous = _input(1, MONDAY - D(days=1), {("hip", "muscular"): 30.0, ("hip", "impact"): 10.0})
    current = _input(2, MONDAY, {("shoulder", "muscular"): 60.0})
    hip = _region(_summary(kb, [current], [previous]), "hip")
    assert hip.total == 0.0 and hip.by_load_type == {}
    assert hip.by_load_type_change_vs_previous_week_pct == {
        "impact": pytest.approx(-100.0),
        "muscular": pytest.approx(-100.0),
    }


def test_per_load_type_deltas_sum_over_sessions_and_ignore_older_weeks(kb: KnowledgeBase) -> None:
    # previous week: two sessions, shoulder muscular 10 + 30 = 40; week -2 adds 1000 (ignored)
    history = [
        _input(1, MONDAY - D(days=7), {("shoulder", "muscular"): 10.0}),
        _input(2, MONDAY - D(days=1), {("shoulder", "muscular"): 30.0}),
        _input(3, MONDAY - D(days=8), {("shoulder", "muscular"): 1000.0}),
    ]
    week = [
        _input(4, MONDAY, {("shoulder", "muscular"): 20.0}),
        _input(5, MONDAY + D(days=6), {("shoulder", "muscular"): 10.0}),
    ]
    shoulder = _region(_summary(kb, week, history), "shoulder")
    # (30 - 40) / 40 x 100 = -25
    assert shoulder.by_load_type_change_vs_previous_week_pct == {"muscular": pytest.approx(-25.0)}


def test_per_load_type_deltas_with_no_history_are_null(kb: KnowledgeBase) -> None:
    current = _input(1, MONDAY, {("shoulder", "muscular"): 60.0})
    shoulder = _region(_summary(kb, [current], []), "shoulder")
    assert shoulder.by_load_type_change_vs_previous_week_pct == {"muscular": None}


def test_per_load_type_keys_cover_by_load_type(kb: KnowledgeBase) -> None:
    """Property: every load type shown this week has a delta entry (possibly null)."""
    previous = _input(1, MONDAY - D(days=2), {("shoulder", "tendon"): 5.0})
    current = _input(2, MONDAY, {("shoulder", "muscular"): 6.0, ("elbow", "tendon"): 3.0})
    for region in _summary(kb, [current], [previous]).regions:
        assert set(region.by_load_type) <= set(region.by_load_type_change_vs_previous_week_pct)


@pytest.mark.parametrize(
    ("current", "previous", "expected"),
    [
        ({}, None, {}),
        ({"a": 1.0}, None, {"a": None}),
        ({"a": 3.0}, {}, {"a": None}),
        ({}, {"a": 2.0}, {"a": -100.0}),
        ({"b": 3.0, "a": 1.0}, {"a": 2.0, "b": 0.0}, {"a": -50.0, "b": None}),  # (1-2)/2 x 100
    ],
)
def test_load_type_changes_edge_cases(
    current: dict[str, float],
    previous: dict[str, float] | None,
    expected: dict[str, float | None],
) -> None:
    result = load_type_changes(current, previous)
    assert list(result) == sorted(expected)
    for key, value in expected.items():
        assert result[key] is None if value is None else result[key] == pytest.approx(value)


# === item 4: zero-load weeks excluded from the week-level 4-week mean (LOAD_MODEL.md 6.7) =====


def test_zero_load_logged_week_is_excluded_from_the_four_week_mean(kb: KnowledgeBase) -> None:
    # week -1: a session without session-RPE load (logged, total 0) -> excluded
    # week -2: 400 AU, week -3: 200 AU, week -4: unlogged
    # mean(400, 200) = 300 (before 0.3.2: mean(0, 400, 200) = 200)
    history = [
        _input(1, MONDAY - D(days=1), {("shoulder", "muscular"): 10.0}, load=None),
        _input(2, MONDAY - D(days=10), {("shoulder", "muscular"): 10.0}, load=400.0),
        _input(3, MONDAY - D(days=17), {("shoulder", "muscular"): 10.0}, load=200.0),
    ]
    week = [_input(4, MONDAY, {("shoulder", "muscular"): 20.0}, load=450.0)]
    summary = _summary(kb, week, history)
    assert summary.change_vs_previous_week_pct is None  # previous total 0 -> null
    assert summary.change_vs_4_week_average_pct == pytest.approx(50.0)  # (450 - 300) / 300 x 100
    # region baselines unchanged: shoulder weeks -1, -2, -3 all logged with 10 each -> mean 10
    shoulder = _region(summary, "shoulder")
    assert shoulder.change_vs_previous_week_pct == pytest.approx(100.0)  # (20 - 10) / 10 x 100
    assert shoulder.change_vs_4_week_average_pct == pytest.approx(100.0)


def test_every_baseline_week_zero_load_gives_null_four_week_delta(kb: KnowledgeBase) -> None:
    history = [
        _input(1, MONDAY - D(days=1), {("shoulder", "muscular"): 10.0}, load=None),
        _input(2, MONDAY - D(days=20), {("shoulder", "muscular"): 10.0}, load=None),
    ]
    week = [_input(3, MONDAY, {("shoulder", "muscular"): 10.0}, load=300.0)]
    summary = _summary(kb, week, history)
    assert summary.change_vs_previous_week_pct is None
    assert summary.change_vs_4_week_average_pct is None  # no baseline week with a total > 0
    # region baselines still exist (exposures without RPE): (10 - 10) / 10 x 100 = 0
    assert _region(summary, "shoulder").change_vs_4_week_average_pct == pytest.approx(0.0)


def test_positive_weeks_are_averaged_as_before(kb: KnowledgeBase) -> None:
    # weeks -1..-4: 100, 200, 300, 400 -> mean 250; current 500 -> (500 - 250) / 250 x 100 = 100
    history = [
        _input(k, MONDAY - D(days=7 * k), {("shoulder", "muscular"): 1.0}, load=100.0 * k)
        for k in range(1, 5)
    ]
    week = [_input(9, MONDAY, {("shoulder", "muscular"): 1.0}, load=500.0)]
    summary = _summary(kb, week, history)
    assert summary.change_vs_previous_week_pct == pytest.approx(400.0)  # (500 - 100) / 100
    assert summary.change_vs_4_week_average_pct == pytest.approx(100.0)


def test_serves_baseline_is_unchanged_by_the_zero_load_rule(kb: KnowledgeBase) -> None:
    """Serves are a count, not session-RPE load: a logged week with 0 AU still counts there."""
    history = [_input(1, MONDAY - D(days=1), {("shoulder", "muscular"): 1.0}, load=None)]
    week = [_input(2, MONDAY, {("shoulder", "muscular"): 1.0}, load=100.0)]
    serves = _summary(kb, week, history).serves
    # 0 serves this week vs 0 last week: change_pct with a 0 baseline is null either way,
    # but the previous week is logged, so the serve block is built from it (no error)
    assert serves.total == 0 and serves.change_vs_previous_week_pct is None


# === item 5: session-RPE load confidence (LOAD_MODEL.md 6.3) ===================================


def _parsed(**overrides: Any) -> ParsedSession:
    return ParsedSession.model_validate(make_session(**overrides))


def test_session_rpe_confidence_is_the_parse_confidence_when_both_inputs_are_present() -> None:
    parsed = _parsed(duration_min=90, session_rpe=6, overall_confidence=0.85)
    assert session_rpe_confidence(parsed) == pytest.approx(0.85)


def test_session_rpe_confidence_with_rpe_zero_is_still_present() -> None:
    parsed = _parsed(duration_min=30, session_rpe=0, overall_confidence=0.6)
    assert session_rpe_confidence(parsed) == pytest.approx(0.6)  # load 30 x 0 = 0 AU exists


@pytest.mark.parametrize(
    "fields",
    [{"duration_min": 90}, {"session_rpe": 6}, {}],
)
def test_session_rpe_confidence_is_null_when_an_input_is_missing(fields: dict[str, Any]) -> None:
    assert session_rpe_confidence(_parsed(overall_confidence=0.9, **fields)) is None


def test_session_rpe_confidence_is_deterministic() -> None:
    parsed = _parsed(duration_min=60, session_rpe=7, overall_confidence=0.7)
    assert session_rpe_confidence(parsed) == session_rpe_confidence(parsed)


def test_load_estimate_session_rpe_confidence_defaults_to_null_and_is_bounded() -> None:
    regional = RegionalLoadResult(kb_version="0.2.0", exposures=[], region_totals={}, unmapped=[])
    base: dict[str, Any] = {
        "session_id": UUID(int=1),
        "session_date": MONDAY,
        "kb_version": "0.2.0",
        "engine_version": ENGINE_VERSION,
        "session_rpe_load": 540.0,
        "regional": regional,
        "confidence": None,
        "source": Source.REPORTED,
        "computed_at": dt.datetime(2026, 10, 11, tzinfo=dt.UTC),
        "stale": False,
    }
    assert LoadEstimate.model_validate(base).session_rpe_confidence is None
    assert (
        LoadEstimate.model_validate({**base, "session_rpe_confidence": 0.8}).session_rpe_confidence
        == 0.8
    )
    with pytest.raises(ValueError):
        LoadEstimate.model_validate({**base, "session_rpe_confidence": 1.2})
