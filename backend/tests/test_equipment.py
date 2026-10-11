"""Phase 4 T3: equipment and equipment events (docs/API.md "Equipment"; AC4.4).

CRUD and validation, events (dates not in the future), `usage_minutes_since_last_event`
computed by hand (tennis sessions only, strictly after the latest reset event, recomputed when
events change, null for inactive items or without a reset event), the authorisation matrix
(401 first, another athlete's item or event is a 404), cascades and log hygiene. The clock is
frozen through `app.services.equipment.utcnow`. No network, no LLM.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EquipmentEvent
from app.safety.language import find_violations
from tests.conftest import api_create_session, collect_strings, make_activity

EQUIPMENT_URL = "/api/v1/equipment"
NOW = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)  # today (UTC athlete) = 2026-10-15


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.equipment.utcnow", lambda: NOW)


def _create(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"kind": "racket", "name": "Blue racket"}
    payload.update(overrides)
    res = client.post(EQUIPMENT_URL, json=payload)
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def _event(client: TestClient, equipment_id: str, kind: str, day: str, **extra: Any) -> Any:
    return client.post(
        f"{EQUIPMENT_URL}/{equipment_id}/events", json={"kind": kind, "date": day, **extra}
    )


def _add_event(client: TestClient, equipment_id: str, kind: str, day: str) -> dict[str, Any]:
    res = _event(client, equipment_id, kind, day)
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


def _get(client: TestClient, equipment_id: str) -> dict[str, Any]:
    res = client.get(f"{EQUIPMENT_URL}/{equipment_id}")
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def _usage(client: TestClient, equipment_id: str) -> Any:
    return _get(client, equipment_id)["usage_minutes_since_last_event"]


ITEM_KEYS = {
    "id", "kind", "name", "details", "active", "created_at", "updated_at", "last_event",
    "usage_minutes_since_last_event",
}  # fmt: skip


# --- CRUD and validation ---------------------------------------------------------------------


def test_create_get_list_patch_delete(auth_client: TestClient) -> None:
    racket = _create(
        auth_client,
        name="  Blue racket ",
        details={"model": "Pro 97", "tension": 23, "tension_unit": "kg", "string_type": "Poly"},
    )
    assert set(racket) == ITEM_KEYS | {"events"}
    assert racket["name"] == "Blue racket" and racket["active"] is True
    assert racket["details"] == {
        "model": "Pro 97",
        "string_type": "Poly",
        "tension": 23.0,
        "tension_unit": "kg",
        "size": None,
    }
    assert (racket["events"], racket["last_event"]) == ([], None)
    assert racket["usage_minutes_since_last_event"] is None

    shoes = _create(auth_client, kind="shoes", name="Clay shoes", details={"size": "42"})
    strings = _create(auth_client, kind="strings", name="Poly set")
    old = _create(auth_client, kind="racket", name="Old racket", active=False)
    listed = auth_client.get(EQUIPMENT_URL).json()["items"]
    # Active first, then racket < strings < shoes, then oldest first.
    assert [i["id"] for i in listed] == [racket["id"], strings["id"], shoes["id"], old["id"]]
    assert all(set(i) == ITEM_KEYS for i in listed)

    res = auth_client.patch(
        f"{EQUIPMENT_URL}/{racket['id']}", json={"name": "Main racket", "details": None}
    )
    assert res.status_code == 200, res.text
    assert (res.json()["name"], res.json()["details"], res.json()["kind"]) == (
        "Main racket",
        None,
        "racket",
    )
    assert (
        auth_client.patch(f"{EQUIPMENT_URL}/{racket['id']}", json={"active": False}).json()[
            "active"
        ]
        is False
    )

    assert auth_client.delete(f"{EQUIPMENT_URL}/{racket['id']}").status_code == 204
    assert auth_client.get(f"{EQUIPMENT_URL}/{racket['id']}").status_code == 404
    assert len(auth_client.get(EQUIPMENT_URL).json()["items"]) == 3


@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "ball", "name": "x"},
        {"kind": "racket", "name": ""},
        {"kind": "racket", "name": "x" * 81},
        {"kind": "racket"},
        {"name": "x"},
        {"kind": "racket", "name": "x", "details": {"tension": 23}},  # no unit
        {"kind": "racket", "name": "x", "details": {"tension_unit": "lb"}},  # no tension
        {"kind": "racket", "name": "x", "details": {"tension": 0, "tension_unit": "kg"}},
        {"kind": "racket", "name": "x", "details": {"tension": 91, "tension_unit": "lb"}},
        {"kind": "racket", "name": "x", "details": {"tension": 23, "tension_unit": "psi"}},
        {"kind": "racket", "name": "x", "details": {"notes": "free text"}},
        {"kind": "racket", "name": "x", "details": {"model": "x" * 81}},
        {"kind": "racket", "name": "x", "active": None},
        {"kind": "racket", "name": "x", "extra": 1},
    ],
)
def test_create_validation(auth_client: TestClient, payload: dict[str, Any]) -> None:
    assert auth_client.post(EQUIPMENT_URL, json=payload).status_code == 422, payload
    assert auth_client.get(EQUIPMENT_URL).json()["items"] == []


@pytest.mark.parametrize(
    "patch", [{}, {"name": None}, {"active": None}, {"kind": "shoes"}, {"name": ""}]
)
def test_patch_validation(auth_client: TestClient, patch: dict[str, Any]) -> None:
    item = _create(auth_client)
    assert auth_client.patch(f"{EQUIPMENT_URL}/{item['id']}", json=patch).status_code == 422
    assert _get(auth_client, item["id"])["name"] == "Blue racket"


# --- events ----------------------------------------------------------------------------------


def test_events_are_listed_newest_first_with_the_last_event(auth_client: TestClient) -> None:
    item = _create(auth_client, kind="strings", name="Poly set")
    first = _add_event(auth_client, item["id"], "started_using", "2026-09-01")
    second = _add_event(auth_client, item["id"], "restrung", "2026-10-01")
    same_day = _add_event(auth_client, item["id"], "retired", "2026-10-01")
    assert set(first) == {"id", "equipment_id", "kind", "date", "note", "created_at"}
    detail = _get(auth_client, item["id"])
    assert [e["id"] for e in detail["events"]] == [same_day["id"], second["id"], first["id"]]
    assert detail["last_event"] == same_day


def test_event_validation(auth_client: TestClient) -> None:
    item = _create(auth_client)
    res = _event(auth_client, item["id"], "restrung", "2026-10-16")  # tomorrow
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "date_in_future"
    assert _event(auth_client, item["id"], "restrung", "2026-10-15").status_code == 201  # today
    for body in (
        {"kind": "repaired", "date": "2026-10-01"},
        {"kind": "restrung"},
        {"kind": "restrung", "date": "2026-10-01", "note": "x" * 301},
        {"kind": "restrung", "date": "2026-10-01", "extra": 1},
    ):
        res = auth_client.post(f"{EQUIPMENT_URL}/{item['id']}/events", json=body)
        assert res.status_code == 422, body
    assert len(_get(auth_client, item["id"])["events"]) == 1


def test_event_note_is_stripped_and_blank_is_null(auth_client: TestClient) -> None:
    item = _create(auth_client)
    body = _event(auth_client, item["id"], "restrung", "2026-10-01", note="  24 kg  ").json()
    assert body["note"] == "24 kg"
    body = _event(auth_client, item["id"], "restrung", "2026-10-02", note="   ").json()
    assert body["note"] is None


# --- usage minutes, by hand ------------------------------------------------------------------


def _seed_sessions(client: TestClient) -> None:
    """Tennis sessions 09-05 (60), 09-10 (45), 09-12 (no duration; activities 20 + 25), 09-20
    (90) and a running session 09-15 (30, never counted)."""
    api_create_session(client, session_date="2026-09-05", duration_min=60)
    api_create_session(client, session_date="2026-09-10", duration_min=45)
    api_create_session(
        client,
        session_date="2026-09-12",
        activities=[make_activity(duration_min=20), make_activity(duration_min=25)],
    )
    api_create_session(
        client,
        session_date="2026-09-15",
        sport="running",
        duration_min=30,
        activities=[
            make_activity(
                name_raw="easy run", canonical_id="easy_run", kind="conditioning", duration_min=30
            )
        ],
    )
    api_create_session(client, session_date="2026-09-20", duration_min=90)


def test_usage_minutes_count_tennis_minutes_after_the_latest_reset_event(
    auth_client: TestClient,
) -> None:
    _seed_sessions(auth_client)
    racket = _create(auth_client)
    assert _usage(auth_client, racket["id"]) is None  # no reset event yet

    _add_event(auth_client, racket["id"], "started_using", "2026-09-01")
    assert _usage(auth_client, racket["id"]) == 60 + 45 + 45 + 90

    restrung = _add_event(auth_client, racket["id"], "restrung", "2026-09-10")
    # Strictly after 09-10: the 09-10 session itself is not counted.
    assert _usage(auth_client, racket["id"]) == 45 + 90

    # `retired` is not a reset event: usage still counts from 09-10, but it is the last event.
    retired = _add_event(auth_client, racket["id"], "retired", "2026-09-25")
    detail = _get(auth_client, racket["id"])
    assert detail["usage_minutes_since_last_event"] == 45 + 90
    assert detail["last_event"]["id"] == retired["id"]

    # Deleting the restring goes back to the started_using anchor.
    assert auth_client.delete(f"{EQUIPMENT_URL}/events/{restrung['id']}").status_code == 204
    assert _usage(auth_client, racket["id"]) == 60 + 45 + 45 + 90

    # A replacement after every session: zero minutes, not null.
    _add_event(auth_client, racket["id"], "replaced", "2026-10-01")
    assert _usage(auth_client, racket["id"]) == 0

    # A session logged later is counted.
    api_create_session(auth_client, session_date="2026-10-05", duration_min=30)
    assert _usage(auth_client, racket["id"]) == 30


def test_usage_is_null_for_inactive_items_and_without_a_reset_event(
    auth_client: TestClient,
) -> None:
    _seed_sessions(auth_client)
    shoes = _create(auth_client, kind="shoes", name="Clay shoes")
    _add_event(auth_client, shoes["id"], "started_using", "2026-09-11")
    only_retired = _create(auth_client, kind="strings", name="Old set")
    _add_event(auth_client, only_retired["id"], "retired", "2026-09-01")
    inactive = _create(auth_client, kind="racket", name="Spare", active=False)
    _add_event(auth_client, inactive["id"], "restrung", "2026-09-01")

    listed = {i["id"]: i for i in auth_client.get(EQUIPMENT_URL).json()["items"]}
    assert listed[shoes["id"]]["usage_minutes_since_last_event"] == 45 + 90
    assert listed[only_retired["id"]]["usage_minutes_since_last_event"] is None
    assert listed[inactive["id"]]["usage_minutes_since_last_event"] is None

    # Reactivating brings the number back; deactivating hides it again.
    url = f"{EQUIPMENT_URL}/{inactive['id']}"
    assert auth_client.patch(url, json={"active": True}).json()[
        "usage_minutes_since_last_event"
    ] == (60 + 45 + 45 + 90)
    assert (
        auth_client.patch(url, json={"active": False}).json()["usage_minutes_since_last_event"]
        is None
    )


def test_usage_never_counts_another_athletes_sessions(
    auth_client: TestClient, other_client: TestClient
) -> None:
    api_create_session(other_client, session_date="2026-09-20", duration_min=120)
    racket = _create(auth_client)
    _add_event(auth_client, racket["id"], "started_using", "2026-09-01")
    assert _usage(auth_client, racket["id"]) == 0


# --- authorisation, cascades, logs -----------------------------------------------------------


def test_every_equipment_endpoint_needs_auth_first(client: TestClient) -> None:
    some = str(uuid.uuid4())
    for method, url, body in (
        ("POST", EQUIPMENT_URL, {"kind": "ball"}),
        ("GET", EQUIPMENT_URL, None),
        ("GET", f"{EQUIPMENT_URL}/{some}", None),
        ("PATCH", f"{EQUIPMENT_URL}/{some}", {}),
        ("DELETE", f"{EQUIPMENT_URL}/{some}", None),
        ("POST", f"{EQUIPMENT_URL}/{some}/events", {"kind": "restrung"}),
        ("DELETE", f"{EQUIPMENT_URL}/events/{some}", None),
        ("GET", f"{EQUIPMENT_URL}/not-a-uuid", None),
    ):
        res = client.request(method, url, json=body)
        assert res.status_code == 401, (method, url)
        assert res.json()["detail"]["code"] == "not_authenticated"


def test_another_athletes_item_and_event_are_404(
    auth_client: TestClient, other_client: TestClient
) -> None:
    item = _create(auth_client)
    event = _add_event(auth_client, item["id"], "restrung", "2026-10-01")
    url = f"{EQUIPMENT_URL}/{item['id']}"
    for method, target, body in (
        ("GET", url, None),
        ("PATCH", url, {"name": "Mine now"}),
        ("DELETE", url, None),
        ("POST", f"{url}/events", {"kind": "retired", "date": "2026-10-02"}),
        ("DELETE", f"{EQUIPMENT_URL}/events/{event['id']}", None),
    ):
        res = other_client.request(method, target, json=body)
        assert res.status_code == 404, (method, target)
        assert res.json()["detail"]["code"] == "not_found"
    assert other_client.get(EQUIPMENT_URL).json()["items"] == []
    detail = _get(auth_client, item["id"])
    assert detail["name"] == "Blue racket"
    assert [e["id"] for e in detail["events"]] == [event["id"]]
    assert auth_client.delete(f"{EQUIPMENT_URL}/events/{uuid.uuid4()}").status_code == 404


def test_deleting_an_item_deletes_its_events(auth_client: TestClient, db_session: Session) -> None:
    item = _create(auth_client)
    keep = _create(auth_client, kind="shoes", name="Shoes")
    _add_event(auth_client, item["id"], "restrung", "2026-10-01")
    _add_event(auth_client, item["id"], "restrung", "2026-10-02")
    kept = _add_event(auth_client, keep["id"], "started_using", "2026-10-01")
    assert auth_client.delete(f"{EQUIPMENT_URL}/{item['id']}").status_code == 204
    db_session.expire_all()
    assert [str(e.id) for e in db_session.scalars(select(EquipmentEvent)).all()] == [kept["id"]]


def test_responses_carry_no_wear_or_injury_wording(auth_client: TestClient) -> None:
    _seed_sessions(auth_client)
    item = _create(auth_client)
    _add_event(auth_client, item["id"], "restrung", "2026-09-01")
    strings: list[tuple[str, str]] = []
    collect_strings(auth_client.get(EQUIPMENT_URL).json(), strings)
    collect_strings(_get(auth_client, item["id"]), strings)
    for path, value in strings:
        assert find_violations(value) == [], path


def test_logs_carry_ids_never_names_details_or_notes(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        item = _create(auth_client, name="SENTINEL-NAME", details={"model": "SENTINEL-MODEL"})
        event = _event(auth_client, item["id"], "restrung", "2026-10-01", note="SENTINEL-NOTE")
        auth_client.patch(f"{EQUIPMENT_URL}/{item['id']}", json={"name": "SENTINEL-2"})
        auth_client.delete(f"{EQUIPMENT_URL}/events/{event.json()['id']}")
        auth_client.delete(f"{EQUIPMENT_URL}/{item['id']}")
    for message in (
        "equipment created",
        "equipment event created",
        "equipment patched",
        "equipment event deleted",
        "equipment deleted",
    ):
        assert any(message in r.getMessage() for r in caplog.records), message
    assert "SENTINEL" not in caplog.text


def test_openapi_documents_the_equipment_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert set(paths[EQUIPMENT_URL]) == {"get", "post"}
    assert set(paths[f"{EQUIPMENT_URL}/{{equipment_id}}"]) == {"get", "patch", "delete"}
    assert set(paths[f"{EQUIPMENT_URL}/{{equipment_id}}/events"]) == {"post"}
    assert set(paths[f"{EQUIPMENT_URL}/events/{{event_id}}"]) == {"delete"}
    out = spec["components"]["schemas"]["EquipmentOut"]["properties"]
    assert set(out) == ITEM_KEYS
    assert "wear" in out["usage_minutes_since_last_event"]["description"]
