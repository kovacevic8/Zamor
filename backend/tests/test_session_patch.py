"""`PATCH /api/v1/sessions/{id}` and session-level corrections (docs/API.md
"PATCH /sessions/{id}", docs/DATA_MODEL.md "corrections"; Phase 2 pre-plan 2).

Clocks are injected through `app.services.sessions.utcnow`, so no test depends on the wall
clock. Authorization follows the Phase 1 rules: 401 without a cookie, 404 (never 403) for
another athlete's session.
"""

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Correction, LoadEstimateRow, TrainingSession
from app.services import sessions as session_service
from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    api_patch_activity,
    athlete_id_of,
    make_activity,
)

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}
T0 = datetime(2026, 10, 1, 8, 0, 0, tzinfo=UTC)
CORRECTION_KEYS = {
    "id",
    "session_id",
    "activity_id",
    "activity_position",
    "field",
    "before",
    "after",
    "created_at",
}
SECRET_NOTE = "XYZZY-5150 pickled kumquat"


def api_patch_session(client: TestClient, session_id: str, body: dict[str, Any]) -> Any:
    return client.patch(f"{SESSIONS_URL}/{session_id}", json=body)


def _count(db: Session, model: type[Any]) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def _rows(db: Session) -> list[Correction]:
    db.expire_all()
    return list(db.scalars(select(Correction)).all())


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def set(self, value: datetime) -> None:
        self.now = value


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Injected clock for every session-service write; `clock.set(t)` moves it."""
    instance = Clock()
    monkeypatch.setattr("app.services.sessions.utcnow", lambda: instance.now)
    return instance


# --- each field: before/after rows ---------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "create_overrides", "value", "before"),
    [
        ("session_rpe", {}, 7.5, None),
        ("duration_min", {"duration_min": 90}, 60, 90),
        ("surface", {}, "clay", None),
        ("notes", {}, "Felt sharp; served well.", None),
    ],
)
def test_each_field_changes_and_records_before_and_after(
    auth_client: TestClient,
    db_session: Session,
    field: str,
    create_overrides: dict[str, Any],
    value: Any,
    before: Any,
) -> None:
    created = api_create_session(auth_client, **create_overrides)
    assert created[field] == before

    res = api_patch_session(auth_client, created["id"], {field: value})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body[field] == value
    assert body["activities"] == created["activities"]  # untouched
    assert body["activity_count"] == created["activity_count"]
    for other in ("session_rpe", "duration_min", "surface", "notes"):
        if other != field:
            assert body[other] == created[other]

    (row,) = body["corrections"]
    assert set(row) == CORRECTION_KEYS
    assert row["session_id"] == created["id"]
    assert row["activity_id"] is None
    assert row["activity_position"] is None
    assert (row["field"], row["before"], row["after"]) == (field, before, value)
    assert uuid.UUID(row["id"])
    assert row["created_at"].endswith("Z")

    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == body
    if field != "notes":  # the summary carries the other three
        assert auth_client.get(SESSIONS_URL).json()["items"][0][field] == value

    (stored,) = _rows(db_session)
    assert stored.activity_id is None
    assert str(stored.session_id) == created["id"]
    assert str(stored.athlete_id) == athlete_id_of(auth_client)
    assert (stored.field, stored.before, stored.after) == (field, before, value)


def test_all_four_fields_in_one_request_follow_session_field_order(
    auth_client: TestClient, clock: Clock
) -> None:
    """One PATCH writes every row with the same `created_at`; the order is the session field
    order (`session_rpe`, `duration_min`, `surface`, `notes`), not the body's key order."""
    created = api_create_session(auth_client, duration_min=90)
    res = api_patch_session(
        auth_client,
        created["id"],
        {"notes": "windy", "surface": "hard", "duration_min": 75, "session_rpe": 6},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["session_rpe"], body["duration_min"], body["surface"], body["notes"]) == (
        6,
        75,
        "hard",
        "windy",
    )
    assert [(c["field"], c["before"], c["after"]) for c in body["corrections"]] == [
        ("session_rpe", None, 6),
        ("duration_min", 90, 75),
        ("surface", None, "hard"),
        ("notes", None, "windy"),
    ]
    assert {c["created_at"] for c in body["corrections"]} == {"2026-10-01T08:00:00Z"}
    assert body["updated_at"] == "2026-10-01T08:00:00Z"
    detail = auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()
    assert detail["corrections"] == body["corrections"]


def test_explicit_null_clears_notes_and_surface_and_absent_leaves_untouched(
    auth_client: TestClient,
) -> None:
    created = api_create_session(
        auth_client, duration_min=90, session_rpe=7, surface="clay", notes="tired legs"
    )
    res = api_patch_session(auth_client, created["id"], {"surface": None, "notes": None})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["surface"] is None and body["notes"] is None
    assert body["duration_min"] == 90 and body["session_rpe"] == 7  # absent keys: untouched
    assert [(c["field"], c["before"], c["after"]) for c in body["corrections"]] == [
        ("surface", "clay", None),
        ("notes", "tired legs", None),
    ]
    detail = auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()
    assert detail["surface"] is None and detail["notes"] is None


def test_same_value_writes_no_row_but_bumps_updated_at(
    auth_client: TestClient, db_session: Session, clock: Clock
) -> None:
    created = api_create_session(auth_client, duration_min=90, surface="clay", notes="ok")
    clock.set(T0 + timedelta(hours=1))
    res = api_patch_session(
        auth_client,
        created["id"],
        {"duration_min": 90.0, "surface": "clay", "notes": "ok", "session_rpe": None},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["corrections"] == []
    assert body["updated_at"] == "2026-10-01T09:00:00Z"
    assert body["created_at"] == created["created_at"]
    assert _count(db_session, Correction) == 0
    row = db_session.get(TrainingSession, uuid.UUID(created["id"]))
    assert row is not None and row.updated_at == T0 + timedelta(hours=1)


def test_notes_at_2000_chars_is_accepted(auth_client: TestClient) -> None:
    created = api_create_session(auth_client)
    res = api_patch_session(auth_client, created["id"], {"notes": "n" * 2000})
    assert res.status_code == 200, res.text
    assert res.json()["notes"] == "n" * 2000
    assert len(res.json()["corrections"]) == 1


# --- validation: 422 and nothing stored -------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"bogus": 1},
        {"session_rpe": 11},
        {"session_rpe": -0.5},
        {"session_rpe": "hard"},
        {"duration_min": 0},
        {"duration_min": 600.5},
        {"notes": "n" * 2001},
        {"surface": "moon"},
        {"sport": "padel"},
        {"session_date": "2026-01-01"},
        {"activities": []},
        {"original_text": "rewritten"},
        {"session_rpe": 7, "load_estimate": 123},
    ],
    ids=[
        "empty-body",
        "unknown-field",
        "session_rpe-11",
        "session_rpe-negative",
        "session_rpe-string",
        "duration_min-0",
        "duration_min-600.5",
        "notes-2001",
        "surface-unknown",
        "sport-not-patchable",
        "session_date-not-patchable",
        "activities-not-patchable",
        "original_text-not-patchable",
        "valid-plus-unknown",
    ],
)
def test_invalid_bodies_are_422_and_store_nothing(
    auth_client: TestClient, db_session: Session, body: dict[str, Any]
) -> None:
    created = api_create_session(auth_client, duration_min=90)
    res = api_patch_session(auth_client, created["id"], body)
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)  # request validation, never a business error
    for entry in res.json()["detail"]:
        assert set(entry) == {"loc", "msg", "type"}
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created
    assert _count(db_session, Correction) == 0


def test_malformed_session_id_is_422(auth_client: TestClient) -> None:
    res = api_patch_session(auth_client, "not-a-uuid", {"session_rpe": 5})
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)


# --- authorization --------------------------------------------------------------------------


def test_401_without_cookie_even_with_an_invalid_body(
    client: TestClient, auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client, duration_min=90)
    for body in ({"session_rpe": 5}, {}, {"bogus": 1}):
        res = client.patch(f"{SESSIONS_URL}/{created['id']}", json=body)
        assert res.status_code == 401, body
        assert res.json() == NOT_AUTHENTICATED
    assert _count(db_session, Correction) == 0
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created


def test_other_athlete_is_404_not_403_and_writes_nothing(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client, duration_min=90)
    res = api_patch_session(
        other_client, created["id"], {"session_rpe": 9, "notes": "stolen", "duration_min": 1}
    )
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert _count(db_session, Correction) == 0
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created
    assert other_client.get(SESSIONS_URL).json()["total"] == 0

    assert api_patch_session(auth_client, str(uuid.uuid4()), {"session_rpe": 5}).status_code == 404
    assert _count(db_session, Correction) == 0

    # The owner can still correct it, and the row belongs to the owner.
    assert api_patch_session(auth_client, created["id"], {"session_rpe": 6}).status_code == 200
    (row,) = _rows(db_session)
    assert str(row.athlete_id) == athlete_id_of(auth_client)
    assert other_client.get(f"{SESSIONS_URL}/{created['id']}").status_code == 404


# --- activity-level and session-level rows together -----------------------------------------


def test_session_and_activity_corrections_interleave_oldest_first(
    auth_client: TestClient, db_session: Session, clock: Clock
) -> None:
    created = api_create_session(
        auth_client,
        activities=[make_activity(), make_activity(name_raw="serves")],
        duration_min=90,
    )
    sid = created["id"]
    first_id, second_id = (a["id"] for a in created["activities"])

    clock.set(T0 + timedelta(minutes=1))
    assert api_patch_activity(auth_client, sid, 1, {"rpe": 6}).status_code == 200
    clock.set(T0 + timedelta(minutes=2))
    assert api_patch_session(auth_client, sid, {"session_rpe": 7, "duration_min": 80}).status_code
    clock.set(T0 + timedelta(minutes=3))
    res = api_patch_activity(auth_client, sid, 0, {"name_raw": "footwork"})
    assert res.status_code == 200, res.text

    corrections = res.json()["corrections"]
    assert [(c["activity_position"], c["field"], c["before"], c["after"]) for c in corrections] == [
        (1, "rpe", None, 6),
        (None, "session_rpe", None, 7),
        (None, "duration_min", 90, 80),
        (0, "name_raw", "side to side hitting", "footwork"),
    ]
    assert [c["created_at"] for c in corrections] == [
        "2026-10-01T08:01:00Z",
        "2026-10-01T08:02:00Z",
        "2026-10-01T08:02:00Z",
        "2026-10-01T08:03:00Z",
    ]
    assert [c["activity_id"] for c in corrections] == [second_id, None, None, first_id]
    assert {c["session_id"] for c in corrections} == {sid}
    assert all(set(c) == CORRECTION_KEYS for c in corrections)
    assert auth_client.get(f"{SESSIONS_URL}/{sid}").json()["corrections"] == corrections

    # Every row, activity-level included, carries the session id in the database.
    rows = _rows(db_session)
    assert {str(r.session_id) for r in rows} == {sid}
    assert sorted(str(r.activity_id) if r.activity_id else "" for r in rows) == sorted(
        ["", "", first_id, second_id]
    )


def test_same_timestamp_activity_rows_rank_before_session_rows_even_for_duration_min(
    auth_client: TestClient, db_session: Session, clock: Clock
) -> None:
    """`duration_min` exists at both levels. With one `created_at` the activity row comes first
    (ParsedActivity field order), then the session rows (session field order), whatever the
    insertion order: the API sort and the DB relationship order agree."""
    created = api_create_session(
        auth_client, activities=[make_activity(duration_min=30)], duration_min=90
    )
    sid = created["id"]
    assert api_patch_session(auth_client, sid, {"duration_min": 80, "session_rpe": 7}).status_code
    res = api_patch_activity(auth_client, sid, 0, {"duration_min": 25, "rpe": 6})
    assert res.status_code == 200, res.text
    corrections = res.json()["corrections"]
    assert {c["created_at"] for c in corrections} == {"2026-10-01T08:00:00Z"}
    assert [(c["activity_position"], c["field"]) for c in corrections] == [
        (0, "duration_min"),
        (0, "rpe"),
        (None, "session_rpe"),
        (None, "duration_min"),
    ]
    assert [(c["before"], c["after"]) for c in corrections] == [
        (30, 25),
        (None, 6),
        (None, 7),
        (90, 80),
    ]
    db_session.expire_all()
    row = db_session.get(TrainingSession, uuid.UUID(sid))
    assert row is not None
    assert [(c.activity_id is None, c.field) for c in row.corrections] == [
        (False, "duration_min"),
        (False, "rpe"),
        (True, "session_rpe"),
        (True, "duration_min"),
    ]


def test_updated_at_is_bumped_with_the_injected_clock(
    auth_client: TestClient, db_session: Session, clock: Clock
) -> None:
    created = api_create_session(auth_client)
    clock.set(T0 + timedelta(days=1))
    res = api_patch_session(auth_client, created["id"], {"session_rpe": 8})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["updated_at"] == "2026-10-02T08:00:00Z"
    assert body["created_at"] == created["created_at"]
    assert body["corrections"][0]["created_at"] == "2026-10-02T08:00:00Z"
    row = db_session.get(TrainingSession, uuid.UUID(created["id"]))
    assert row is not None and row.updated_at == T0 + timedelta(days=1)
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()["updated_at"] == (
        "2026-10-02T08:00:00Z"
    )


# --- deletion -------------------------------------------------------------------------------


def test_delete_cascades_session_level_corrections(
    auth_client: TestClient, db_session: Session
) -> None:
    kept = api_create_session(auth_client)
    assert api_patch_session(auth_client, kept["id"], {"session_rpe": 5}).status_code == 200
    gone = api_create_session(auth_client, duration_min=90)
    res = api_patch_session(auth_client, gone["id"], {"session_rpe": 7, "duration_min": 60})
    assert res.status_code == 200, res.text
    assert api_patch_activity(auth_client, gone["id"], 0, {"rpe": 6}).status_code == 200
    assert _count(db_session, Correction) == 4
    session_level = db_session.scalar(
        select(func.count()).select_from(Correction).where(Correction.activity_id.is_(None))
    )
    assert session_level == 3

    assert auth_client.delete(f"{SESSIONS_URL}/{gone['id']}").status_code == 204
    assert _count(db_session, Correction) == 1
    (row,) = _rows(db_session)
    assert str(row.session_id) == kept["id"] and row.activity_id is None
    assert auth_client.get(f"{SESSIONS_URL}/{kept['id']}").json()["corrections"][0]["id"] == str(
        row.id
    )


# --- the recomputation hook (Phase 2 T3 wires load recomputation here) ----------------------


def test_on_session_changed_hook_runs_after_every_write(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[uuid.UUID, int, int]] = []

    def record(db: Session, session: TrainingSession) -> None:
        calls.append((session.id, len(session.activities), len(session.corrections)))

    monkeypatch.setattr(session_service, "on_session_changed", record)
    created = api_create_session(auth_client)
    sid = uuid.UUID(created["id"])
    assert calls == [(sid, 1, 0)]
    assert api_patch_activity(auth_client, created["id"], 0, {"rpe": 6}).status_code == 200
    assert calls[-1] == (sid, 1, 1)
    assert api_patch_session(auth_client, created["id"], {"session_rpe": 7}).status_code == 200
    assert calls[-1] == (sid, 1, 2)
    assert len(calls) == 3

    # A rejected write never reaches the hook.
    assert api_patch_session(auth_client, created["id"], {"session_rpe": 11}).status_code == 422
    assert api_patch_session(auth_client, str(uuid.uuid4()), {"session_rpe": 5}).status_code == 404
    assert len(calls) == 3


def test_default_hook_stores_the_sessions_estimate_and_leaves_the_session_unchanged(
    auth_client: TestClient, db_session: Session
) -> None:
    """Phase 2 T3: the default hook writes the session's single `load_estimates` row
    (docs/API.md "Load endpoints"); the session itself and its response are untouched."""
    created = api_create_session(auth_client)
    row = db_session.get(TrainingSession, uuid.UUID(created["id"]))
    assert row is not None
    assert _count(db_session, LoadEstimateRow) == 1  # written by the create's own hook call
    assert session_service.on_session_changed(db_session, row) is None
    assert _count(db_session, LoadEstimateRow) == 1  # replaced in place, not duplicated
    estimate = db_session.scalar(
        select(LoadEstimateRow).where(LoadEstimateRow.session_id == uuid.UUID(created["id"]))
    )
    assert estimate is not None
    assert str(estimate.athlete_id) == athlete_id_of(auth_client)
    assert estimate.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created


# --- contract: OpenAPI, no load-like keys, no text in logs ----------------------------------


def test_openapi_documents_patch_session(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    operation = spec["paths"]["/api/v1/sessions/{session_id}"]["patch"]
    assert set(operation["responses"]) == {"200", "401", "404", "422"}
    request_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert request_schema["$ref"].endswith("/SessionPatch")
    assert operation["requestBody"]["required"] is True
    response_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema["$ref"].endswith("/SessionDetail")

    patch_schema = spec["components"]["schemas"]["SessionPatch"]
    assert set(patch_schema["properties"]) == {
        "session_rpe", "duration_min", "surface", "notes",
        # Phase 4: athlete-entered weather context (docs/API.md "Session weather context").
        "temperature_band", "humidity_band", "indoor",
        # 2026-12-04 (migration 0030): hand-entered start time and differential effort.
        "start_time", "effort_legs", "effort_upper_body", "effort_breathing",
    }  # fmt: skip
    assert "rpe_rated_at" not in patch_schema["properties"]  # set by the server only
    assert patch_schema["additionalProperties"] is False
    assert "required" not in patch_schema

    correction = spec["components"]["schemas"]["CorrectionOut"]
    assert set(correction["properties"]) == CORRECTION_KEYS
    assert set(correction["required"]) == CORRECTION_KEYS
    assert correction["additionalProperties"] is False


LOAD_LIKE = re.compile(r"load|exposure|strain|monoton|ewma|acwr|region", re.IGNORECASE)


def _collect_keys(node: Any, keys: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            keys.add(str(key))
            _collect_keys(value, keys)
    elif isinstance(node, list):
        for item in node:
            _collect_keys(item, keys)


def test_patch_session_response_contains_no_load_like_keys(auth_client: TestClient) -> None:
    created = api_create_session(auth_client, duration_min=90)
    body = api_patch_session(auth_client, created["id"], {"session_rpe": 7}).json()
    keys: set[str] = set()
    _collect_keys(body, keys)
    assert {k for k in keys if LOAD_LIKE.search(k)} == {"load_kg"}


def test_patch_session_never_logs_the_notes_text(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    created = api_create_session(auth_client)
    with caplog.at_level(logging.DEBUG):
        res = api_patch_session(auth_client, created["id"], {"notes": SECRET_NOTE})
    assert res.status_code == 200, res.text
    assert "session patched" in caplog.text
    assert "fields=notes" in caplog.text
    assert SECRET_NOTE not in caplog.text
