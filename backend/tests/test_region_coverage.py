"""KB 0.5.0 region coverage (docs/LOAD_MODEL.md section 12, knowledge_base/CHANGELOG.md 0.5.0).

Five regions were added so the body map is covered from the neck down: neck, upper_arm, hand,
shin and foot. `ankle_foot` kept its id (stored estimates and soreness entries reference it) and
is now displayed as "Ankle". These tests pin the region list, the per-sport coverage of the new
regions, the rule that shared the old ankle_foot impact weight with foot, and the staleness of
rows stored with KB 0.4.0. Expected values are written out by hand, not read from the engine.
"""

import datetime as dt
from uuid import UUID

import pytest
import yaml

from app.knowledge.loader import DEFAULT_KB_DIR
from app.knowledge.models import UPPER_LIMB_REGIONS, KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import is_stale, session_estimate_confidence, weekly_summary
from app.load_engine.regional import compute_regional_exposure
from app.safety.language import find_violations
from app.schemas.common import Source, Sport
from app.schemas.load import Contribution, RegionalLoadResult, RegionExposure, SessionLoadInput
from app.schemas.parsed_session import ParsedSession
from tests.conftest import make_activity, make_session

MONDAY = dt.date(2026, 10, 5)

# The 16 regions plus whole_body that existed up to KB 0.4.0: none may be renamed or removed.
REGIONS_UNTIL_0_4_0 = {
    "shoulder", "elbow", "forearm_wrist", "upper_back", "chest", "trunk_obliques", "lumbar",
    "hip_glutes", "hip_adductors", "hip_flexors", "quadriceps", "hamstrings", "knee", "calves",
    "achilles", "ankle_foot", "whole_body",
}  # fmt: skip
NEW_REGIONS = {
    "neck": "Neck",
    "upper_arm": "Upper arm (biceps and triceps)",
    "hand": "Hand and fingers",
    "shin": "Shin (tibialis anterior and tibia)",
    "foot": "Foot (incl. plantar fascia)",
}

# Which new regions each sport must reach through at least one of its entries (the anatomical
# expectation: racket, bat, club and ball sports load the hand and upper arm; running-based
# sports the shin and foot; swimming the neck and arms; strength lifts the arm, grip and neck).
EXPECTED_BY_SPORT: dict[str, set[str]] = {
    "tennis": {"neck", "upper_arm", "hand", "shin", "foot"},
    "running": {"shin", "foot"},
    "strength": {"neck", "upper_arm", "hand"},
    "soccer": {"neck", "shin", "foot"},
    "basketball": {"upper_arm", "hand", "shin", "foot"},
    "swimming": {"neck", "upper_arm", "hand", "foot"},
    "baseball": {"upper_arm", "hand", "shin", "foot"},
    "softball": {"upper_arm", "hand"},
    "golf": {"neck", "upper_arm", "hand", "foot"},
    "volleyball": {"neck", "upper_arm", "hand", "shin", "foot"},
}

# ankle_foot `impact` weights of KB 0.4.0, copied from that release. KB 0.5.0 shares each one
# between ankle_foot and foot so that the two still sum to it.
ANKLE_FOOT_IMPACT_0_4_0 = {
    "tennis_overhead_drill": 0.4,
    "tennis_footwork_drill": 0.6,
    "easy_run": 0.6,
    "interval_run": 0.6,
    "jump_rope": 0.6,
    "running_training_session": 0.6,
    "running_race": 0.6,
    "tempo_run": 0.6,
    "long_run": 0.6,
    "strides": 0.4,
    "fartlek": 0.6,
    "treadmill_run": 0.4,
    "soccer_training_session": 0.6,
    "soccer_match": 0.6,
    "soccer_shooting_drill": 0.4,
    "soccer_conditioning_runs": 0.6,
    "basketball_training_session": 0.6,
    "basketball_game": 0.8,
    "basketball_scrimmage": 0.6,
    "basketball_conditioning_runs": 0.6,
    "basketball_rebounding_finishing_drill": 0.8,
    "golf_round": 0.2,
    "volleyball_training_session": 0.6,
    "volleyball_match": 0.8,
    "volleyball_serving_practice": 0.4,
    "volleyball_hitting_drill": 0.8,
    "volleyball_blocking_drill": 0.8,
}


# --- the region list ---------------------------------------------------------------------------


def test_region_list_is_the_old_one_plus_the_five_new_regions(kb: KnowledgeBase) -> None:
    assert kb.version == "0.7.0"  # the regions are unchanged since 0.5.0
    assert set(kb.body_regions) == REGIONS_UNTIL_0_4_0 | set(NEW_REGIONS)
    assert len(kb.body_regions) == 22  # 21 regions + whole_body
    for region_id, name in NEW_REGIONS.items():
        assert kb.body_regions[region_id].name == name


def test_ankle_foot_keeps_its_id_and_is_displayed_as_ankle(kb: KnowledgeBase) -> None:
    assert kb.body_regions["ankle_foot"].name == "Ankle"
    assert kb.body_regions["forearm_wrist"].name == "Forearm and wrist"
    assert "ankle" not in kb.body_regions and "wrist" not in kb.body_regions


def test_region_names_are_unique_and_pass_the_language_checker(kb: KnowledgeBase) -> None:
    names = [entry.name for entry in kb.body_regions.values()]
    assert len(set(names)) == len(names)
    for name in names:
        assert find_violations(name) == [], name


def test_every_region_id_in_every_activity_file_exists(kb: KnowledgeBase) -> None:
    """Read the YAML directly, so the check does not depend on the loader's own validation."""
    files = sorted((DEFAULT_KB_DIR / "activities").glob("*.yaml"))
    assert len(files) == 11
    seen = 0
    for path in files:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        for entry in raw["activities"]:
            seen += 1
            unknown = set(entry["regions"]) - set(kb.body_regions)
            assert not unknown, f"{path.name}:{entry['id']}: {sorted(unknown)}"
            assert set(entry["regions"]) == set(kb.activities[entry["id"]].regions)
    assert seen == len(kb.activities) == 80


def test_every_region_is_loaded_by_at_least_one_activity(kb: KnowledgeBase) -> None:
    used = {region for activity in kb.activities.values() for region in activity.regions}
    assert used == set(kb.body_regions)


# --- coverage of the new regions ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("sport", "region"),
    [(sport, region) for sport, regions in EXPECTED_BY_SPORT.items() for region in sorted(regions)],
)
def test_new_region_gets_exposure_from_each_sport_where_expected(
    kb: KnowledgeBase, sport: str, region: str
) -> None:
    entries = [
        a.id
        for a in kb.activities.values()
        if a.sport.value == sport and sum(a.regions.get(region, {}).values()) > 0
    ]
    assert entries, f"no {sport} entry loads {region}"


def test_expected_sports_are_the_ten_supported_sports() -> None:
    assert set(EXPECTED_BY_SPORT) == {
        "tennis", "running", "strength", "soccer", "basketball", "swimming", "baseball",
        "softball", "golf", "volleyball",
    }  # fmt: skip
    assert {s.value for s in Sport} >= set(EXPECTED_BY_SPORT)
    # every new region is expected in at least three sports
    for region in NEW_REGIONS:
        assert sum(region in regions for regions in EXPECTED_BY_SPORT.values()) >= 3, region


def test_running_entries_carry_no_arm_hand_or_neck_weights(kb: KnowledgeBase) -> None:
    """A region is added only where the movement involves it: running loads the legs."""
    for activity in kb.activities.values():
        if activity.sport is Sport.RUNNING:
            assert not {"neck", "upper_arm", "hand"} & set(activity.regions), activity.id


@pytest.mark.parametrize(
    ("activity_id", "regions"),
    [
        ("tennis_serve_practice", {"upper_arm", "hand", "neck", "foot"}),
        ("long_run", {"shin", "foot"}),
        ("swim_freestyle_set", {"neck", "upper_arm", "hand"}),
        ("baseball_pitching_bullpen", {"upper_arm", "hand"}),
        ("soccer_shooting_drill", {"shin", "foot"}),
        ("volleyball_blocking_drill", {"hand", "shin", "foot"}),
        ("pull_up", {"upper_arm", "hand"}),
        ("trap_bar_deadlift", {"hand"}),
        ("overhead_press", {"upper_arm", "neck"}),
    ],
)
def test_named_movements_load_the_expected_new_regions(
    kb: KnowledgeBase, activity_id: str, regions: set[str]
) -> None:
    assert regions <= set(kb.activities[activity_id].regions)


def test_new_region_weights_stay_on_the_coarse_grid_and_below_the_entry_maximum(
    kb: KnowledgeBase,
) -> None:
    for activity in kb.activities.values():
        old_max = max(
            w
            for region, weights in activity.regions.items()
            if region not in NEW_REGIONS
            for w in weights.values()
        )
        for region in NEW_REGIONS:
            for load_type, weight in activity.regions.get(region, {}).items():
                where = f"{activity.id}:{region}:{load_type}"
                assert weight in {0.2, 0.4, 0.6, 0.8, 1.0}, where
                assert weight <= old_max, where


def test_changed_entries_carry_a_kb_0_5_0_evidence_note(kb: KnowledgeBase) -> None:
    for activity in kb.activities.values():
        notes = [e for e in activity.evidence if e.note.startswith("KB 0.5.0 region coverage")]
        if NEW_REGIONS.keys() & activity.regions.keys():
            assert len(notes) == 1, activity.id
            assert notes[0].type == "expert_estimate"
            assert find_violations(notes[0].note) == [], activity.id
        else:
            assert notes == [], activity.id


# --- ankle / foot split ------------------------------------------------------------------------


def test_old_ankle_foot_impact_is_shared_with_foot_and_the_sum_is_unchanged(
    kb: KnowledgeBase,
) -> None:
    for activity_id, old in ANKLE_FOOT_IMPACT_0_4_0.items():
        regions = kb.activities[activity_id].regions
        ankle = regions.get("ankle_foot", {}).get("impact", 0.0)
        foot = regions.get("foot", {}).get("impact", 0.0)
        assert ankle + foot == pytest.approx(old), activity_id
        assert foot >= ankle, activity_id  # ground contact is at the foot: it takes the larger part
        assert foot > 0, activity_id


def test_no_other_entry_has_ankle_foot_impact(kb: KnowledgeBase) -> None:
    with_impact = {
        a.id for a in kb.activities.values() if "impact" in a.regions.get("ankle_foot", {})
    }
    assert with_impact <= set(ANKLE_FOOT_IMPACT_0_4_0)


def test_easy_run_ankle_and_foot_exposure_hand_computed(kb: KnowledgeBase) -> None:
    run = make_activity(
        name_raw="jog", canonical_id="easy_run", kind="conditioning", duration_min=10,
        intensity="moderate",
    )  # fmt: skip
    result = compute_regional_exposure(ParsedSession.model_validate(make_session([run])), kb)
    # scaled = 10 min x moderate 1.0 x unit_scale 0.8 = 8
    # KB 0.4.0: ankle_foot impact 0.6 -> 4.8
    # KB 0.5.0: ankle_foot impact 0.2 -> 1.6; foot impact 0.4 -> 3.2 (1.6 + 3.2 = 4.8) and
    #           tendon 0.4 -> 3.2, total 6.4; shin impact 0.4 -> 3.2 + muscular 0.4 -> 3.2 = 6.4
    assert result.region_totals["ankle_foot"] == pytest.approx(1.6)
    assert result.region_totals["foot"] == pytest.approx(6.4)
    assert result.region_totals["shin"] == pytest.approx(6.4)
    foot_impact = [
        e.value for e in result.exposures if (e.region_id, e.load_type) == ("foot", "impact")
    ]
    assert foot_impact == [pytest.approx(3.2)]
    # regions that existed before keep their KB 0.4.0 values: calves 8 x (0.6 + 0.6) = 9.6,
    # achilles 8 x 0.6 = 4.8, knee 8 x 0.4 = 3.2, whole_body 8 x 0.8 = 6.4
    assert result.region_totals["calves"] == pytest.approx(9.6)
    assert result.region_totals["achilles"] == pytest.approx(4.8)
    assert result.region_totals["knee"] == pytest.approx(3.2)
    assert result.region_totals["whole_body"] == pytest.approx(6.4)


def test_pull_up_grip_and_upper_arm_exposure_hand_computed(kb: KnowledgeBase) -> None:
    pull_ups = make_activity(
        name_raw="pull ups", canonical_id="pull_up", kind="strength", duration_min=None,
        sets=3, reps=10, intensity="moderate",
    )  # fmt: skip
    result = compute_regional_exposure(ParsedSession.model_validate(make_session([pull_ups])), kb)
    # scaled = 30 reps x 1.0 x unit_scale 0.3 = 9
    # upper_arm muscular 0.8 -> 7.2; hand muscular 0.6 -> 5.4;
    # unchanged: upper_back 1.0 -> 9.0; forearm_wrist 0.6 -> 5.4; shoulder 0.6 + 0.4 -> 9.0
    assert result.region_totals["upper_arm"] == pytest.approx(7.2)
    assert result.region_totals["hand"] == pytest.approx(5.4)
    assert result.region_totals["upper_back"] == pytest.approx(9.0)
    assert result.region_totals["forearm_wrist"] == pytest.approx(5.4)
    assert result.region_totals["shoulder"] == pytest.approx(9.0)


# --- surface modifier and side split -----------------------------------------------------------


def test_tennis_impact_weights_stay_on_lower_limb_regions(kb: KnowledgeBase) -> None:
    """docs/LOAD_MODEL.md 7.3: the surface multiplier scales `impact`, so a tennis entry must
    not carry impact on the hand, arm, neck or trunk."""
    lower_limb = {"knee", "calves", "shin", "achilles", "ankle_foot", "foot"}
    for activity in kb.activities.values():
        if activity.sport is not Sport.TENNIS:
            continue
        with_impact = {
            region for region, weights in activity.regions.items() if "impact" in weights
        }
        assert with_impact <= lower_limb, activity.id


def test_tennis_entries_without_impact_before_0_5_0_still_have_none(kb: KnowledgeBase) -> None:
    """The entries that did not respond to the surface in KB 0.4.0 still do not: their foot
    weight is `deceleration` (braking foot plants), which every surface leaves at x1.0."""
    for activity_id in (
        "tennis_side_to_side_drill",
        "tennis_groundstroke_rally",
        "tennis_mini_tennis",
        "tennis_volley_drill",
        "tennis_return_drill",
        "tennis_point_play",
        "tennis_match",
    ):
        regions = kb.activities[activity_id].regions
        assert not any("impact" in weights for weights in regions.values()), activity_id


def test_upper_arm_and_hand_are_part_of_the_side_split_regions(kb: KnowledgeBase) -> None:
    assert {"upper_arm", "hand"} <= UPPER_LIMB_REGIONS
    assert not {"neck", "shin", "foot", "ankle_foot"} & UPPER_LIMB_REGIONS
    # every tennis entry with a share loads the hand that holds the racket
    for activity in kb.activities.values():
        if activity.dominant_side_share is not None:
            assert "hand" in activity.regions, activity.id


# --- staleness of rows stored with KB 0.4.0 ----------------------------------------------------


def test_a_row_stored_with_kb_0_4_0_is_stale(kb: KnowledgeBase) -> None:
    # the versions every stored row had before this release
    assert is_stale("0.4.0", "0.5.0", kb.version, ENGINE_VERSION) is True
    # the KB alone is enough, whatever the engine
    assert is_stale("0.4.0", ENGINE_VERSION, kb.version, ENGINE_VERSION) is True
    assert is_stale(kb.version, ENGINE_VERSION, kb.version, ENGINE_VERSION) is False


def test_weekly_summary_counts_a_kb_0_4_0_row_as_stale_and_serves_it_as_stored(
    kb: KnowledgeBase,
) -> None:
    """A stale row is reported, not reinterpreted: its old ankle_foot value is used as stored and
    it has no exposure on the new regions until it is recomputed."""
    old = RegionalLoadResult(
        kb_version="0.4.0",
        exposures=[
            RegionExposure(
                region_id="ankle_foot",
                load_type="impact",
                value=4.8,  # easy run 10 min: 8 x 0.6 with the KB 0.4.0 weight
                confidence=0.6,
                contributions=[Contribution(activity_index=0, canonical_id="easy_run", value=4.8)],
            )
        ],
        region_totals={"ankle_foot": 4.8},
        unmapped=[],
    )
    stored = SessionLoadInput(
        session_id=UUID(int=1),
        session_date=MONDAY,
        sport=Sport.RUNNING,
        session_rpe_load=50.0,
        regional=old,
        confidence=session_estimate_confidence(old),
        source=Source.REPORTED,
        stale=is_stale(old.kb_version, "0.5.0", kb.version, ENGINE_VERSION),
    )
    summary = weekly_summary(
        [stored], MONDAY, kb=kb, kb_version=kb.version, engine_version=ENGINE_VERSION
    )
    assert summary.stale_estimates == 1
    assert [s.stale for s in summary.sessions] == [True]
    assert (summary.kb_version, summary.engine_version) == ("0.7.0", ENGINE_VERSION)
    assert [(r.region_id, r.name, r.total) for r in summary.regions] == [
        ("ankle_foot", "Ankle", pytest.approx(4.8))
    ]
