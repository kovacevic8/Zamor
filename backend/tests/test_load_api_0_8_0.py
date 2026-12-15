"""Engine 0.8.0 through the API (docs/API.md "GET /load/weekly", "GET /load/sessions/{id}",
"PATCH /sessions/{id}/activities/{position}"): rolling averages that skip not-logged days, the
muscle view, session types, hard and rest days, the strength dose, the site counts and the
hand-entered activity distance. Expected values are hand-computed in the comments.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_now
from app.db.models import Activity, Athlete, Correction
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.services import load as load_service
from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    api_patch_activity,
    athlete_id_of,
    make_activity,
    make_create_payload,
)

WEEKLY_URL = "/api/v1/load/weekly"
EXPLAIN_URL = "/api/v1/load/sessions"
REST_URL = "/api/v1/rest-days"
MONDAY = date(2026, 10, 5)
D = timedelta
THURSDAY_NOON = datetime(2026, 10, 8, 12, 0, tzinfo=UTC)


@pytest.fixture()
def thursday(fastapi_app: FastAPI) -> None:
    fastapi_app.dependency_overrides[get_now] = lambda: THURSDAY_NOON


def weekly(client: TestClient, start: date = MONDAY) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def squat(**overrides: Any) -> dict[str, Any]:
    base = {
        "name_raw": "back squat",
        "canonical_id": "back_squat",
        "kind": "strength",
        "sets": 4,
        "reps": 5,
        "load_kg": 100,
        "confidence": 0.9,
    }
    base.update(overrides)
    return base


def run(**overrides: Any) -> dict[str, Any]:
    base = {
        "name_raw": "easy run",
        "canonical_id": "easy_run",
        "kind": "conditioning",
        "duration_min": 40,
        "confidence": 0.9,
    }
    base.update(overrides)
    return base


# --- E1 ---------------------------------------------------------------------------------------


def test_weekly_averages_skip_not_logged_days_and_count_rest_as_zero(
    auth_client: TestClient, thursday: None
) -> None:
    api_create_session(auth_client, session_date="2026-10-05", duration_min=45, session_rpe=6)
    api_create_session(auth_client, session_date="2026-10-08", duration_min=60, session_rpe=5)
    assert auth_client.put(f"{REST_URL}/2026-10-06").status_code in (200, 201)
    body = weekly(auth_client)
    assert body["engine_version"] == ENGINE_VERSION == "0.8.0"
    # Fed: Mon 270, Tue 0 (rest), Thu 300. Wednesday was not logged and is skipped.
    # span 7: 270 -> 202.5 -> 300 x 0.25 + 202.5 x 0.75 = 226.875
    assert body["ewma_7"] == pytest.approx(226.875)
    # span 28: 270 x 27/29 = 251.3793; then 300 x 2/29 + 251.3793 x 27/29 = 254.7325
    assert body["ewma_28"] == pytest.approx(300 * 2 / 29 + 270 * (27 / 29) ** 2)
    assert body["ewma_days_fed"] == 3
    assert body["ewma_settling_days"] == 42
    # The disclosure counts are kept: Wednesday is the one not-logged day in both windows.
    assert body["coverage"]["ewma_7_days_not_logged"] == 1
    assert body["coverage"]["ewma_28_days_not_logged"] == 1
    assert body["rest_days"] == body["coverage"]["rest_days"] == 1


def test_a_session_without_load_does_not_move_the_averages(
    auth_client: TestClient, thursday: None
) -> None:
    api_create_session(auth_client, session_date="2026-10-05", duration_min=45, session_rpe=6)
    before = weekly(auth_client)
    api_create_session(auth_client, session_date="2026-10-06")  # no duration, no effort
    after = weekly(auth_client)
    assert after["ewma_7"] == before["ewma_7"] == pytest.approx(270.0)
    assert after["ewma_days_fed"] == 1
    assert after["sessions_without_load"] == 1
    assert after["days_logged"] == 2


# --- E4, E5, E7 on the weekly response ------------------------------------------------------------


def _seed_week(client: TestClient) -> dict[str, str]:
    court = api_create_session(
        client,
        session_date="2026-10-05",
        duration_min=60,
        session_rpe=7,
        surface="clay",
        activities=[
            make_activity(duration_min=40),
            make_activity(
                name_raw="serves",
                canonical_id="tennis_serve_practice",
                duration_min=20,
                count=80,
                count_unit="serves",
            ),
        ],
    )
    gym = api_create_session(
        client,
        session_date="2026-10-06",
        sport="strength",
        duration_min=40,
        session_rpe=8,
        activities=[squat(), squat(sets=3, reps=10, load_kg=60, intensity="low")],
    )
    payload = make_create_payload(
        [run()], session_date="2026-10-07", sport="running", duration_min=40, session_rpe=4
    )
    payload["activity_distances"] = [{"position": 0, "reported_distance_m": 8000}]
    res = client.post(SESSIONS_URL, json=payload)
    assert res.status_code == 201, res.text
    last_week = api_create_session(
        client,
        session_date="2026-09-30",
        sport="strength",
        duration_min=30,
        session_rpe=5,
        activities=[squat(sets=2, reps=5, load_kg=90)],
    )
    return {"court": court["id"], "gym": gym["id"], "run": res.json()["id"], "old": last_week["id"]}


def test_weekly_own_view_has_session_types_hard_days_strength_and_sites(
    auth_client: TestClient, thursday: None
) -> None:
    _seed_week(auth_client)
    body = weekly(auth_client)

    # by_session_type: 420 AU court (60 x 7), 320 AU gym (40 x 8), 160 AU conditioning (40 x 4).
    assert [row["type"] for row in body["by_session_type"]] == [
        "court",
        "match",
        "gym",
        "conditioning",
        "other",
    ]
    by_type = {row["type"]: row for row in body["by_session_type"]}
    assert by_type["court"] == {
        "type": "court",
        "session_rpe_load": 420.0,
        "minutes": 60.0,
        "sessions": 1,
    }
    assert (by_type["gym"]["session_rpe_load"], by_type["gym"]["minutes"]) == (320.0, 40.0)
    assert by_type["conditioning"]["session_rpe_load"] == 160.0
    assert by_type["match"] == {
        "type": "match",
        "session_rpe_load": 0.0,
        "minutes": 0.0,
        "sessions": 0,
    }
    assert sum(r["session_rpe_load"] for r in body["by_session_type"]) == pytest.approx(
        body["total_session_rpe_load"]
    )
    assert body["hard_days"] == 2  # Monday (7) and Tuesday (8)
    assert body["rest_days"] == 0

    strength = body["strength"]
    (lift,) = strength["lifts"]
    assert lift["canonical_id"] == "back_squat"
    assert lift["name"] == "Back squat"
    assert (lift["sets"], lift["reps"], lift["heaviest_kg"]) == (7, 50, 100.0)
    assert lift["volume_load_kg"] == pytest.approx(3800.0)  # 4x5x100 + 3x10x60
    assert lift["hard_sets"] == 4  # the second entry states intensity low
    assert lift["previous_week"]["volume_load_kg"] == pytest.approx(900.0)  # 2x5x90
    assert lift["previous_week"]["hard_sets"] == 0
    assert (strength["unit"], strength["label"]) == ("kg", "Reported")
    assert strength["previous_week_logged"] is True

    sites = {site["id"]: {f["key"]: f for f in site["facts"]} for site in body["sites"]}
    assert sites["shoulder_elbow"]["serves_counted"] == {
        "key": "serves_counted",
        "label": "Serves counted",
        "value": 80.0,
        "unit": "serves",
        "basis": "stated",
        "previous_week_value": 0.0,
    }
    assert sites["knee"]["running_distance"]["value"] == 8000.0
    assert sites["knee"]["running_distance"]["unit"] == "m"
    assert sites["knee"]["hard_lower_body_strength_sets"]["value"] == 4.0
    assert sites["shin_foot"]["court_minutes_clay"]["value"] == 60.0
    assert sites["lower_back"]["hard_back_strength_sets"]["previous_week_value"] == 0.0
    # No level, share or colour anywhere in a site.
    for site in body["sites"]:
        assert set(site) == {"id", "name", "facts"}
    # No handedness on the profile: no text fact.
    assert "playing_hand" not in sites["wrist"]


def test_weekly_muscle_view_and_structures(auth_client: TestClient, thursday: None) -> None:
    ids = _seed_week(auth_client)
    body = weekly(auth_client)
    view = body["muscle_view"]
    assert view["load_type"] == "muscular"
    assert (view["unit"], view["label"]) == ("AU", "Estimated")
    assert view["source"] == "reported"
    assert 0 < view["confidence"] <= 1
    regions = {r["region_id"]: r for r in view["regions"]}
    assert "whole_body" not in regions
    # Each row is the region's muscular part of the all-types summary, never more.
    all_types = {r["region_id"]: r for r in body["regions"]}
    for region_id, row in regions.items():
        assert row["value"] == pytest.approx(all_types[region_id]["by_load_type"]["muscular"])
        assert sum(day["total"] for day in row["by_day"]) == pytest.approx(row["value"])
        assert len(row["by_day"]) == 7
    # Squats: 4 sets x 3.0 x 1.3 (effort 8 -> high) x 1.0 = 15.6, plus 3 sets x 3.0 x 0.75
    # (low) x 1.0 = 6.75, plus the court work. The squat part alone:
    gym = auth_client.get(f"{EXPLAIN_URL}/{ids['gym']}").json()
    gym_view = gym["muscle_view"]
    gym_regions = {r["region_id"]: r["value"] for r in gym_view["regions"]}
    assert gym_regions["quadriceps"] == pytest.approx(15.6 + 6.75)
    assert gym_view["reference"] == view["reference"]
    assert all("by_day" not in r for r in gym_view["regions"])  # a weekly aggregate only
    # The reference is the view's own: the largest muscular region value, not the all-types one.
    assert view["reference"]["region"] == pytest.approx(max(r["value"] for r in view["regions"]))
    assert view["reference"]["weeks"] == 1
    assert view["reference"]["region"] < body["regional_reference"]["region"]
    # The old all-types fields are still there, and structures are marked for group display.
    assert body["regions"] and body["regional_reference"] is not None
    assert body["structures"] and all(row["display"] == "group" for row in body["structures"])
    assert body["tennis"]["serves_estimate_note"].startswith("Assumes about 40 serves per set.")


def test_count_blocks_are_for_the_own_view_only_and_averages_match_everywhere(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase, thursday: None
) -> None:
    _seed_week(auth_client)
    own = weekly(auth_client)
    athlete = db_session.scalar(select(Athlete).where(Athlete.id.isnot(None)))
    assert athlete is not None and str(athlete.id) == athlete_id_of(auth_client)
    shared = load_service.weekly(db_session, athlete, MONDAY, kb)  # as reports and shares call it
    assert shared.by_session_type == []
    assert shared.sites == []
    assert shared.strength is None
    assert shared.hard_days is None
    assert shared.rest_days is None
    assert shared.muscle_view is not None
    assert shared.muscle_view.model_dump(mode="json") == own["muscle_view"]
    assert shared.ewma_7 == pytest.approx(own["ewma_7"])
    assert shared.ewma_days_fed == own["ewma_days_fed"] == 4


# --- E5: distance on activities -------------------------------------------------------------------


def test_distance_is_written_on_create_and_patch_and_read_back(
    auth_client: TestClient, db_session: Session, thursday: None
) -> None:
    payload = make_create_payload(
        [run(), make_activity()], session_date="2026-10-07", sport="running"
    )
    payload["activity_distances"] = [{"position": 0, "reported_distance_m": 8000}]
    created = auth_client.post(SESSIONS_URL, json=payload)
    assert created.status_code == 201, created.text
    session_id = created.json()["id"]
    assert [a["reported_distance_m"] for a in created.json()["activities"]] == [8000.0, None]

    patched = api_patch_activity(auth_client, session_id, 0, {"reported_distance_m": 10500.5})
    assert patched.status_code == 200, patched.text
    detail = auth_client.get(f"{SESSIONS_URL}/{session_id}").json()
    assert detail["activities"][0]["reported_distance_m"] == 10500.5
    (correction,) = [c for c in detail["corrections"] if c["field"] == "reported_distance_m"]
    assert (correction["before"], correction["after"]) == (8000.0, 10500.5)
    assert correction["activity_position"] == 0

    # The same value again writes no correction; null clears it.
    assert (
        api_patch_activity(auth_client, session_id, 0, {"reported_distance_m": 10500.5}).status_code
        == 200
    )
    assert (
        api_patch_activity(auth_client, session_id, 0, {"reported_distance_m": None}).status_code
        == 200
    )
    db_session.expire_all()
    rows = db_session.scalars(select(Activity).order_by(Activity.position)).all()
    assert [row.reported_distance_m for row in rows] == [None, None]
    fields = db_session.scalars(select(Correction.field)).all()
    assert fields.count("reported_distance_m") == 2

    # Together with a parsed field in one PATCH.
    both = api_patch_activity(
        auth_client, session_id, 0, {"duration_min": 50, "reported_distance_m": 9000}
    )
    assert both.status_code == 200
    activity = both.json()["activities"][0]
    assert (activity["duration_min"], activity["reported_distance_m"]) == (50.0, 9000.0)
    sites = {site["id"]: site for site in weekly(auth_client)["sites"]}
    (distance,) = [f for f in sites["knee"]["facts"] if f["key"] == "running_distance"]
    assert distance["value"] == 9000.0


@pytest.mark.parametrize("bad", [0, -5, 1_000_001, "far"])
def test_distance_is_validated(auth_client: TestClient, bad: Any) -> None:
    created = api_create_session(auth_client, activities=[run()], sport="running")
    assert (
        api_patch_activity(auth_client, created["id"], 0, {"reported_distance_m": bad}).status_code
        == 422
    )
    payload = make_create_payload([run()], sport="running")
    payload["activity_distances"] = [{"position": 0, "reported_distance_m": bad}]
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422


def test_activity_distances_must_name_existing_positions_once(auth_client: TestClient) -> None:
    payload = make_create_payload([run()], sport="running")
    payload["activity_distances"] = [{"position": 1, "reported_distance_m": 100}]
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422
    payload["activity_distances"] = [
        {"position": 0, "reported_distance_m": 100},
        {"position": 0, "reported_distance_m": 200},
    ]
    assert auth_client.post(SESSIONS_URL, json=payload).status_code == 422


def test_distance_is_not_a_parser_field() -> None:
    from app.schemas.parsed_session import ParsedActivity
    from app.schemas.session import ActivityOut, ActivityPatch

    assert "reported_distance_m" not in ParsedActivity.model_fields
    assert "reported_distance_m" in ActivityOut.model_fields
    assert "reported_distance_m" in ActivityPatch.model_fields


def test_migration_0029_runs_on_sqlite_both_ways() -> None:
    """The revision's own upgrade and downgrade on SQLite (the full chain is exercised on
    Postgres by `tests/test_migrations.py`): `ALTER TABLE activities ADD COLUMN reported_distance_m
    FLOAT`, existing rows read NULL, and the downgrade drops only that column."""
    import importlib.util
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, inspect, text

    path = Path(__file__).resolve().parents[1] / "alembic/versions/0029_activity_distance.py"
    spec = importlib.util.spec_from_file_location("migration_0029", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.revision, module.down_revision) == ("0029", "0028")

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE activities (id INTEGER PRIMARY KEY, name_raw TEXT)"))
        conn.execute(text("INSERT INTO activities (id, name_raw) VALUES (1, 'easy run')"))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        columns = {c["name"]: c for c in inspect(conn).get_columns("activities")}
        assert columns["reported_distance_m"]["nullable"] is True
        assert conn.execute(text("SELECT reported_distance_m FROM activities")).scalar_one() is None
        conn.execute(text("UPDATE activities SET reported_distance_m = 8000"))
        with Operations.context(MigrationContext.configure(conn)):
            module.downgrade()
        assert [c["name"] for c in inspect(conn).get_columns("activities")] == ["id", "name_raw"]
        assert conn.execute(text("SELECT name_raw FROM activities")).scalar_one() == "easy run"
