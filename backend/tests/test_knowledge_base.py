from pathlib import Path

import pytest
import yaml

from app.knowledge.loader import DEFAULT_KB_DIR, KnowledgeBaseError, load_knowledge_base
from app.knowledge.models import KnowledgeBase, normalize_alias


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
