"""`GET /api/v1/kb/activities` edge cases (docs/API.md "GET /kb/activities"): the whole
response equals an independent rendering of the documented contract over the real knowledge
base, every movement pattern and region is a named vocabulary entry, weights are the per-region
maximum over load types, ties in weight (after rounding) are broken by region id, the response
strings come only from the public vocabulary (no aliases, evidence, load-type tables, unit
scales or mapping confidence), and the list is the same for every athlete.
"""

from typing import Any

from fastapi.testclient import TestClient

from app.knowledge.models import ActivityDefinition, KnowledgeBase, MappingConfidence
from app.schemas.common import ActivityKind, Sport
from app.services.load import list_kb_activities
from tests.conftest import KB_ACTIVITIES_URL, collect_keys, collect_strings

PUBLIC_KEYS = {
    "kb_version",
    "items",
    "id",
    "name",
    "sport",
    "kind",
    "base_unit",
    "movement_patterns",
    "regions",
    "region_id",
    "weight",
}


def _expected_items(kb: KnowledgeBase) -> list[dict[str, Any]]:
    """The documented contract rendered independently of the service: items by name then id,
    patterns in KB order with vocabulary names, one region entry per region with the maximum
    load-type weight rounded to 2 decimals, by weight desc then region id."""
    items: list[dict[str, Any]] = []
    for definition in sorted(kb.activities.values(), key=lambda d: (d.name, d.id)):
        regions = [
            {
                "region_id": region_id,
                "name": kb.body_regions[region_id].name,
                "weight": round(max(weights.values()), 2),
            }
            for region_id, weights in definition.regions.items()
        ]
        regions.sort(key=lambda r: (-r["weight"], r["region_id"]))
        items.append(
            {
                "id": definition.id,
                "name": definition.name,
                "sport": definition.sport.value,
                "kind": definition.kind.value,
                "base_unit": definition.base_unit,
                "movement_patterns": [
                    {"id": pattern, "name": kb.movement_patterns[pattern].name}
                    for pattern in definition.movement_patterns
                ],
                "regions": regions,
            }
        )
    return items


def test_response_equals_an_independent_rendering_of_the_whole_kb(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    assert len(kb.activities) >= 20  # the real KB, not a stub
    expected = {"kb_version": kb.version, "items": _expected_items(kb)}
    assert list_kb_activities(kb).model_dump(mode="json") == expected
    res = auth_client.get(KB_ACTIVITIES_URL)
    assert res.status_code == 200, res.text
    assert res.json() == expected


def test_every_pattern_and_region_is_a_named_vocabulary_entry(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    items = auth_client.get(KB_ACTIVITIES_URL).json()["items"]
    assert len(items) == len(kb.activities)
    for item in items:
        assert item["movement_patterns"], item["id"]
        for pattern in item["movement_patterns"]:
            assert pattern["id"] in kb.movement_patterns, (item["id"], pattern)
            assert pattern["name"].strip(), (item["id"], pattern)
            assert pattern["name"] == kb.movement_patterns[pattern["id"]].name
        assert item["regions"], item["id"]
        for region in item["regions"]:
            assert region["region_id"] in kb.body_regions, (item["id"], region)
            assert region["name"].strip(), (item["id"], region)
            assert region["name"] == kb.body_regions[region["region_id"]].name
            assert 0.0 <= region["weight"] <= 1.0
            assert region["weight"] == round(region["weight"], 2)
    region_ids = {r["region_id"] for item in items for r in item["regions"]}
    assert region_ids <= set(kb.body_regions)
    assert "whole_body" in region_ids  # included when an entry has it; the UI decides


def test_weights_are_the_per_region_maximum_over_load_types_for_every_activity(
    kb: KnowledgeBase,
) -> None:
    """Iterates the real KB: for every activity and region the weight is the maximum of that
    region's per-load-type weights (rounded to 2 decimals) and the region order is weight desc
    then id, ties included (side-to-side has quadriceps and whole_body both at 1.0)."""
    out = list_kb_activities(kb)
    assert out.kb_version == kb.version
    for item in out.items:
        definition = kb.activities[item.id]
        for region in item.regions:
            by_load_type = definition.regions[region.region_id]
            assert region.weight == round(max(by_load_type.values()), 2), (item.id, region)
            assert region.weight >= round(min(by_load_type.values()), 2)
        assert [r.region_id for r in item.regions] == sorted(
            definition.regions,
            key=lambda rid: (-round(max(definition.regions[rid].values()), 2), rid),
        )
    # the maximum matters: at least one entry has differing load-type weights in a region
    assert any(
        len(set(weights.values())) > 1
        for definition in kb.activities.values()
        for weights in definition.regions.values()
    )
    side_to_side = next(i for i in out.items if i.id == "tennis_side_to_side_drill")
    assert [(r.region_id, r.weight) for r in side_to_side.regions[:2]] == [
        ("quadriceps", 1.0),
        ("whole_body", 1.0),
    ]


def test_region_order_breaks_ties_by_region_id_after_rounding(kb: KnowledgeBase) -> None:
    """Sorting uses the rounded weight: 0.804 and 0.8 are the same 0.8 and fall back to the
    region id, while 0.81 stays ahead. A real region (knee) and unknown ids mix the same way."""
    definition = ActivityDefinition.model_validate(
        {
            "id": "tie_drill",
            "name": "Tie drill",
            "sport": "tennis",
            "kind": "sport_drill",
            "base_unit": "minutes",
            "movement_patterns": ["striking"],
            "regions": {
                "zeta_region": {"muscular": 0.804},
                "alpha_region": {"impact": 0.8},
                "mid_region": {"tendon": 0.8, "joint": 0.1},
                "top_region": {"joint": 0.81},
                "knee": {"joint": 0.8},
            },
            "mapping_confidence": "low",
            "evidence": [{"type": "expert_estimate", "note": "test only"}],
        }
    )
    patched = kb.model_copy(update={"activities": {**kb.activities, "tie_drill": definition}})
    item = next(i for i in list_kb_activities(patched).items if i.id == "tie_drill")
    assert [(r.region_id, r.weight) for r in item.regions] == [
        ("top_region", 0.81),
        ("alpha_region", 0.8),
        ("knee", 0.8),
        ("mid_region", 0.8),
        ("zeta_region", 0.8),
    ]
    assert [r.name for r in item.regions][2] == "Knee (incl. patellar tendon)"


def test_response_strings_come_only_from_the_public_vocabulary(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """Every string value in the response is a KB id or display name, a sport/kind/base-unit
    value or the KB version. Aliases, evidence notes and citations, load-type ids and names,
    mapping confidence and region descriptions therefore never leave the server."""
    body = auth_client.get(KB_ACTIVITIES_URL).json()
    found: list[tuple[str, str]] = []
    collect_strings(body, found)
    served = {text for _, text in found}
    allowed = (
        {kb.version, "minutes", "reps", "sets", "count"}
        | {s.value for s in Sport}
        | {k.value for k in ActivityKind}
        | set(kb.activities)
        | {d.name for d in kb.activities.values()}
        | set(kb.movement_patterns)
        | {p.name for p in kb.movement_patterns.values()}
        | set(kb.body_regions)
        | {r.name for r in kb.body_regions.values()}
    )
    assert sorted(served - allowed) == []

    evidence = {e.note for d in kb.activities.values() for e in d.evidence}
    evidence |= {e.citation for d in kb.activities.values() for e in d.evidence if e.citation}
    assert evidence and served.isdisjoint(evidence)
    private_aliases = {a for d in kb.activities.values() for a in d.aliases} - allowed
    assert private_aliases and served.isdisjoint(private_aliases)
    # `deceleration` is both a movement-pattern id and a load-type id, hence the subtraction:
    # the load-type *tables* never appear (no load-type keys, checked below).
    assert served.isdisjoint(set(kb.load_types) - allowed)
    assert served.isdisjoint({lt.name for lt in kb.load_types.values()} - allowed)
    assert served.isdisjoint({c.value for c in MappingConfidence})
    descriptions = {r.description for r in kb.body_regions.values() if r.description}
    assert served.isdisjoint(descriptions - allowed)

    keys: set[str] = set()
    collect_keys(body, keys)
    assert keys == PUBLIC_KEYS
    assert keys.isdisjoint(
        {"aliases", "evidence", "unit_scale", "mapping_confidence", "description", "citation"}
    )


def test_kb_activities_are_identical_for_every_athlete(
    auth_client: TestClient, other_client: TestClient
) -> None:
    """Static per deployment: two unrelated athletes get byte-identical lists."""
    first = auth_client.get(KB_ACTIVITIES_URL)
    second = other_client.get(KB_ACTIVITIES_URL)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
