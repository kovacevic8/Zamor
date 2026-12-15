"""`RegionSummary.by_day` (engine 0.2.3, docs/LOAD_MODEL.md section 6.12): per-region daily
totals aligned with `WeeklySummary.days`. Pure-engine tests; expected values are hand-computed
in comments against KB 0.1.0.

The conftest activity is 5 min of side-to-side at intensity high (confidence 0.8):
scaled = 5 x 1.3 (high) x 1.3 (unit_scale) = 8.45 AU; quadriceps = 8.45 x (muscular 0.8 +
deceleration 1.0) = 15.21 AU; shoulder = 8.45 x repetition 0.4 = 3.38 AU.
The footwork drill at 5 min high: scaled = 5 x 1.3 x 1.2 = 7.8 AU; quadriceps = 7.8 x
(muscular 0.6 + deceleration 0.8) = 10.92 AU; it has no shoulder weight.
"""

import datetime as dt
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import is_stale
from app.schemas.common import Source, Sport
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionDay,
    RegionExposure,
    RegionSummary,
    SessionLoadInput,
)
from tests.conftest import make_activity
from tests.test_aggregate import MONDAY, _assert_invariants, _input, _region, _summary

D = dt.timedelta
WEEK_DATES = [MONDAY + D(days=i) for i in range(7)]
FOOTWORK = make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill")


def test_engine_version_is_0_7_0_and_older_rows_are_stale() -> None:
    """Each output-shape or formula change bumps the engine (by_day in 0.2.3, the per-region
    deltas in 0.2.4, surface/side split/serves in 0.3.0, surface_adjusted in 0.3.1, baseline
    rule and new fields in 0.3.2, Phase 6 outputs in 0.4.0, WHOOP/Garmin additions in 0.5.0,
    upper_arm and hand in the side split in 0.5.1, per-structure estimates in 0.6.0, the
    AI-estimate fields in 0.7.0, strength in sets, skipped not-logged days and the muscle
    view, session types, strength dose and sites in 0.8.0);
    rows stored by any earlier engine are stale."""
    assert ENGINE_VERSION == "0.8.0"
    assert is_stale("0.1.0", "0.7.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.6.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.5.1", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.5.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.4.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.2", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.1", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.3.0", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.2.4", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.2.2", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", "0.2.3", "0.1.0", ENGINE_VERSION) is True
    assert is_stale("0.1.0", ENGINE_VERSION, "0.1.0", ENGINE_VERSION) is False


def test_by_day_is_aligned_with_days_and_sums_to_the_region_total(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 960.0),
        _input(kb, 2, MONDAY + D(days=3), 300.0, [make_activity(), FOOTWORK]),
    ]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.engine_version == "0.8.0"

    quad = _region(s, "quadriceps")
    assert [d.date for d in quad.by_day] == WEEK_DATES == [d.date for d in s.days]
    # Monday 15.21; Thursday 15.21 + 10.92 = 26.13; total 41.34
    assert [d.total for d in quad.by_day] == pytest.approx([15.21, 0, 0, 26.13, 0, 0, 0])
    assert quad.total == pytest.approx(41.34)
    assert sum(d.total for d in quad.by_day) == pytest.approx(quad.total, abs=1e-6)

    # shoulder: only the side-to-side drill loads it, 3.38 on each of its two days
    shoulder = _region(s, "shoulder")
    assert [d.total for d in shoulder.by_day] == pytest.approx([3.38, 0, 0, 3.38, 0, 0, 0])
    assert shoulder.total == pytest.approx(6.76)

    for region in s.regions:
        assert len(region.by_day) == 7
        assert [d.date for d in region.by_day] == WEEK_DATES
        assert sum(d.total for d in region.by_day) == pytest.approx(region.total, abs=1e-6)


def test_day_with_a_session_but_no_exposure_in_the_region_is_zero(kb: KnowledgeBase) -> None:
    """Tuesday is logged (footwork only) but the shoulder sees nothing that day: 0.0, not
    missing."""
    week = [_input(kb, 1, MONDAY, 100.0), _input(kb, 2, MONDAY + D(days=1), 100.0, [FOOTWORK])]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert [d.sessions for d in s.days] == [1, 1, 0, 0, 0, 0, 0]
    assert [d.total for d in _region(s, "shoulder").by_day] == pytest.approx(
        [3.38, 0, 0, 0, 0, 0, 0]
    )
    assert [d.total for d in _region(s, "quadriceps").by_day] == pytest.approx(
        [15.21, 10.92, 0, 0, 0, 0, 0]
    )


def test_two_sessions_on_one_day_add_up(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 100.0), _input(kb, 2, MONDAY, 200.0)]
    s = _summary(kb, week)
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    # 2 x 15.21 = 30.42 on Monday, nothing elsewhere
    assert [d.total for d in quad.by_day] == pytest.approx([30.42, 0, 0, 0, 0, 0, 0])
    assert quad.total == pytest.approx(30.42)
    assert quad.sessions == 2 and s.days[0].sessions == 2


def test_stale_sessions_are_included_in_by_day_as_stored(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, 100.0, stale=True), _input(kb, 2, MONDAY + D(days=2), 100.0)]
    s = _summary(kb, week)
    _assert_invariants(s)
    assert s.stale_estimates == 1
    assert [d.total for d in _region(s, "quadriceps").by_day] == pytest.approx(
        [15.21, 0, 15.21, 0, 0, 0, 0]
    )


def test_session_without_a_session_rpe_load_still_contributes_its_exposure(
    kb: KnowledgeBase,
) -> None:
    s = _summary(kb, [_input(kb, 1, MONDAY, None)])
    _assert_invariants(s)
    assert s.days[0].session_rpe_load == 0 and s.days[0].logged
    assert [d.total for d in _region(s, "quadriceps").by_day] == pytest.approx(
        [15.21, 0, 0, 0, 0, 0, 0]
    )


def test_by_day_follows_the_window_start_whatever_the_weekday(kb: KnowledgeBase) -> None:
    start = MONDAY + D(days=2)  # a Wednesday
    s = _summary(kb, [_input(kb, 1, start + D(days=6), 100.0)], start=start)
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    assert [d.date for d in quad.by_day] == [start + D(days=i) for i in range(7)]
    assert [d.total for d in quad.by_day] == pytest.approx([0, 0, 0, 0, 0, 0, 15.21])


def test_scaling_duration_scales_every_day_total_linearly(kb: KnowledgeBase) -> None:
    short = _summary(kb, [_input(kb, 1, MONDAY, 100.0, [make_activity(duration_min=5)])])
    long = _summary(kb, [_input(kb, 1, MONDAY, 100.0, [make_activity(duration_min=10)])])
    assert [r.region_id for r in short.regions] == [r.region_id for r in long.regions]
    for a, b in zip(short.regions, long.regions, strict=True):
        assert [d.total for d in b.by_day] == pytest.approx([2 * d.total for d in a.by_day])


def test_empty_week_has_no_regions(kb: KnowledgeBase) -> None:
    s = _summary(kb, [])
    assert s.regions == []
    assert s.engine_version == ENGINE_VERSION


def test_by_day_is_summed_from_the_same_exposures_as_the_total(kb: KnowledgeBase) -> None:
    """A hand-built estimate (as an old stored row would be): two exposures of one region on
    one day give that day's total 10 + 2.5 = 12.5 = the region total."""
    regional = RegionalLoadResult(
        kb_version="0.0.9",
        exposures=[
            RegionExposure(
                region_id="quadriceps",
                load_type="muscular",
                value=10.0,
                confidence=0.5,
                contributions=[Contribution(activity_index=0, canonical_id="old", value=10.0)],
            ),
            RegionExposure(
                region_id="quadriceps",
                load_type="tendon",
                value=2.5,
                confidence=0.5,
                contributions=[Contribution(activity_index=0, canonical_id="old", value=2.5)],
            ),
        ],
        region_totals={"quadriceps": 12.5},
        unmapped=[],
    )
    s = _summary(
        kb,
        [
            SessionLoadInput(
                session_id=UUID(int=1),
                session_date=MONDAY + D(days=5),
                sport=Sport.TENNIS,
                session_rpe_load=10.0,
                regional=regional,
                confidence=0.5,
                source=Source.REPORTED,
                stale=True,
            )
        ],
    )
    _assert_invariants(s)
    quad = _region(s, "quadriceps")
    assert quad.total == 12.5
    assert [d.total for d in quad.by_day] == [0, 0, 0, 0, 0, 12.5, 0]


def test_same_inputs_give_identical_by_day_regardless_of_input_order(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, 100.0),
        _input(kb, 2, MONDAY, 50.0, [FOOTWORK]),
        _input(kb, 3, MONDAY + D(days=4), 80.0, [make_activity(), FOOTWORK]),
    ]
    first = [r.model_dump() for r in _summary(kb, week).regions]
    shuffled = [r.model_dump() for r in _summary(kb, list(reversed(week))).regions]
    assert first == shuffled
    assert all("by_day" in r and len(r["by_day"]) == 7 for r in first)


# --- schema ----------------------------------------------------------------------------------


def _summary_kwargs(by_day: list[RegionDay]) -> dict[str, object]:
    return {
        "region_id": "quadriceps",
        "name": "Quadriceps",
        "total": 1.0,
        "confidence": 0.5,
        "change_vs_previous_week_pct": None,
        "change_vs_4_week_average_pct": None,
        "by_load_type": {"muscular": 1.0},
        "top_contributors": [],
        "sessions": 1,
        "by_day": by_day,
    }


def test_region_summary_requires_exactly_seven_days() -> None:
    seven = [RegionDay(date=day, total=0.0) for day in WEEK_DATES]
    RegionSummary.model_validate(_summary_kwargs(seven))
    for wrong in (seven[:6], [*seven, RegionDay(date=MONDAY + D(days=7), total=0.0)], []):
        with pytest.raises(ValidationError, match="exactly 7"):
            RegionSummary.model_validate(_summary_kwargs(wrong))
    with pytest.raises(ValidationError):
        RegionSummary.model_validate(
            {k: v for k, v in _summary_kwargs(seven).items() if k != "by_day"}
        )


def test_region_day_rejects_negative_totals_and_extra_fields() -> None:
    assert RegionDay(date=MONDAY, total=0.0).total == 0.0
    with pytest.raises(ValidationError):
        RegionDay(date=MONDAY, total=-0.1)
    with pytest.raises(ValidationError):
        RegionDay.model_validate({"date": MONDAY, "total": 1.0, "sessions": 1})
