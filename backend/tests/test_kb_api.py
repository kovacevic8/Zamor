"""`GET /api/v1/kb/activities` (docs/API.md "GET /kb/activities"): the list behind the
"help us understand this drill" picker (AC2.6). Auth required; contents are the knowledge base.
"""

from fastapi.testclient import TestClient

from app.knowledge.models import KnowledgeBase

URL = "/api/v1/kb/activities"
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}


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
        assert set(item) == {"id", "name", "sport", "kind", "base_unit"}
        assert item["name"] == definition.name
        assert item["sport"] == definition.sport.value
        assert item["kind"] == definition.kind.value
        assert item["base_unit"] == definition.base_unit
        assert item["base_unit"] in {"minutes", "reps", "count"}
    # The conftest drill is in the list under its KB display name.
    (side_to_side,) = [i for i in items if i["id"] == "tennis_side_to_side_drill"]
    assert side_to_side == {
        "id": "tennis_side_to_side_drill",
        "name": "Side-to-side groundstroke drill",
        "sport": "tennis",
        "kind": "sport_drill",
        "base_unit": "minutes",
    }


def test_kb_activities_carry_no_weights_or_athlete_data(auth_client: TestClient) -> None:
    """The picker needs names only; region weights, evidence notes and aliases stay server-side,
    and nothing in the response is athlete-specific."""
    body = auth_client.get(URL).json()
    text = str(body)
    for forbidden in ("regions", "evidence", "aliases", "unit_scale", "athlete", "user"):
        assert forbidden not in text


def test_openapi_documents_kb_activities(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operation = spec["paths"][URL]["get"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/KBActivitiesResponse"
    )
    assert "401" in operation["responses"]
    item = spec["components"]["schemas"]["KBActivityOut"]["properties"]
    assert set(item) == {"id", "name", "sport", "kind", "base_unit"}
