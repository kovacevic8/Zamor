"""KB 0.7.0: `body_areas.yaml`, the pain-log body areas and the region -> area mapping
(health log, package H1; `knowledge_base/README.md`). The areas are not load regions: nothing
here feeds an estimate. The loader rejects a mapping that is incomplete or names an unknown id.
"""

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.knowledge.loader import DEFAULT_KB_DIR, KnowledgeBaseError, load_knowledge_base
from app.knowledge.models import KnowledgeBase


def _kb_with(tmp_path: Path, change: Any) -> Path:
    target = tmp_path / "kb"
    shutil.copytree(DEFAULT_KB_DIR, target)
    path = target / "body_areas.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return target


def test_changelog_and_readme_record_the_body_areas(kb: KnowledgeBase) -> None:
    assert tuple(int(part) for part in kb.version.split(".")) >= (0, 7, 0)
    changelog = (DEFAULT_KB_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 0.7.0" in changelog and "`body_areas.yaml`" in changelog
    assert "`body_areas.yaml`" in (DEFAULT_KB_DIR / "README.md").read_text(encoding="utf-8")


def test_the_18_areas_are_in_the_file_in_order_and_no_region_was_added_or_renamed(
    kb: KnowledgeBase,
) -> None:
    assert list(kb.body_areas) == [
        "head", "neck", "shoulder", "upper_arm", "elbow", "forearm", "wrist", "hand", "chest",
        "thoracic_spine", "lumbosacral", "abdomen", "hip_groin", "thigh", "knee", "lower_leg",
        "ankle", "foot",
    ]  # fmt: skip
    assert all(area.name and area.name[0].isupper() for area in kb.body_areas.values())
    # The load regions are exactly the 22 they were (21 plus whole_body): region ids are
    # permanent and the areas were not added to them.
    assert list(kb.body_regions) == [
        "neck", "shoulder", "upper_arm", "elbow", "forearm_wrist", "hand", "upper_back", "chest",
        "trunk_obliques", "lumbar", "hip_glutes", "hip_adductors", "hip_flexors", "quadriceps",
        "hamstrings", "knee", "calves", "shin", "achilles", "ankle_foot", "foot", "whole_body",
    ]  # fmt: skip


def test_every_region_but_whole_body_maps_to_exactly_one_known_area(kb: KnowledgeBase) -> None:
    assert set(kb.region_to_area) == set(kb.body_regions) - {"whole_body"}
    assert set(kb.region_to_area.values()) <= set(kb.body_areas)
    assert len(kb.region_to_area) == 21
    # Areas with no load region behind them can only be logged as areas.
    assert set(kb.body_areas) - set(kb.region_to_area.values()) == {"head", "wrist"}


def test_no_activity_pattern_or_structure_refers_to_an_area(kb: KnowledgeBase) -> None:
    area_only = set(kb.body_areas) - set(kb.body_regions)
    for activity in kb.activities.values():
        assert area_only.isdisjoint(activity.regions), activity.id
    assert area_only.isdisjoint(structure.region for structure in kb.structures.values())


def test_a_region_without_an_area_is_rejected(tmp_path: Path) -> None:
    kb_dir = _kb_with(tmp_path, lambda data: data["region_to_area"].pop("knee"))
    with pytest.raises(KnowledgeBaseError, match="region 'knee' maps to no body area"):
        load_knowledge_base(kb_dir)


def test_an_unknown_area_or_region_in_the_mapping_is_rejected(tmp_path: Path) -> None:
    kb_dir = _kb_with(tmp_path, lambda data: data["region_to_area"].update(knee="kneecap"))
    with pytest.raises(KnowledgeBaseError, match="unknown body area 'kneecap'"):
        load_knowledge_base(kb_dir)
    other = tmp_path / "second"
    other.mkdir()
    kb_dir = _kb_with(other, lambda data: data["region_to_area"].update(spleen="abdomen"))
    with pytest.raises(KnowledgeBaseError, match="region_to_area:spleen: unknown body region"):
        load_knowledge_base(kb_dir)


def test_whole_body_may_not_be_given_an_area_and_duplicate_ids_are_rejected(
    tmp_path: Path,
) -> None:
    kb_dir = _kb_with(tmp_path, lambda data: data["region_to_area"].update(whole_body="chest"))
    with pytest.raises(KnowledgeBaseError, match="whole_body: this region has no body area"):
        load_knowledge_base(kb_dir)
    other = tmp_path / "second"
    other.mkdir()
    kb_dir = _kb_with(other, lambda data: data["body_areas"].append({"id": "head", "name": "H"}))
    with pytest.raises(KnowledgeBaseError, match="duplicate id 'head'"):
        load_knowledge_base(kb_dir)


def test_a_knowledge_base_without_the_file_loads_with_no_areas(tmp_path: Path) -> None:
    target = tmp_path / "kb"
    shutil.copytree(DEFAULT_KB_DIR, target)
    (target / "body_areas.yaml").unlink()
    loaded = load_knowledge_base(target)
    assert loaded.body_areas == {} and loaded.region_to_area == {}
    assert loaded.area_of_region("knee") is None
