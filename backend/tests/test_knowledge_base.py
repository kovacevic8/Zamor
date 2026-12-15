from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.knowledge.loader import DEFAULT_KB_DIR, KnowledgeBaseError, load_knowledge_base
from app.knowledge.models import UPPER_LIMB_REGIONS, KnowledgeBase, normalize_alias


def test_kb_loads_and_has_version(kb: KnowledgeBase) -> None:
    assert kb.version.count(".") == 2
    assert len(kb.activities) >= 20


def test_every_activity_has_evidence_and_valid_refs(kb: KnowledgeBase) -> None:
    for act in kb.activities.values():
        assert act.evidence, act.id
        for region, weights in act.regions.items():
            assert region in kb.body_regions
            assert weights, f"{act.id}:{region} has no load types"
            assert all(0 <= w <= 1 for w in weights.values())


def test_changelog_mentions_current_version(kb: KnowledgeBase) -> None:
    changelog = (DEFAULT_KB_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {kb.version}" in changelog, "bump CHANGELOG.md when bumping version.yaml"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Side-to-side hitting", "tennis_side_to_side_drill"),
        ("TRAP BAR DL", "trap_bar_deadlift"),
        ("pallof", "pallof_press"),
        ("serves", "tennis_serve_practice"),
        ("RDLs", "romanian_deadlift"),
    ],
)
def test_alias_resolution(kb: KnowledgeBase, text: str, expected: str) -> None:
    resolved = kb.resolve(text)
    assert resolved is not None
    assert resolved.id == expected


def test_unknown_alias_returns_none(kb: KnowledgeBase) -> None:
    assert kb.resolve("underwater basket weaving") is None


def test_normalize_alias() -> None:
    assert normalize_alias("  Trap-Bar  DL! ") == "trap bar dl"


def _copy_kb(tmp_path: Path) -> Path:
    import shutil

    target = tmp_path / "kb"
    shutil.copytree(DEFAULT_KB_DIR, target)
    return target


def test_unknown_region_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path = kb_dir / "activities" / "mobility.yaml"
    data = yaml.safe_load(path.read_text())
    data["activities"][0]["regions"]["spleen"] = {"muscular": 0.2}
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="unknown body region 'spleen'"):
        load_knowledge_base(kb_dir)


def test_alias_collision_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path = kb_dir / "activities" / "mobility.yaml"
    data = yaml.safe_load(path.read_text())
    data["activities"][0]["aliases"].append("squats")
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="alias 'squats' already used by"):
        load_knowledge_base(kb_dir)


# --- dominant_side_share (Phase 4, docs/LOAD_MODEL.md section 8) ---------------------------


def _set_tennis_field(kb_dir: Path, activity_id: str, field: str, value: object) -> None:
    path = kb_dir / "activities" / "tennis.yaml"
    data = yaml.safe_load(path.read_text())
    entry = next(a for a in data["activities"] if a["id"] == activity_id)
    entry[field] = value
    path.write_text(yaml.safe_dump(data))


def test_shipped_dominant_side_shares_are_in_range(kb: KnowledgeBase) -> None:
    # Values are filled by the knowledge-curator; whatever ships must respect the bounds.
    for activity in kb.activities.values():
        if activity.dominant_side_share is not None:
            assert 0.5 <= activity.dominant_side_share <= 1.0


@pytest.mark.parametrize("share", [0.5, 0.8, 1.0])
def test_dominant_side_share_accepts_range_bounds(tmp_path: Path, share: float) -> None:
    kb_dir = _copy_kb(tmp_path)
    _set_tennis_field(kb_dir, "tennis_serve_practice", "dominant_side_share", share)
    kb = load_knowledge_base(kb_dir)
    assert kb.activities["tennis_serve_practice"].dominant_side_share == share


@pytest.mark.parametrize("share", [0.0, 0.49, 1.01, -0.5, 2.0])
def test_dominant_side_share_out_of_range_is_rejected(tmp_path: Path, share: float) -> None:
    kb_dir = _copy_kb(tmp_path)
    _set_tennis_field(kb_dir, "tennis_serve_practice", "dominant_side_share", share)
    with pytest.raises(ValidationError, match="dominant_side_share"):
        load_knowledge_base(kb_dir)


def test_dominant_side_share_explicit_null_is_allowed(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    _set_tennis_field(kb_dir, "tennis_serve_practice", "dominant_side_share", None)
    kb = load_knowledge_base(kb_dir)
    assert kb.activities["tennis_serve_practice"].dominant_side_share is None


def test_dominant_side_share_requires_an_upper_limb_region(tmp_path: Path) -> None:
    # tennis_footwork_drill loads no upper-limb region (shoulder, upper_arm, elbow, forearm_wrist,
    # hand; upper_arm and hand joined the set with KB 0.5.0): a share is meaningless.
    kb_dir = _copy_kb(tmp_path)
    _set_tennis_field(kb_dir, "tennis_footwork_drill", "dominant_side_share", 0.7)
    with pytest.raises(
        KnowledgeBaseError,
        match="tennis_footwork_drill: dominant_side_share is set but the entry loads none of "
        "elbow, forearm_wrist, hand, shoulder, upper_arm",
    ):
        load_knowledge_base(kb_dir)


@pytest.mark.parametrize("region", ["shoulder", "upper_arm", "elbow", "forearm_wrist", "hand"])
def test_dominant_side_share_accepts_any_single_upper_limb_region(
    tmp_path: Path, region: str
) -> None:
    # Footwork drill plus exactly one upper-limb region is enough for the rule.
    kb_dir = _copy_kb(tmp_path)
    path = kb_dir / "activities" / "tennis.yaml"
    data = yaml.safe_load(path.read_text())
    entry = next(a for a in data["activities"] if a["id"] == "tennis_footwork_drill")
    entry["regions"][region] = {"repetition": 0.2}
    entry["dominant_side_share"] = 0.6
    path.write_text(yaml.safe_dump(data))
    kb = load_knowledge_base(kb_dir)
    assert kb.activities["tennis_footwork_drill"].dominant_side_share == 0.6


def test_upper_limb_regions_exist_in_kb(kb: KnowledgeBase) -> None:
    # KB 0.5.0 / engine 0.5.1: upper_arm and hand are parts of the same arm and join the split.
    assert {"shoulder", "upper_arm", "elbow", "forearm_wrist", "hand"} == UPPER_LIMB_REGIONS
    assert kb.body_regions.keys() >= UPPER_LIMB_REGIONS


@pytest.mark.parametrize(
    ("file", "activity_id", "sport"),
    [("strength.yaml", "overhead_press", "strength"), ("mobility.yaml", None, None)],
)
def test_dominant_side_share_on_a_non_tennis_entry_is_rejected(
    tmp_path: Path, file: str, activity_id: str | None, sport: str | None
) -> None:
    # docs/LOAD_MODEL.md 8.2: the engine only reads shares on tennis entries, so a share on any
    # other entry would be silently ignored. overhead_press loads the shoulder and elbow, so
    # only the sport rule fires; for mobility, pick the first entry with an upper-limb region.
    kb_dir = _copy_kb(tmp_path)
    path = kb_dir / "activities" / file
    data = yaml.safe_load(path.read_text())
    if activity_id is None:
        entry = next(a for a in data["activities"] if UPPER_LIMB_REGIONS & a["regions"].keys())
    else:
        entry = next(a for a in data["activities"] if a["id"] == activity_id)
    entry["dominant_side_share"] = 0.7
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(
        KnowledgeBaseError,
        match=f"{entry['id']}: dominant_side_share is set on a '{sport or entry['sport']}' entry; "
        "only tennis entries may carry it",
    ):
        load_knowledge_base(kb_dir)


def test_shipped_dominant_side_shares_are_only_on_tennis_entries(kb: KnowledgeBase) -> None:
    for activity in kb.activities.values():
        if activity.dominant_side_share is not None:
            assert activity.sport == "tennis", activity.id
