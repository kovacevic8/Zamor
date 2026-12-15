"""Stored load estimates and the load endpoints (docs/API.md "Load endpoints (Phase 2)",
docs/DATA_MODEL.md "Phase 2", docs/LOAD_MODEL.md): AC2.1 determinism and recomputation on every
session write, AC2.2 weekly aggregation, AC2.3 completeness and undefined monotony, stale /
recompute semantics, lazy computation, authz (401 / 404, never 403) and id-only logging.

Hand-computed expectations use the conftest activity (5 min side-to-side, intensity high,
confidence 0.8) against KB 0.1.0: scaled = 5 x 1.3 (high) x 1.3 (unit_scale) = 8.45 AU;
quadriceps = 8.45 x (muscular 0.8 + deceleration 1.0) = 15.21 AU; confidence = 0.8 x 0.75.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import LoadEstimateRow, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.services import load as load_service
from app.services import sessions as session_service
from tests.conftest import (
    SESSIONS_URL,
    api_create_session,
    api_patch_activity,
    api_patch_session,
    athlete_id_of,
    make_activity,
    make_create_payload,
)

WEEKLY_URL = "/api/v1/load/weekly"
EXPLAIN_URL = "/api/v1/load/sessions"
RECOMPUTE_URL = "/api/v1/load/recompute"
KB_ACTIVITIES_URL = "/api/v1/kb/activities"

NOT_FOUND = {"detail": {"code": "not_found", "message": "Not found."}}
NOT_AUTHENTICATED = {
    "detail": {"code": "not_authenticated", "message": "Please log in to continue."}
}

MONDAY = date(2026, 10, 5)
D = timedelta
T0 = datetime(2026, 10, 9, 8, 0, tzinfo=UTC)
SECRET = "XYZZY-7371 pickled kumquat"


def iso(day: date) -> str:
    return day.isoformat()


def weekly(client: TestClient, start: date | str) -> Any:
    return client.get(WEEKLY_URL, params={"start": start if isinstance(start, str) else iso(start)})


def explain(client: TestClient, session_id: str) -> Any:
    return client.get(f"{EXPLAIN_URL}/{session_id}")


def recompute(client: TestClient, *, force: bool | None = None) -> Any:
    params = {} if force is None else {"force": "true" if force else "false"}
    return client.post(RECOMPUTE_URL, params=params)


def rows(db: Session) -> list[LoadEstimateRow]:
    db.expire_all()
    return list(db.scalars(select(LoadEstimateRow).order_by(LoadEstimateRow.created_at)).all())


def row_for(db: Session, session_id: str) -> LoadEstimateRow:
    db.expire_all()
    row = db.scalar(
        select(LoadEstimateRow).where(LoadEstimateRow.session_id == uuid.UUID(session_id))
    )
    assert row is not None, "expected a load_estimates row for the session"
    return row


def count_rows(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(LoadEstimateRow)) or 0)


def session_row(db: Session, session_id: str) -> TrainingSession:
    db.expire_all()
    row = db.get(TrainingSession, uuid.UUID(session_id))
    assert row is not None
    return row


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=iso(day), **overrides)


# --- AC2.1: every write (re)computes the single row -------------------------------------------


def test_create_session_stores_one_estimate_row(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    created = api_create_session(auth_client, duration_min=45, session_rpe=6)
    (row,) = rows(db_session)
    assert str(row.session_id) == created["id"]
    assert str(row.athlete_id) == athlete_id_of(auth_client)
    assert row.kb_version == kb.version
    assert row.engine_version == ENGINE_VERSION
    assert row.session_rpe_load == 270  # 45 x 6
    assert row.regional["kb_version"] == kb.version
    assert row.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)
    assert row.regional["activity_factors"][0]["scaled_units"] == pytest.approx(8.45)
    assert row.regional["unmapped"] == []
    assert row.confidence == pytest.approx(0.6)
    assert row.computed_at.tzinfo is not None
    assert row.created_at.tzinfo is not None and row.updated_at.tzinfo is not None
    # The session response itself still carries no load number (AC1.11 / docs/API.md).
    assert not any("load" in key and key != "load_kg" for key in created)
    assert not any("load" in key and key != "load_kg" for key in created["activities"][0])


def test_compute_estimate_is_deterministic(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase
) -> None:
    """Same session + same KB + same engine = identical JSON; only `computed_at` is a clock."""
    created = api_create_session(auth_client, duration_min=90, session_rpe=7)
    session = session_row(db_session, created["id"])
    first = load_service.compute_estimate(session, kb, now=T0).model_dump(mode="json")
    second = load_service.compute_estimate(session, kb, now=T0).model_dump(mode="json")
    assert first == second
    later = load_service.compute_estimate(session, kb, now=T0 + D(hours=1)).model_dump(mode="json")
    assert {k: v for k, v in later.items() if k != "computed_at"} == {
        k: v for k, v in first.items() if k != "computed_at"
    }
    assert first["stale"] is False
    assert first["unit"] == "AU" and first["label"] == "Estimated"
    assert first["kb_version"] == kb.version and first["engine_version"] == ENGINE_VERSION
    # ... and the stored row is exactly that computation.
    stored = row_for(db_session, created["id"])
    assert stored.regional == first["regional"]
    assert stored.session_rpe_load == first["session_rpe_load"] == 630


def test_same_input_saved_twice_stores_identical_estimates(
    auth_client: TestClient, db_session: Session
) -> None:
    a = api_create_session(auth_client, duration_min=60, session_rpe=5)
    b = api_create_session(auth_client, duration_min=60, session_rpe=5)
    assert a["id"] != b["id"]
    ra, rb = row_for(db_session, a["id"]), row_for(db_session, b["id"])
    assert ra.regional == rb.regional
    assert ra.session_rpe_load == rb.session_rpe_load == 300
    assert ra.confidence == rb.confidence
    assert (ra.kb_version, ra.engine_version) == (rb.kb_version, rb.engine_version)


def test_activity_patch_recomputes_the_estimate(
    auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client)
    before = row_for(db_session, created["id"])
    assert before.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)
    first_computed_at = before.computed_at

    res = api_patch_activity(auth_client, created["id"], 0, {"duration_min": 10})
    assert res.status_code == 200, res.text

    after = row_for(db_session, created["id"])
    assert count_rows(db_session) == 1  # still one row per session
    # 10 min x 1.3 x 1.3 = 16.9 scaled; quadriceps x 1.8 = 30.42
    assert after.regional["activity_factors"][0]["base_units"] == 10
    assert after.regional["activity_factors"][0]["scaled_units"] == pytest.approx(16.9)
    assert after.regional["region_totals"]["quadriceps"] == pytest.approx(30.42)
    assert after.computed_at >= first_computed_at
    assert after.session_rpe_load is None  # no session duration/RPE on this session


def test_activity_patch_to_an_unmapped_id_lists_it_as_unmapped(
    auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client)
    res = api_patch_activity(auth_client, created["id"], 0, {"canonical_id": None})
    assert res.status_code == 200, res.text
    after = row_for(db_session, created["id"])
    assert after.regional["region_totals"] == {}
    assert after.regional["activity_factors"] == []
    assert [u["activity_index"] for u in after.regional["unmapped"]] == [0]
    assert after.confidence is None


def test_session_patch_recomputes_session_rpe_load(
    auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(auth_client, duration_min=45)
    assert row_for(db_session, created["id"]).session_rpe_load is None

    res = auth_client.patch(f"{SESSIONS_URL}/{created['id']}", json={"session_rpe": 7})
    assert res.status_code == 200, res.text
    after = row_for(db_session, created["id"])
    assert after.session_rpe_load == 315  # 45 x 7
    # The activity has its own intensity, so the regional estimate is unchanged by session RPE.
    assert after.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)

    res = auth_client.patch(f"{SESSIONS_URL}/{created['id']}", json={"duration_min": 60})
    assert res.status_code == 200, res.text
    assert row_for(db_session, created["id"]).session_rpe_load == 420


def test_delete_session_removes_its_estimate(auth_client: TestClient, db_session: Session) -> None:
    created = api_create_session(auth_client)
    keep = api_create_session(auth_client)
    assert count_rows(db_session) == 2
    assert auth_client.delete(f"{SESSIONS_URL}/{created['id']}").status_code == 204
    (remaining,) = rows(db_session)
    assert str(remaining.session_id) == keep["id"]


# --- AC2.2: weekly aggregation ------------------------------------------------------------------


@pytest.fixture()
def two_session_week(auth_client: TestClient) -> list[dict[str, Any]]:
    """Monday 120 min x RPE 8 (960 AU) with an extra unmapped drill; Thursday 60 min x RPE 5
    (300 AU) with side-to-side plus footwork."""
    monday = create_on(
        auth_client,
        MONDAY,
        duration_min=120,
        session_rpe=8,
        activities=[
            make_activity(),
            make_activity(name_raw="mystery shadow drill", canonical_id=None),
        ],
    )
    thursday = create_on(
        auth_client,
        MONDAY + D(days=3),
        duration_min=60,
        session_rpe=5,
        activities=[
            make_activity(),
            make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill"),
        ],
    )
    return [monday, thursday]


def test_weekly_returns_days_totals_monotony_strain_and_regions(
    auth_client: TestClient,
    db_session: Session,
    kb: KnowledgeBase,
    two_session_week: list[dict[str, Any]],
) -> None:
    res = weekly(auth_client, MONDAY)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["start"] == iso(MONDAY) and body["end"] == iso(MONDAY + D(days=6))
    assert [d["date"] for d in body["days"]] == [iso(MONDAY + D(days=i)) for i in range(7)]
    assert [d["session_rpe_load"] for d in body["days"]] == [960, 0, 0, 300, 0, 0, 0]
    assert [d["sessions"] for d in body["days"]] == [1, 0, 0, 1, 0, 0, 0]
    assert [d["logged"] for d in body["days"]] == [True, False, False, True, False, False, False]
    assert body["total_session_rpe_load"] == 1260
    assert body["days_logged"] == 2
    assert body["completeness"] == pytest.approx(2 / 7)
    assert body["monotony"] == pytest.approx(0.5375787, rel=1e-6)
    assert body["strain"] == pytest.approx(677.3491, rel=1e-6)
    # engine 0.8.0: fed the two logged days only, lambda_7 = 0.25: 960 -> 0.25 x 300 + 0.75 x 960
    # = 795 (until 0.8.0, with zeros for the five not-logged days: 202.5)
    assert body["ewma_7"] == pytest.approx(795.0)
    assert body["ewma_days_fed"] == 2 and body["ewma_settling_days"] == 42
    assert body["ewma_28"] is not None
    assert body["change_vs_previous_week_pct"] is None
    assert body["change_vs_4_week_average_pct"] is None
    assert body["sport_mix"] == [{"sport": "tennis", "session_rpe_load": 1260, "pct": 100.0}]
    assert body["unit"] == "AU" and body["label"] == "Estimated"
    assert body["kb_version"] == kb.version and body["engine_version"] == ENGINE_VERSION
    assert body["stale_estimates"] == 0
    assert 0 < body["confidence"] <= 1

    # Per-region totals are the sum of the stored rows' region_totals ...
    stored_totals: dict[str, float] = {}
    for row in rows(db_session):
        for region, total in row.regional["region_totals"].items():
            stored_totals[region] = stored_totals.get(region, 0.0) + total
    assert {r["region_id"]: r["total"] for r in body["regions"]} == pytest.approx(stored_totals)
    assert body["regions"], "expected at least one region"
    # ... every region's contributors sum to its total and their percentages to 100 +- 0.1.
    for region in body["regions"]:
        assert region["top_contributors"], region["region_id"]
        assert sum(c["pct"] for c in region["top_contributors"]) == pytest.approx(100.0, abs=0.1)
        assert sum(c["value"] for c in region["top_contributors"]) == pytest.approx(region["total"])
        assert sum(region["by_load_type"].values()) == pytest.approx(region["total"])
        assert region["name"] == kb.body_regions[region["region_id"]].name
        assert 0 <= region["confidence"] <= 1
    quad = next(r for r in body["regions"] if r["region_id"] == "quadriceps")
    assert [c["canonical_id"] for c in quad["top_contributors"]] == [
        "tennis_side_to_side_drill",
        "tennis_footwork_drill",
    ]
    assert quad["top_contributors"][0]["sessions"] == 2
    assert quad["top_contributors"][1]["sessions"] == 1
    assert quad["top_contributors"][0]["name"] == "Side-to-side groundstroke drill"

    # Unmapped activities are returned with their session reference (AC2.6).
    monday_id = two_session_week[0]["id"]
    assert body["unmapped"] == [
        {
            "session_id": monday_id,
            "session_date": iso(MONDAY),
            "activity_position": 1,
            "name_raw": "mystery shadow drill",
            "reason": "no confident knowledge-base match",
            "reason_code": "no_match",
            "ai_state": None,  # 2026-12-03, additive: no AI estimate was asked for
            "ai_reason_code": None,
        }
    ]


def test_weekly_uses_only_the_window_and_history_before_start(
    auth_client: TestClient, two_session_week: list[dict[str, Any]]
) -> None:
    """A session the week after is neither in the week nor in its history; one the week before
    is history (previous-week comparison) but not a day of the week."""
    create_on(auth_client, MONDAY + D(days=7), duration_min=30, session_rpe=4)  # next Monday
    create_on(auth_client, MONDAY - D(days=2), duration_min=60, session_rpe=7)  # 420, prior week
    body = weekly(auth_client, MONDAY).json()
    assert body["total_session_rpe_load"] == 1260
    assert [d["sessions"] for d in body["days"]] == [1, 0, 0, 1, 0, 0, 0]
    assert body["change_vs_previous_week_pct"] == pytest.approx((1260 - 420) / 420 * 100)
    assert body["change_vs_4_week_average_pct"] == pytest.approx((1260 - 420) / 420 * 100)
    assert len(body["unmapped"]) == 1

    following = weekly(auth_client, MONDAY + D(days=7)).json()
    assert following["total_session_rpe_load"] == 120
    assert following["change_vs_previous_week_pct"] == pytest.approx((120 - 1260) / 1260 * 100)


# --- AC2.3: completeness and undefined monotony -------------------------------------------------


def test_week_with_two_logged_days_reports_completeness(
    auth_client: TestClient, two_session_week: list[dict[str, Any]]
) -> None:
    body = weekly(auth_client, MONDAY).json()
    assert body["days_logged"] == 2
    assert body["completeness"] == pytest.approx(2 / 7)
    assert body["monotony"] is not None and body["strain"] is not None


def test_empty_week_is_all_zeros_with_null_monotony(auth_client: TestClient) -> None:
    res = weekly(auth_client, MONDAY)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [d["session_rpe_load"] for d in body["days"]] == [0] * 7
    assert all(d["sessions"] == 0 and d["logged"] is False for d in body["days"])
    assert body["total_session_rpe_load"] == 0
    assert body["days_logged"] == 0 and body["completeness"] == 0
    assert body["monotony"] is None and body["strain"] is None
    assert body["ewma_7"] is None and body["ewma_28"] is None
    assert body["sport_mix"] == [] and body["regions"] == [] and body["unmapped"] == []
    assert body["confidence"] is None
    assert body["stale_estimates"] == 0


def test_all_equal_week_has_null_monotony(auth_client: TestClient) -> None:
    for offset in range(7):
        create_on(auth_client, MONDAY + D(days=offset), duration_min=50, session_rpe=4)
    body = weekly(auth_client, MONDAY).json()
    assert body["days_logged"] == 7 and body["completeness"] == 1
    assert [d["session_rpe_load"] for d in body["days"]] == [200] * 7
    assert body["total_session_rpe_load"] == 1400
    assert body["monotony"] is None and body["strain"] is None
    assert body["ewma_7"] == pytest.approx(200)


def test_session_without_duration_or_rpe_is_logged_with_zero_load(
    auth_client: TestClient,
) -> None:
    create_on(auth_client, MONDAY)  # conftest default: no session duration, no RPE
    body = weekly(auth_client, MONDAY).json()
    assert body["days"][0] == {
        "date": iso(MONDAY),
        "session_rpe_load": 0,
        "sessions": 1,
        "logged": True,
        "state": "logged",  # 2026-12-02, additive: the day's state in the athlete's own view
    }
    assert body["days_logged"] == 1
    assert body["regions"], "regional exposure is still aggregated"


# --- explain -------------------------------------------------------------------------------


def test_explain_returns_the_estimate_and_one_row_per_activity(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    created = api_create_session(
        auth_client,
        duration_min=90,
        session_rpe=7,
        activities=[
            make_activity(assumptions=["Assumed 5 min."]),
            make_activity(name_raw="mystery shadow drill", canonical_id=None),
        ],
    )
    res = explain(auth_client, created["id"])
    assert res.status_code == 200, res.text
    body = res.json()
    estimate = body["estimate"]
    assert estimate["session_id"] == created["id"]
    assert estimate["session_date"] == created["session_date"]
    assert estimate["session_rpe_load"] == 630
    assert estimate["stale"] is False
    assert estimate["unit"] == "AU" and estimate["label"] == "Estimated"
    assert estimate["kb_version"] == kb.version
    assert estimate["engine_version"] == ENGINE_VERSION
    assert estimate["confidence"] == pytest.approx(0.6)
    assert estimate["computed_at"].endswith("Z")
    assert body["formula"] == (
        "exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight "
        "(surface_multiplier: tennis activities only, 1.0 otherwise); "
        "session load = duration_min x session_rpe"
    )
    assert body["kb_version"] == kb.version and body["engine_version"] == ENGINE_VERSION

    mapped, unmapped = body["activities"]
    assert mapped["position"] == 0
    assert mapped["canonical_id"] == "tennis_side_to_side_drill"
    assert mapped["name"] == "Side-to-side groundstroke drill"
    assert mapped["assumptions"] == ["Assumed 5 min."]
    assert mapped["unmapped_reason"] is None
    factors = mapped["factors"]
    assert factors["base_unit"] == "minutes" and factors["base_units"] == 5
    assert factors["intensity"] == "high" and factors["intensity_defaulted"] is False
    assert factors["intensity_multiplier"] == 1.3 and factors["unit_scale"] == 1.3
    assert factors["mapping_confidence"] == "moderate" and factors["mapping_factor"] == 0.75
    assert factors["scaled_units"] == pytest.approx(8.45)
    assert factors["confidence"] == pytest.approx(0.6)
    quad = [e for e in mapped["exposures"] if e["region_id"] == "quadriceps"]
    assert {e["load_type"]: e["value"] for e in quad} == pytest.approx(
        {"muscular": 6.76, "deceleration": 8.45}
    )
    assert unmapped["position"] == 1
    assert unmapped["canonical_id"] is None and unmapped["name"] is None
    assert unmapped["factors"] is None
    assert unmapped["unmapped_reason"] == "no confident knowledge-base match"
    assert unmapped["exposures"] == []


def test_explain_unknown_or_malformed_id(auth_client: TestClient) -> None:
    res = explain(auth_client, str(uuid.uuid4()))
    assert res.status_code == 404 and res.json() == NOT_FOUND
    res = explain(auth_client, "not-a-uuid")
    assert res.status_code == 422 and isinstance(res.json()["detail"], list)


# --- stale and recompute -------------------------------------------------------------------


def test_stale_estimates_are_reported_and_recomputed_on_demand(
    auth_client: TestClient,
    db_session: Session,
    kb: KnowledgeBase,
    monkeypatch: pytest.MonkeyPatch,
    two_session_week: list[dict[str, Any]],
) -> None:
    monday_id = two_session_week[0]["id"]
    assert recompute(auth_client).json() == {
        "recomputed": 0,
        "skipped": 2,
        "kb_version": kb.version,
        "engine_version": ENGINE_VERSION,
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }

    # The engine moves on: every stored row is now stale, reads say so without recomputing.
    monkeypatch.setattr(load_service, "ENGINE_VERSION", "9.9.9-test")
    body = weekly(auth_client, MONDAY).json()
    assert body["stale_estimates"] == 2
    assert body["engine_version"] == "9.9.9-test"
    assert body["total_session_rpe_load"] == 1260  # stale rows are still used as stored
    assert {r.engine_version for r in rows(db_session)} == {ENGINE_VERSION}
    estimate = explain(auth_client, monday_id).json()["estimate"]
    assert estimate["stale"] is True
    assert estimate["engine_version"] == ENGINE_VERSION

    res = recompute(auth_client)
    assert res.status_code == 200, res.text
    assert res.json() == {
        "recomputed": 2,
        "skipped": 0,
        "kb_version": body["kb_version"],
        "engine_version": "9.9.9-test",
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }
    assert {r.engine_version for r in rows(db_session)} == {"9.9.9-test"}
    assert count_rows(db_session) == 2
    assert weekly(auth_client, MONDAY).json()["stale_estimates"] == 0
    assert explain(auth_client, monday_id).json()["estimate"]["stale"] is False

    assert recompute(auth_client).json()["recomputed"] == 0
    assert recompute(auth_client, force=False).json()["skipped"] == 2
    forced = recompute(auth_client, force=True).json()
    assert (forced["recomputed"], forced["skipped"]) == (2, 0)


def test_recompute_fills_sessions_without_a_row(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    created = api_create_session(auth_client)
    assert count_rows(db_session) == 0
    monkeypatch.undo()
    with_row = api_create_session(auth_client)
    assert count_rows(db_session) == 1

    assert recompute(auth_client).json()["recomputed"] == 1
    assert {str(r.session_id) for r in rows(db_session)} == {created["id"], with_row["id"]}
    assert recompute(auth_client).json() == {
        "recomputed": 0,
        "skipped": 2,
        "kb_version": row_for(db_session, created["id"]).kb_version,
        "engine_version": ENGINE_VERSION,
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }


def test_recompute_invalid_force_is_422(auth_client: TestClient) -> None:
    res = auth_client.post(RECOMPUTE_URL, params={"force": "maybe"})
    assert res.status_code == 422 and isinstance(res.json()["detail"], list)


# --- lazy computation (sessions saved before Phase 2) ----------------------------------------


def test_weekly_computes_missing_estimates_on_first_read(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch, kb: KnowledgeBase
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    assert count_rows(db_session) == 0

    body = weekly(auth_client, MONDAY).json()
    assert body["total_session_rpe_load"] == 300
    assert body["stale_estimates"] == 0
    row = row_for(db_session, created["id"])
    assert (row.kb_version, row.engine_version) == (kb.version, ENGINE_VERSION)
    assert row.session_rpe_load == 300
    assert row.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)
    # A second read reuses the row rather than writing another.
    weekly(auth_client, MONDAY)
    assert count_rows(db_session) == 1


def test_explain_computes_a_missing_estimate_on_first_read(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    created = api_create_session(auth_client, duration_min=60, session_rpe=5)
    assert count_rows(db_session) == 0
    body = explain(auth_client, created["id"]).json()
    assert body["estimate"]["session_rpe_load"] == 300
    assert body["estimate"]["stale"] is False
    assert count_rows(db_session) == 1


def test_weekly_history_rows_are_computed_lazily_too(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    create_on(auth_client, MONDAY - D(days=3), duration_min=60, session_rpe=5)
    body = weekly(auth_client, MONDAY).json()
    assert body["days_logged"] == 0
    # change_pct(0, 300) = -100: the baseline week (the history session) is logged, so the
    # descriptor is defined; it is only null when there is no logged baseline.
    assert body["change_vs_previous_week_pct"] == pytest.approx(-100.0)
    assert body["ewma_7"] is not None  # history feeds the EWMA
    assert count_rows(db_session) == 1


# --- request validation --------------------------------------------------------------------


@pytest.mark.parametrize(
    "params", [{}, {"start": ""}, {"start": "2026-13-01"}, {"start": "monday"}]
)
def test_weekly_requires_a_valid_start(auth_client: TestClient, params: dict[str, str]) -> None:
    res = auth_client.get(WEEKLY_URL, params=params)
    assert res.status_code == 422, res.text
    (entry,) = res.json()["detail"]
    assert entry["loc"] == ["query", "start"]
    assert set(entry) == {"loc", "msg", "type"}


@pytest.mark.parametrize("start", ["0001-01-01", "0001-01-28", "9999-12-26", "9999-12-31"])
def test_weekly_start_outside_the_engines_date_range_is_422(
    auth_client: TestClient, start: str
) -> None:
    """The week reaches `start+6` and the baseline windows `start-28`; a well-formed `start`
    whose derived dates leave the `date` type is a request-validation 422 with the documented
    shape (docs/API.md "GET /load/weekly"), never an unhandled OverflowError (500)."""
    res = weekly(auth_client, start)
    assert res.status_code == 422, res.text
    (entry,) = res.json()["detail"]
    assert entry["loc"] == ["query", "start"]
    assert entry["type"] == "value_error"
    assert set(entry) == {"loc", "msg", "type"}
    assert "0001-01-29" in entry["msg"] and "9999-12-25" in entry["msg"]
    assert start not in entry["msg"]  # the accepted range is stated; the input is not echoed


@pytest.mark.parametrize("start", ["0001-01-29", "0001-02-05", "9999-12-25"])
def test_weekly_start_at_the_edges_of_the_accepted_range_is_200(
    auth_client: TestClient, start: str
) -> None:
    """The bounds are the tightest ones: the first and last `start` the engine can handle
    (and one a week inside the lower bound) are ordinary empty weeks."""
    res = weekly(auth_client, start)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["start"] == start
    assert len(body["days"]) == 7 and body["days_logged"] == 0


# --- authorization: 401 without a cookie, 404 (never 403) across athletes ------------------


@pytest.mark.parametrize(
    ("method", "path", "params"),
    [
        ("GET", WEEKLY_URL, {"start": iso(MONDAY)}),
        ("GET", f"{EXPLAIN_URL}/{uuid.UUID(int=1)}", {}),
        ("POST", RECOMPUTE_URL, {}),
        ("GET", KB_ACTIVITIES_URL, {}),
    ],
)
def test_401_without_cookie(
    client: TestClient, method: str, path: str, params: dict[str, str]
) -> None:
    res = client.request(method, path, params=params)
    assert res.status_code == 401, res.text
    assert res.json() == NOT_AUTHENTICATED


def test_401_with_a_missing_start_is_still_401(client: TestClient) -> None:
    assert client.get(WEEKLY_URL).status_code == 401


def test_explain_of_another_athletes_session_is_404(
    auth_client: TestClient, other_client: TestClient
) -> None:
    created = api_create_session(auth_client)
    res = explain(other_client, created["id"])
    assert res.status_code == 404
    assert res.json() == NOT_FOUND
    assert explain(auth_client, created["id"]).status_code == 200


def test_weekly_and_recompute_are_scoped_to_the_caller(
    auth_client: TestClient,
    other_client: TestClient,
    db_session: Session,
    two_session_week: list[dict[str, Any]],
) -> None:
    create_on(other_client, MONDAY + D(days=1), duration_min=30, session_rpe=4)  # 120
    mine = weekly(auth_client, MONDAY).json()
    theirs = weekly(other_client, MONDAY).json()
    assert mine["total_session_rpe_load"] == 1260 and mine["days_logged"] == 2
    assert theirs["total_session_rpe_load"] == 120 and theirs["days_logged"] == 1
    assert {u["session_id"] for u in theirs["unmapped"]} == set()
    assert len(mine["unmapped"]) == 1

    # Recompute only touches the caller's rows (force=true recomputes exactly their count).
    assert recompute(other_client, force=True).json()["recomputed"] == 1
    assert recompute(auth_client, force=True).json()["recomputed"] == 2
    assert count_rows(db_session) == 3


def test_explain_404_does_not_create_a_row(
    auth_client: TestClient,
    other_client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    created = api_create_session(auth_client)
    assert explain(other_client, created["id"]).status_code == 404
    assert count_rows(db_session) == 0


# --- logging: ids, counts and versions only --------------------------------------------------


def test_load_logs_never_contain_athlete_text(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        created = create_on(
            auth_client,
            MONDAY,
            duration_min=60,
            session_rpe=5,
            original_text=f"60 min {SECRET}",
            notes=f"notes {SECRET}",
            activities=[
                make_activity(name_raw=f"drills {SECRET}", assumptions=[f"assumed {SECRET}"]),
                make_activity(name_raw=f"mystery {SECRET}", canonical_id=None),
            ],
        )
        assert (
            api_patch_activity(auth_client, created["id"], 0, {"duration_min": 7}).status_code
            == 200
        )
        assert weekly(auth_client, MONDAY).status_code == 200
        assert explain(auth_client, created["id"]).status_code == 200
        assert recompute(auth_client, force=True).status_code == 200
    assert any("load estimate computed" in r.getMessage() for r in caplog.records)
    assert any("weekly load" in r.getMessage() for r in caplog.records)
    assert any("load recompute" in r.getMessage() for r in caplog.records)
    assert SECRET not in caplog.text
    assert "kumquat" not in caplog.text


# --- OpenAPI ----------------------------------------------------------------------------------


def test_openapi_documents_the_load_endpoints(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    weekly_op = spec["paths"][WEEKLY_URL]["get"]
    (start,) = [p for p in weekly_op["parameters"] if p["name"] == "start"]
    assert start["required"] is True and start["in"] == "query"
    assert start["schema"]["format"] == "date"
    assert weekly_op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/WeeklySummary"
    )
    assert "401" in weekly_op["responses"]

    explain_op = spec["paths"][f"{EXPLAIN_URL}/{{session_id}}"]["get"]
    assert explain_op["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/SessionLoadExplanation"
    )
    assert {"401", "404"} <= set(explain_op["responses"])

    recompute_op = spec["paths"][RECOMPUTE_URL]["post"]
    (force,) = [p for p in recompute_op["parameters"] if p["name"] == "force"]
    assert force["required"] is False and force["schema"]["default"] is False
    assert recompute_op["responses"]["200"]["content"]["application/json"]["schema"][
        "$ref"
    ].endswith("/RecomputeResponse")

    # The weekly response carries the estimate labelling the UI must show (AC2.4).
    weekly_schema = spec["components"]["schemas"]["WeeklySummary"]["properties"]
    assert weekly_schema["unit"]["default"] == "AU"
    assert weekly_schema["label"]["default"] == "Estimated"
    assert {"kb_version", "engine_version", "confidence", "stale_estimates"} <= set(weekly_schema)


def test_openapi_load_estimate_requires_confidence_and_source(client: TestClient) -> None:
    """CLAUDE.md rule 3: every estimate carries confidence and a source; the contract says so."""
    spec = client.get("/openapi.json").json()
    estimate = spec["components"]["schemas"]["LoadEstimate"]
    assert {"source", "confidence"} <= set(estimate["required"])
    assert estimate["properties"]["source"]["$ref"].endswith("/Source")
    assert "reported < wearable < video < ai_estimated" in estimate["properties"]["source"].get(
        "description", ""
    )
    assert spec["components"]["schemas"]["Source"]["enum"] == [
        "reported",
        "wearable",
        "video",
        "ai_estimated",
    ]


# --- source: every estimate carries one (CLAUDE.md rule 3) -------------------------------------


def test_reported_only_session_estimate_source_is_reported(
    auth_client: TestClient, db_session: Session
) -> None:
    created = api_create_session(
        auth_client,
        duration_min=60,
        session_rpe=5,
        activities=[make_activity(), make_activity(name_raw="footwork", canonical_id=None)],
    )
    assert created["source"] == "reported"
    assert {a["source"] for a in created["activities"]} == {"reported"}
    assert row_for(db_session, created["id"]).source == "reported"
    estimate = explain(auth_client, created["id"]).json()["estimate"]
    assert estimate["source"] == "reported"
    assert estimate["confidence"] is not None  # confidence and source, never one without the other


def test_activity_source_patch_recomputes_the_estimate_source(
    auth_client: TestClient, db_session: Session
) -> None:
    """One `ai_estimated` activity makes the whole estimate `ai_estimated`; correcting it back
    to `reported` recomputes (the source is derived on every write, not sticky)."""
    created = api_create_session(auth_client, activities=[make_activity(), make_activity()])
    assert row_for(db_session, created["id"]).source == "reported"

    res = api_patch_activity(auth_client, created["id"], 1, {"source": "ai_estimated"})
    assert res.status_code == 200, res.text
    assert [a["source"] for a in res.json()["activities"]] == ["reported", "ai_estimated"]
    assert row_for(db_session, created["id"]).source == "ai_estimated"
    assert explain(auth_client, created["id"]).json()["estimate"]["source"] == "ai_estimated"
    assert count_rows(db_session) == 1

    res = api_patch_activity(auth_client, created["id"], 1, {"source": "wearable"})
    assert res.status_code == 200, res.text
    assert row_for(db_session, created["id"]).source == "wearable"

    res = api_patch_activity(auth_client, created["id"], 1, {"source": "reported"})
    assert res.status_code == 200, res.text
    assert row_for(db_session, created["id"]).source == "reported"
    assert explain(auth_client, created["id"]).json()["estimate"]["source"] == "reported"


def test_estimate_source_survives_lazy_computation_and_recompute(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    assert api_patch_activity(auth_client, created["id"], 0, {"source": "video"}).status_code == 200
    assert count_rows(db_session) == 0
    monkeypatch.undo()

    assert weekly(auth_client, MONDAY).status_code == 200  # lazy: computed on first read
    assert row_for(db_session, created["id"]).source == "video"
    assert recompute(auth_client, force=True).json()["recomputed"] == 1
    assert row_for(db_session, created["id"]).source == "video"
    assert explain(auth_client, created["id"]).json()["estimate"]["source"] == "video"


# --- hook resilience: a failing estimate never fails the session write ----------------------


def _break_estimates(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    """Make the hook's estimate computation raise, with athlete text in the exception message
    so the tests can prove the log line carries ids and the exception class only.

    `store_estimate`: the call raises outright; `get_knowledge_base`: the knowledge base cannot
    be loaded; `after_apply`: the new row is already attached to the session when the commit
    fails, so the rollback has pending state to discard."""

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError(f"boom {SECRET}")

    def attach_then_boom(
        db: Session,
        session: TrainingSession,
        kb: KnowledgeBase,
        *,
        now: datetime | None = None,
        request: bool = False,
    ) -> Any:
        load_service._apply_estimate(db, session, kb, now=now, request=request)
        raise RuntimeError(f"boom {SECRET}")

    if failure == "get_knowledge_base":
        monkeypatch.setattr(session_service, "get_knowledge_base", boom)
    elif failure == "after_apply":
        monkeypatch.setattr(load_service, "store_estimate", attach_then_boom)
    else:
        monkeypatch.setattr(load_service, "store_estimate", boom)


def _deferred_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if "load estimate deferred" in r.getMessage()]


@pytest.mark.parametrize("failure", ["store_estimate", "get_knowledge_base", "after_apply"])
def test_create_is_201_when_the_estimate_fails_and_the_row_is_computed_on_first_read(
    auth_client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    _break_estimates(monkeypatch, failure)
    with caplog.at_level(logging.DEBUG):
        res = auth_client.post(
            SESSIONS_URL,
            json=make_create_payload(
                session_date=iso(MONDAY),
                duration_min=60,
                session_rpe=5,
                original_text=f"60 min {SECRET}",
                notes=f"notes {SECRET}",
                activities=[make_activity(name_raw=f"drills {SECRET}")],
            ),
        )
    assert res.status_code == 201, res.text
    created = res.json()
    assert created["activity_count"] == 1 and len(created["activities"]) == 1
    assert count_rows(db_session) == 0  # deferred: the hook left no row behind
    assert auth_client.get(f"{SESSIONS_URL}/{created['id']}").json() == created

    deferred = _deferred_records(caplog)
    assert len(deferred) == 1 and deferred[0].levelno == logging.WARNING
    message = deferred[0].getMessage()
    assert f"session_id={created['id']}" in message
    assert f"athlete_id={athlete_id_of(auth_client)}" in message
    assert "error=RuntimeError" in message
    assert SECRET not in caplog.text and "kumquat" not in caplog.text
    assert "boom" not in caplog.text  # the exception message is never logged, only its class

    monkeypatch.undo()
    assert explain(auth_client, created["id"]).json()["estimate"]["session_rpe_load"] == 300
    assert count_rows(db_session) == 1


def test_weekly_computes_the_deferred_row_lazily(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _break_estimates(monkeypatch, "store_estimate")
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    assert count_rows(db_session) == 0
    monkeypatch.undo()

    body = weekly(auth_client, MONDAY).json()
    assert body["total_session_rpe_load"] == 300
    assert [s["session_id"] for s in body["sessions"]] == [created["id"]]
    assert body["stale_estimates"] == 0
    assert row_for(db_session, created["id"]).session_rpe_load == 300


@pytest.mark.parametrize("failure", ["store_estimate", "after_apply"])
def test_patches_are_200_when_the_estimate_fails_and_the_outdated_row_is_dropped(
    auth_client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    assert row_for(db_session, created["id"]).session_rpe_load == 300

    _break_estimates(monkeypatch, failure)
    with caplog.at_level(logging.DEBUG):
        res = api_patch_session(auth_client, created["id"], {"session_rpe": 7, "notes": SECRET})
        assert res.status_code == 200, res.text
        assert res.json()["session_rpe"] == 7
        assert [c["field"] for c in res.json()["corrections"]] == ["session_rpe", "notes"]
        # The 300 AU row described the session before the patch; serving it as current would
        # be wrong, so the hook drops it and the next read computes the current estimate.
        assert count_rows(db_session) == 0
        res = api_patch_activity(auth_client, created["id"], 0, {"rpe": 6})
        assert res.status_code == 200, res.text
        assert res.json()["activities"][0]["rpe"] == 6
        assert count_rows(db_session) == 0
    deferred = _deferred_records(caplog)
    assert len(deferred) == 2
    assert all(f"session_id={created['id']}" in r.getMessage() for r in deferred)
    assert SECRET not in caplog.text and "boom" not in caplog.text

    monkeypatch.undo()
    assert weekly(auth_client, MONDAY).json()["total_session_rpe_load"] == 420  # 60 x 7, current
    assert row_for(db_session, created["id"]).session_rpe_load == 420
    assert explain(auth_client, created["id"]).json()["estimate"]["stale"] is False


# --- by_day (engine 0.2.3, LOAD_MODEL.md 6.12) ------------------------------------------------


def test_weekly_regions_carry_by_day_aligned_with_days(
    auth_client: TestClient, two_session_week: list[dict[str, Any]]
) -> None:
    body = weekly(auth_client, MONDAY).json()
    assert body["engine_version"] == ENGINE_VERSION == "0.8.0"
    quad = next(r for r in body["regions"] if r["region_id"] == "quadriceps")
    assert [d["date"] for d in quad["by_day"]] == [d["date"] for d in body["days"]]
    assert all(set(d) == {"date", "total"} for d in quad["by_day"])
    # Monday 15.21 (side-to-side); Thursday 15.21 + footwork 5 x 1.3 x 1.2 = 7.8 x (0.6 + 0.8)
    # = 10.92 -> 26.13; total 41.34
    assert [d["total"] for d in quad["by_day"]] == pytest.approx([15.21, 0, 0, 26.13, 0, 0, 0])
    assert quad["total"] == pytest.approx(41.34)
    for region in body["regions"]:
        assert len(region["by_day"]) == 7
        assert sum(d["total"] for d in region["by_day"]) == pytest.approx(region["total"], abs=1e-6)


def test_row_stored_by_engine_0_2_2_is_stale_and_recomputes_to_the_same_numbers(
    auth_client: TestClient,
    db_session: Session,
    kb: KnowledgeBase,
    two_session_week: list[dict[str, Any]],
) -> None:
    """A 0.2.2 row is stale, feeds `by_day` as stored, and recomputing it changes only its
    version: the session has no surface, so the 0.3.0 surface modifier does not apply and the
    row (already holding the 0.3.0 fields) recomputes to the same numbers (LOAD_MODEL.md 6.1)."""
    monday_id = two_session_week[0]["id"]
    row = row_for(db_session, monday_id)
    before = (row.session_rpe_load, row.regional, row.confidence, row.source)
    row.engine_version = "0.2.2"
    db_session.commit()

    body = weekly(auth_client, MONDAY).json()
    assert body["stale_estimates"] == 1 and body["engine_version"] == "0.8.0"
    quad = next(r for r in body["regions"] if r["region_id"] == "quadriceps")
    assert quad["by_day"][0]["total"] == pytest.approx(15.21)
    assert explain(auth_client, monday_id).json()["estimate"]["stale"] is True

    assert recompute(auth_client).json() == {
        "recomputed": 1,
        "skipped": 1,
        "kb_version": kb.version,
        "engine_version": "0.8.0",
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }
    row = row_for(db_session, monday_id)
    assert row.engine_version == "0.8.0"
    assert (row.session_rpe_load, row.regional, row.confidence, row.source) == before
    after = weekly(auth_client, MONDAY).json()
    assert after["stale_estimates"] == 0
    assert after["regions"] == body["regions"]


# --- launch final L4: previous_week and the sessions behind a contributor -------------------------


def test_weekly_carries_the_previous_weeks_totals(auth_client: TestClient) -> None:
    api_create_session(auth_client, session_date=iso(MONDAY - D(days=5)), duration_min=60,
                       session_rpe=6)  # fmt: skip
    api_create_session(
        auth_client,
        activities=[make_activity(), make_activity(name_raw="run", canonical_id="easy_run",
                                                   kind="conditioning", duration_min=20)],
        session_date=iso(MONDAY + D(days=1)),
    )  # fmt: skip
    body = weekly(auth_client, MONDAY).json()
    earlier = weekly(auth_client, MONDAY - D(days=7)).json()
    previous = body["previous_week"]
    assert previous["start"] == iso(MONDAY - D(days=7)) and previous["end"] == iso(
        MONDAY - D(days=1)
    )
    assert previous["logged"] is True and previous["sessions"] == 1
    assert previous["total_session_rpe_load"] == earlier["total_session_rpe_load"] == 360.0
    assert previous["days_logged"] == earlier["days_logged"] == 1
    assert previous["regions"] == [
        {k: r[k] for k in ("region_id", "name", "total", "by_load_type")}
        for r in earlier["regions"]
    ]
    assert (previous["confidence"], previous["source"]) == (
        earlier["confidence"],
        earlier["source"],
    )
    assert (previous["unit"], previous["label"]) == ("AU", "Estimated")
    # The week before that has no session: logged false, zero totals, no regions.
    assert earlier["previous_week"]["logged"] is False
    assert earlier["previous_week"]["regions"] == [] and earlier["previous_week"]["sessions"] == 0

    # The sessions behind each contributor are the refs naming its canonical id.
    (ref,) = body["sessions"]
    assert ref["canonical_ids"] == ["easy_run", "tennis_side_to_side_drill"]
    for region in body["regions"]:
        for contributor in region["top_contributors"]:
            assert contributor["canonical_id"] in ref["canonical_ids"]


def test_unmapped_activities_add_no_canonical_id(auth_client: TestClient) -> None:
    api_create_session(
        auth_client,
        activities=[make_activity(name_raw="mystery", canonical_id=None)],
        session_date=iso(MONDAY),
    )
    (ref,) = weekly(auth_client, MONDAY).json()["sessions"]
    assert ref["canonical_ids"] == [] and ref["unmapped"] == 1


def test_previous_week_is_null_only_for_the_first_week_of_year_one(
    auth_client: TestClient,
) -> None:
    assert weekly(auth_client, "0001-01-29").json()["previous_week"] is None
    assert weekly(auth_client, "0001-02-05").json()["previous_week"]["start"] == "0001-01-29"
