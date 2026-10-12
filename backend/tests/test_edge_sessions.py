"""Session endpoint edge cases not covered by `test_sessions_api.py` (docs/API.md "Session
endpoints", docs/DATA_MODEL.md "Deletion", AC1.3, AC1.9, AC1.11).

Clocks are injected (`app.services.sessions.utcnow`) or timestamps written directly, so no
test depends on the wall clock.
"""

import re
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Activity, Correction, ParseRun, TrainingSession
from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    api_patch_activity,
    athlete_id_of,
    make_activity,
    make_create_payload,
    seed_parse_run,
)

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
FIXED_LATER = datetime(2026, 10, 1, 8, 0, 0, tzinfo=UTC)


def _count(db: Session, model: type[Any]) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


# --- list: pagination bounds and ordering -----------------------------------------------------


def test_list_limit_100_is_accepted_and_offset_beyond_total_is_empty(
    auth_client: TestClient,
) -> None:
    created = [api_create_session(auth_client)["id"] for _ in range(3)]
    res = auth_client.get(SESSIONS_URL, params={"limit": 100})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["limit"] == 100 and body["total"] == 3
    assert {s["id"] for s in body["items"]} == set(created)

    res = auth_client.get(SESSIONS_URL, params={"limit": 100, "offset": 1000})
    assert res.status_code == 200
    assert res.json() == {"items": [], "total": 3, "limit": 100, "offset": 1000}

    res = auth_client.get(SESSIONS_URL, params={"limit": 1, "offset": 3})
    assert res.json() == {"items": [], "total": 3, "limit": 1, "offset": 3}


def test_list_orders_by_session_date_then_created_at_with_injected_timestamps(
    auth_client: TestClient, db_session: Session
) -> None:
    """Deterministic tie-break: three sessions on the same date get explicit `created_at`
    values written out of order; an older-dated session with the newest `created_at` must
    still come last."""
    same_day = [api_create_session(auth_client, session_date="2026-09-28")["id"] for _ in range(3)]
    older = api_create_session(auth_client, session_date="2026-09-27")["id"]
    stamps = {
        same_day[0]: datetime(2026, 9, 28, 10, 0, tzinfo=UTC),
        same_day[1]: datetime(2026, 9, 28, 12, 0, tzinfo=UTC),
        same_day[2]: datetime(2026, 9, 28, 11, 0, tzinfo=UTC),
        older: datetime(2026, 9, 28, 23, 0, tzinfo=UTC),
    }
    for session_id, stamp in stamps.items():
        row = db_session.get(TrainingSession, uuid.UUID(session_id))
        assert row is not None
        row.created_at = stamp
    db_session.commit()

    items = auth_client.get(SESSIONS_URL).json()["items"]
    assert [s["id"] for s in items] == [same_day[1], same_day[2], same_day[0], older]
    assert [s["created_at"] for s in items] == [
        "2026-09-28T12:00:00Z",
        "2026-09-28T11:00:00Z",
        "2026-09-28T10:00:00Z",
        "2026-09-28T23:00:00Z",
    ]


# --- create: validation boundaries -----------------------------------------------------------


def test_create_accepts_40_activities_and_rejects_41(
    auth_client: TestClient, db_session: Session
) -> None:
    activities = [make_activity(name_raw=f"drill {i}") for i in range(40)]
    body = api_create_session(auth_client, activities=activities)
    assert body["activity_count"] == 40
    assert [a["position"] for a in body["activities"]] == list(range(40))
    assert [a["name_raw"] for a in body["activities"]] == [f"drill {i}" for i in range(40)]

    res = auth_client.post(
        SESSIONS_URL, json=make_create_payload(activities=[*activities, make_activity()])
    )
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session, TrainingSession) == 1
    assert _count(db_session, Activity) == 40


@pytest.mark.parametrize(
    ("payload_overrides", "reason"),
    [
        (
            {
                "clarification": {
                    "question": "How long?",
                    "options": ["30 min", "60 min"],
                    "activity_index": 1,
                    "reason": "Duration matters.",
                }
            },
            "clarification.activity_index out of range for one activity",
        ),
        ({"activities": [make_activity(name_raw="x" * 301)]}, "name_raw over 300 chars"),
        ({"activities": [make_activity(confidence=1.01)]}, "confidence above 1"),
        ({"activities": [make_activity(duration_min=0)]}, "duration_min must be > 0"),
        ({"activities": [make_activity(duration_min=600.5)]}, "duration_min above 600"),
        ({"activities": [make_activity(source="guessed")]}, "unknown source"),
        ({"activities": [make_activity(assumptions=["a"] * 11)]}, "more than 10 assumptions"),
        ({"notes": "n" * 2001}, "notes over 2000 chars"),
        ({"session_rpe": 10.5}, "session_rpe above 10"),
        ({"sport": "chess"}, "unknown sport"),
        ({"load_estimate": 123}, "unknown top-level key (no load numbers accepted)"),
    ],
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_create_rejects_invalid_sessions_with_422_and_stores_nothing(
    auth_client: TestClient,
    db_session: Session,
    payload_overrides: dict[str, Any],
    reason: str,
) -> None:
    res = auth_client.post(SESSIONS_URL, json=make_create_payload(**payload_overrides))
    assert res.status_code == 422, reason
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session, TrainingSession) == 0
    assert _count(db_session, Activity) == 0


def test_create_with_malformed_parse_run_id_is_422(
    auth_client: TestClient, db_session: Session
) -> None:
    res = auth_client.post(SESSIONS_URL, json=make_create_payload(parse_run_id="not-a-uuid"))
    assert res.status_code == 422
    assert isinstance(res.json()["detail"], list)
    assert _count(db_session, TrainingSession) == 0


def test_create_strips_original_text_but_keeps_interior_whitespace(
    auth_client: TestClient,
) -> None:
    text = "  90 min on clay,\n  then 3x8 squats   at 60kg  \n"
    body = api_create_session(auth_client, original_text=text)
    assert body["original_text"] == "90 min on clay,\n  then 3x8 squats   at 60kg"
    assert auth_client.get(f"{SESSIONS_URL}/{body['id']}").json()["original_text"] == (
        "90 min on clay,\n  then 3x8 squats   at 60kg"
    )


def test_create_keeps_name_raw_at_300_chars_and_confidence_bounds(
    auth_client: TestClient,
) -> None:
    activities = [
        make_activity(name_raw="x" * 300, confidence=0.0),
        make_activity(name_raw="serves", confidence=1.0),
    ]
    body = api_create_session(auth_client, activities=activities, overall_confidence=0.0)
    assert body["activities"][0]["name_raw"] == "x" * 300
    assert body["activities"][0]["confidence"] == 0.0
    assert body["activities"][1]["confidence"] == 1.0
    assert body["overall_confidence"] == 0.0


# --- create: parse_run_id is single-use and must be a success (hardening H1) ---------------------
#
# RULE CHANGED (hardening H1, 2026-10-12), not weakened: these two tests used to document that a
# `failure` run could be saved and that one run could back two sessions (deleting either then
# scrubbed the run for both). docs/API.md "POST /sessions" now forbids both; the tests below
# assert the new, stricter contract (422 `parse_run_failed`, 409 `parse_run_already_used`).
# The concurrent case is in `test_sessions_parse_run_postgres.py`.


def test_saving_a_failed_parse_run_is_refused_and_stores_nothing(
    auth_client: TestClient, db_session: Session
) -> None:
    """A run whose `status` is `failure` produced no draft, so it cannot back a session: 422
    `parse_run_failed`, no session, and the run is left untouched (not scrubbed)."""
    run_id = seed_parse_run(
        db_session,
        athlete_id_of(auth_client),
        "unparseable text",
        status="failure",
        errors=["activities: List should have at least 1 item"],
    )
    res = auth_client.post(SESSIONS_URL, json=make_create_payload(parse_run_id=run_id))
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "parse_run_failed"
    assert _count(db_session, TrainingSession) == 0
    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None and run.input_text == "unparseable text" and run.scrubbed_at is None
    # Saving the same content without the failed run is still allowed (manual entry).
    assert api_create_session(auth_client)["parse_run_id"] is None


def test_same_parse_run_cannot_be_saved_twice_and_delete_scrubs_only_its_own_run(
    auth_client: TestClient, db_session: Session
) -> None:
    """A second save with the same run is 409 `parse_run_already_used` and stores nothing, so
    the training is never counted twice. Deleting the session scrubs its run and no other."""
    athlete_id = athlete_id_of(auth_client)
    run_id = seed_parse_run(db_session, athlete_id, "hit for an hour")
    other_run_id = seed_parse_run(db_session, athlete_id, "gym 45 min")
    first = api_create_session(auth_client, parse_run_id=run_id)
    other = api_create_session(auth_client, parse_run_id=other_run_id)

    second = auth_client.post(SESSIONS_URL, json=make_create_payload(parse_run_id=run_id))
    assert second.status_code == 409
    assert second.json() == {
        "detail": {
            "code": "parse_run_already_used",
            "message": "This session has already been saved.",
        }
    }
    assert auth_client.get(SESSIONS_URL).json()["total"] == 2
    db_session.expire_all()
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(TrainingSession)
            .where(TrainingSession.parse_run_id == uuid.UUID(run_id))
        )
        == 1
    )

    assert auth_client.delete(f"{SESSIONS_URL}/{first['id']}").status_code == 204
    db_session.expire_all()
    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None
    assert run.input_text is None and run.scrubbed_at is not None
    kept = db_session.get(ParseRun, uuid.UUID(other_run_id))
    assert kept is not None and kept.input_text == "gym 45 min" and kept.scrubbed_at is None
    assert auth_client.get(f"{SESSIONS_URL}/{other['id']}").json()["parse_run_id"] == other_run_id


def test_a_deleted_sessions_run_can_back_one_new_save_and_stays_scrubbed(
    auth_client: TestClient, db_session: Session
) -> None:
    """After the session is deleted its run is scrubbed and unreferenced. Saving it again is
    allowed by the single-use rule (no session references it), and the draft text was already
    the athlete's to resend; the run stays scrubbed."""
    run_id = seed_parse_run(db_session, athlete_id_of(auth_client), "hit for an hour")
    first = api_create_session(auth_client, parse_run_id=run_id)
    assert auth_client.delete(f"{SESSIONS_URL}/{first['id']}").status_code == 204
    again = api_create_session(auth_client, parse_run_id=run_id)
    assert again["parse_run_id"] == run_id
    db_session.expire_all()
    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None and run.input_text is None and run.scrubbed_at is not None


def test_another_athletes_parse_run_is_404_even_when_unused(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    run_id = seed_parse_run(db_session, athlete_id_of(other_client), "their text")
    res = auth_client.post(SESSIONS_URL, json=make_create_payload(parse_run_id=run_id))
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "parse_run_not_found"
    assert _count(db_session, TrainingSession) == 0


# --- patch: authorization, validation, unchanged values ------------------------------------------


def test_patch_by_another_athlete_writes_no_correction_and_rows_belong_to_the_owner(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client)
    res = api_patch_activity(other_client, created["id"], 0, {"rpe": 9, "name_raw": "stolen"})
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert _count(db_session, Correction) == 0
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created

    assert api_patch_activity(auth_client, created["id"], 0, {"rpe": 6}).status_code == 200
    rows = db_session.scalars(select(Correction)).all()
    assert len(rows) == 1
    assert str(rows[0].athlete_id) == athlete_id_of(auth_client)
    assert str(rows[0].athlete_id) != athlete_id_of(other_client)
    # The other athlete still cannot see the correction through any endpoint.
    assert other_client.get(f"{SESSIONS_URL}/{created['id']}").status_code == 404
    assert other_client.get(SESSIONS_URL).json()["total"] == 0


@pytest.mark.parametrize(
    ("position", "body"),
    [
        (0, {"confidence": 1.5}),
        (0, {"confidence": -0.1}),
        (0, {"name_raw": "x" * 301}),
        (0, {"name_raw": "   "}),
        (0, {"assumptions": ["a"] * 11}),
        (0, {"assumptions": [""]}),
        (0, {"sets": 0, "reps": 8}),
        (0, {"load_kg": -1}),
        (0, {"kind": "bogus"}),
        (0, {"source": "guessed"}),
        (0, {"duration_min": 0}),
        (0, {"rpe": 10.01}),
        ("abc", {"rpe": 5}),
        ("1.5", {"rpe": 5}),
    ],
    ids=[
        "confidence-1.5",
        "confidence-negative",
        "name_raw-301",
        "name_raw-blank",
        "assumptions-11",
        "assumptions-empty-string",
        "sets-0",
        "load_kg-negative",
        "kind-unknown",
        "source-unknown",
        "duration-0",
        "rpe-10.01",
        "position-not-int",
        "position-float",
    ],
)
def test_patch_field_validation_is_422_and_changes_nothing(
    auth_client: TestClient,
    db_session: Session,
    position: int | str,
    body: dict[str, Any],
) -> None:
    created = api_create_session(auth_client)
    res = api_patch_activity(auth_client, created["id"], position, body)
    assert res.status_code == 422, res.text
    assert isinstance(res.json()["detail"], list)  # request validation, not `invalid_activity`
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created
    assert _count(db_session, Correction) == 0


def test_patch_with_only_unchanged_values_bumps_updated_at_and_writes_no_rows(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = api_create_session(
        auth_client, activities=[make_activity(duration_min=5, assumptions=["Assumed 5 min."])]
    )
    monkeypatch.setattr("app.services.sessions.utcnow", lambda: FIXED_LATER)
    res = api_patch_activity(
        auth_client,
        created["id"],
        0,
        {
            "duration_min": 5.0,
            "intensity": "high",
            "assumptions": ["Assumed 5 min."],
            "canonical_id": "tennis_side_to_side_drill",
            "rpe": None,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["corrections"] == []
    assert body["updated_at"] == "2026-10-01T08:00:00Z"
    assert body["created_at"] == created["created_at"]
    assert body["activities"] == created["activities"]
    assert _count(db_session, Correction) == 0
    row = db_session.get(TrainingSession, uuid.UUID(created["id"]))
    assert row is not None and row.updated_at == FIXED_LATER


def test_patch_assumptions_list_change_records_list_before_and_after(
    auth_client: TestClient,
) -> None:
    created = api_create_session(
        auth_client, activities=[make_activity(assumptions=["First guess.", "Second guess."])]
    )
    res = api_patch_activity(
        auth_client, created["id"], 0, {"assumptions": ["Second guess.", "Confirmed by athlete."]}
    )
    assert res.status_code == 200, res.text
    (correction,) = res.json()["corrections"]
    assert correction["field"] == "assumptions"
    assert correction["before"] == ["First guess.", "Second guess."]
    assert correction["after"] == ["Second guess.", "Confirmed by athlete."]

    res = api_patch_activity(auth_client, created["id"], 0, {"assumptions": []})
    corrections = res.json()["corrections"]
    assert len(corrections) == 2
    assert corrections[-1]["before"] == ["Second guess.", "Confirmed by athlete."]
    assert corrections[-1]["after"] == []
    assert res.json()["activities"][0]["assumptions"] == []


def test_patch_source_change_is_allowed_and_recorded_and_confidence_kept(
    auth_client: TestClient,
) -> None:
    """Non-negotiable: every activity keeps `confidence` + `source`; changing the source is a
    normal correction with before/after."""
    created = api_create_session(auth_client)
    res = api_patch_activity(auth_client, created["id"], 0, {"source": "ai_estimated"})
    assert res.status_code == 200, res.text
    activity = res.json()["activities"][0]
    assert activity["source"] == "ai_estimated"
    assert activity["confidence"] == 0.8
    (correction,) = res.json()["corrections"]
    assert (correction["field"], correction["before"], correction["after"]) == (
        "source",
        "reported",
        "ai_estimated",
    )
    # `source: null` is not a way to drop the field: the merged activity must still carry it.
    res = api_patch_activity(auth_client, created["id"], 0, {"source": None})
    assert res.status_code == 422, res.text
    assert res.json()["detail"]["code"] == "invalid_activity"
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json()["activities"][0]["source"] == (
        "ai_estimated"
    )


# --- activity_count and deletion ---------------------------------------------------------------


def test_activity_count_is_stable_across_patch_and_delete(
    auth_client: TestClient, db_session: Session
) -> None:
    three = api_create_session(
        auth_client,
        activities=[make_activity(name_raw=f"drill {i}") for i in range(3)],
    )
    one = api_create_session(auth_client)
    assert {
        s["id"]: s["activity_count"] for s in auth_client.get(SESSIONS_URL).json()["items"]
    } == {
        three["id"]: 3,
        one["id"]: 1,
    }

    res = api_patch_activity(auth_client, three["id"], 2, {"name_raw": "footwork"})
    assert res.status_code == 200
    assert res.json()["activity_count"] == 3
    assert len(res.json()["activities"]) == 3
    assert auth_client.get(f"{SESSIONS_URL}/{three['id']}").json()["activity_count"] == 3

    assert auth_client.delete(f"{SESSIONS_URL}/{one['id']}").status_code == 204
    listing = auth_client.get(SESSIONS_URL).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == three["id"]
    assert listing["items"][0]["activity_count"] == 3
    assert _count(db_session, Activity) == 3
    assert _count(db_session, Correction) == 1


def test_delete_by_another_athlete_leaves_the_parse_run_unscrubbed(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    run_id = seed_parse_run(db_session, athlete_id_of(auth_client), "kept text")
    created = api_create_session(auth_client, parse_run_id=run_id)
    res = other_client.delete(f"{SESSIONS_URL}/{created['id']}")
    assert res.status_code == 404
    assert res.json() == NOT_FOUND

    db_session.expire_all()
    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None
    assert run.input_text == "kept text"
    assert run.raw_output == {"sport": "tennis", "echo": "kept text"}
    assert run.scrubbed_at is None
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").status_code == 200
    assert _count(db_session, TrainingSession) == 1


def test_delete_is_404_for_a_parse_run_id_used_as_a_session_id(
    auth_client: TestClient, db_session: Session
) -> None:
    """Ids are not interchangeable across tables; a guessed id of the wrong kind is 404."""
    run_id = seed_parse_run(db_session, athlete_id_of(auth_client), "some text")
    assert auth_client.delete(f"{SESSIONS_URL}/{run_id}").status_code == 404
    assert auth_client.get(f"{SESSIONS_URL}/{run_id}").status_code == 404
    db_session.expire_all()
    run = db_session.get(ParseRun, uuid.UUID(run_id))
    assert run is not None and run.input_text == "some text"


# --- timestamps and the no-load-numbers backstop ------------------------------------------------


def test_timestamps_are_utc_iso8601_with_z_and_match_the_database(
    auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client)
    patched = api_patch_activity(auth_client, created["id"], 0, {"rpe": 6}).json()
    stamps = [
        created["created_at"],
        created["updated_at"],
        patched["updated_at"],
        patched["corrections"][0]["created_at"],
        auth_client.get(SESSIONS_URL).json()["items"][0]["created_at"],
    ]
    for stamp in stamps:
        assert stamp.endswith("Z"), stamp
        parsed = datetime.fromisoformat(stamp)
        assert parsed.tzinfo is not None and parsed.utcoffset() == UTC.utcoffset(None)

    row = db_session.get(TrainingSession, uuid.UUID(created["id"]))
    assert row is not None
    assert row.created_at == datetime.fromisoformat(created["created_at"])
    assert row.updated_at == datetime.fromisoformat(patched["updated_at"])
    assert row.created_at.tzinfo is not None
    assert datetime.fromisoformat(patched["updated_at"]) >= datetime.fromisoformat(
        created["updated_at"]
    )


LOAD_LIKE = re.compile(r"load|exposure|strain|monoton|ewma|acwr|region", re.IGNORECASE)


def collect_keys(node: Any, keys: set[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            keys.add(str(key))
            collect_keys(value, keys)
    elif isinstance(node, list):
        for item in node:
            collect_keys(item, keys)


def test_session_responses_contain_no_load_like_keys(auth_client: TestClient) -> None:
    """AC1.11 backstop on the actual JSON, not just the schema: the only 'load' key is the
    athlete-reported `load_kg` weight."""
    created = api_create_session(
        auth_client,
        activities=[
            make_activity(),
            make_activity(
                name_raw="squats",
                canonical_id="back_squat",
                kind="strength",
                duration_min=None,
                intensity=None,
                sets=3,
                reps=8,
                load_kg=60,
            ),
        ],
        duration_min=90,
        session_rpe=7,
    )
    patched = api_patch_activity(auth_client, created["id"], 1, {"load_kg": 62.5}).json()
    detail_payloads = (
        created,
        patched,
        auth_client.get(f"{SESSIONS_URL}/{created['id']}").json(),
    )
    for payload in detail_payloads:
        keys: set[str] = set()
        collect_keys(payload, keys)
        load_like = {k for k in keys if LOAD_LIKE.search(k)}
        assert load_like == {"load_kg"}, load_like
    listing_keys: set[str] = set()
    collect_keys(auth_client.get(SESSIONS_URL).json(), listing_keys)
    assert {k for k in listing_keys if LOAD_LIKE.search(k)} == set()  # summaries carry no weights
    assert patched["activities"][1]["load_kg"] == 62.5
