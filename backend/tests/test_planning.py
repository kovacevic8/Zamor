"""Planned vs actual (LOAD_MODEL.md section 10.2). Expected values are hand-computed in comments.

KB entries used (KB 0.5.0, expert estimates):
- easy_run: minutes, unit_scale 0.8, mapping moderate (0.75); calves {muscular 0.6, impact 0.6},
  achilles {tendon 0.6}, knee {impact 0.4}, ankle_foot {impact 0.2}, foot {impact 0.4, tendon
  0.4}, shin {impact 0.4, muscular 0.4}, quadriceps {muscular 0.4}, hip_flexors {muscular 0.4},
  whole_body {metabolic 0.8} (until KB 0.4.0: ankle_foot {impact 0.6}, no foot or shin)
- back_squat: reps, unit_scale 0.3, mapping moderate; quadriceps {muscular 1.0}, hip_glutes
  {muscular 0.8}, hip_adductors {muscular 0.4}, knee {joint 0.6, tendon 0.4}, lumbar {muscular
  0.4, joint 0.4}, whole_body {neuromuscular 0.6}
"""

import datetime as dt
from typing import Any
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import estimate_source, session_estimate_confidence
from app.load_engine.planning import planned_session_rpe_load, planned_vs_actual
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_confidence
from app.schemas.common import Source, Sport
from app.schemas.load import LoadEstimate, PlannedVsActual, RegionPlannedVsActual, SessionLoadInput
from app.schemas.parsed_session import ParsedSession

DAY = dt.date(2026, 10, 7)
COMPUTED_AT = dt.datetime(2026, 10, 7, 12, 0, tzinfo=dt.UTC)


def _run(minutes: float, **extra: Any) -> dict[str, Any]:
    return {
        "name_raw": "easy run",
        "canonical_id": "easy_run",
        "kind": "conditioning",
        "duration_min": minutes,
        "confidence": 0.9,
        **extra,
    }


def _squat(sets: int, reps: int) -> dict[str, Any]:
    return {
        "name_raw": "back squat",
        "canonical_id": "back_squat",
        "kind": "strength",
        "sets": sets,
        "reps": reps,
        "confidence": 0.9,
    }


def _session(
    activities: list[dict[str, Any]],
    *,
    duration: float | None = None,
    rpe: float | None = None,
    sport: str = "running",
) -> ParsedSession:
    return ParsedSession.model_validate(
        {
            "sport": sport,
            "duration_min": duration,
            "session_rpe": rpe,
            "activities": activities,
            "overall_confidence": 0.8,
        }
    )


def _estimate(
    parsed: ParsedSession, kb: KnowledgeBase, *, engine_version: str = ENGINE_VERSION
) -> LoadEstimate:
    """The stored estimate the API would build for a logged session (services/load.py)."""
    regional = compute_regional_exposure(parsed, kb)
    return LoadEstimate(
        session_id=UUID(int=1),
        session_date=DAY,
        kb_version=kb.version,
        engine_version=engine_version,
        session_rpe_load=planned_session_rpe_load(parsed),
        session_rpe_confidence=session_rpe_confidence(parsed),
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=estimate_source([a.source for a in parsed.activities], Source.REPORTED),
        computed_at=COMPUTED_AT,
        stale=False,
    )


def _region(result: PlannedVsActual, region_id: str) -> RegionPlannedVsActual:
    [match] = [r for r in result.regions if r.region_id == region_id]
    return match


# --- hand-computed comparison -----------------------------------------------------------------


@pytest.fixture()
def planned() -> ParsedSession:
    # easy run 40 min, session RPE 5 -> moderate (1.0); scaled = 40 x 1.0 x 0.8 = 32
    return _session([_run(40)], duration=40, rpe=5)


@pytest.fixture()
def actual(kb: KnowledgeBase) -> LoadEstimate:
    # easy run 50 min + back squat 3 x 5, session RPE 7 -> high (1.3)
    # run scaled = 50 x 1.3 x 0.8 = 52
    # squat, KB 0.7.0 (strength entries are measured in sets, unit scale 3.0):
    # scaled = 3 sets x 1.3 x 3.0 = 11.7 (until 0.7.0, in reps: 15 x 1.3 x 0.3 = 5.85)
    return _estimate(_session([_run(50), _squat(3, 5)], duration=50, rpe=7), kb)


def test_session_rpe_load_planned_vs_actual(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    result = planned_vs_actual(planned, actual, kb)
    # planned 40 x 5 = 200; actual 50 x 7 = 350; difference 150; (350 - 200) / 200 x 100 = 75
    assert result.planned_session_rpe_load == pytest.approx(200.0)
    assert result.actual_session_rpe_load == pytest.approx(350.0)
    assert result.session_rpe_load_difference == pytest.approx(150.0)
    assert result.session_rpe_load_change_pct == pytest.approx(75.0)
    # both inputs present -> the parse's overall_confidence (section 6.3)
    assert result.planned_session_rpe_confidence == pytest.approx(0.8)
    assert result.actual_session_rpe_confidence == pytest.approx(0.8)


def test_region_values_hand_computed(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    result = planned_vs_actual(planned, actual, kb)
    calves = _region(result, "calves")
    # planned 32 x (0.6 + 0.6) = 38.4; actual 52 x 1.2 = 62.4; diff 24.0; 24 / 38.4 = 62.5 %
    assert (calves.planned, calves.actual) == (pytest.approx(38.4), pytest.approx(62.4))
    assert calves.difference == pytest.approx(24.0)
    assert calves.change_pct == pytest.approx(62.5)
    assert calves.name == "Calves"
    whole_body = _region(result, "whole_body")
    # planned 32 x 0.8 = 25.6; actual 52 x 0.8 + 11.7 x 0.6 = 41.6 + 7.02 = 48.62
    # (45.11 while the squat was 5.85)
    assert whole_body.planned == pytest.approx(25.6)
    assert whole_body.actual == pytest.approx(48.62)
    knee = _region(result, "knee")
    # planned 32 x 0.4 = 12.8; actual 52 x 0.4 + 11.7 x (0.6 + 0.4) = 20.8 + 11.7 = 32.5
    # (26.65 while the squat was 5.85)
    assert knee.planned == pytest.approx(12.8)
    assert knee.actual == pytest.approx(32.5)
    assert knee.change_pct == pytest.approx((32.5 - 12.8) / 12.8 * 100)
    # confidence = 0.9 x 0.75 (moderate mapping) = 0.675 for every exposure on both sides
    assert calves.planned_confidence == pytest.approx(0.675)
    assert calves.actual_confidence == pytest.approx(0.675)
    assert result.planned_confidence == pytest.approx(0.675)
    assert result.actual_confidence == pytest.approx(0.675)


def test_region_only_in_actual_has_null_change_and_planned_confidence(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    lumbar = _region(planned_vs_actual(planned, actual, kb), "lumbar")
    # lumbar comes from the squat only: 11.7 x (0.4 + 0.4) = 9.36 (KB 0.7.0, sets; it was
    # 5.85 x 0.8 = 4.68 in reps); planned 0 -> change null
    assert lumbar.planned == 0.0
    assert lumbar.actual == pytest.approx(9.36)
    assert lumbar.difference == pytest.approx(9.36)
    assert lumbar.change_pct is None
    assert lumbar.planned_confidence is None
    assert lumbar.actual_confidence == pytest.approx(0.675)


def test_region_only_in_planned_is_minus_100(kb: KnowledgeBase, planned: ParsedSession) -> None:
    # the logged session was squats only: no calf exposure; planned calves 38.4
    actual = _estimate(_session([_squat(3, 5)], duration=30, rpe=7), kb)
    calves = _region(planned_vs_actual(planned, actual, kb), "calves")
    assert calves.actual == 0.0
    assert calves.difference == pytest.approx(-38.4)
    assert calves.change_pct == pytest.approx(-100.0)
    assert calves.actual_confidence is None


def test_labels_versions_and_sources(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    result = planned_vs_actual(planned, actual, kb)
    assert (result.unit, result.label) == ("AU", "Estimated")
    assert (result.kb_version, result.engine_version) == (kb.version, ENGINE_VERSION)
    assert result.planned_source is Source.REPORTED
    assert result.actual_source is Source.REPORTED
    assert result.actual_stale is False
    assert result.planned_regional == compute_regional_exposure(planned, kb)


def test_regions_sorted_by_larger_side_then_id(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    result = planned_vs_actual(planned, actual, kb)
    keys = [(-max(r.planned, r.actual), r.region_id) for r in result.regions]
    assert keys == sorted(keys)
    # calves 62.4 is the largest side, then whole_body 45.11
    assert [r.region_id for r in result.regions[:2]] == ["calves", "whole_body"]
    # every region of either side, once
    expected = set(actual.regional.region_totals) | {
        "calves",
        "achilles",
        "knee",
        "ankle_foot",
        "foot",
        "shin",
        "quadriceps",
        "hip_flexors",
        "whole_body",
    }
    assert {r.region_id for r in result.regions} == expected


# --- properties ------------------------------------------------------------------------------


def test_identical_plan_and_log_give_zero_differences(kb: KnowledgeBase) -> None:
    session = _session([_run(45), _squat(4, 6)], duration=60, rpe=6)
    result = planned_vs_actual(session, _estimate(session, kb), kb)
    assert result.session_rpe_load_difference == 0.0
    assert result.session_rpe_load_change_pct == 0.0
    for region in result.regions:
        assert region.difference == 0.0
        assert region.change_pct == 0.0
        assert region.planned_confidence == region.actual_confidence


def test_difference_is_actual_minus_planned_and_values_non_negative(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    result = planned_vs_actual(planned, actual, kb)
    for region in result.regions:
        assert region.planned >= 0 and region.actual >= 0
        assert region.difference == region.actual - region.planned
    assert sum(r.planned for r in result.regions) == pytest.approx(
        sum(result.planned_regional.region_totals.values())
    )
    assert sum(r.actual for r in result.regions) == pytest.approx(
        sum(actual.regional.region_totals.values())
    )


def test_scaling_planned_duration_scales_planned_values_linearly(
    kb: KnowledgeBase, actual: LoadEstimate
) -> None:
    one = planned_vs_actual(_session([_run(30)], duration=30, rpe=5), actual, kb)
    two = planned_vs_actual(_session([_run(60)], duration=60, rpe=5), actual, kb)
    # 30 x 5 = 150 -> 60 x 5 = 300
    assert two.planned_session_rpe_load == pytest.approx(2 * (one.planned_session_rpe_load or 0))
    for region in one.regions:
        assert _region(two, region.region_id).planned == pytest.approx(2 * region.planned)


def test_deterministic_output(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    first = planned_vs_actual(planned, actual, kb).model_dump_json()
    assert planned_vs_actual(planned, actual, kb).model_dump_json() == first


# --- edge cases ------------------------------------------------------------------------------


def test_plan_without_duration_or_rpe_has_null_session_load(
    kb: KnowledgeBase, actual: LoadEstimate
) -> None:
    # no session RPE and no activity intensity -> intensity defaulted (moderate 1.0, x0.8 conf)
    plan = _session([_run(40)])
    result = planned_vs_actual(plan, actual, kb)
    assert result.planned_session_rpe_load is None
    assert result.session_rpe_load_difference is None
    assert result.session_rpe_load_change_pct is None
    assert result.planned_session_rpe_confidence is None
    # regional estimate still exists: calves 40 x 1.0 x 0.8 x 1.2 = 38.4; conf 0.675 x 0.8 = 0.54
    assert _region(result, "calves").planned == pytest.approx(38.4)
    assert result.planned_confidence == pytest.approx(0.54)


def test_logged_session_without_load_has_null_session_difference(
    kb: KnowledgeBase, planned: ParsedSession
) -> None:
    actual = _estimate(_session([_run(50, rpe=7)]), kb)  # no session duration or RPE
    result = planned_vs_actual(planned, actual, kb)
    assert result.planned_session_rpe_load == pytest.approx(200.0)
    assert result.actual_session_rpe_load is None
    assert result.session_rpe_load_difference is None
    assert result.session_rpe_load_change_pct is None
    assert result.actual_session_rpe_confidence is None


def test_planned_rpe_zero_gives_zero_load_and_null_change(
    kb: KnowledgeBase, actual: LoadEstimate
) -> None:
    # 40 x 0 = 0 AU planned; change_pct's 0 rule -> null; difference 350 - 0 = 350
    result = planned_vs_actual(_session([_run(40)], duration=40, rpe=0), actual, kb)
    assert result.planned_session_rpe_load == 0.0
    assert result.session_rpe_load_difference == pytest.approx(350.0)
    assert result.session_rpe_load_change_pct is None


def test_unknown_and_unmatched_planned_activities_are_listed_not_dropped(
    kb: KnowledgeBase, actual: LoadEstimate
) -> None:
    plan = _session(
        [
            {**_run(20), "canonical_id": "not_in_the_kb", "name_raw": "mystery drill"},
            {**_run(20), "canonical_id": None, "name_raw": "something"},
        ],
        duration=40,
        rpe=5,
    )
    result = planned_vs_actual(plan, actual, kb)
    codes = [u.reason_code for u in result.planned_regional.unmapped]
    assert codes == ["unknown_id", "no_match"]
    assert result.planned_confidence is None
    # every region comes from the actual side only
    for region in result.regions:
        assert region.planned == 0.0 and region.change_pct is None
    assert result.planned_session_rpe_load == pytest.approx(200.0)


def test_planned_source_is_least_certain_activity_source(
    kb: KnowledgeBase, actual: LoadEstimate
) -> None:
    plan = _session([_run(20), _run(20, source="ai_estimated")], duration=40, rpe=5)
    assert planned_vs_actual(plan, actual, kb).planned_source is Source.AI_ESTIMATED


def test_stale_actual_estimate_is_flagged(kb: KnowledgeBase, planned: ParsedSession) -> None:
    old = _estimate(_session([_run(50)], duration=50, rpe=7), kb, engine_version="0.0.1")
    assert planned_vs_actual(planned, old, kb).actual_stale is True
    flagged = _estimate(_session([_run(50)], duration=50, rpe=7), kb).model_copy(
        update={"stale": True}
    )
    assert planned_vs_actual(planned, flagged, kb).actual_stale is True


def test_accepts_session_load_input(
    kb: KnowledgeBase, planned: ParsedSession, actual: LoadEstimate
) -> None:
    as_input = SessionLoadInput(
        session_id=actual.session_id,
        session_date=actual.session_date,
        sport=Sport.RUNNING,
        session_rpe_load=actual.session_rpe_load,
        regional=actual.regional,
        confidence=actual.confidence,
        source=actual.source,
        stale=False,
    )
    from_input = planned_vs_actual(planned, as_input, kb)
    from_estimate = planned_vs_actual(planned, actual, kb)
    # SessionLoadInput carries no session_rpe_confidence; everything else is identical
    assert from_input.actual_session_rpe_confidence is None
    assert from_input.model_copy(update={"actual_session_rpe_confidence": 0.8}) == from_estimate
    assert from_input.actual_stale is False
    other_kb = as_input.model_copy(
        update={"regional": as_input.regional.model_copy(update={"kb_version": "0.0.1"})}
    )
    assert planned_vs_actual(planned, other_kb, kb).actual_stale is True
