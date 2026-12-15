"""`GET /api/v1/kb/activities` (docs/API.md "GET /kb/activities"): the list behind the
"help us understand this drill" picker (AC2.6) and the parse-review chips (movement patterns and
the strongest relative weight per region). Auth required; contents are the knowledge base.
"""

from fastapi.testclient import TestClient

from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.schemas.load import KBMovementPattern, KBRegionWeight
from app.services.load import list_kb_activities
from tests.conftest import collect_keys

URL = "/api/v1/kb/activities"
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
ITEM_KEYS = {"id", "name", "sport", "kind", "base_unit", "movement_patterns", "regions"}


def test_kb_activities_requires_auth(client: TestClient) -> None:
    res = client.get(URL)
    assert res.status_code == 401
    assert res.json() == NOT_AUTHENTICATED


def test_kb_activities_lists_every_activity_sorted_by_name(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    res = auth_client.get(URL)
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"kb_version", "items"}
    assert body["kb_version"] == kb.version
    assert body["kb_version"] == auth_client.get("/health").json()["kb_version"]

    items = body["items"]
    assert {item["id"] for item in items} == set(kb.activities)
    assert len(items) == len(kb.activities)
    keys = [(item["name"], item["id"]) for item in items]
    assert keys == sorted(keys)
    for item in items:
        definition = kb.activities[item["id"]]
        assert set(item) == ITEM_KEYS
        assert item["name"] == definition.name
        assert item["sport"] == definition.sport.value
        assert item["kind"] == definition.kind.value
        assert item["base_unit"] == definition.base_unit
        assert item["base_unit"] in {"minutes", "reps", "sets", "count"}  # sets: KB 0.7.0
    # The conftest drill is in the list under its KB display name, with its movement patterns
    # in KB order and its regions by max weight desc then id (KB 0.1.0 weights:
    # quadriceps max(0.8, 1.0) = 1.0, whole_body max(1.0, 0.6) = 1.0, knee max(0.6, 0.8) = 0.8 ...).
    # KB 0.5.0 adds foot {impact 0.4} -> 0.4, hand {muscular 0.2, repetition 0.4} -> 0.4,
    # shin {muscular 0.4} -> 0.4 and upper_arm {repetition 0.2} -> 0.2, and shows ankle_foot as
    # "Ankle" (its weights in this entry, joint 0.6 and deceleration 0.6, are unchanged).
    (side_to_side,) = [i for i in items if i["id"] == "tennis_side_to_side_drill"]
    assert side_to_side == {
        "id": "tennis_side_to_side_drill",
        "name": "Side-to-side groundstroke drill",
        "sport": "tennis",
        "kind": "sport_drill",
        "base_unit": "minutes",
        "movement_patterns": [
            {"id": "lateral_push_off", "name": "Lateral push-off"},
            {"id": "crossover_step", "name": "Crossover / recovery step"},
            {"id": "deceleration", "name": "Deceleration / braking"},
            {"id": "acceleration", "name": "Acceleration"},
            {"id": "change_of_direction", "name": "Change of direction"},
            {"id": "trunk_rotation", "name": "Trunk rotation"},
            {"id": "striking", "name": "Striking (racket or bat)"},
        ],
        "regions": [
            {"region_id": "quadriceps", "name": "Quadriceps", "weight": 1.0},
            {"region_id": "whole_body", "name": "Whole body (systemic)", "weight": 1.0},
            {"region_id": "hip_adductors", "name": "Adductors and groin", "weight": 0.8},
            {"region_id": "hip_glutes", "name": "Glutes and hip abductors", "weight": 0.8},
            {"region_id": "knee", "name": "Knee (incl. patellar tendon)", "weight": 0.8},
            {"region_id": "achilles", "name": "Achilles tendon", "weight": 0.6},
            {"region_id": "ankle_foot", "name": "Ankle", "weight": 0.6},
            {"region_id": "calves", "name": "Calves", "weight": 0.6},
            {"region_id": "trunk_obliques", "name": "Trunk and obliques", "weight": 0.6},
            {"region_id": "foot", "name": "Foot (incl. plantar fascia)", "weight": 0.4},
            {"region_id": "forearm_wrist", "name": "Forearm and wrist", "weight": 0.4},
            {"region_id": "hamstrings", "name": "Hamstrings", "weight": 0.4},
            {"region_id": "hand", "name": "Hand and fingers", "weight": 0.4},
            {"region_id": "shin", "name": "Shin (tibialis anterior and tibia)", "weight": 0.4},
            {"region_id": "shoulder", "name": "Shoulder", "weight": 0.4},
            {"region_id": "upper_arm", "name": "Upper arm (biceps and triceps)", "weight": 0.2},
        ],
    }


def test_every_activity_carries_movement_patterns_and_region_weights(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """`movement_patterns` follow the KB entry's order with vocabulary names; `regions` has one
    entry per region of the entry (incl. `whole_body`), `weight` = max over the entry's load
    types rounded to 2 decimals, within [0, 1], sorted by weight desc then region id."""
    items = auth_client.get(URL).json()["items"]
    for item in items:
        definition = kb.activities[item["id"]]
        patterns = item["movement_patterns"]
        assert patterns, item["id"]  # the KB requires at least one pattern
        assert all(set(p) == {"id", "name"} for p in patterns)
        assert [p["id"] for p in patterns] == definition.movement_patterns
        assert [p["name"] for p in patterns] == [
            kb.movement_patterns[p].name for p in definition.movement_patterns
        ]

        regions = item["regions"]
        assert regions, item["id"]  # the KB requires at least one region
        assert all(set(r) == {"region_id", "name", "weight"} for r in regions)
        assert [r["region_id"] for r in regions] != [] and len(regions) == len(definition.regions)
        assert {r["region_id"] for r in regions} == set(definition.regions)
        for region in regions:
            weights = definition.regions[region["region_id"]]
            assert 0.0 <= region["weight"] <= 1.0
            assert region["weight"] == round(max(weights.values()), 2)
            assert region["weight"] >= max(weights.values()) - 0.005
            assert region["name"] == kb.body_regions[region["region_id"]].name
        order = [(-r["weight"], r["region_id"]) for r in regions]
        assert order == sorted(order)
    # whole_body is included when the entry has it (the frontend decides how to show it)
    by_id = {item["id"]: item for item in items}
    assert {r["region_id"]: r["weight"] for r in by_id["back_squat"]["regions"]} == {
        "quadriceps": 1.0,
        "hip_glutes": 0.8,
        "hip_adductors": 0.4,
        "knee": 0.6,  # max(joint 0.6, tendon 0.4)
        "lumbar": 0.4,
        "whole_body": 0.6,
    }
    assert [r["region_id"] for r in by_id["back_squat"]["regions"]] == [
        "quadriceps",
        "hip_glutes",
        "knee",
        "whole_body",
        "hip_adductors",
        "lumbar",
    ]
    assert by_id["back_squat"]["movement_patterns"] == [{"id": "squat", "name": "Squat"}]


def test_kb_activities_carry_no_per_load_type_weights_evidence_aliases_or_athlete_data(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """The response carries names, movement patterns and one summary weight per region; the
    per-load-type weight tables, aliases, unit scales, evidence notes and mapping confidence
    stay server-side, and nothing in the response is athlete-specific."""
    body = auth_client.get(URL).json()
    text = str(body)
    for forbidden in (
        "evidence",
        "aliases",
        "unit_scale",
        "mapping_confidence",
        "citation",
        "athlete",
        "user",
    ):
        assert forbidden not in text
    keys: set[str] = set()
    collect_keys(body, keys)
    assert keys == {"kb_version", "items", *ITEM_KEYS, "region_id", "weight"}
    assert keys.isdisjoint(kb.load_types)  # no load_type -> weight tables


def test_kb_activities_are_deterministic(auth_client: TestClient) -> None:
    assert auth_client.get(URL).content == auth_client.get(URL).content


def test_region_weights_round_to_two_decimals_and_names_fall_back_to_humanised_ids(
    kb: KnowledgeBase,
) -> None:
    """Service-level: `weight` is the per-region maximum rounded to 2 decimals; a vocabulary
    entry without a name (never produced by the loader, which cross-validates ids) falls back
    to a humanised id rather than failing."""
    definition = ActivityDefinition.model_validate(
        {
            "id": "test_drill",
            "name": "Test drill",
            "sport": "tennis",
            "kind": "sport_drill",
            "base_unit": "minutes",
            "movement_patterns": ["jump", "no_such_pattern"],
            "regions": {
                "knee": {"impact": 0.333, "tendon": 0.125},
                "calves": {"impact": 0.7},
                "no_such_region": {"muscular": 0.5},
            },
            "mapping_confidence": "low",
            "evidence": [{"type": "expert_estimate", "note": "test only"}],
        }
    )
    patched = kb.model_copy(update={"activities": {**kb.activities, "test_drill": definition}})
    out = list_kb_activities(patched)
    assert out.kb_version == kb.version
    (item,) = [i for i in out.items if i.id == "test_drill"]
    assert item.movement_patterns == [
        KBMovementPattern(id="jump", name="Jump"),
        KBMovementPattern(id="no_such_pattern", name="No such pattern"),
    ]
    # max(0.333, 0.125) = 0.333 -> 0.33; sorted 0.7 (calves), 0.5 (no_such_region), 0.33 (knee)
    assert item.regions == [
        KBRegionWeight(region_id="calves", name="Calves", weight=0.7),
        KBRegionWeight(region_id="no_such_region", name="No such region", weight=0.5),
        KBRegionWeight(region_id="knee", name="Knee (incl. patellar tendon)", weight=0.33),
    ]
    # the other items are untouched by the patched entry
    assert [i.id for i in out.items if i.id != "test_drill"] == [
        i.id for i in list_kb_activities(kb).items
    ]


def test_openapi_documents_kb_activities(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operation = spec["paths"][URL]["get"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/KBActivitiesResponse"
    )
    assert "401" in operation["responses"]
    schemas = spec["components"]["schemas"]
    item = schemas["KBActivityOut"]["properties"]
    assert set(item) == ITEM_KEYS
    assert set(schemas["KBActivityOut"]["required"]) == ITEM_KEYS
    assert item["movement_patterns"]["items"]["$ref"].endswith("/KBMovementPattern")
    assert item["regions"]["items"]["$ref"].endswith("/KBRegionWeight")
    assert set(schemas["KBMovementPattern"]["properties"]) == {"id", "name"}
    weight = schemas["KBRegionWeight"]["properties"]["weight"]
    assert set(schemas["KBRegionWeight"]["properties"]) == {"region_id", "name", "weight"}
    assert weight["minimum"] == 0.0 and weight["maximum"] == 1.0
    assert "not a force" in weight["description"]
