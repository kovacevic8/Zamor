"""Session CRUD endpoints: AC1.3 (authz per endpoint), AC1.9 (corrections), deletion scrub.

`POST /api/v1/sessions/parse` is covered in T3b once the parser exists.
"""

import logging
import traceback
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Activity, Correction, ParseRun, TrainingSession
from app.db.session import build_engine
from tests.conftest import (
    athlete_id_of,
    make_activity,
    make_client,
    make_create_payload,
    make_session,
    signup,
)

SESSIONS = "/api/v1/sessions"


def insert_parse_run(db: Session, athlete_id: str, text: str) -> str:
    run = ParseRun(
        athlete_id=uuid.UUID(athlete_id),
        input_text=text,
        model="stub",
        prompt_version="1.0.0",
        kb_version="0.1.0",
        raw_output={"sport": "tennis", "echo": text},
        status="success",
        errors=None,
        latency_ms=12,
        attempts=1,
    )
    db.add(run)
    db.commit()
    return str(run.id)


def create(client: TestClient, **kwargs: Any) -> dict[str, Any]:
    res = client.post(SESSIONS, json=make_create_payload(**kwargs))
    assert res.status_code == 201, res.text
    body: dict[str, Any] = res.json()
    return body


# --- create ------------------------------------------------------------------------------------


def test_create_session_stores_activities_in_order(auth_client: TestClient) -> None:
    activities = [
        make_activity(
            name_raw="side to side drills", duration_min=60, assumptions=["Assumed 60 min."]
        ),
        make_activity(
            name_raw="squats",
            canonical_id="back_squat",
            kind="strength",
            duration_min=None,
            intensity=None,
            sets=3,
            reps=8,
            load_kg=60,
            confidence=0.9,
        ),
    ]
    text = "90 min on clay, mostly side to side drills, then 3x8 squats at 60kg"
    body = create(
        auth_client,
        activities=activities,
        original_text=text,
        session_date="2026-09-28",
        duration_min=90,
        session_rpe=7,
        surface="clay",
        notes="felt good",
    )
    assert uuid.UUID(body["id"])
    assert body["session_date"] == "2026-09-28"
    assert body["sport"] == "tennis"
    assert body["duration_min"] == 90
    assert body["session_rpe"] == 7
    assert body["surface"] == "clay"
    assert body["notes"] == "felt good"
    assert body["original_text"] == text
    assert body["parse_run_id"] is None
    assert body["source"] == "reported"
    assert body["overall_confidence"] == 0.8
    assert body["activity_count"] == 2
    assert body["corrections"] == []
    assert body["created_at"].endswith("Z") and body["updated_at"].endswith("Z")
    assert "clarification" not in body
    assert [a["position"] for a in body["activities"]] == [0, 1]
    first, second = body["activities"]
    assert first["name_raw"] == "side to side drills"
    assert first["assumptions"] == ["Assumed 60 min."]
    assert first["source"] == "reported"
    assert first["sets"] is None and first["load_kg"] is None
    assert second["name_raw"] == "squats"
    assert second["sets"] == 3 and second["reps"] == 8 and second["load_kg"] == 60
    assert second["confidence"] == 0.9
    assert uuid.UUID(first["id"]) != uuid.UUID(second["id"])
    assert set(first) == {
        "id", "position", "name_raw", "canonical_id", "kind", "duration_min", "sets", "reps",
        "load_kg", "count", "count_unit", "intensity", "rpe", "side", "confidence", "source",
        "assumptions", "reported_distance_m",
    }  # fmt: skip
    # 2026-12-04: the hand-entered distance, null until the athlete types one
    assert first["reported_distance_m"] is None and second["reported_distance_m"] is None


@pytest.mark.parametrize(
    ("timezone", "expected_date"),
    [
        ("Pacific/Auckland", "2026-09-29"),
        ("UTC", "2026-09-28"),
        ("America/Los_Angeles", "2026-09-28"),
    ],
)
def test_create_session_defaults_date_to_today_in_athlete_timezone(
    fastapi_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    timezone: str,
    expected_date: str,
) -> None:
    from tests.conftest import make_client, signup

    monkeypatch.setattr(
        "app.services.sessions.utcnow", lambda: datetime(2026, 9, 28, 23, 30, tzinfo=UTC)
    )
    with make_client(fastapi_app) as client:
        assert signup(client, timezone=timezone).status_code == 201
        body = create(client)
        assert body["session_date"] == expected_date
        assert client.get(SESSIONS).json()["items"][0]["session_date"] == expected_date


def test_create_session_ignores_clarification_and_applies_defaults(
    auth_client: TestClient,
) -> None:
    body = create(
        auth_client,
        clarification={
            "question": "How long?",
            "options": ["30 min", "60 min"],
            "activity_index": 0,
            "reason": "Duration matters.",
        },
    )
    assert "clarification" not in body
    activity = body["activities"][0]
    assert activity["source"] == "reported"
    assert activity["assumptions"] == []
    assert activity["side"] is None


def test_create_session_validation_errors_are_fastapi_422(auth_client: TestClient) -> None:
    res = auth_client.post(SESSIONS, json=make_create_payload(activities=[]))
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    res = auth_client.post(SESSIONS, json=make_create_payload(original_text="   "))
    assert res.status_code == 422
    res = auth_client.post(SESSIONS, json={"session": make_session()})
    assert res.status_code == 422
    res = auth_client.post(
        SESSIONS,
        json=make_create_payload(activities=[make_activity(sets=3)]),  # reps missing
    )
    assert res.status_code == 422


def test_create_session_with_own_parse_run(auth_client: TestClient, db_session: Session) -> None:
    run_id = insert_parse_run(db_session, athlete_id_of(auth_client), "hit for an hour")
    body = create(auth_client, parse_run_id=run_id)
    assert body["parse_run_id"] == run_id
    detail = auth_client.get(f"{SESSIONS}/{body['id']}").json()
    assert detail["parse_run_id"] == run_id


def test_create_session_with_foreign_or_unknown_parse_run_is_404(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    foreign_run = insert_parse_run(db_session, athlete_id_of(other_client), "bo's text")
    res = auth_client.post(SESSIONS, json=make_create_payload(parse_run_id=foreign_run))
    assert res.status_code == 404
    assert res.json()["detail"] == {"code": "parse_run_not_found", "message": "Not found."}

    res = auth_client.post(SESSIONS, json=make_create_payload(parse_run_id=str(uuid.uuid4())))
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "parse_run_not_found"

    assert auth_client.get(SESSIONS).json()["total"] == 0
    assert db_session.scalar(select(TrainingSession)) is None


# --- list ---------------------------------------------------------------------------------------


def test_list_sessions_orders_and_paginates(auth_client: TestClient) -> None:
    older = create(auth_client, session_date="2026-09-26")
    newest_a = create(auth_client, session_date="2026-09-28")
    middle = create(auth_client, session_date="2026-09-27")
    newest_b = create(auth_client, session_date="2026-09-28")  # same day, created later

    res = auth_client.get(SESSIONS)
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 4 and body["limit"] == 20 and body["offset"] == 0
    assert [s["id"] for s in body["items"]] == [
        newest_b["id"],
        newest_a["id"],
        middle["id"],
        older["id"],
    ]
    summary = body["items"][0]
    assert set(summary) == {
        "id", "session_date", "sport", "duration_min", "session_rpe", "surface",
        "activity_count", "match_count", "overall_confidence", "source", "created_at",
        "wearable_linked",  # hardening H2: added to the documented SessionSummary
    }  # fmt: skip
    assert summary["wearable_linked"] is False
    assert summary["activity_count"] == 1
    assert summary["match_count"] == 0
    assert "original_text" not in summary and "activities" not in summary

    page = auth_client.get(SESSIONS, params={"limit": 2, "offset": 0}).json()
    assert [s["id"] for s in page["items"]] == [newest_b["id"], newest_a["id"]]
    assert page["total"] == 4 and page["limit"] == 2 and page["offset"] == 0
    page = auth_client.get(SESSIONS, params={"limit": 2, "offset": 2}).json()
    assert [s["id"] for s in page["items"]] == [middle["id"], older["id"]]
    page = auth_client.get(SESSIONS, params={"limit": 2, "offset": 4}).json()
    assert page["items"] == [] and page["total"] == 4


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"limit": "x"}])
def test_list_sessions_rejects_out_of_range_pagination(
    auth_client: TestClient, params: dict[str, Any]
) -> None:
    res = auth_client.get(SESSIONS, params=params)
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)


def test_list_sessions_returns_only_own_sessions(
    auth_client: TestClient, other_client: TestClient
) -> None:
    mine = create(auth_client)
    create(other_client)
    create(other_client)
    body = auth_client.get(SESSIONS).json()
    assert body["total"] == 1
    assert [s["id"] for s in body["items"]] == [mine["id"]]
    assert other_client.get(SESSIONS).json()["total"] == 2


def test_list_sessions_empty(auth_client: TestClient) -> None:
    assert auth_client.get(SESSIONS).json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }


# --- detail -------------------------------------------------------------------------------------


def test_get_session_detail(auth_client: TestClient) -> None:
    created = create(auth_client)
    res = auth_client.get(f"{SESSIONS}/{created['id']}")
    assert res.status_code == 200
    assert res.json() == created


def test_get_unknown_session_is_404(auth_client: TestClient) -> None:
    res = auth_client.get(f"{SESSIONS}/{uuid.uuid4()}")
    assert res.status_code == 404
    assert res.json()["detail"] == {"code": "not_found", "message": "Not found."}
    assert auth_client.get(f"{SESSIONS}/not-a-uuid").status_code == 422


# --- AC1.3: every endpoint is 401 without auth and 404 for another athlete's resource ------------


ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("POST", SESSIONS, make_create_payload()),
    ("GET", SESSIONS, None),
    ("GET", SESSIONS + "/{id}", None),
    ("PATCH", SESSIONS + "/{id}/activities/0", {"rpe": 5}),
    ("DELETE", SESSIONS + "/{id}", None),
]


@pytest.mark.parametrize(
    ("method", "path", "body"), ENDPOINTS, ids=[f"{m} {p}" for m, p, _ in ENDPOINTS]
)
def test_every_session_endpoint_is_401_without_auth(
    client: TestClient, auth_client: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    session_id = create(auth_client)["id"]
    res = client.request(method, path.format(id=session_id), json=body)
    assert res.status_code == 401
    assert res.json() == {
        "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
    }


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [e for e in ENDPOINTS if "{id}" in e[1]],
    ids=[f"{m} {p}" for m, p, _ in ENDPOINTS if "{id}" in p],
)
def test_another_athletes_session_is_404_not_403(
    auth_client: TestClient,
    other_client: TestClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    created = create(auth_client)
    res = other_client.request(method, path.format(id=created["id"]), json=body)
    assert res.status_code == 404
    assert res.json() == {"detail": {"code": "not_found", "message": "Not found."}}
    # Nothing changed for the owner.
    assert auth_client.get(f"{SESSIONS}/{created['id']}").json() == created


# --- AC1.9: corrections -------------------------------------------------------------------------


def patch(client: TestClient, session_id: str, position: int, body: dict[str, Any]) -> Any:
    return client.patch(f"{SESSIONS}/{session_id}/activities/{position}", json=body)


def test_patch_records_corrections_with_before_and_after(
    auth_client: TestClient, db_session: Session
) -> None:
    created = create(auth_client, activities=[make_activity(duration_min=60, rpe=None)])
    activity_id = created["activities"][0]["id"]

    res = patch(auth_client, created["id"], 0, {"rpe": 7.5, "duration_min": 45})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["activities"][0]["rpe"] == 7.5
    assert body["activities"][0]["duration_min"] == 45
    assert body["activities"][0]["id"] == activity_id
    assert body["activity_count"] == 1
    assert body["updated_at"] > created["updated_at"]

    by_field = {c["field"]: c for c in body["corrections"]}
    assert set(by_field) == {"rpe", "duration_min"}
    assert by_field["rpe"]["before"] is None
    assert by_field["rpe"]["after"] == 7.5
    assert by_field["duration_min"]["before"] == 60
    assert by_field["duration_min"]["after"] == 45
    for correction in body["corrections"]:
        assert correction["activity_id"] == activity_id
        assert correction["activity_position"] == 0
        assert uuid.UUID(correction["id"])
        assert correction["created_at"].endswith("Z")

    # Persisted and returned again on the detail endpoint.
    detail = auth_client.get(f"{SESSIONS}/{created['id']}").json()
    assert detail["corrections"] == body["corrections"]
    rows = db_session.scalars(select(Correction)).all()
    assert {(r.field, r.before, r.after) for r in rows} == {
        ("rpe", None, 7.5),
        ("duration_min", 60.0, 45.0),
    }
    assert all(str(r.activity_id) == activity_id for r in rows)
    assert {str(r.athlete_id) for r in rows} == {athlete_id_of(auth_client)}


def test_patch_same_value_writes_no_correction(auth_client: TestClient) -> None:
    created = create(auth_client, activities=[make_activity(duration_min=60)])
    res = patch(auth_client, created["id"], 0, {"duration_min": 60})
    assert res.status_code == 200
    assert res.json()["corrections"] == []
    res = patch(auth_client, created["id"], 0, {"duration_min": 60.0, "rpe": None})
    assert res.json()["corrections"] == []


def test_patch_explicit_null_clears_and_absent_leaves_untouched(auth_client: TestClient) -> None:
    created = create(
        auth_client,
        activities=[
            make_activity(
                kind="strength", duration_min=None, intensity=None, sets=3, reps=8, load_kg=60
            )
        ],
    )
    res = patch(
        auth_client,
        created["id"],
        0,
        {"sets": None, "reps": None, "load_kg": None, "duration_min": 20},
    )
    assert res.status_code == 200, res.text
    activity = res.json()["activities"][0]
    assert activity["sets"] is None and activity["reps"] is None and activity["load_kg"] is None
    assert activity["duration_min"] == 20
    assert activity["name_raw"] == "side to side hitting"  # untouched
    fields = sorted(c["field"] for c in res.json()["corrections"])
    assert fields == ["duration_min", "load_kg", "reps", "sets"]
    sets_row = next(c for c in res.json()["corrections"] if c["field"] == "sets")
    assert sets_row["before"] == 3 and sets_row["after"] is None


def test_patch_corrections_accumulate_oldest_first(auth_client: TestClient) -> None:
    created = create(auth_client, activities=[make_activity(), make_activity(name_raw="serves")])
    patch(auth_client, created["id"], 1, {"name_raw": "serve practice"})
    patch(auth_client, created["id"], 0, {"intensity": "moderate"})
    res = patch(auth_client, created["id"], 1, {"name_raw": "first serves"})
    corrections = res.json()["corrections"]
    assert [(c["activity_position"], c["field"], c["before"], c["after"]) for c in corrections] == [
        (1, "name_raw", "serves", "serve practice"),
        (0, "intensity", "high", "moderate"),
        (1, "name_raw", "serve practice", "first serves"),
    ]
    assert [c["created_at"] for c in corrections] == sorted(c["created_at"] for c in corrections)


def test_patch_enum_and_list_fields(auth_client: TestClient) -> None:
    created = create(auth_client)
    res = patch(
        auth_client,
        created["id"],
        0,
        {
            "kind": "conditioning",
            "side": "left",
            "assumptions": ["Guessed the side."],
            "source": "ai_estimated",
        },
    )
    assert res.status_code == 200, res.text
    activity = res.json()["activities"][0]
    assert activity["kind"] == "conditioning"
    assert activity["side"] == "left"
    assert activity["assumptions"] == ["Guessed the side."]
    assert activity["source"] == "ai_estimated"
    by_field = {c["field"]: c for c in res.json()["corrections"]}
    assert by_field["kind"] == {
        **by_field["kind"],
        "before": "sport_drill",
        "after": "conditioning",
    }
    assert by_field["assumptions"]["before"] == [] and by_field["assumptions"]["after"] == [
        "Guessed the side."
    ]


def test_patch_unknown_or_empty_body_is_422(auth_client: TestClient) -> None:
    created = create(auth_client)
    res = patch(auth_client, created["id"], 0, {"bogus": 1})
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    res = patch(auth_client, created["id"], 0, {})
    assert res.status_code == 422
    res = patch(auth_client, created["id"], 0, {"rpe": 11})
    assert res.status_code == 422
    assert auth_client.get(f"{SESSIONS}/{created['id']}").json()["corrections"] == []


def test_patch_invalid_merge_is_422_invalid_activity_and_stores_nothing(
    auth_client: TestClient, db_session: Session
) -> None:
    created = create(auth_client)
    res = patch(auth_client, created["id"], 0, {"sets": 3})  # reps missing
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_activity"
    assert res.json()["detail"]["message"] == "sets and reps must be provided together"

    res = patch(auth_client, created["id"], 0, {"kind": "strength", "duration_min": None})
    assert res.status_code == 422
    assert res.json()["detail"]["message"] == "strength activities need sets+reps or a duration"

    res = patch(auth_client, created["id"], 0, {"count": 40})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "invalid_activity"

    detail = auth_client.get(f"{SESSIONS}/{created['id']}").json()
    assert detail == created
    assert db_session.scalar(select(Correction)) is None


def test_patch_position_out_of_range_is_404(auth_client: TestClient) -> None:
    created = create(auth_client)
    for position in (1, 99):
        res = patch(auth_client, created["id"], position, {"rpe": 5})
        assert res.status_code == 404
        assert res.json()["detail"]["code"] == "not_found"
    assert patch(auth_client, created["id"], -1, {"rpe": 5}).status_code == 404
    assert patch(auth_client, str(uuid.uuid4()), 0, {"rpe": 5}).status_code == 404


# --- delete -------------------------------------------------------------------------------------


SECRET_PHRASE = "XYZZY-7731 pickled kumquat"


def _all_rows(db: Session) -> list[tuple[str, dict[str, Any]]]:
    db.expire_all()
    rows: list[tuple[str, dict[str, Any]]] = []
    for table in Base.metadata.sorted_tables:
        for row in db.execute(select(table)).mappings():
            rows.append((table.name, dict(row)))
    return rows


def test_delete_session_removes_rows_and_scrubs_parse_run(
    auth_client: TestClient, db_session: Session
) -> None:
    athlete_id = athlete_id_of(auth_client)
    run_id = insert_parse_run(db_session, athlete_id, f"90 min {SECRET_PHRASE} then squats")
    created = create(
        auth_client,
        activities=[
            make_activity(
                name_raw=f"drills {SECRET_PHRASE}", assumptions=[f"Assumed {SECRET_PHRASE}."]
            ),
            make_activity(
                name_raw="squats",
                kind="strength",
                duration_min=None,
                intensity=None,
                sets=3,
                reps=8,
            ),
        ],
        original_text=f"90 min {SECRET_PHRASE} then squats",
        parse_run_id=run_id,
        notes=f"note {SECRET_PHRASE}",
    )
    # A correction whose before/after carries the athlete's words too.
    assert (
        patch(auth_client, created["id"], 0, {"name_raw": f"footwork {SECRET_PHRASE}"}).status_code
        == 200
    )
    assert any(
        SECRET_PHRASE in str(value) for _, row in _all_rows(db_session) for value in row.values()
    )
    assert (
        len(_all_rows(db_session)) >= 7
    )  # user, athlete, parse_run, session, 2 activities, correction

    res = auth_client.delete(f"{SESSIONS}/{created['id']}")
    assert res.status_code == 204
    assert res.content == b""

    assert auth_client.get(f"{SESSIONS}/{created['id']}").status_code == 404
    assert auth_client.get(SESSIONS).json()["total"] == 0

    db_session.expire_all()
    assert db_session.scalar(select(TrainingSession)) is None
    assert db_session.scalar(select(Activity)) is None
    assert db_session.scalar(select(Correction)) is None

    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None, "parse_runs row is scrubbed, not deleted"
    assert run.input_text is None
    assert run.raw_output is None
    assert run.errors is None
    assert run.scrubbed_at is not None and run.scrubbed_at.tzinfo is not None
    metadata = (run.model, run.prompt_version, run.kb_version, run.status)
    assert metadata == ("stub", "1.0.0", "0.1.0", "success")
    assert (run.latency_ms, run.attempts) == (12, 1)
    assert str(run.athlete_id) == athlete_id

    for table_name, row in _all_rows(db_session):
        for column, value in row.items():
            assert SECRET_PHRASE not in str(value), (
                f"{table_name}.{column} still holds athlete text"
            )


def test_delete_session_without_parse_run(auth_client: TestClient, db_session: Session) -> None:
    created = create(auth_client)
    other = create(auth_client)
    assert auth_client.delete(f"{SESSIONS}/{created['id']}").status_code == 204
    assert auth_client.get(f"{SESSIONS}/{created['id']}").status_code == 404
    assert auth_client.get(f"{SESSIONS}/{other['id']}").status_code == 200
    assert db_session.scalar(select(ParseRun)) is None
    assert auth_client.delete(f"{SESSIONS}/{created['id']}").status_code == 404  # already gone


def test_delete_does_not_scrub_a_parse_run_shared_by_no_one_else(
    auth_client: TestClient, db_session: Session
) -> None:
    """Deleting a session with a parse run leaves other parse runs untouched."""
    athlete_id = athlete_id_of(auth_client)
    used = insert_parse_run(db_session, athlete_id, "used text")
    unused = insert_parse_run(db_session, athlete_id, "unused text")
    created = create(auth_client, parse_run_id=used)
    assert auth_client.delete(f"{SESSIONS}/{created['id']}").status_code == 204
    db_session.expire_all()
    untouched = db_session.get(ParseRun, uuid.UUID(unused))
    assert untouched is not None and untouched.input_text == "unused text"
    assert untouched.scrubbed_at is None


# --- wiring: the real engine / dependency path (make dev, Playwright) ---------------------------


def test_app_uses_real_engine_and_auto_create_when_get_db_is_not_overridden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DB_AUTO_CREATE=true with a SQLite file: the lifespan creates the tables and the
    un-overridden `get_db` dependency serves requests."""
    from app.core.config import get_settings
    from app.db.session import get_engine, get_session_factory
    from app.main import create_app
    from tests.conftest import make_client, signup

    db_file = tmp_path / "dev.db"
    monkeypatch.setenv("DB_AUTO_CREATE", "true")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{db_file}")
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()
    try:
        with make_client(create_app()) as client:
            assert signup(client).status_code == 201
            body = create(client)
            assert client.get(f"{SESSIONS}/{body['id']}").json()["id"] == body["id"]
            assert client.get(SESSIONS).json()["total"] == 1
        assert db_file.exists()
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
        get_engine.cache_clear()
        get_session_factory.cache_clear()


# --- correction order within one PATCH (docs/API.md "GET /sessions/{id}") ------------------------

STRENGTH_ROW: dict[str, Any] = {
    "kind": "strength",
    "duration_min": None,
    "intensity": None,
    "sets": 3,
    "reps": 8,
    "load_kg": 60,
}
FROZEN = datetime(2026, 10, 1, 8, 0, tzinfo=UTC)


def test_corrections_from_one_patch_follow_parsed_activity_field_order(
    auth_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One PATCH writes every correction with the same `created_at`; the response and the detail
    endpoint order them by the field's position in `ParsedActivity` (sets, reps, load_kg), not by
    the key order of the request body or whatever the database returns for a tie."""
    monkeypatch.setattr("app.services.sessions.utcnow", lambda: FROZEN)
    created = create(auth_client, activities=[make_activity(**STRENGTH_ROW)])
    res = patch(auth_client, created["id"], 0, {"load_kg": 70, "reps": 10, "sets": 4})
    assert res.status_code == 200, res.text
    corrections = res.json()["corrections"]
    assert [c["field"] for c in corrections] == ["sets", "reps", "load_kg"]
    assert {c["created_at"] for c in corrections} == {"2026-10-01T08:00:00Z"}
    detail = auth_client.get(f"{SESSIONS}/{created['id']}").json()
    assert [c["field"] for c in detail["corrections"]] == ["sets", "reps", "load_kg"]
    assert [(c["before"], c["after"]) for c in detail["corrections"]] == [
        (3, 4),
        (8, 10),
        (60, 70),
    ]


def test_same_timestamp_corrections_order_by_field_whatever_the_insertion_order(
    auth_client: TestClient, db_session: Session
) -> None:
    """Rows inserted in reverse schema order with one `created_at` still read back in schema
    order, and an older row on a later field still comes first: `created_at` leads, the field's
    position in `ParsedActivity` breaks ties."""
    created = create(auth_client, activities=[make_activity(**STRENGTH_ROW)])
    activity_id = uuid.UUID(created["activities"][0]["id"])
    athlete_id = uuid.UUID(athlete_id_of(auth_client))
    older = FROZEN - timedelta(minutes=5)
    rows: list[tuple[str, Any, Any, datetime]] = [
        ("load_kg", 60, 70, FROZEN),
        ("reps", 8, 10, FROZEN),
        ("sets", 3, 4, FROZEN),
        ("rpe", None, 7, older),
    ]
    for field, before, after, stamp in rows:
        db_session.add(
            Correction(
                athlete_id=athlete_id,
                session_id=uuid.UUID(created["id"]),
                activity_id=activity_id,
                field=field,
                before=before,
                after=after,
                created_at=stamp,
                updated_at=stamp,
            )
        )
        db_session.commit()  # one commit per row: insertion order is load_kg, reps, sets, rpe
    detail = auth_client.get(f"{SESSIONS}/{created['id']}").json()
    assert [c["field"] for c in detail["corrections"]] == ["rpe", "sets", "reps", "load_kg"]


# --- database errors never leak athlete text (docs/API.md "Logging") ----------------------------

LEAK_PHRASE = "XYZZY-4471 pickled kumquat"


def _leaky_payload() -> dict[str, Any]:
    """Two activities: with both forced to position 0 (below) their INSERT trips the
    `(session_id, position)` unique constraint, a genuine `IntegrityError` whose bound
    parameters are the athlete's own words."""
    return make_create_payload(
        activities=[
            make_activity(name_raw=f"drills {LEAK_PHRASE}"),
            make_activity(name_raw=f"serves {LEAK_PHRASE}"),
        ],
        original_text=f"45 min {LEAK_PHRASE}",
    )


@pytest.fixture()
def duplicate_activity_positions(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import sessions as session_service

    original = session_service._activity_row
    monkeypatch.setattr(
        session_service, "_activity_row", lambda parsed, position: original(parsed, 0)
    )


def test_db_error_response_and_logs_never_contain_athlete_text(
    fastapi_app: FastAPI,
    duplicate_activity_positions: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A flush that fails inside a request is a plain 500: neither the body nor anything logged
    while handling it contains the athlete's text, and nothing is stored."""
    with TestClient(
        fastapi_app, base_url="https://testserver", raise_server_exceptions=False
    ) as quiet:
        assert signup(quiet).status_code == 201
        with caplog.at_level(logging.DEBUG):
            res = quiet.post(SESSIONS, json=_leaky_payload())
        assert res.status_code == 500
        assert LEAK_PHRASE not in res.text
        assert LEAK_PHRASE not in caplog.text
        assert quiet.get(SESSIONS).json()["total"] == 0  # rolled back


def test_db_error_traceback_hides_bound_parameters(
    fastapi_app: FastAPI,
    duplicate_activity_positions: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Starlette re-raises the exception for the ASGI server to log with its traceback (uvicorn's
    "Exception in ASGI application"). With `hide_parameters=True` on the engine that traceback
    names the statement but never its values."""
    with make_client(fastapi_app) as loud:
        assert signup(loud).status_code == 201
        with pytest.raises(IntegrityError) as excinfo:
            loud.post(SESSIONS, json=_leaky_payload())
    rendered = "".join(traceback.format_exception(excinfo.value))
    assert "INSERT INTO activities" in rendered
    assert "hide_parameters=True" in rendered
    assert LEAK_PHRASE not in rendered
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("tests.asgi").error(
            "Exception in ASGI application", exc_info=excinfo.value
        )
    assert "hide_parameters=True" in caplog.text
    assert LEAK_PHRASE not in caplog.text


def test_engine_hides_bound_parameters_in_error_messages(engine: Engine) -> None:
    """`build_engine` sets `hide_parameters=True` on every backend: a failing statement's
    exception carries the SQL, never the bound values."""
    params = {"t": LEAK_PHRASE, "e": "leak@example.com", "h": "$argon2id$leaked-hash"}
    with engine.connect() as conn, pytest.raises(OperationalError) as excinfo:
        conn.execute(
            text(
                "INSERT INTO no_such_table (original_text, email, password_hash) "
                "VALUES (:t, :e, :h)"
            ),
            params,
        )
    message = str(excinfo.value)
    assert "no_such_table" in message
    assert "hide_parameters=True" in message
    for value in params.values():
        assert value not in message
    assert engine.hide_parameters is True

    postgres = build_engine("postgresql+psycopg://athleteos:athleteos@localhost:5432/athleteos")
    try:
        assert postgres.hide_parameters is True  # engines are lazy: no connection is made
    finally:
        postgres.dispose()
