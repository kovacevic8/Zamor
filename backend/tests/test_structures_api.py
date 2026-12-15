"""Engine 0.6.0 on the API (docs/API.md "GET /load/weekly", "GET /kb/structures";
docs/LOAD_MODEL.md section 13): `structures` and `structure_reference` on the weekly summary and
the structure catalogue. A shared view shows structures under exactly the rule it shows regions
under (the `load` category), never wider."""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.sharing import DataCategory
from app.knowledge.models import KnowledgeBase
from app.load_engine.structures import STRUCTURE_SPLIT_CONFIDENCE
from tests.conftest import api_create_session, collect_strings, make_activity
from tests.test_permissions import WEEK, World, seed_owner_data, shared_get
from tests.test_permissions import clock as clock
from tests.test_permissions import world as world

WEEKLY_URL = "/api/v1/load/weekly"
KB_URL = "/api/v1/kb/structures"
MONDAY = date(2026, 10, 5)
D = timedelta
# `display` (engine 0.8.0): always "group", the row is shown at muscle-group level.
ROW_KEYS = {
    "structure_id",
    "region_id",
    "value",
    "share_of_region",
    "confidence",
    "source",
    "display",
}


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=day.isoformat(), **overrides)


def weekly(client: TestClient, start: date) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def largest(body: dict[str, Any]) -> float:
    return max((row["value"] for row in body["structures"]), default=0.0)


# --- GET /load/weekly ---------------------------------------------------------------------


def test_empty_week_has_no_structures_and_a_zero_reference(auth_client: TestClient) -> None:
    body = weekly(auth_client, MONDAY)
    assert body["structures"] == []
    assert body["structure_reference"] == {"weeks": 0, "structure": 0.0}


def test_weekly_structures_fields_and_conservation(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    create_on(auth_client, MONDAY)
    create_on(
        auth_client,
        MONDAY + D(days=2),
        activities=[make_activity(name_raw="easy jog", canonical_id="easy_run", duration_min=30)],
    )
    body = weekly(auth_client, MONDAY)
    rows = body["structures"]
    assert rows
    regions = {r["region_id"]: r for r in body["regions"]}
    by_region: dict[str, float] = {}
    for row in rows:
        assert set(row) == ROW_KEYS
        assert row["display"] == "group"
        structure = kb.structures[row["structure_id"]]
        assert row["region_id"] == structure.region != "whole_body"
        assert row["value"] > 0
        region = regions[row["region_id"]]
        assert row["share_of_region"] == pytest.approx(row["value"] / region["total"])
        # rule 3: a confidence and a source on every row
        assert row["confidence"] == pytest.approx(region["confidence"] * STRUCTURE_SPLIT_CONFIDENCE)
        assert row["source"] == body["source"]
        by_region[row["region_id"]] = by_region.get(row["region_id"], 0.0) + row["value"]
    # every mapped region with exposure is shared out in full; whole_body has no structures
    assert "whole_body" in regions
    assert set(by_region) == {r for r, s in regions.items() if r != "whole_body" and s["total"] > 0}
    for region_id, total in by_region.items():
        assert total == pytest.approx(regions[region_id]["total"]), region_id
    order = [(-row["value"], row["structure_id"]) for row in rows]
    assert order == sorted(order)
    assert body["engine_version"] == "0.8.0" and body["kb_version"] == "0.7.0"


def test_hand_checked_single_structure_region(auth_client: TestClient) -> None:
    """The conftest activity (5 min side-to-side, high: scaled = 5 x 1.3 x 1.3 = 8.45) loads the
    achilles region, whose only structure is the Achilles tendon: it carries the whole region."""
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    (achilles,) = [r for r in body["regions"] if r["region_id"] == "achilles"]
    (tendon,) = [r for r in body["structures"] if r["region_id"] == "achilles"]
    assert tendon["structure_id"] == "achilles_tendon"
    assert tendon["value"] == pytest.approx(achilles["total"])
    assert tendon["share_of_region"] == pytest.approx(1.0)
    assert tendon["confidence"] == pytest.approx(achilles["confidence"] * 0.5)


def test_structures_do_not_change_any_region_value(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    # quadriceps = 8.45 x (0.8 + 1.0), as before engine 0.6.0 (tests/test_regional_reference.py)
    (quadriceps,) = [r for r in body["regions"] if r["region_id"] == "quadriceps"]
    assert quadriceps["total"] == pytest.approx(15.21)


def test_reference_without_an_earlier_week_is_this_weeks_largest_structure(
    auth_client: TestClient,
) -> None:
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    assert body["structure_reference"]["weeks"] == 0
    assert body["structure_reference"]["structure"] == pytest.approx(largest(body))
    assert body["structure_reference"]["structure"] > 0


def test_a_light_week_is_scaled_against_the_heavier_earlier_week(auth_client: TestClient) -> None:
    """Last week three sessions, this week one of the same: this week's largest structure is a
    third of the reference, and the reference is last week's largest structure."""
    for offset in (0, 2, 4):
        create_on(auth_client, MONDAY - D(days=7) + D(days=offset))
    create_on(auth_client, MONDAY)
    earlier = weekly(auth_client, MONDAY - D(days=7))
    body = weekly(auth_client, MONDAY)
    reference = body["structure_reference"]
    assert reference["weeks"] == 1 == body["regional_reference"]["weeks"]
    assert reference["structure"] == pytest.approx(largest(earlier))
    assert largest(body) / reference["structure"] == pytest.approx(1 / 3)
    # a structure is part of a region, so its reference never exceeds the region's
    assert reference["structure"] <= body["regional_reference"]["region"] + 1e-9


def test_this_week_sets_the_reference_when_it_is_the_larger(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY - D(days=7))
    for offset in (0, 1):
        create_on(auth_client, MONDAY + D(days=offset))
    body = weekly(auth_client, MONDAY)
    assert body["structure_reference"]["weeks"] == 1
    assert body["structure_reference"]["structure"] == pytest.approx(largest(body))


def test_only_the_four_weeks_before_count_and_only_logged_ones(auth_client: TestClient) -> None:
    for offset in (0, 1, 2):
        create_on(auth_client, MONDAY - D(days=35) + D(days=offset))  # 5 weeks back: too old
    create_on(auth_client, MONDAY - D(days=21))
    create_on(auth_client, MONDAY - D(days=7))
    create_on(auth_client, MONDAY + D(days=7))  # the week after: never counts
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    assert body["structure_reference"]["weeks"] == 2
    assert body["structure_reference"]["structure"] == pytest.approx(largest(body))


def test_weekly_response_is_deterministic(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY)
    create_on(auth_client, MONDAY + D(days=1))
    first = weekly(auth_client, MONDAY)
    again = weekly(auth_client, MONDAY)
    assert first["structures"] == again["structures"]
    assert first["structure_reference"] == again["structure_reference"]


def test_the_engines_own_weekly_output_leaves_structures_unset(kb: KnowledgeBase) -> None:
    from app.load_engine.aggregate import weekly_summary

    summary = weekly_summary([], MONDAY, kb=kb, kb_version=kb.version, engine_version="x")
    assert summary.structures == [] and summary.structure_reference is None


# --- shared views: the rule `regions` follows, never wider ---------------------------------


def test_shared_view_shows_structures_exactly_when_it_shows_regions(world: World) -> None:
    owner = world.person("Owner")
    seed_owner_data(owner)
    coach = world.person("Coach")
    physio = world.person("Physio")
    world.grant(owner, coach, "coach", ["load"])
    world.grant(owner, physio, "physio", ["training", "wellness", "soreness"])  # no `load`

    own = owner.client.get(WEEKLY_URL, params={"start": WEEK.isoformat()}).json()
    assert own["structures"] and own["regions"]

    shared = shared_get(coach, owner.athlete_id, DataCategory.LOAD)
    assert shared.status_code == 200, shared.text
    assert shared.json()["regions"] == own["regions"]
    assert shared.json()["structures"] == own["structures"]
    assert shared.json()["structure_reference"] == own["structure_reference"]

    # without the `load` category there is no weekly summary at all (the same 404 a stranger
    # gets): no regions, no structures
    stranger = world.person("Stranger")
    for viewer in (physio, stranger):
        denied = shared_get(viewer, owner.athlete_id, DataCategory.LOAD)
        assert denied.status_code == 404
        assert "structure" not in denied.text and "regions" not in denied.text


# --- GET /kb/structures --------------------------------------------------------------------


def test_kb_structures_requires_auth(client: TestClient) -> None:
    res = client.get(KB_URL)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "not_authenticated"


def test_kb_structures_lists_the_catalogue(auth_client: TestClient, kb: KnowledgeBase) -> None:
    res = auth_client.get(KB_URL)
    assert res.status_code == 200, res.text
    body = res.json()
    assert set(body) == {"kb_version", "items"}
    assert body["kb_version"] == kb.version
    items = body["items"]
    assert len(items) == 114
    assert [item["id"] for item in items] == list(kb.structures)  # knowledge-base order
    for item in items:
        assert set(item) == {"id", "name", "kind", "region_id"}
        structure = kb.structures[item["id"]]
        assert item["name"] == structure.name
        assert item["kind"] == structure.kind.value
        assert item["kind"] in {"muscle", "tendon", "fascia", "ligament"}
        assert item["region_id"] == structure.region
        assert item["region_id"] in kb.body_regions
    assert {
        "id": "patellar_tendon",
        "name": "Patellar tendon",
        "kind": "tendon",
        "region_id": "knee",
    } in items
    # every structure a weekly row can name is in the catalogue
    api_create_session(auth_client, session_date=MONDAY.isoformat())
    named = {row["structure_id"] for row in weekly(auth_client, MONDAY)["structures"]}
    assert named and named <= {item["id"] for item in items}


def test_catalogue_names_pass_the_safety_checker(auth_client: TestClient) -> None:
    from app.safety.language import find_violations

    strings: list[tuple[str, str]] = []
    collect_strings(auth_client.get(KB_URL).json(), strings)
    assert strings
    for path, text in strings:
        assert find_violations(text) == [], path
