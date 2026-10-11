"""Phase 4 T3: athlete-entered weather context on a session (docs/API.md "Session weather
context"; AC4.7).

Saved through `SessionCreateRequest.extras`, corrected through `PATCH /sessions/{id}` with
session-level corrections rows, shown on `SessionDetail`, validated as enums, and never a load
modifier (the stored estimate is identical with and without it). No network, no LLM.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    api_explain,
    api_patch_session,
    make_create_payload,
)

WEATHER = ("temperature_band", "humidity_band", "indoor")


def _create_with(client: TestClient, extras: dict[str, Any] | None, **session: Any) -> Any:
    payload = make_create_payload(**session)
    if extras is not None:
        payload["extras"] = extras
    return client.post(SESSIONS_URL, json=payload)


def test_weather_is_saved_from_extras_and_shown_on_the_detail(auth_client: TestClient) -> None:
    res = _create_with(
        auth_client, {"temperature_band": "hot", "humidity_band": "high", "indoor": False}
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert [body[f] for f in WEATHER] == ["hot", "high", False]
    detail = auth_client.get(f"{SESSIONS_URL}/{body['id']}").json()
    assert [detail[f] for f in WEATHER] == ["hot", "high", False]


def test_weather_defaults_to_null(auth_client: TestClient) -> None:
    body = api_create_session(auth_client)
    assert [body[f] for f in WEATHER] == [None, None, None]
    body = _create_with(auth_client, {"indoor": True}).json()
    assert [body[f] for f in WEATHER] == [None, None, True]
    # Weather is detail-only: the list stays compact.
    assert not set(WEATHER) & set(auth_client.get(SESSIONS_URL).json()["items"][0])


@pytest.mark.parametrize(
    "extras",
    [
        {"temperature_band": "scorching"},
        {"temperature_band": 35},
        {"humidity_band": "very_high"},
        {"indoor": "maybe"},
    ],
)
def test_invalid_weather_is_422(auth_client: TestClient, extras: dict[str, Any]) -> None:
    assert _create_with(auth_client, extras).status_code == 422
    assert auth_client.get(SESSIONS_URL).json()["total"] == 0


def test_patch_weather_writes_session_level_corrections_in_field_order(
    auth_client: TestClient,
) -> None:
    created = _create_with(auth_client, {"temperature_band": "mild"}).json()
    res = api_patch_session(
        auth_client,
        created["id"],
        {"indoor": True, "humidity_band": "low", "temperature_band": "warm", "notes": "windy"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert [body[f] for f in WEATHER] == ["warm", "low", True]
    assert [(c["field"], c["before"], c["after"]) for c in body["corrections"]] == [
        ("notes", None, "windy"),
        ("temperature_band", "mild", "warm"),
        ("humidity_band", None, "low"),
        ("indoor", None, True),
    ]
    assert all(c["activity_id"] is None for c in body["corrections"])

    # Explicit null clears; the same value writes no row.
    body = api_patch_session(
        auth_client, created["id"], {"temperature_band": None, "indoor": True}
    ).json()
    assert body["temperature_band"] is None and body["indoor"] is True
    assert [(c["field"], c["before"], c["after"]) for c in body["corrections"][4:]] == [
        ("temperature_band", "warm", None)
    ]
    # `indoor: false` is a value, not a clear.
    body = api_patch_session(auth_client, created["id"], {"indoor": False}).json()
    assert body["corrections"][-1]["field"] == "indoor"
    assert (body["corrections"][-1]["before"], body["corrections"][-1]["after"]) == (True, False)


@pytest.mark.parametrize(
    "patch", [{"temperature_band": "boiling"}, {"humidity_band": 80}, {"indoor": "yes please"}]
)
def test_patch_invalid_weather_is_422(auth_client: TestClient, patch: dict[str, Any]) -> None:
    created = api_create_session(auth_client)
    assert api_patch_session(auth_client, created["id"], patch).status_code == 422


def test_weather_is_not_a_load_modifier(auth_client: TestClient) -> None:
    plain = api_create_session(auth_client, duration_min=60, session_rpe=7)
    hot = _create_with(
        auth_client,
        {"temperature_band": "hot", "humidity_band": "high", "indoor": False},
        duration_min=60,
        session_rpe=7,
    ).json()
    a = api_explain(auth_client, plain["id"]).json()["estimate"]
    b = api_explain(auth_client, hot["id"]).json()["estimate"]
    assert a["session_rpe_load"] == b["session_rpe_load"] == 420
    assert a["regional"] == b["regional"]
    assert (a["confidence"], a["source"]) == (b["confidence"], b["source"])

    api_patch_session(auth_client, plain["id"], {"temperature_band": "cool", "indoor": True})
    c = api_explain(auth_client, plain["id"]).json()["estimate"]
    assert c["session_rpe_load"] == 420 and c["regional"] == a["regional"]


def test_another_athlete_cannot_patch_weather(
    auth_client: TestClient, other_client: TestClient
) -> None:
    created = api_create_session(auth_client)
    res = api_patch_session(other_client, created["id"], {"temperature_band": "hot"})
    assert res.status_code == 404
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()["temperature_band"] is None
