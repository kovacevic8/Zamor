"""Engine 0.3.0: surface modifier (LOAD_MODEL.md 7), dominant/non-dominant split (8), serve totals
(9) and regions that dropped to zero (6.9). Expected values are hand-computed in comments.

Fixture week: Monday 2026-10-05 .. Sunday 2026-10-11; session ids are `UUID(int=n)`.
"""

import datetime as dt
import random
from typing import Any
from uuid import UUID

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import session_estimate_confidence, weekly_summary
from app.load_engine.explain import FORMULA_TEXT, explain_activities
from app.load_engine.regional import (
    SERVE_ACTIVITY_IDS,
    SURFACE_MULTIPLIER,
    compute_regional_exposure,
)
from app.load_engine.side import SidePart, side_split, side_split_for_session
from app.schemas.common import Handedness, Source, Sport, Surface
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    SessionLoadInput,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_activity, make_session

MONDAY = dt.date(2026, 10, 5)
D = dt.timedelta
# KB 0.5.0 / engine 0.5.1: upper_arm and hand join the upper-limb regions of the side split.
UPPER = ("shoulder", "upper_arm", "elbow", "forearm_wrist", "hand")

# --- activity fixtures (all at explicit moderate intensity -> multiplier 1.0) ----------------

SIDE_TO_SIDE = make_activity(duration_min=10, intensity="moderate")  # scaled 10 x 1.3 = 13
FOOTWORK = make_activity(
    name_raw="footwork",
    canonical_id="tennis_footwork_drill",
    duration_min=10,
    intensity="moderate",
)  # scaled 10 x 1.2 = 12
MINI = make_activity(
    name_raw="mini tennis",
    canonical_id="tennis_mini_tennis",
    duration_min=10,
    intensity="moderate",
)  # scaled 10 x 0.5 = 5
SQUAT = make_activity(
    name_raw="squats",
    canonical_id="back_squat",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=10,
    intensity="moderate",
)  # scaled 30 x 0.3 = 9
SERVES_100 = make_activity(
    name_raw="serves",
    canonical_id="tennis_serve_practice",
    duration_min=None,
    count=100,
    count_unit="serves",
    intensity="moderate",
)  # scaled 100 x 0.15 = 15; confidence 0.8 x 0.75 = 0.6
RALLY_20 = make_activity(
    name_raw="rally",
    canonical_id="tennis_groundstroke_rally",
    duration_min=20,
    intensity="moderate",
    confidence=1.0,
)  # scaled 20 x 1.0 = 20; confidence 1.0 x 0.75 = 0.75
OHP = make_activity(
    name_raw="ohp",
    canonical_id="overhead_press",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=10,
    intensity="moderate",
)  # scaled 30 x 0.25 = 7.5; no dominant_side_share (strength entry)


def _regional(
    kb: KnowledgeBase, activities: list[dict[str, Any]], surface: str | None = None, **kw: Any
) -> RegionalLoadResult:
    session = ParsedSession.model_validate(make_session(activities, surface=surface, **kw))
    return compute_regional_exposure(session, kb)


def _value(result: RegionalLoadResult, region: str, load_type: str) -> float:
    matches = [e for e in result.exposures if e.region_id == region and e.load_type == load_type]
    assert len(matches) == 1, f"expected one exposure for {region}/{load_type}"
    return matches[0].value


def _input(
    kb: KnowledgeBase,
    n: int,
    day: dt.date,
    activities: list[dict[str, Any]],
    *,
    load: float | None = 100.0,
    surface: str | None = None,
    source: Source = Source.REPORTED,
) -> SessionLoadInput:
    regional = _regional(kb, activities, surface)
    return SessionLoadInput(
        session_id=UUID(int=n),
        session_date=day,
        sport=Sport.TENNIS,
        session_rpe_load=load,
        regional=regional,
        confidence=session_estimate_confidence(regional),
        source=source,
        stale=False,
    )


def _week(
    kb: KnowledgeBase,
    week: list[SessionLoadInput],
    history: list[SessionLoadInput] | None = None,
    handedness: Handedness | None = None,
) -> WeeklySummary:
    return weekly_summary(
        week,
        MONDAY,
        history=history or [],
        kb=kb,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
        handedness=handedness,
    )


def _region(summary: WeeklySummary, region_id: str) -> Any:
    matches = [r for r in summary.regions if r.region_id == region_id]
    assert len(matches) == 1, f"expected one summary for {region_id}"
    return matches[0]


# === section 7: surface modifier =============================================================


def test_surface_multiplier_table_matches_load_model_section_7_3() -> None:
    modified = {
        surface: {lt: m for lt, m in table.items() if m != 1.0}
        for surface, table in SURFACE_MULTIPLIER.items()
    }
    assert modified == {
        Surface.HARD: {},
        Surface.INDOOR_HARD: {},
        # engine 0.3.2: deceleration neutral everywhere, carpet neutral (LOAD_MODEL 7.3)
        Surface.CLAY: {"impact": 0.9},
        Surface.GRASS: {"impact": 0.9},
        Surface.CARPET: {},
        Surface.OTHER: {},
    }
    assert set(SURFACE_MULTIPLIER) == set(Surface)


def test_clay_vs_hard_vs_no_surface_for_a_tennis_drill(kb: KnowledgeBase) -> None:
    none = _regional(kb, [FOOTWORK])
    hard = _regional(kb, [FOOTWORK], "hard")
    clay = _regional(kb, [FOOTWORK], "clay")
    # footwork: scaled 12
    # KB 0.5.0 shares the old ankle_foot/impact weight 0.6 between ankle_foot 0.2 and foot 0.4.
    # ankle_foot/impact weight 0.2: none/hard 12 x 0.2 = 2.4; clay 12 x 0.9 x 0.2 = 2.16
    assert _value(none, "ankle_foot", "impact") == pytest.approx(2.4)
    assert _value(hard, "ankle_foot", "impact") == pytest.approx(2.4)
    assert _value(clay, "ankle_foot", "impact") == pytest.approx(2.16)
    # foot/impact weight 0.4: none/hard 12 x 0.4 = 4.8; clay 12 x 0.9 x 0.4 = 4.32
    assert _value(none, "foot", "impact") == pytest.approx(4.8)
    assert _value(hard, "foot", "impact") == pytest.approx(4.8)
    assert _value(clay, "foot", "impact") == pytest.approx(4.32)
    # together they equal the pre-0.5.0 ankle_foot/impact value: 2.4 + 4.8 = 7.2; clay 6.48
    assert _value(clay, "ankle_foot", "impact") + _value(clay, "foot", "impact") == (
        pytest.approx(6.48)
    )
    # quadriceps/deceleration weight 0.8: none/hard 9.6; clay 12 x 1.0 x 0.8 = 9.6 (engine 0.3.2)
    assert _value(none, "quadriceps", "deceleration") == pytest.approx(9.6)
    assert _value(clay, "quadriceps", "deceleration") == pytest.approx(9.6)
    # other load types x1.0: ankle_foot/joint 12 x 0.6 = 7.2; calves/tendon 12 x 0.8 = 9.6;
    # whole_body/metabolic 12 x 0.8 = 9.6 on every surface
    for result in (none, hard, clay):
        assert _value(result, "ankle_foot", "joint") == pytest.approx(7.2)
        assert _value(result, "calves", "tendon") == pytest.approx(9.6)
        assert _value(result, "whole_body", "metabolic") == pytest.approx(9.6)
    # region total: ankle_foot none 2.4 + 7.2 = 9.6; clay 2.16 + 7.2 = 9.36
    assert none.region_totals["ankle_foot"] == pytest.approx(9.6)
    assert clay.region_totals["ankle_foot"] == pytest.approx(9.36)
    # foot: impact + tendon 12 x 0.4 = 4.8 (not modified): none 9.6; clay 4.32 + 4.8 = 9.12
    assert none.region_totals["foot"] == pytest.approx(9.6)
    assert clay.region_totals["foot"] == pytest.approx(9.12)
    # no surface and hard give byte-identical exposures (x1.0 is exact in float)
    assert none.exposures == hard.exposures
    # confidence is unchanged by the surface (section 7.4): 0.8 x 0.75 = 0.6
    assert all(e.confidence == pytest.approx(0.6) for e in clay.exposures)


def test_side_to_side_deceleration_on_grass_and_carpet(kb: KnowledgeBase) -> None:
    # side-to-side: scaled 13; quadriceps/deceleration weight 1.0
    # engine 0.3.2: grass 13 x 1.0 = 13.0; carpet 13 x 1.0 = 13.0; it has no impact weights
    assert _value(_regional(kb, [SIDE_TO_SIDE], "grass"), "quadriceps", "deceleration") == (
        pytest.approx(13.0)
    )
    assert _value(_regional(kb, [SIDE_TO_SIDE], "carpet"), "quadriceps", "deceleration") == (
        pytest.approx(13.0)
    )
    # grass impact 0.9 on footwork (KB 0.5.0: ankle_foot impact 0.2, foot impact 0.4):
    # ankle_foot 12 x 0.9 x 0.2 = 2.16, foot 12 x 0.9 x 0.4 = 4.32;
    # carpet impact 1.0: ankle_foot 12 x 0.2 = 2.4, foot 12 x 0.4 = 4.8
    assert _value(_regional(kb, [FOOTWORK], "grass"), "ankle_foot", "impact") == (
        pytest.approx(2.16)
    )
    assert _value(_regional(kb, [FOOTWORK], "grass"), "foot", "impact") == pytest.approx(4.32)
    assert _value(_regional(kb, [FOOTWORK], "carpet"), "ankle_foot", "impact") == (
        pytest.approx(2.4)
    )
    assert _value(_regional(kb, [FOOTWORK], "carpet"), "foot", "impact") == pytest.approx(4.8)


def test_surface_has_no_effect_on_a_strength_activity(kb: KnowledgeBase) -> None:
    none = _regional(kb, [SQUAT])
    clay = _regional(kb, [SQUAT], "clay")
    # 30 reps x 1.0 x 0.3 = 9; knee/joint weight 0.6 = 5.4 on every surface
    assert _value(clay, "knee", "joint") == pytest.approx(5.4)
    assert clay.exposures == none.exposures
    factors = clay.activity_factors[0]
    assert factors.surface is None and factors.surface_multipliers is None
    assert factors.dominant_side_share is None


def test_mixed_session_only_the_tennis_entry_is_modified(kb: KnowledgeBase) -> None:
    clay = _regional(kb, [FOOTWORK, SQUAT], "clay")
    # ankle_foot/impact only from footwork (KB 0.5.0 weight 0.2): 12 x 0.9 x 0.2 = 2.16;
    # foot/impact only from footwork (weight 0.4): 12 x 0.9 x 0.4 = 4.32
    # knee/deceleration only from footwork: 12 x 1.0 x 0.6 = 7.2 (deceleration 1.0, engine 0.3.2)
    # knee/joint only from squat: 9 x 0.6 = 5.4 (not modified)
    assert _value(clay, "ankle_foot", "impact") == pytest.approx(2.16)
    assert _value(clay, "foot", "impact") == pytest.approx(4.32)
    assert _value(clay, "knee", "deceleration") == pytest.approx(7.2)
    assert _value(clay, "knee", "joint") == pytest.approx(5.4)
    assert [f.surface for f in clay.activity_factors] == [Surface.CLAY, None]


def test_tennis_entry_without_impact_or_deceleration_is_identical_on_every_surface(
    kb: KnowledgeBase,
) -> None:
    base = _regional(kb, [MINI])
    # mini tennis forearm_wrist/repetition: 5 x 0.4 = 2.0
    assert _value(base, "forearm_wrist", "repetition") == pytest.approx(2.0)
    for surface in Surface:
        assert _regional(kb, [MINI], surface.value).exposures == base.exposures


def test_surface_other_records_factors_with_all_ones(kb: KnowledgeBase) -> None:
    other = _regional(kb, [FOOTWORK], "other")
    assert other.exposures == _regional(kb, [FOOTWORK]).exposures
    factors = other.activity_factors[0]
    assert factors.surface is Surface.OTHER
    assert factors.surface_multipliers is not None
    assert set(factors.surface_multipliers.values()) == {1.0}


def test_explain_factors_carry_surface_and_multipliers(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(make_session([FOOTWORK, SQUAT], surface="clay"))
    regional = compute_regional_exposure(session, kb)
    rows = explain_activities(session, regional, kb)
    footwork = rows[0].factors
    assert footwork is not None
    assert footwork.surface is Surface.CLAY
    # every load type in footwork's regions, keys sorted, 1.0 entries included
    assert footwork.surface_multipliers == {
        "deceleration": 1.0,
        "impact": 0.9,
        "joint": 1.0,
        "metabolic": 1.0,
        "muscular": 1.0,
        "neuromuscular": 1.0,
        "tendon": 1.0,
    }
    assert list(footwork.surface_multipliers) == sorted(footwork.surface_multipliers)
    # scaled_units stays surface-free (section 7.2): 10 x 1.0 x 1.2 = 12
    assert footwork.scaled_units == pytest.approx(12.0)
    # footwork is a tennis entry without a share in KB 0.2.0
    assert footwork.dominant_side_share is None
    squat = rows[1].factors
    assert squat is not None and squat.surface is None and squat.surface_multipliers is None
    # the explanation slices carry the surface-adjusted values (KB 0.5.0 weights):
    # ankle_foot 12 x 0.9 x 0.2 = 2.16, foot 12 x 0.9 x 0.4 = 4.32
    slices = [
        e for e in rows[0].exposures if (e.region_id, e.load_type) == ("ankle_foot", "impact")
    ]
    assert slices[0].value == pytest.approx(2.16)
    foot_slices = [e for e in rows[0].exposures if (e.region_id, e.load_type) == ("foot", "impact")]
    assert foot_slices[0].value == pytest.approx(4.32)
    assert "surface_multiplier" in FORMULA_TEXT


def test_scaling_duration_scales_exposure_linearly_on_every_surface(kb: KnowledgeBase) -> None:
    double = {**FOOTWORK, "duration_min": 20}
    for surface in [None, *(s.value for s in Surface)]:
        one = _regional(kb, [FOOTWORK], surface)
        two = _regional(kb, [double], surface)
        assert [(e.region_id, e.load_type) for e in one.exposures] == [
            (e.region_id, e.load_type) for e in two.exposures
        ]
        for a, b in zip(one.exposures, two.exposures, strict=True):
            assert b.value == pytest.approx(2 * a.value)


def test_surface_does_not_change_upper_limb_exposure(kb: KnowledgeBase) -> None:
    """Section 7.3: only impact/deceleration are modified, so upper-limb regions (and hence
    the side split of section 8) are surface-independent."""
    hard = _regional(kb, [SERVES_100, RALLY_20], "hard")
    for surface in Surface:
        other = _regional(kb, [SERVES_100, RALLY_20], surface.value)
        for region in UPPER:
            assert other.region_totals[region] == hard.region_totals[region]


def test_surface_session_is_deterministic(kb: KnowledgeBase) -> None:
    a = _regional(kb, [FOOTWORK, SERVES_100, SQUAT], "grass")
    b = _regional(kb, [FOOTWORK, SERVES_100, SQUAT], "grass")
    assert a.model_dump_json() == b.model_dump_json()


def test_contributions_sum_to_exposure_values_with_a_surface(kb: KnowledgeBase) -> None:
    result = _regional(kb, [FOOTWORK, SIDE_TO_SIDE, SERVES_100, SQUAT], "clay")
    for exposure in result.exposures:
        assert exposure.value > 0
        assert sum(c.value for c in exposure.contributions) == pytest.approx(exposure.value)
    for region, total in result.region_totals.items():
        assert total == pytest.approx(
            sum(e.value for e in result.exposures if e.region_id == region)
        )


# === section 8: dominant/non-dominant split ==================================================

# Hand computation for SERVES_100 (s 0.9, conf 0.6) + RALLY_20 (s 0.75, conf 0.75) + OHP (unsplit):
# shoulder: serve muscular 15 x 0.8 = 12, joint 12, tendon 15 x 0.6 = 9, repetition 15 -> 48
#           rally muscular 20 x 0.4 = 8, repetition 20 x 0.6 = 12 -> 20
#           ohp muscular 7.5 x 1.0 = 7.5, joint 7.5 x 0.8 = 6 -> 13.5
#   total 81.5; dominant 0.9 x 48 + 0.75 x 20 = 43.2 + 15 = 58.2
#   non_dominant 0.1 x 48 + 0.25 x 20 = 4.8 + 5 = 9.8; unsplit 13.5
#   dominant_pct 58.2 / 68 x 100 = 85.588...; confidence (48 x 0.6 + 20 x 0.75) / 68 = 43.8 / 68
# elbow: serve joint 9, tendon 9, repetition 15 x 0.8 = 12 -> 30; rally repetition 8; ohp joint 3
#   dominant 27 + 6 = 33; non_dominant 3 + 2 = 5; unsplit 3; pct 33 / 38 x 100
# forearm_wrist: serve muscular 6, repetition 9 -> 15; rally muscular 8, repetition 12 -> 20
#   dominant 13.5 + 15 = 28.5; non_dominant 1.5 + 5 = 6.5; unsplit 0; pct 28.5 / 35 x 100
# KB 0.5.0 regions (engine 0.5.1 splits them too):
# upper_arm: serve muscular 15 x 0.6 = 9, repetition 9 -> 18; rally muscular 20 x 0.4 = 8,
#            repetition 8 -> 16; ohp muscular 7.5 x 0.8 = 6
#   dominant 0.9 x 18 + 0.75 x 16 = 16.2 + 12 = 28.2; non_dominant 1.8 + 4 = 5.8; unsplit 6;
#   pct 28.2 / 34 x 100
# hand: serve muscular 15 x 0.4 = 6, repetition 15 x 0.6 = 9 -> 15; rally muscular 20 x 0.4 = 8,
#       repetition 20 x 0.6 = 12 -> 20; ohp muscular 7.5 x 0.2 = 1.5
#   dominant 0.9 x 15 + 0.75 x 20 = 13.5 + 15 = 28.5; non_dominant 1.5 + 5 = 6.5; unsplit 1.5;
#   pct 28.5 / 35 x 100


def _assert_shoulder(split: Any, side: Handedness) -> None:
    assert split.dominant_side is side
    assert split.dominant == pytest.approx(58.2)
    assert split.non_dominant == pytest.approx(9.8)
    assert split.unsplit == pytest.approx(13.5)
    assert split.dominant_pct == pytest.approx(58.2 / 68 * 100)
    assert split.confidence == pytest.approx(43.8 / 68)
    assert split.unit == "AU" and split.label == "Estimated"


def test_factors_record_dominant_side_share_for_tennis_entries(kb: KnowledgeBase) -> None:
    regional = _regional(kb, [SERVES_100, RALLY_20, OHP])
    assert [f.dominant_side_share for f in regional.activity_factors] == [0.9, 0.75, None]


def test_session_side_split_mixed_serve_rally_and_unsplit_strength(kb: KnowledgeBase) -> None:
    regional = _regional(kb, [SERVES_100, RALLY_20, OHP])
    assert regional.region_totals["shoulder"] == pytest.approx(81.5)
    splits = side_split_for_session(regional, Handedness.RIGHT)
    assert list(splits) == ["elbow", "forearm_wrist", "hand", "shoulder", "upper_arm"]
    _assert_shoulder(splits["shoulder"], Handedness.RIGHT)
    elbow = splits["elbow"]
    assert (elbow.dominant, elbow.non_dominant, elbow.unsplit) == (
        pytest.approx(33.0),
        pytest.approx(5.0),
        pytest.approx(3.0),
    )
    assert elbow.dominant_pct == pytest.approx(33 / 38 * 100)
    forearm = splits["forearm_wrist"]
    assert (forearm.dominant, forearm.non_dominant, forearm.unsplit) == (
        pytest.approx(28.5),
        pytest.approx(6.5),
        pytest.approx(0.0),
    )
    upper_arm = splits["upper_arm"]
    assert (upper_arm.dominant, upper_arm.non_dominant, upper_arm.unsplit) == (
        pytest.approx(28.2),
        pytest.approx(5.8),
        pytest.approx(6.0),
    )
    assert upper_arm.dominant_pct == pytest.approx(28.2 / 34 * 100)
    hand = splits["hand"]
    assert (hand.dominant, hand.non_dominant, hand.unsplit) == (
        pytest.approx(28.5),
        pytest.approx(6.5),
        pytest.approx(1.5),
    )
    assert hand.dominant_pct == pytest.approx(28.5 / 35 * 100)
    for region, split in splits.items():
        assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(
            regional.region_totals[region]
        )


def test_session_side_split_is_empty_without_handedness(kb: KnowledgeBase) -> None:
    assert side_split_for_session(_regional(kb, [SERVES_100, RALLY_20]), None) == {}


def test_session_side_split_null_for_only_unsplit_contributions(kb: KnowledgeBase) -> None:
    # overhead press alone loads shoulder and elbow but has no share: no split anywhere
    assert side_split_for_session(_regional(kb, [OHP]), Handedness.RIGHT) == {}


def test_session_side_split_for_a_pre_0_3_0_row_is_unsplit() -> None:
    """A stored row without `activity_factors` (or without shares) cannot be split."""
    row = RegionalLoadResult(
        kb_version="0.1.0",
        exposures=[
            RegionExposure(
                region_id="shoulder",
                load_type="repetition",
                value=15.0,
                confidence=0.6,
                contributions=[
                    Contribution(activity_index=0, canonical_id="tennis_serve_practice", value=15)
                ],
            )
        ],
        region_totals={"shoulder": 15.0},
        unmapped=[],
    )
    assert side_split_for_session(row, Handedness.LEFT) == {}


def test_weekly_side_split_over_two_sessions(kb: KnowledgeBase) -> None:
    # serve + overhead press on Monday, rally on Wednesday: same contributions as the session test
    week = [
        _input(kb, 1, MONDAY, [SERVES_100, OHP]),
        _input(kb, 2, MONDAY + D(days=2), [RALLY_20]),
    ]
    s = _week(kb, week, handedness=Handedness.RIGHT)
    shoulder = _region(s, "shoulder")
    assert shoulder.total == pytest.approx(81.5)
    _assert_shoulder(shoulder.side_split, Handedness.RIGHT)
    for region in s.regions:
        if region.region_id in UPPER:
            split = region.side_split
            assert split is not None
            assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(
                region.total
            )
        else:
            assert region.side_split is None, region.region_id


def test_weekly_side_split_null_without_handedness(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, [SERVES_100, RALLY_20, OHP])]
    s = _week(kb, week)
    assert all(region.side_split is None for region in s.regions)


def test_left_and_right_handedness_give_identical_numbers(kb: KnowledgeBase) -> None:
    week = [_input(kb, 1, MONDAY, [SERVES_100, RALLY_20, OHP])]
    left = _week(kb, week, handedness=Handedness.LEFT)
    right = _week(kb, week, handedness=Handedness.RIGHT)
    _assert_shoulder(_region(left, "shoulder").side_split, Handedness.LEFT)
    _assert_shoulder(_region(right, "shoulder").side_split, Handedness.RIGHT)
    for a, b in zip(left.regions, right.regions, strict=True):
        if a.side_split is None:
            assert b.side_split is None
            continue
        assert b.side_split is not None
        assert a.side_split.model_dump(exclude={"dominant_side"}) == b.side_split.model_dump(
            exclude={"dominant_side"}
        )


def test_weekly_side_split_ignores_history(kb: KnowledgeBase) -> None:
    history = [_input(kb, 9, MONDAY - D(days=3), [OHP])]  # unsplit shoulder work last week
    week = [_input(kb, 1, MONDAY, [SERVES_100])]
    split = _region(_week(kb, week, history, Handedness.RIGHT), "shoulder").side_split
    # only this week's serve: dominant 0.9 x 48 = 43.2, non 4.8, unsplit 0
    assert split.dominant == pytest.approx(43.2)
    assert split.non_dominant == pytest.approx(4.8)
    assert split.unsplit == 0.0
    assert split.dominant_pct == pytest.approx(90.0)


def test_side_split_core_edge_shares() -> None:
    # s = 0.5 gives 50/50
    half = side_split([SidePart(10.0, 0.5, 0.6)], Handedness.RIGHT)
    assert half is not None
    assert (half.dominant, half.non_dominant, half.dominant_pct) == (5.0, 5.0, 50.0)
    # s = 1.0 gives non_dominant = 0
    full = side_split([SidePart(10.0, 1.0, 0.6), SidePart(4.0, None, 0.9)], Handedness.LEFT)
    assert full is not None
    assert (full.dominant, full.non_dominant, full.unsplit, full.dominant_pct) == (
        10.0,
        0.0,
        4.0,
        100.0,
    )
    # confidence only over the shared parts: 0.6 (the unsplit part's 0.9 is ignored)
    assert full.confidence == pytest.approx(0.6)
    # only unsplit, empty, or no handedness: null
    assert side_split([SidePart(4.0, None, 0.9)], Handedness.RIGHT) is None
    assert side_split([], Handedness.RIGHT) is None
    assert side_split([SidePart(10.0, 0.5, 0.6)], None) is None


# === section 6.9: regions that dropped to zero ===============================================


def test_region_that_dropped_to_zero_is_listed_last_with_minus_100(kb: KnowledgeBase) -> None:
    # previous week: serve practice -> shoulder 48, elbow 30, forearm_wrist 15, lumbar, trunk,
    # knee, calves, whole_body and (KB 0.5.0) upper_arm, hand, neck, foot; two weeks ago:
    # overhead press -> shoulder 13.5, upper_back 3, ...
    history = [
        _input(kb, 2, MONDAY - D(days=7), [SERVES_100]),
        _input(kb, 3, MONDAY - D(days=14), [OHP]),
    ]
    # this week: footwork only (quadriceps, hip_glutes, hip_adductors, calves, achilles,
    # ankle_foot, knee, whole_body and (KB 0.5.0) foot, shin)
    week = [_input(kb, 1, MONDAY, [FOOTWORK])]
    s = _week(kb, week, history, Handedness.RIGHT)
    ids = [r.region_id for r in s.regions]
    # dropped to zero: the serve's regions not loaded by footwork, by id, after every loaded one
    # (KB 0.5.0 adds the serve's hand, neck and upper_arm; its foot is loaded by footwork too)
    dropped = [
        "elbow", "forearm_wrist", "hand", "lumbar", "neck", "shoulder", "trunk_obliques",
        "upper_arm",
    ]  # fmt: skip
    assert ids[-len(dropped) :] == dropped
    assert all(r.total > 0 for r in s.regions[: -len(dropped)])
    # upper_back and the OHP-only load are two weeks old: not listed
    assert "upper_back" not in ids
    shoulder = _region(s, "shoulder")
    assert shoulder.total == 0.0
    assert shoulder.by_load_type == {} and shoulder.top_contributors == []
    assert shoulder.sessions == 0 and shoulder.confidence is None
    assert [d.total for d in shoulder.by_day] == [0.0] * 7
    assert [d.date for d in shoulder.by_day] == [d.date for d in s.days]
    assert shoulder.side_split is None  # handedness given, but nothing to split
    # previous 48 -> (0 - 48) / 48 x 100 = -100; 4-week mean (48 + 13.5) / 2 = 30.75 -> -100
    assert shoulder.change_vs_previous_week_pct == -100.0
    assert shoulder.change_vs_4_week_average_pct == -100.0
    # zero regions add nothing to the weekly confidence: all footwork exposures are 0.6
    assert s.confidence == pytest.approx(0.6)
    assert shoulder.name == kb.body_regions["shoulder"].name


def test_no_dropped_regions_without_a_logged_previous_week(kb: KnowledgeBase) -> None:
    history = [_input(kb, 2, MONDAY - D(days=14), [SERVES_100])]
    s = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK])], history)
    assert all(r.total > 0 for r in s.regions)


def test_empty_week_after_a_loaded_week_lists_only_zero_regions(kb: KnowledgeBase) -> None:
    history = [_input(kb, 2, MONDAY - D(days=7), [SERVES_100])]
    s = _week(kb, [], history, Handedness.RIGHT)
    assert [r.region_id for r in s.regions] == sorted(_regional(kb, [SERVES_100]).region_totals)
    assert all(r.total == 0.0 and r.change_vs_previous_week_pct == -100.0 for r in s.regions)
    assert s.confidence is None


# === section 9: serve totals =================================================================


def test_serve_count_per_session(kb: KnowledgeBase) -> None:
    activities = [
        # serve practice: counted whatever the unit (the fast path writes "reps")
        {**SERVES_100, "count": 80, "count_unit": "reps", "confidence": 0.9},
        # match with a serve count in "Serves": counted (normalised), no duration -> unmapped
        make_activity(
            name_raw="match",
            canonical_id="tennis_match",
            kind="match",
            duration_min=None,
            count=40,
            count_unit="Serves",
            confidence=0.6,
            source="ai_estimated",
        ),
        # match counted in games: not counted
        make_activity(
            name_raw="match",
            canonical_id="tennis_match",
            kind="match",
            duration_min=60,
            count=12,
            count_unit="games",
        ),
        # point play / overhead / mini tennis: never counted
        make_activity(
            name_raw="points",
            canonical_id="tennis_point_play",
            count=30,
            count_unit="serves",
        ),
        make_activity(
            name_raw="overheads",
            canonical_id="tennis_overhead_drill",
            count=20,
            count_unit="serves",
        ),
        {**MINI, "count": 50, "count_unit": "serve"},
    ]
    regional = _regional(kb, activities)
    # 80 + 40 = 120
    assert regional.serve_count == 120
    # count-weighted confidence (80 x 0.9 + 40 x 0.6) / 120 = 96 / 120 = 0.8
    assert regional.serve_confidence == pytest.approx(0.8)
    assert regional.serve_source is Source.AI_ESTIMATED
    assert [(u.activity_index, u.reason_code) for u in regional.unmapped] == [
        (1, "missing_quantity")
    ]
    assert {"tennis_serve_practice", "tennis_match"} == SERVE_ACTIVITY_IDS


def test_serve_unit_spelling_serve_is_counted_for_a_match(kb: KnowledgeBase) -> None:
    match = make_activity(
        name_raw="match",
        canonical_id="tennis_match",
        kind="match",
        duration_min=90,
        count=55,
        count_unit=" serve ",
    )
    assert _regional(kb, [match]).serve_count == 55


def test_serve_practice_without_count_is_unmapped_with_zero_serves(kb: KnowledgeBase) -> None:
    serves = {**SERVES_100, "count": None, "count_unit": None, "duration_min": 30}
    regional = _regional(kb, [serves])
    assert regional.serve_count == 0
    assert regional.serve_confidence is None and regional.serve_source is None
    assert regional.unmapped[0].reason_code == "missing_quantity"


def test_surface_does_not_change_serve_count(kb: KnowledgeBase) -> None:
    assert _regional(kb, [SERVES_100], "clay").serve_count == 100


def test_pre_0_3_0_row_reads_as_zero_serves() -> None:
    stored = {
        "kb_version": "0.1.0",
        "exposures": [],
        "region_totals": {},
        "unmapped": [],
        "activity_factors": [
            {
                "activity_index": 0,
                "canonical_id": "tennis_serve_practice",
                "base_unit": "count",
                "base_units": 80.0,
                "intensity": "moderate",
                "intensity_defaulted": False,
                "intensity_multiplier": 1.0,
                "unit_scale": 0.15,
                "mapping_confidence": "moderate",
                "mapping_factor": 0.75,
                "scaled_units": 12.0,
                "confidence": 0.6,
            }
        ],
    }
    row = RegionalLoadResult.model_validate(stored)
    assert row.serve_count == 0 and row.serve_confidence is None
    factors = row.activity_factors[0]
    assert factors.surface is None and factors.surface_multipliers is None
    assert factors.dominant_side_share is None


def _serves(kb: KnowledgeBase, n: int, day: dt.date, count: int, **kw: Any) -> SessionLoadInput:
    return _input(kb, n, day, [{**SERVES_100, "count": count, **kw}])


def test_weekly_serve_totals_and_deltas(kb: KnowledgeBase) -> None:
    match_40 = make_activity(
        name_raw="match",
        canonical_id="tennis_match",
        kind="match",
        duration_min=90,
        count=40,
        count_unit="serves",
        confidence=0.6,
    )
    week = [
        _serves(kb, 1, MONDAY, 80, confidence=0.9),
        _input(kb, 2, MONDAY + D(days=3), [match_40], source=Source.AI_ESTIMATED),
        _input(kb, 3, MONDAY + D(days=4), [RALLY_20]),  # logged, no serves
    ]
    history = [
        _serves(kb, 10, MONDAY - D(days=5), 100),  # week -1: 100
        _input(kb, 11, MONDAY - D(days=12), [RALLY_20]),  # week -2: logged, 0 serves
        # week -3 unlogged (excluded)
        _serves(kb, 12, MONDAY - D(days=28), 60),  # week -4: 60 + 80 = 140
        _serves(kb, 13, MONDAY - D(days=23), 80),
        _serves(kb, 14, MONDAY - D(days=40), 500),  # older than 4 weeks: ignored
    ]
    serves = _week(kb, week, history).serves
    assert serves.total == 120  # 80 + 40
    assert [d.total for d in serves.by_day] == [80, 0, 0, 40, 0, 0, 0]
    assert [d.date for d in serves.by_day] == [MONDAY + D(days=i) for i in range(7)]
    assert serves.sessions == 2
    # vs previous week: (120 - 100) / 100 x 100 = 20
    assert serves.change_vs_previous_week_pct == pytest.approx(20.0)
    # 4-week mean over logged weeks (100 + 0 + 140) / 3 = 80 -> (120 - 80) / 80 x 100 = 50
    assert serves.change_vs_4_week_average_pct == pytest.approx(50.0)
    # confidence (80 x 0.9 + 40 x 0.6) / 120 = 0.8; least certain source: reported
    # (the counted activities are reported; the session source does not count)
    assert serves.confidence == pytest.approx(0.8)
    assert serves.source is Source.REPORTED
    assert serves.unit == "serves" and serves.label == "Reported"


def test_weekly_serves_source_is_least_certain_counted_activity(kb: KnowledgeBase) -> None:
    week = [
        _serves(kb, 1, MONDAY, 10),
        _serves(kb, 2, MONDAY + D(days=1), 10, source="video"),
    ]
    assert _week(kb, week).serves.source is Source.VIDEO


def test_weekly_serves_none_with_zero_baseline_and_unlogged_previous(kb: KnowledgeBase) -> None:
    # no serves this week; previous week logged without serves -> baseline 0 -> null deltas
    history = [_input(kb, 9, MONDAY - D(days=2), [RALLY_20])]
    serves = _week(kb, [_input(kb, 1, MONDAY, [RALLY_20])], history).serves
    assert serves.total == 0 and serves.sessions == 0
    assert serves.change_vs_previous_week_pct is None
    assert serves.change_vs_4_week_average_pct is None
    assert serves.confidence is None and serves.source is None
    # previous week unlogged, an older logged week with serves: previous delta null,
    # 4-week mean 50 -> (30 - 50) / 50 x 100 = -40
    history = [_serves(kb, 9, MONDAY - D(days=20), 50)]
    serves = _week(kb, [_serves(kb, 1, MONDAY, 30)], history).serves
    assert serves.change_vs_previous_week_pct is None
    assert serves.change_vs_4_week_average_pct == pytest.approx(-40.0)


def test_weekly_serves_drop_to_zero_is_minus_100(kb: KnowledgeBase) -> None:
    history = [_serves(kb, 9, MONDAY - D(days=7), 90)]
    serves = _week(kb, [_input(kb, 1, MONDAY, [RALLY_20])], history).serves
    # (0 - 90) / 90 x 100 = -100 for both descriptors
    assert serves.change_vs_previous_week_pct == -100.0
    assert serves.change_vs_4_week_average_pct == -100.0
    assert serves.confidence is None and serves.source is None


def test_empty_week_and_no_history_has_zero_serves(kb: KnowledgeBase) -> None:
    s = _week(kb, [])
    assert s.serves.total == 0 and [d.total for d in s.serves.by_day] == [0] * 7
    assert s.regions == []


# === determinism and invariants ==============================================================


def test_weekly_summary_is_deterministic_and_order_independent(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, [SERVES_100, OHP], surface="clay"),
        _input(kb, 2, MONDAY + D(days=2), [RALLY_20, FOOTWORK], surface="grass"),
        _input(kb, 3, MONDAY + D(days=5), [SIDE_TO_SIDE, MINI]),
    ]
    history = [
        _input(kb, 4, MONDAY - D(days=6), [SERVES_100, SQUAT], surface="hard"),
        _input(kb, 5, MONDAY - D(days=17), [RALLY_20]),
    ]
    first = _week(kb, week, history, Handedness.LEFT).model_dump_json()
    shuffled_week = list(week)
    shuffled_history = list(history)
    random.Random(7).shuffle(shuffled_week)
    random.Random(7).shuffle(shuffled_history)
    assert _week(kb, shuffled_week, shuffled_history, Handedness.LEFT).model_dump_json() == first


def test_invariants_hold_with_surfaces_splits_and_dropped_regions(kb: KnowledgeBase) -> None:
    week = [
        _input(kb, 1, MONDAY, [SERVES_100, OHP, FOOTWORK], surface="clay"),
        _input(kb, 2, MONDAY + D(days=3), [RALLY_20, SQUAT], surface="carpet"),
    ]
    history = [_input(kb, 3, MONDAY - D(days=7), [SIDE_TO_SIDE, {**OHP, "sets": 5}])]
    s = _week(kb, week, history, Handedness.RIGHT)
    keys = [(-r.total, r.region_id) for r in s.regions]
    assert keys == sorted(keys)
    for region in s.regions:
        assert region.total >= 0
        assert sum(region.by_load_type.values()) == pytest.approx(region.total)
        assert sum(c.value for c in region.top_contributors) == pytest.approx(region.total)
        assert sum(d.total for d in region.by_day) == pytest.approx(region.total)
        if region.side_split is not None:
            split = region.side_split
            assert region.region_id in UPPER
            assert split.dominant + split.non_dominant + split.unsplit == pytest.approx(
                region.total
            )
            assert 50.0 <= split.dominant_pct <= 100.0
    assert s.serves.total == 100
    assert sum(d.total for d in s.serves.by_day) == s.serves.total
    assert s.engine_version == "0.8.0"


# === surface_adjusted (engine 0.3.1, LOAD_MODEL.md 6.9 and 7.4) ================================


def _adjusted(s: WeeklySummary) -> dict[str, bool]:
    return {r.region_id: r.surface_adjusted for r in s.regions}


def test_surface_adjusted_follows_the_load_type_multiplier_on_clay(kb: KnowledgeBase) -> None:
    # Footwork on clay (engine 0.3.2): impact x 0.9, everything else (deceleration included)
    # x 1.0. Only the regions with an impact weight are adjusted: ankle_foot (impact 0.2) and,
    # from KB 0.5.0, foot (impact 0.4) and shin (impact 0.4); quadriceps (decel 0.8),
    # hip_adductors (decel 0.6) and knee (decel 0.6) no longer are. hip_glutes, calves, achilles
    # (muscular/tendon) and whole_body (metabolic/neuromuscular) only have 1.0 load types.
    s = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK], surface="clay")])
    assert _adjusted(s) == {
        "quadriceps": False,
        "hip_adductors": False,
        "knee": False,
        "ankle_foot": True,
        "foot": True,
        "shin": True,
        "hip_glutes": False,
        "calves": False,
        "achilles": False,
        "whole_body": False,
    }
    assert s.surface_adjusted is True


def test_surface_adjusted_on_grass_only_touches_impact(kb: KnowledgeBase) -> None:
    # grass (engine 0.3.2): impact 0.9, deceleration 1.0 -> only the regions with an impact
    # weight: ankle_foot (0.2) and, from KB 0.5.0, foot (0.4) and shin (0.4)
    s = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK], surface="grass")])
    assert {r for r, adjusted in _adjusted(s).items() if adjusted} == {
        "ankle_foot", "foot", "shin"
    }  # fmt: skip
    assert s.surface_adjusted is True


@pytest.mark.parametrize("surface", [None, "hard", "indoor_hard", "carpet", "other"])
def test_surface_adjusted_is_false_when_every_multiplier_is_one(
    kb: KnowledgeBase, surface: str | None
) -> None:
    # no surface: the modifier does not apply; hard/indoor_hard/carpet (engine 0.3.2)/other:
    # it applies at 1.0
    s = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK, SIDE_TO_SIDE], surface=surface)])
    assert s.regions and not any(_adjusted(s).values())
    assert s.surface_adjusted is False


def test_surface_adjusted_ignores_non_tennis_entries_on_clay(kb: KnowledgeBase) -> None:
    # back squat in a clay session: the modifier does not apply to a strength entry
    s = _week(kb, [_input(kb, 1, MONDAY, [SQUAT], surface="clay")])
    assert not any(_adjusted(s).values()) and s.surface_adjusted is False


def test_surface_adjusted_is_true_when_any_contribution_was_adjusted(kb: KnowledgeBase) -> None:
    # knee: squat (no surface, Tuesday; knee joint/tendon) + serves on clay (Monday; knee
    # impact 0.4 x 0.9) -> adjusted; the squat alone would not be (previous test)
    s = _week(
        kb,
        [
            _input(kb, 1, MONDAY, [SERVES_100], surface="clay"),
            _input(kb, 2, MONDAY + D(days=1), [SQUAT]),
        ],
    )
    knee = next(r for r in s.regions if r.region_id == "knee")
    contributors = {c.canonical_id for c in knee.top_contributors}
    assert contributors == {"back_squat", "tennis_serve_practice"}
    assert knee.surface_adjusted is True


def test_surface_adjusted_only_looks_at_the_week_not_history(kb: KnowledgeBase) -> None:
    # clay footwork last week, hard footwork this week: nothing this week is adjusted, and a
    # region that dropped to zero is never adjusted
    history = [_input(kb, 9, MONDAY - D(days=7), [FOOTWORK, SERVES_100], surface="clay")]
    s = _week(kb, [_input(kb, 1, MONDAY, [FOOTWORK], surface="hard")], history)
    assert any(r.total == 0.0 for r in s.regions)  # serve regions dropped to zero
    assert not any(_adjusted(s).values()) and s.surface_adjusted is False


def test_surface_adjusted_is_false_for_rows_without_factors(kb: KnowledgeBase) -> None:
    # a pre-0.3.0 row has no activity_factors: nothing says a multiplier applied
    legacy = _input(kb, 1, MONDAY, [FOOTWORK], surface="clay")
    legacy = legacy.model_copy(
        update={"regional": legacy.regional.model_copy(update={"activity_factors": []})}
    )
    s = _week(kb, [legacy])
    assert not any(_adjusted(s).values()) and s.surface_adjusted is False


def test_empty_week_is_not_surface_adjusted(kb: KnowledgeBase) -> None:
    assert _week(kb, []).surface_adjusted is False
