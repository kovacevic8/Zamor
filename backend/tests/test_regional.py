import pytest
from pydantic import ValidationError

from app.knowledge.models import KnowledgeBase, MappingConfidence
from app.load_engine.explain import FORMULA_TEXT, explain_activities
from app.load_engine.regional import compute_regional_exposure, intensity_from_rpe
from app.schemas.common import Intensity
from app.schemas.load import (
    RegionalLoadResult,
    RegionExposure,
    UnmappedActivity,
    reason_code_from_text,
)
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_activity, make_session


def _get(exposures: list[RegionExposure], region: str, load_type: str) -> RegionExposure:
    matches = [e for e in exposures if e.region_id == region and e.load_type == load_type]
    assert len(matches) == 1, f"expected one exposure for {region}/{load_type}"
    return matches[0]


def test_side_to_side_hand_computed(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(make_session())
    result = compute_regional_exposure(session, kb)
    quad = _get(result.exposures, "quadriceps", "deceleration")
    # 5 min x high (1.3) x unit_scale 1.3 x weight 1.0 = 8.45
    assert quad.value == pytest.approx(8.45)
    # activity confidence 0.8 x moderate mapping 0.75 = 0.6
    assert quad.confidence == pytest.approx(0.6)
    assert result.kb_version == kb.version
    assert result.unmapped == []


def test_serve_count_uses_session_rpe(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(
                    name_raw="serves",
                    canonical_id="tennis_serve_practice",
                    duration_min=30,
                    count=80,
                    count_unit="serves",
                    intensity=None,
                )
            ],
            session_rpe=8,
        )
    )
    result = compute_regional_exposure(session, kb)
    # 80 serves x high (RPE 8 -> 1.3) x unit_scale 0.15 x weight 1.0 = 15.6
    assert _get(result.exposures, "shoulder", "repetition").value == pytest.approx(15.6)


def test_defaulted_intensity_lowers_confidence(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(
                    name_raw="trap bar",
                    canonical_id="trap_bar_deadlift",
                    kind="strength",
                    duration_min=None,
                    sets=4,
                    reps=5,
                    load_kg=100,
                    intensity=None,
                    confidence=0.9,
                )
            ]
        )
    )
    glutes = _get(compute_regional_exposure(session, kb).exposures, "hip_glutes", "muscular")
    # KB 0.7.0: 4 sets x moderate 1.0 x unit_scale 3.0 x weight 1.0 = 12.0
    # (until then: 4x5 = 20 reps x 1.0 x 0.3 = 6.0)
    assert glutes.value == pytest.approx(12.0)
    # 0.9 x 0.75 x defaulted-intensity penalty 0.8 = 0.54
    assert glutes.confidence == pytest.approx(0.54)


def test_contributions_sum_to_totals(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(),
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
            ]
        )
    )
    result = compute_regional_exposure(session, kb)
    for exposure in result.exposures:
        assert exposure.value == pytest.approx(sum(c.value for c in exposure.contributions))
        assert exposure.value > 0
    for region, total in result.region_totals.items():
        assert total == pytest.approx(
            sum(e.value for e in result.exposures if e.region_id == region)
        )


def test_duration_scales_linearly(kb: KnowledgeBase) -> None:
    short = compute_regional_exposure(ParsedSession.model_validate(make_session()), kb)
    long = compute_regional_exposure(
        ParsedSession.model_validate(make_session([make_activity(duration_min=10)])), kb
    )
    for region, total in short.region_totals.items():
        assert long.region_totals[region] == pytest.approx(total * 2)


def test_unmapped_activities_are_reported_not_dropped(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(name_raw="mystery drill", canonical_id=None),
                make_activity(name_raw="ghost", canonical_id="does_not_exist"),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
            ]
        )
    )
    result = compute_regional_exposure(session, kb)
    assert [u.activity_index for u in result.unmapped] == [0, 1, 2]
    assert "missing quantity" in result.unmapped[2].reason
    assert result.exposures == []


@pytest.mark.parametrize(
    ("rpe", "expected"),
    [
        (0, Intensity.VERY_LOW),
        (2, Intensity.VERY_LOW),
        (3, Intensity.LOW),
        (6, Intensity.MODERATE),
        (8, Intensity.HIGH),
        (8.5, Intensity.VERY_HIGH),
        (10, Intensity.VERY_HIGH),
    ],
)
def test_intensity_from_rpe(rpe: float, expected: Intensity) -> None:
    assert intensity_from_rpe(rpe) is expected


# --- activity_factors (Phase 2) ------------------------------------------------------------


def test_activity_factors_for_the_conftest_session(kb: KnowledgeBase) -> None:
    result = compute_regional_exposure(ParsedSession.model_validate(make_session()), kb)
    assert len(result.activity_factors) == 1
    f = result.activity_factors[0]
    assert f.activity_index == 0
    assert f.canonical_id == "tennis_side_to_side_drill"
    assert f.base_unit == "minutes"
    assert f.base_units == 5
    assert f.intensity is Intensity.HIGH
    assert f.intensity_defaulted is False
    assert f.intensity_multiplier == pytest.approx(1.3)
    assert f.unit_scale == pytest.approx(kb.activities["tennis_side_to_side_drill"].unit_scale)
    assert f.unit_scale == pytest.approx(1.3)
    assert f.mapping_confidence is MappingConfidence.MODERATE
    assert f.mapping_factor == pytest.approx(0.75)
    # scaled = 5 min x high 1.3 x unit_scale 1.3 = 8.45
    assert f.scaled_units == pytest.approx(5 * 1.3 * 1.3)
    assert f.scaled_units == pytest.approx(8.45)
    # activity confidence 0.8 x moderate mapping 0.75 = 0.6 (intensity given, no penalty)
    assert f.confidence == pytest.approx(0.8 * 0.75)


def test_activity_factors_for_a_defaulted_intensity(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(
                    name_raw="trap bar",
                    canonical_id="trap_bar_deadlift",
                    kind="strength",
                    duration_min=None,
                    sets=4,
                    reps=5,
                    intensity=None,
                    confidence=0.9,
                )
            ]
        )
    )
    f = compute_regional_exposure(session, kb).activity_factors[0]
    assert f.base_unit == "sets"  # KB 0.7.0: strength entries are measured in sets
    assert f.base_units == 4  # 4 sets (x 5 reps: the reps are not part of the estimate)
    assert f.intensity is Intensity.MODERATE
    assert f.intensity_defaulted is True
    assert f.intensity_multiplier == pytest.approx(1.0)
    assert f.unit_scale == pytest.approx(3.0)
    # 4 x 1.0 x 3.0 = 12.0
    assert f.scaled_units == pytest.approx(12.0)
    # 0.9 x moderate mapping 0.75 x defaulted-intensity penalty 0.8 = 0.54
    assert f.confidence == pytest.approx(0.9 * 0.75 * 0.8)
    assert f.confidence == pytest.approx(0.54)


def test_activity_factors_follow_activity_order_and_skip_unmapped(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(name_raw="mystery drill", canonical_id=None),
                make_activity(),
                make_activity(name_raw="ghost", canonical_id="does_not_exist"),
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
            ]
        )
    )
    result = compute_regional_exposure(session, kb)
    assert [f.activity_index for f in result.activity_factors] == [1, 3]
    assert [f.canonical_id for f in result.activity_factors] == [
        "tennis_side_to_side_drill",
        "tennis_footwork_drill",
    ]
    assert [u.activity_index for u in result.unmapped] == [0, 2, 4]


def test_every_contribution_is_scaled_units_times_a_kb_weight(kb: KnowledgeBase) -> None:
    """Property: contribution = scaled_units x weight[region][load_type] for the activity."""
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(),
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
            ]
        )
    )
    result = compute_regional_exposure(session, kb)
    factors = {f.activity_index: f for f in result.activity_factors}
    seen = 0
    for exposure in result.exposures:
        for c in exposure.contributions:
            f = factors[c.activity_index]
            weight = kb.activities[f.canonical_id].regions[exposure.region_id][exposure.load_type]
            assert c.value == pytest.approx(f.scaled_units * weight)
            assert f.scaled_units == pytest.approx(
                f.base_units * f.intensity_multiplier * f.unit_scale
            )
            seen += 1
    assert seen > 0


def test_activity_factors_default_to_empty_for_old_results() -> None:
    """Estimates stored before engine 0.2.0 validate without the field (backward compatible)."""
    old = RegionalLoadResult.model_validate(
        {"kb_version": "0.1.0", "exposures": [], "region_totals": {}, "unmapped": []}
    )
    assert old.activity_factors == []


# --- unmapped reason codes (engine 0.2.1, LOAD_MODEL.md 6.11) -------------------------------


def test_each_unmapped_cause_gets_its_stable_reason_code(kb: KnowledgeBase) -> None:
    """no canonical_id -> no_match; id not in the KB -> unknown_id; no value for the entry's
    base unit (count for serves, sets for a lift) -> missing_quantity. The text stays."""
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(name_raw="mystery drill", canonical_id=None),
                make_activity(name_raw="ghost", canonical_id="does_not_exist"),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
                make_activity(
                    name_raw="trap bar",
                    canonical_id="trap_bar_deadlift",
                    kind="strength",
                    duration_min=5,
                ),
            ]
        )
    )
    result = compute_regional_exposure(session, kb)
    assert [(u.activity_index, u.reason_code) for u in result.unmapped] == [
        (0, "no_match"),
        (1, "unknown_id"),
        (2, "missing_quantity"),
        (3, "missing_quantity"),
    ]
    assert [u.reason for u in result.unmapped] == [
        "no confident knowledge-base match",
        "unknown canonical_id 'does_not_exist'",
        "missing quantity for base unit 'count'",
        "missing quantity for base unit 'sets'",
    ]
    # the legacy text-derivation agrees with every code the engine emits today
    for u in result.unmapped:
        assert reason_code_from_text(u.reason) == u.reason_code
    assert result.exposures == [] and result.activity_factors == []


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("no confident knowledge-base match", "no_match"),
        ("unknown canonical_id 'nope'", "unknown_id"),
        ("missing quantity for base unit 'count'", "missing_quantity"),
        ("missing quantity for base unit 'reps'", "missing_quantity"),
        ("missing quantity for base unit 'minutes'", "missing_quantity"),
        ("some text an older engine wrote", "no_match"),
        ("", "no_match"),
    ],
)
def test_legacy_unmapped_json_without_reason_code_gets_one_from_the_text(
    reason: str, expected: str
) -> None:
    """`load_estimates.regional` rows written before engine 0.2.1 have no `reason_code`; the
    before-validator derives it from the text prefix so `RegionalLoadResult` still validates."""
    legacy = {"activity_index": 1, "name_raw": "x", "reason": reason}
    assert reason_code_from_text(reason) == expected
    assert UnmappedActivity.model_validate(legacy).reason_code == expected
    old = RegionalLoadResult.model_validate(
        {"kb_version": "0.1.0", "exposures": [], "region_totals": {}, "unmapped": [legacy]}
    )
    assert old.unmapped[0].reason_code == expected
    assert old.unmapped[0].reason == reason
    assert old.unmapped[0].activity_index == 1


def test_unmapped_reason_code_is_kept_when_given_validated_and_round_trips() -> None:
    explicit = UnmappedActivity.model_validate(
        {"activity_index": 0, "name_raw": "x", "reason": "whatever", "reason_code": "unknown_id"}
    )
    assert explicit.reason_code == "unknown_id"  # an explicit code is never overridden
    dumped = explicit.model_dump(mode="json")
    assert dumped == {
        "activity_index": 0,
        "name_raw": "x",
        "reason": "whatever",
        "reason_code": "unknown_id",
        "ai_state": None,  # 2026-12-03, additive: no AI estimate was asked for
        "ai_reason_code": None,
    }
    assert UnmappedActivity.model_validate(dumped) == explicit
    with pytest.raises(ValidationError):
        UnmappedActivity.model_validate(
            {"activity_index": 0, "name_raw": "x", "reason": "whatever", "reason_code": "bogus"}
        )
    with pytest.raises(ValidationError):  # the validator never invents a reason
        UnmappedActivity.model_validate({"activity_index": 0, "name_raw": "x"})
    with pytest.raises(ValidationError):  # nor derives a code from a non-string reason
        UnmappedActivity.model_validate({"activity_index": 0, "name_raw": "x", "reason": None})


def test_stored_regional_json_round_trips_with_reason_codes(kb: KnowledgeBase) -> None:
    """What `services/load.py` stores (`model_dump(mode="json")`) validates back unchanged."""
    session = ParsedSession.model_validate(
        make_session([make_activity(), make_activity(name_raw="mystery", canonical_id=None)])
    )
    result = compute_regional_exposure(session, kb)
    dumped = result.model_dump(mode="json")
    assert dumped["unmapped"] == [
        {
            "activity_index": 1,
            "name_raw": "mystery",
            "reason": "no confident knowledge-base match",
            "reason_code": "no_match",
            "ai_state": None,  # 2026-12-03, additive: no AI estimate was asked for
            "ai_reason_code": None,
        }
    ]
    assert RegionalLoadResult.model_validate(dumped) == result


# --- explain_activities (Phase 2) -----------------------------------------------------------


def test_explain_activities_rows_for_mapped_and_unmapped(kb: KnowledgeBase) -> None:
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(assumptions=["assumed 5 minutes"]),
                make_activity(name_raw="mystery drill", canonical_id=None),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
            ]
        )
    )
    regional = compute_regional_exposure(session, kb)
    rows = explain_activities(session, regional, kb)
    assert [r.position for r in rows] == [0, 1, 2]

    mapped = rows[0]
    assert mapped.name_raw == "side to side hitting"
    assert mapped.canonical_id == "tennis_side_to_side_drill"
    assert mapped.name == "Side-to-side groundstroke drill"
    assert mapped.factors is not None and mapped.factors.activity_index == 0
    assert mapped.unmapped_reason is None
    assert mapped.assumptions == ["assumed 5 minutes"]
    # side-to-side maps 16 regions with 24 (region, load_type) weights in the KB (12 and 19
    # until KB 0.4.0; KB 0.5.0 adds upper_arm {repetition}, hand {muscular, repetition},
    # shin {muscular} and foot {deceleration})
    assert len(mapped.exposures) == sum(
        len(w) for w in kb.activities["tennis_side_to_side_drill"].regions.values()
    )
    assert len(mapped.exposures) == 24
    # quadriceps/deceleration: 8.45 x 1.0; confidence is the activity's own (0.8 x 0.75)
    quad = _get(mapped.exposures, "quadriceps", "deceleration")
    assert quad.value == pytest.approx(8.45)
    assert quad.confidence == pytest.approx(0.6)
    assert [c.activity_index for c in quad.contributions] == [0]

    unmapped = rows[1]
    assert unmapped.canonical_id is None
    assert unmapped.name is None
    assert unmapped.factors is None
    assert unmapped.unmapped_reason == "no confident knowledge-base match"
    assert unmapped.exposures == []

    # known id but no quantity: the KB name is still shown next to the reason
    missing = rows[2]
    assert missing.canonical_id == "tennis_serve_practice"
    assert missing.name == "Serve practice"
    assert missing.factors is None
    assert missing.unmapped_reason is not None and "missing quantity" in missing.unmapped_reason
    assert missing.exposures == []


def test_explain_activities_slices_sum_back_to_the_session_exposures(kb: KnowledgeBase) -> None:
    """Property: per-activity exposure slices re-sum to the session's (region, load_type) totals."""
    session = ParsedSession.model_validate(
        make_session(
            [
                make_activity(),
                make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
            ]
        )
    )
    regional = compute_regional_exposure(session, kb)
    rows = explain_activities(session, regional, kb)
    for exposure in regional.exposures:
        slices = [
            e
            for row in rows
            for e in row.exposures
            if e.region_id == exposure.region_id and e.load_type == exposure.load_type
        ]
        assert len(slices) == len(exposure.contributions)
        assert sum(e.value for e in slices) == pytest.approx(exposure.value)
    # quadriceps/muscular: side-to-side 8.45 x 0.8 = 6.76, footwork 7.8 x 0.6 = 4.68
    assert _get(rows[0].exposures, "quadriceps", "muscular").value == pytest.approx(6.76)
    assert _get(rows[1].exposures, "quadriceps", "muscular").value == pytest.approx(4.68)


def test_formula_text_matches_load_model_doc() -> None:
    # engine 0.3.0 adds the surface term (LOAD_MODEL.md section 7.4)
    assert FORMULA_TEXT == (
        "exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight "
        "(surface_multiplier: tennis activities only, 1.0 otherwise); "
        "session load = duration_min x session_rpe"
    )
