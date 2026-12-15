"""KB 0.6.0: `structures.yaml` and the movement patterns' `structure_emphasis`
(docs/LOAD_MODEL.md section 13, knowledge_base/README.md "Structures"). The loader rejects
unknown ids, shares that do not sum to 1.0 per region, a region without a structure and a factor
outside {0.5, 1.5, 2.0}."""

import json
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.knowledge.loader import DEFAULT_KB_DIR, KnowledgeBaseError, load_knowledge_base
from app.knowledge.models import (
    STRUCTURE_EMPHASIS_FACTORS,
    STRUCTURELESS_REGIONS,
    KnowledgeBase,
    StructureKind,
)

CONTRACT = DEFAULT_KB_DIR.parents[1] / "tools" / "anatomy" / "structures.json"
DRAWN = {
    "latissimus_dorsi",
    "rectus_abdominis",
    "patellar_tendon",
    "quadriceps_tendon",
    "plantar_fascia",
}


def _copy_kb(tmp_path: Path) -> Path:
    target = tmp_path / "kb"
    shutil.copytree(DEFAULT_KB_DIR, target)
    return target


def _edit(kb_dir: Path, name: str) -> tuple[Path, Any]:
    path = kb_dir / name
    return path, yaml.safe_load(path.read_text(encoding="utf-8"))


def _structure(data: Any, structure_id: str) -> dict[str, Any]:
    (entry,) = [s for s in data["structures"] if s["id"] == structure_id]
    return entry  # type: ignore[no-any-return]


def _pattern(data: Any, pattern_id: str) -> dict[str, Any]:
    (entry,) = [p for p in data["movement_patterns"] if p["id"] == pattern_id]
    return entry  # type: ignore[no-any-return]


def test_kb_version_is_0_6_0(kb: KnowledgeBase) -> None:
    # The structures came with 0.6.0; the current knowledge base is 0.7.0 (body areas, strength
    # entries in sets, sites). No structure, share or emphasis factor changed in 0.7.0.
    assert kb.version == "0.7.0"


def test_114_structures_and_every_mapped_region_has_one(kb: KnowledgeBase) -> None:
    assert len(kb.structures) == 114
    for region_id in kb.body_regions:
        members = kb.structures_of(region_id)
        if region_id in STRUCTURELESS_REGIONS:
            assert members == []
        else:
            assert members, region_id
    assert kb.structures_of("no_such_region") == []


def test_shares_of_each_region_sum_to_one(kb: KnowledgeBase) -> None:
    totals: dict[str, float] = defaultdict(float)
    for structure in kb.structures.values():
        assert 0 < structure.base_share <= 1
        totals[structure.region] += structure.base_share
    assert set(totals) == set(kb.body_regions) - STRUCTURELESS_REGIONS
    for region_id, total in totals.items():
        assert total == pytest.approx(1.0, abs=1e-9), region_id


def test_structures_match_the_anatomy_contract(kb: KnowledgeBase) -> None:
    """ids, names, kinds and regions are exactly those of tools/anatomy/structures.json."""
    if not CONTRACT.is_file():
        pytest.skip("tools/anatomy/structures.json is not in this checkout")
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert {(s["id"], s["name"], s["kind"], s["region"]) for s in contract} == {
        (s.id, s.name, s.kind.value, s.region) for s in kb.structures.values()
    }
    assert {s["id"] for s in contract if s.get("drawn")} == DRAWN
    # a measured volume in the knowledge base is the contract's
    volumes = {s["id"]: s["volume_cm3"] for s in contract}
    for structure in kb.structures.values():
        if structure.volume_cm3 is not None:
            assert structure.volume_cm3 == volumes[structure.id], structure.id


def test_drawn_and_non_muscle_structures_are_hand_set_with_a_note(kb: KnowledgeBase) -> None:
    for structure in kb.structures.values():
        hand_set = structure.id in DRAWN or structure.kind is not StructureKind.MUSCLE
        if hand_set:
            assert structure.share_basis == "expert_estimate", structure.id
        if structure.share_basis == "expert_estimate":
            assert structure.volume_cm3 is None, structure.id  # a placeholder is never used
            assert structure.evidence, structure.id
            assert all(e.type == "expert_estimate" for e in structure.evidence)
            assert all(e.citation is None for e in structure.evidence)
        else:
            assert structure.kind is StructureKind.MUSCLE
            assert structure.volume_cm3 is not None


def test_muscle_shares_are_in_proportion_to_volume(kb: KnowledgeBase) -> None:
    """Hand-checked on the calves (all four by volume, 877.9 cm3 in total) and on the foot
    (plantar fascia 0.4 and long plantar ligament 0.1 hand-set; the muscles share 0.5)."""
    calves = {s.id: s for s in kb.structures_of("calves")}
    assert calves["soleus"].base_share == pytest.approx(320.5 / 877.9, abs=1e-3)
    assert calves["gastrocnemius_medial"].base_share == pytest.approx(308.8 / 877.9, abs=1e-3)
    assert calves["plantaris"].base_share == pytest.approx(32.8 / 877.9, abs=1e-3)
    foot = {s.id: s for s in kb.structures_of("foot")}
    assert foot["plantar_fascia"].base_share == 0.4
    assert foot["long_plantar_ligament"].base_share == 0.1
    muscle_volume = sum(s.volume_cm3 or 0.0 for s in foot.values())
    assert muscle_volume == pytest.approx(47.2)
    assert foot["flexor_digitorum_brevis"].base_share == pytest.approx(0.5 * 14.6 / 47.2, abs=1e-3)


def test_hand_set_regions(kb: KnowledgeBase) -> None:
    assert {s.id: s.base_share for s in kb.structures_of("achilles")} == {"achilles_tendon": 1.0}
    assert {s.id: s.base_share for s in kb.structures_of("knee")} == {
        "patellar_tendon": 0.4,
        "quadriceps_tendon": 0.3,
        "iliotibial_band": 0.2,
        "popliteus": 0.1,
    }
    assert kb.structures["latissimus_dorsi"].base_share == 0.4
    assert kb.structures["rectus_abdominis"].base_share == 0.4


def test_emphasis_uses_known_structures_and_allowed_factors(kb: KnowledgeBase) -> None:
    assert {0.5, 1.5, 2.0} == STRUCTURE_EMPHASIS_FACTORS
    with_emphasis = 0
    for pattern in kb.movement_patterns.values():
        for structure_id, factor in pattern.structure_emphasis.items():
            assert structure_id in kb.structures, (pattern.id, structure_id)
            assert factor in STRUCTURE_EMPHASIS_FACTORS, (pattern.id, structure_id)
        if pattern.structure_emphasis:
            with_emphasis += 1
            assert pattern.structure_emphasis_evidence, pattern.id
            # nothing is cited: every factor is an expert estimate pending review
            for evidence in pattern.structure_emphasis_evidence:
                assert evidence.type == "expert_estimate" and evidence.citation is None
                assert "not yet reviewed by a sport scientist" in evidence.note
    assert with_emphasis >= 30
    # a few of the anatomy facts the factors encode
    patterns = kb.movement_patterns
    assert patterns["squat"].structure_emphasis["rectus_femoris"] == 0.5
    assert patterns["squat"].structure_emphasis["vastus_lateralis"] == 1.5
    assert patterns["sprint"].structure_emphasis["biceps_femoris_long_head"] == 2.0
    assert patterns["overhead_serve_throw"].structure_emphasis["subscapularis"] == 2.0
    assert patterns["striking"].structure_emphasis["extensor_carpi_radialis_brevis"] == 2.0
    assert patterns["landing"].structure_emphasis["patellar_tendon"] == 2.0
    assert patterns["kicking"].structure_emphasis["rectus_femoris"] == 2.0
    assert patterns["hip_adduction"].structure_emphasis["adductor_longus"] == 2.0
    assert patterns["isometric_hold"].structure_emphasis == {}


def test_evidence_notes_pass_the_safety_checker(kb: KnowledgeBase) -> None:
    from app.safety.language import find_violations

    notes = [e.note for s in kb.structures.values() for e in s.evidence]
    notes += [e.note for p in kb.movement_patterns.values() for e in p.structure_emphasis_evidence]
    notes += [s.name for s in kb.structures.values()]
    for note in notes:
        assert find_violations(note) == [], note


# --- the loader rejects invalid files -----------------------------------------------------


def test_unknown_region_on_a_structure_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    _structure(data, "soleus")["region"] = "spleen"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="soleus: unknown body region 'spleen'"):
        load_knowledge_base(kb_dir)


def test_structure_on_whole_body_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    _structure(data, "plantaris")["region"] = "whole_body"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="region 'whole_body' has no structures"):
        load_knowledge_base(kb_dir)


def test_duplicate_structure_id_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    data["structures"].append(dict(_structure(data, "soleus")))
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="soleus: duplicate structure id"):
        load_knowledge_base(kb_dir)


def test_shares_not_summing_to_one_are_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    _structure(data, "patellar_tendon")["base_share"] = 0.5
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(
        KnowledgeBaseError, match=r"base_share of region 'knee' sums to 1\.100000, not 1\.0"
    ):
        load_knowledge_base(kb_dir)


def test_region_without_a_structure_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    data["structures"] = [s for s in data["structures"] if s["region"] != "achilles"]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="body region 'achilles' has no structure"):
        load_knowledge_base(kb_dir)


def test_volume_share_out_of_proportion_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    soleus, plantaris = _structure(data, "soleus"), _structure(data, "plantaris")
    soleus["base_share"] = round(soleus["base_share"] - 0.1, 4)
    plantaris["base_share"] = round(plantaris["base_share"] + 0.1, 4)  # the sum is still 1.0
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match=r"soleus: base_share .* is not in proportion"):
        load_knowledge_base(kb_dir)


def test_volume_basis_on_a_tendon_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    tendon = _structure(data, "patellar_tendon")
    tendon["share_basis"] = "volume"
    tendon["volume_cm3"] = 1.0
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="only allowed for a muscle"):
        load_knowledge_base(kb_dir)


def test_hand_set_share_without_a_note_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "structures.yaml")
    del _structure(data, "iliotibial_band")["evidence"]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="iliotibial_band: a hand-set base_share needs"):
        load_knowledge_base(kb_dir)


def test_unknown_structure_in_emphasis_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "movement_patterns.yaml")
    _pattern(data, "squat")["structure_emphasis"]["funny_bone"] = 1.5
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="squat: unknown structure 'funny_bone'"):
        load_knowledge_base(kb_dir)


@pytest.mark.parametrize("factor", [0.0, 0.75, 1.0, 1.2, 3.0, -1.5])
def test_factor_outside_the_allowed_set_is_rejected(tmp_path: Path, factor: float) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "movement_patterns.yaml")
    _pattern(data, "squat")["structure_emphasis"]["rectus_femoris"] = factor
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match=r"allowed values are 0\.5, 1\.5, 2\.0"):
        load_knowledge_base(kb_dir)


def test_emphasis_without_evidence_is_rejected(tmp_path: Path) -> None:
    kb_dir = _copy_kb(tmp_path)
    path, data = _edit(kb_dir, "movement_patterns.yaml")
    del _pattern(data, "jog")["structure_emphasis_evidence"]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(KnowledgeBaseError, match="jog: structure_emphasis needs"):
        load_knowledge_base(kb_dir)
