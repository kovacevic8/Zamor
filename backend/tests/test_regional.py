import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine.regional import compute_regional_exposure, intensity_from_rpe
from app.schemas.common import Intensity
from app.schemas.load import RegionExposure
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
    # 4x5 = 20 reps x moderate 1.0 x unit_scale 0.3 x weight 1.0 = 6.0
    assert glutes.value == pytest.approx(6.0)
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
