"""Stored load estimates, edge cases (docs/API.md "Load endpoints (Phase 2)",
docs/DATA_MODEL.md "Phase 2" and "Deletion and retention", docs/LOAD_MODEL.md section 6):
determinism across athletes and across reads/recomputes (AC2.1), stale rows written by an
older knowledge base or engine (including pre-0.2.1 JSON without `reason_code`), lazy
computation never duplicating rows, correction-driven recomputation (the picker path and
clearing a quantity), the hook's recomputation after every session-level PATCH, deletion,
the retention job's interplay with deleted sessions, the knowledge-base picker contract, and
safety (every server-authored string passes the checker; no risk/ratio keys anywhere).

Clocks and dates are injected; nothing depends on the wall clock.
"""

import copy
import logging
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import LoadEstimateRow, ParseRun, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.explain import FORMULA_TEXT
from app.load_engine.regional import compute_regional_exposure
from app.safety.language import find_violations
from app.schemas.parsed_session import ParsedSession
from app.services import sessions as session_service
from app.services.retention import scrub_stale_parse_runs
from tests.conftest import (
    KB_ACTIVITIES_URL,
    SESSIONS_URL,
    api_create_session,
    api_explain,
    api_patch_activity,
    api_patch_session,
    api_recompute,
    api_weekly,
    athlete_id_of,
    collect_keys,
    collect_strings,
    make_activity,
    make_session,
    seed_parse_run,
)

MONDAY = date(2026, 10, 5)
D = timedelta
T0 = datetime(2026, 10, 9, 8, 0, tzinfo=UTC)
NOW = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
SECRET = "XYZZY-4242 pickled kumquat"
RISK_LIKE = re.compile(
    r"(?:^|_)(?:risk|acwr|ratio|injur\w*|predict\w*|danger)(?:_|$)", re.IGNORECASE
)
"""A snake_case key token that would name a risk score or an acute:chronic ratio."""
LOAD_SCHEMAS = (
    "WeeklySummary",
    "DailyLoad",
    "SportShare",
    "RegionSummary",
    "RegionDay",
    "Contributor",
    "WeeklySessionRef",
    "UnmappedActivityRef",
    "SessionLoadExplanation",
    "LoadEstimate",
    "ActivityExplanation",
    "ActivityFactors",
    "RegionalLoadResult",
    "RegionExposure",
    "Contribution",
    "UnmappedActivity",
    "RecomputeResponse",
    "KBActivitiesResponse",
    "KBActivityOut",
    "KBMovementPattern",
    "KBRegionWeight",
    "SessionLoadPreview",
)


def iso(day: date) -> str:
    return day.isoformat()


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=iso(day), **overrides)


def week(client: TestClient, start: date) -> dict[str, Any]:
    res = api_weekly(client, start)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def explanation(client: TestClient, session_id: str) -> dict[str, Any]:
    res = api_explain(client, session_id)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def count_rows(db: Session) -> int:
    db.expire_all()
    return int(db.scalar(select(func.count()).select_from(LoadEstimateRow)) or 0)


def row_for(db: Session, session_id: str) -> LoadEstimateRow:
    db.expire_all()
    row = db.scalar(
        select(LoadEstimateRow).where(LoadEstimateRow.session_id == uuid.UUID(session_id))
    )
    assert row is not None, "expected a load_estimates row for the session"
    return row


def without(body: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {k: v for k, v in body.items() if k not in keys}


def estimate_fields(row: LoadEstimateRow) -> dict[str, Any]:
    """Everything a stored row holds apart from identity and the clock."""
    return {
        "kb_version": row.kb_version,
        "engine_version": row.engine_version,
        "session_rpe_load": row.session_rpe_load,
        "regional": copy.deepcopy(row.regional),
        "confidence": row.confidence,
        "source": row.source,
    }


def old_kb_row(session_id: str, athlete_id: str, *, contributor: str) -> LoadEstimateRow:
    """A `load_estimates` row as a KB 0.0.1 / pre-0.2.0 engine would have written it: no
    `activity_factors`, a contributor id the current knowledge base does not have."""
    return LoadEstimateRow(
        session_id=uuid.UUID(session_id),
        athlete_id=uuid.UUID(athlete_id),
        kb_version="0.0.1",
        engine_version=ENGINE_VERSION,
        session_rpe_load=123.0,
        regional={
            "kb_version": "0.0.1",
            "exposures": [
                {
                    "region_id": "quadriceps",
                    "load_type": "muscular",
                    "value": 10.0,
                    "confidence": 0.5,
                    "contributions": [
                        {"activity_index": 0, "canonical_id": contributor, "value": 10.0}
                    ],
                }
            ],
            "region_totals": {"quadriceps": 10.0},
            "unmapped": [],
        },
        confidence=0.5,
        source="reported",
        computed_at=T0,
    )


@pytest.fixture()
def no_hook(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sessions saved "before Phase 2": the write-time hook stores nothing."""
    monkeypatch.setattr(session_service, "on_session_changed", lambda db, session: None)


# --- AC2.1 determinism through the API ---------------------------------------------------------


def test_same_payload_for_two_athletes_gives_identical_estimates(
    auth_client: TestClient, other_client: TestClient
) -> None:
    """The estimate is a function of the session, the KB and the engine only: two athletes
    saving the same payload get the same `regional` JSON, explanation rows and weekly
    aggregates (ids aside)."""
    activities = [
        make_activity(duration_min=12.5, intensity="very_high", confidence=0.7),
        make_activity(name_raw="footwork", canonical_id="tennis_footwork_drill", rpe=6.5),
        make_activity(name_raw="mystery drill", canonical_id=None),
    ]
    mine = create_on(auth_client, MONDAY, duration_min=75, session_rpe=6, activities=activities)
    theirs = create_on(other_client, MONDAY, duration_min=75, session_rpe=6, activities=activities)
    assert mine["id"] != theirs["id"]

    a = explanation(auth_client, mine["id"])
    b = explanation(other_client, theirs["id"])
    assert without(a["estimate"], "session_id", "computed_at") == without(
        b["estimate"], "session_id", "computed_at"
    )
    assert a["estimate"]["regional"] == b["estimate"]["regional"]
    assert a["estimate"]["session_rpe_load"] == b["estimate"]["session_rpe_load"] == 450
    assert a["activities"] == b["activities"]
    assert without(a, "estimate") == without(b, "estimate")

    wa = week(auth_client, MONDAY)
    wb = week(other_client, MONDAY)
    for body, session_id in ((wa, mine["id"]), (wb, theirs["id"])):
        assert [r["session_id"] for r in body["sessions"]] == [session_id]
        assert [u["session_id"] for u in body["unmapped"]] == [session_id]
        for ref in (*body["sessions"], *body["unmapped"]):
            ref.pop("session_id")
    assert wa == wb


def test_explain_and_weekly_read_twice_are_byte_identical(auth_client: TestClient) -> None:
    """Reads serve the stored row: two reads give the same bytes, `computed_at` included."""
    created = create_on(
        auth_client,
        MONDAY,
        duration_min=60,
        session_rpe=5,
        activities=[make_activity(), make_activity(name_raw="mystery", canonical_id=None)],
    )
    first = api_explain(auth_client, created["id"])
    second = api_explain(auth_client, created["id"])
    assert first.status_code == second.status_code == 200
    assert first.text == second.text
    assert api_weekly(auth_client, MONDAY).text == api_weekly(auth_client, MONDAY).text


def test_forced_recompute_twice_gives_identical_estimates(
    auth_client: TestClient, db_session: Session
) -> None:
    created = [
        create_on(auth_client, MONDAY, duration_min=60, session_rpe=5),
        create_on(
            auth_client,
            MONDAY + D(days=2),
            activities=[
                make_activity(intensity=None, rpe=None),  # defaulted intensity path
                make_activity(name_raw="ghost", canonical_id="nope"),
            ],
        ),
    ]
    before = {c["id"]: estimate_fields(row_for(db_session, c["id"])) for c in created}
    explain_before = {c["id"]: explanation(auth_client, c["id"]) for c in created}
    weekly_before = api_weekly(auth_client, MONDAY).text

    for _ in range(2):
        res = api_recompute(auth_client, force=True)
        assert res.status_code == 200, res.text
        assert (res.json()["recomputed"], res.json()["skipped"]) == (2, 0)
        assert count_rows(db_session) == 2
        for c in created:
            assert estimate_fields(row_for(db_session, c["id"])) == before[c["id"]]
            after = explanation(auth_client, c["id"])
            assert without(after["estimate"], "computed_at") == without(
                explain_before[c["id"]]["estimate"], "computed_at"
            )
            assert without(after, "estimate") == without(explain_before[c["id"]], "estimate")
        assert api_weekly(auth_client, MONDAY).text == weekly_before


# --- stale rows: older knowledge base, legacy JSON -----------------------------------------


def test_row_computed_with_an_older_kb_is_stale_until_recomputed(
    auth_client: TestClient, db_session: Session, kb: KnowledgeBase, no_hook: None
) -> None:
    """A row whose `kb_version` is behind the current KB is used as stored and reported as
    stale (weekly count, session reference, explain flag); a contributor id the current KB
    lacks keeps its id as its name; only the week's rows count, and `recompute` rewrites every
    stale row in place."""
    athlete_id = athlete_id_of(auth_client)
    in_week = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)  # really 300 AU
    history = create_on(auth_client, MONDAY - D(days=3), duration_min=60, session_rpe=5)
    assert count_rows(db_session) == 0
    db_session.add(old_kb_row(in_week["id"], athlete_id, contributor="tennis_shadow_swing_v0"))
    db_session.add(old_kb_row(history["id"], athlete_id, contributor="tennis_shadow_swing_v0"))
    db_session.commit()

    body = week(auth_client, MONDAY)
    assert body["stale_estimates"] == 1  # the history row is stale too but not in the week
    assert body["kb_version"] == kb.version and body["engine_version"] == ENGINE_VERSION
    assert [(r["session_id"], r["stale"]) for r in body["sessions"]] == [(in_week["id"], True)]
    assert body["total_session_rpe_load"] == 123  # the stored value, not a fresh 300
    assert body["sessions"][0]["session_rpe_load"] == 123
    assert body["sessions"][0]["confidence"] == 0.5
    (quad,) = body["regions"]
    assert quad["region_id"] == "quadriceps" and quad["total"] == 10
    assert quad["top_contributors"] == [
        {
            "canonical_id": "tennis_shadow_swing_v0",
            "name": "tennis_shadow_swing_v0",  # not in the current KB: the id is the name
            "provenance": "table",  # 2026-12-03, additive: a knowledge-base contribution
            "value": 10,
            "pct": 100.0,
            "sessions": 1,
        }
    ]
    assert body["change_vs_previous_week_pct"] == pytest.approx((123 - 123) / 123 * 100)

    detail = explanation(auth_client, in_week["id"])
    estimate = detail["estimate"]
    assert estimate["stale"] is True
    assert estimate["kb_version"] == "0.0.1" and estimate["regional"]["kb_version"] == "0.0.1"
    assert estimate["engine_version"] == ENGINE_VERSION
    assert estimate["session_rpe_load"] == 123 and estimate["confidence"] == 0.5
    assert estimate["source"] == "reported"
    assert estimate["computed_at"] == "2026-10-09T08:00:00Z"
    assert estimate["regional"]["activity_factors"] == []  # pre-0.2.0 JSON, read as is
    assert detail["kb_version"] == kb.version and detail["engine_version"] == ENGINE_VERSION
    (row,) = detail["activities"]
    assert row["canonical_id"] == "tennis_side_to_side_drill"
    assert row["name"] == "Side-to-side groundstroke drill"
    assert row["factors"] is None and row["unmapped_reason"] is None
    assert count_rows(db_session) == 2  # reads never write a stale row

    res = api_recompute(auth_client)  # stale rows only: both are
    assert res.status_code == 200, res.text
    assert res.json() == {
        "recomputed": 2,
        "skipped": 0,
        "kb_version": kb.version,
        "engine_version": ENGINE_VERSION,
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }
    assert count_rows(db_session) == 2  # rewritten in place, never duplicated
    for created in (in_week, history):
        row_ = row_for(db_session, created["id"])
        assert (row_.kb_version, row_.engine_version) == (kb.version, ENGINE_VERSION)
        assert row_.regional["kb_version"] == kb.version
        assert row_.session_rpe_load == 300
        assert row_.regional["region_totals"]["quadriceps"] == pytest.approx(15.21)
        assert str(row_.athlete_id) == athlete_id
        assert row_.computed_at != T0
    body = week(auth_client, MONDAY)
    assert body["stale_estimates"] == 0 and body["total_session_rpe_load"] == 300
    assert explanation(auth_client, in_week["id"])["estimate"]["stale"] is False
    assert api_recompute(auth_client).json()["recomputed"] == 0


def test_legacy_regional_json_without_reason_code_reads_and_recompute_replaces_it(
    auth_client: TestClient, db_session: Session
) -> None:
    """Rows written by engine 0.2.0 carry `unmapped[].reason` only; reads derive the
    `reason_code` from the text (LOAD_MODEL.md 6.11) and report the row stale; `recompute`
    stores the code and the factors."""
    created = create_on(
        auth_client,
        MONDAY,
        duration_min=60,
        session_rpe=5,
        activities=[
            make_activity(),
            make_activity(name_raw="mystery drill", canonical_id=None),
            make_activity(name_raw="ghost drill", canonical_id="nope"),
            make_activity(name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10),
        ],
    )
    row = row_for(db_session, created["id"])
    legacy = copy.deepcopy(row.regional)
    for item in legacy["unmapped"]:
        del item["reason_code"]
    del legacy["activity_factors"]
    row.regional = legacy
    row.engine_version = "0.2.0"
    db_session.commit()

    body = week(auth_client, MONDAY)
    assert body["stale_estimates"] == 1
    assert [(u["activity_position"], u["reason_code"]) for u in body["unmapped"]] == [
        (1, "no_match"),
        (2, "unknown_id"),
        (3, "missing_quantity"),
    ]
    assert body["sessions"][0]["unmapped"] == 3 and body["sessions"][0]["stale"] is True
    assert body["regions"]  # the mapped drill's exposures are still aggregated

    detail = explanation(auth_client, created["id"])
    assert detail["estimate"]["stale"] is True
    assert detail["estimate"]["engine_version"] == "0.2.0"
    assert detail["engine_version"] == ENGINE_VERSION
    assert [u["reason_code"] for u in detail["estimate"]["regional"]["unmapped"]] == [
        "no_match",
        "unknown_id",
        "missing_quantity",
    ]
    assert detail["estimate"]["regional"]["activity_factors"] == []
    assert [a["unmapped_reason"] for a in detail["activities"]] == [
        None,
        "no confident knowledge-base match",
        "unknown canonical_id 'nope'",
        "missing quantity for base unit 'count'",
    ]
    assert "reason_code" not in row_for(db_session, created["id"]).regional["unmapped"][0]

    assert api_recompute(auth_client).json()["recomputed"] == 1
    stored = row_for(db_session, created["id"])
    assert stored.engine_version == ENGINE_VERSION
    assert [u["reason_code"] for u in stored.regional["unmapped"]] == [
        "no_match",
        "unknown_id",
        "missing_quantity",
    ]
    assert [f["activity_index"] for f in stored.regional["activity_factors"]] == [0]
    assert count_rows(db_session) == 1
    assert week(auth_client, MONDAY)["stale_estimates"] == 0
    assert explanation(auth_client, created["id"])["activities"][0]["factors"] is not None


# --- lazy computation and the one-row-per-session rule --------------------------------------


def test_repeated_reads_never_duplicate_rows(
    auth_client: TestClient, other_client: TestClient, db_session: Session, no_hook: None
) -> None:
    created = [
        create_on(auth_client, MONDAY - D(days=3), duration_min=60, session_rpe=5),  # history
        create_on(auth_client, MONDAY, duration_min=60, session_rpe=5),
        create_on(auth_client, MONDAY + D(days=3)),
    ]
    assert count_rows(db_session) == 0
    for _ in range(3):
        assert api_weekly(auth_client, MONDAY).status_code == 200
    assert count_rows(db_session) == 3  # history rows are computed on the same read
    for _ in range(2):
        assert api_explain(auth_client, created[1]["id"]).status_code == 200
    assert api_recompute(auth_client).json() == {
        "recomputed": 0,
        "skipped": 3,
        "kb_version": row_for(db_session, created[0]["id"]).kb_version,
        "engine_version": ENGINE_VERSION,
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }
    assert count_rows(db_session) == 3
    assert api_weekly(other_client, MONDAY).json()["sessions"] == []
    assert api_recompute(other_client, force=True).json()["recomputed"] == 0
    assert count_rows(db_session) == 3
    db_session.expire_all()
    assert {str(r.session_id) for r in db_session.scalars(select(LoadEstimateRow))} == {
        c["id"] for c in created
    }


def test_load_estimates_session_id_is_unique_at_the_database(
    auth_client: TestClient, db_session: Session
) -> None:
    """One row per session is a schema rule, not only a service convention."""
    created = api_create_session(auth_client)
    assert count_rows(db_session) == 1
    db_session.add(old_kb_row(created["id"], athlete_id_of(auth_client), contributor="x"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    assert count_rows(db_session) == 1


# --- correction-driven recomputation ---------------------------------------------------------


def test_mapping_an_unmapped_activity_through_the_picker_recomputes(
    auth_client: TestClient, db_session: Session
) -> None:
    """AC2.6 round trip: an unmapped activity, the `/kb/activities` picker, a `canonical_id`
    correction, and the estimate gains exposures while the unmapped list shrinks."""
    created = create_on(
        auth_client,
        MONDAY,
        duration_min=60,
        session_rpe=5,
        activities=[make_activity(name_raw="shuffle steps", canonical_id=None)],
    )
    before = explanation(auth_client, created["id"])
    assert before["estimate"]["regional"]["exposures"] == []
    assert before["estimate"]["confidence"] is None
    assert [u["reason_code"] for u in before["estimate"]["regional"]["unmapped"]] == ["no_match"]
    assert week(auth_client, MONDAY)["regions"] == []

    items = auth_client.get(KB_ACTIVITIES_URL).json()["items"]
    (pick,) = [i for i in items if i["id"] == "tennis_footwork_drill"]
    res = api_patch_activity(auth_client, created["id"], 0, {"canonical_id": pick["id"]})
    assert res.status_code == 200, res.text
    assert [(c["field"], c["before"], c["after"]) for c in res.json()["corrections"]] == [
        ("canonical_id", None, "tennis_footwork_drill")
    ]

    after = explanation(auth_client, created["id"])
    estimate = after["estimate"]
    assert estimate["regional"]["unmapped"] == []
    # 5 min x high 1.3 x unit_scale 1.2 = 7.8 scaled; quadriceps 0.6 + 0.8 = 1.4 -> 10.92
    assert estimate["regional"]["activity_factors"][0]["canonical_id"] == "tennis_footwork_drill"
    assert estimate["regional"]["activity_factors"][0]["scaled_units"] == pytest.approx(7.8)
    assert estimate["regional"]["region_totals"]["quadriceps"] == pytest.approx(10.92)
    assert estimate["confidence"] == pytest.approx(0.6)
    assert estimate["stale"] is False
    (row,) = after["activities"]
    assert row["canonical_id"] == pick["id"] and row["name"] == pick["name"]
    assert row["unmapped_reason"] is None and row["factors"] is not None
    assert row["exposures"]
    assert count_rows(db_session) == 1

    body = week(auth_client, MONDAY)
    assert body["unmapped"] == [] and body["sessions"][0]["unmapped"] == 0
    quad = next(r for r in body["regions"] if r["region_id"] == "quadriceps")
    assert quad["total"] == pytest.approx(10.92)
    assert [c["canonical_id"] for c in quad["top_contributors"]] == ["tennis_footwork_drill"]
    assert quad["top_contributors"][0]["name"] == pick["name"]


def test_clearing_the_duration_of_a_minutes_activity_makes_it_missing_quantity(
    auth_client: TestClient,
) -> None:
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    res = api_patch_activity(auth_client, created["id"], 0, {"duration_min": None})
    assert res.status_code == 200, res.text
    assert res.json()["activities"][0]["duration_min"] is None

    detail = explanation(auth_client, created["id"])
    estimate = detail["estimate"]
    assert estimate["regional"]["unmapped"] == [
        {
            "activity_index": 0,
            "name_raw": "side to side hitting",
            "reason": "missing quantity for base unit 'minutes'",
            "reason_code": "missing_quantity",
            "ai_state": None,  # 2026-12-03, additive: no AI estimate was asked for
            "ai_reason_code": None,
        }
    ]
    assert estimate["regional"]["exposures"] == []
    assert estimate["regional"]["region_totals"] == {}
    assert estimate["regional"]["activity_factors"] == []
    assert estimate["confidence"] is None
    assert estimate["session_rpe_load"] == 300  # the session's own load is unaffected
    (row,) = detail["activities"]
    assert row["canonical_id"] == "tennis_side_to_side_drill"
    assert row["name"] == "Side-to-side groundstroke drill"  # the KB still knows the id
    assert row["factors"] is None and row["exposures"] == []
    assert row["unmapped_reason"] == "missing quantity for base unit 'minutes'"

    body = week(auth_client, MONDAY)
    assert body["regions"] == [] and body["confidence"] is None
    assert [u["reason_code"] for u in body["unmapped"]] == ["missing_quantity"]
    assert body["sessions"][0]["unmapped"] == 1
    assert body["total_session_rpe_load"] == 300

    # Restoring the quantity maps it again.
    assert api_patch_activity(auth_client, created["id"], 0, {"duration_min": 5}).status_code == 200
    restored = explanation(auth_client, created["id"])["estimate"]
    assert restored["regional"]["unmapped"] == []
    assert restored["regional"]["region_totals"]["quadriceps"] == pytest.approx(15.21)
    assert week(auth_client, MONDAY)["unmapped"] == []


# --- the hook after session-level PATCHes --------------------------------------------------


def test_notes_patches_leave_the_estimate_identical_and_a_surface_patch_rescales_it(
    auth_client: TestClient, db_session: Session
) -> None:
    """Notes never touch the estimate. From engine 0.3.0 the surface does (LOAD_MODEL.md 7):
    a clay patch recomputes the estimate and records the surface; from engine 0.3.2 only the
    impact multiplier differs from 1.0 on clay, so this drill (no impact weight) keeps its
    numbers. Impact rescaling is pinned in test_surface_side_serves.py."""
    created = create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)
    before = estimate_fields(row_for(db_session, created["id"]))
    explain_before = explanation(auth_client, created["id"])

    clay = api_patch_session(auth_client, created["id"], {"surface": "clay"})
    assert clay.status_code == 200, clay.text
    on_clay = estimate_fields(row_for(db_session, created["id"]))
    # side-to-side 5 min x high 1.3 x 1.3 = 8.45; ankle_foot joint 8.45 x 0.6 = 5.07 (x1.0) +
    # deceleration 8.45 x 1.0 x 0.6 = 5.07 (x1.0 from engine 0.3.2; was x1.1 = 5.577) -> 10.14,
    # the same as without a surface
    assert before["regional"]["region_totals"]["ankle_foot"] == pytest.approx(10.14)
    assert on_clay["regional"]["region_totals"]["ankle_foot"] == pytest.approx(10.14)
    assert on_clay["regional"]["exposures"] == before["regional"]["exposures"]
    assert on_clay["regional"]["activity_factors"][0]["surface"] == "clay"
    assert on_clay["regional"]["activity_factors"][0]["surface_multipliers"]["deceleration"] == 1.0
    assert on_clay["confidence"] == before["confidence"]  # section 7.4: confidence unchanged
    assert on_clay["session_rpe_load"] == before["session_rpe_load"]
    hard = api_patch_session(auth_client, created["id"], {"surface": "hard"})
    assert hard.status_code == 200, hard.text
    on_hard = estimate_fields(row_for(db_session, created["id"]))
    assert on_hard["regional"]["exposures"] == before["regional"]["exposures"]  # hard = x1.0
    before = on_hard
    explain_before = explanation(auth_client, created["id"])

    for body in ({"notes": "felt sharp today"}, {"notes": None}):
        res = api_patch_session(auth_client, created["id"], body)
        assert res.status_code == 200, res.text
        assert estimate_fields(row_for(db_session, created["id"])) == before
        after = explanation(auth_client, created["id"])
        assert without(after["estimate"], "computed_at") == without(
            explain_before["estimate"], "computed_at"
        )
        assert after["activities"] == explain_before["activities"]
        assert count_rows(db_session) == 1


def test_session_rpe_patch_changes_the_regional_estimate_when_intensity_is_defaulted(
    auth_client: TestClient,
) -> None:
    """Intensity priority (LOAD_MODEL.md 4): with no activity intensity or RPE, the session
    RPE sets the band; without it the engine defaults to moderate and penalises confidence."""
    created = create_on(auth_client, MONDAY, activities=[make_activity(intensity=None, rpe=None)])
    defaulted = explanation(auth_client, created["id"])["activities"][0]["factors"]
    # 5 min x moderate 1.0 x 1.3 = 6.5; confidence 0.8 x 0.75 x 0.8 (defaulted) = 0.48
    assert defaulted["intensity"] == "moderate" and defaulted["intensity_defaulted"] is True
    assert defaulted["intensity_multiplier"] == 1.0
    assert defaulted["scaled_units"] == pytest.approx(6.5)
    assert defaulted["confidence"] == pytest.approx(0.48)
    assert explanation(auth_client, created["id"])["estimate"]["regional"]["region_totals"][
        "quadriceps"
    ] == pytest.approx(6.5 * 1.8)

    assert api_patch_session(auth_client, created["id"], {"session_rpe": 9}).status_code == 200
    detail = explanation(auth_client, created["id"])
    very_high = detail["activities"][0]["factors"]
    # RPE 9 -> very_high 1.6: 5 x 1.6 x 1.3 = 10.4; confidence 0.8 x 0.75 = 0.6 (no penalty)
    assert very_high["intensity"] == "very_high" and very_high["intensity_defaulted"] is False
    assert very_high["intensity_multiplier"] == 1.6
    assert very_high["scaled_units"] == pytest.approx(10.4)
    assert very_high["confidence"] == pytest.approx(0.6)
    assert detail["estimate"]["regional"]["region_totals"]["quadriceps"] == pytest.approx(18.72)
    assert detail["estimate"]["confidence"] == pytest.approx(0.6)
    assert detail["estimate"]["session_rpe_load"] is None  # still no session duration

    # Clearing the session RPE returns to the defaulted band.
    assert api_patch_session(auth_client, created["id"], {"session_rpe": None}).status_code == 200
    back = explanation(auth_client, created["id"])["activities"][0]["factors"]
    assert back == defaulted


# --- deletion --------------------------------------------------------------------------------


def test_delete_removes_the_estimate_and_the_week_no_longer_includes_it(
    auth_client: TestClient, db_session: Session
) -> None:
    gone = create_on(
        auth_client,
        MONDAY,
        duration_min=60,
        session_rpe=5,
        activities=[make_activity(), make_activity(name_raw="mystery", canonical_id=None)],
    )
    kept = create_on(auth_client, MONDAY + D(days=3), duration_min=30, session_rpe=6)  # 180
    assert count_rows(db_session) == 2
    assert week(auth_client, MONDAY)["total_session_rpe_load"] == 480

    assert auth_client.delete(f"{SESSIONS_URL}/{gone['id']}").status_code == 204
    assert count_rows(db_session) == 1
    assert str(row_for(db_session, kept["id"]).session_id) == kept["id"]
    db_session.expire_all()
    assert db_session.get(TrainingSession, uuid.UUID(gone["id"])) is None

    body = week(auth_client, MONDAY)
    assert [d["session_rpe_load"] for d in body["days"]] == [0, 0, 0, 180, 0, 0, 0]
    assert [r["session_id"] for r in body["sessions"]] == [kept["id"]]
    assert body["unmapped"] == []
    assert body["total_session_rpe_load"] == 180
    assert all(r["sessions"] == 1 for r in body["regions"])
    assert api_explain(auth_client, gone["id"]).status_code == 404
    assert api_recompute(auth_client).json()["skipped"] == 1
    assert api_recompute(auth_client, force=True).json()["recomputed"] == 1
    assert count_rows(db_session) == 1


# --- retention: deletion scrubs the run first; the job then leaves it alone -------------------


def seed_aged_run(db: Session, athlete_id: str, *, age: timedelta, text: str) -> uuid.UUID:
    run_id = uuid.UUID(seed_parse_run(db, athlete_id, text))
    run = db.get(ParseRun, run_id)
    assert run is not None
    run.created_at = NOW - age
    run.updated_at = NOW - age
    db.commit()
    return run_id


def fetch_run(db: Session, run_id: uuid.UUID) -> ParseRun:
    db.expire_all()
    run = db.get(ParseRun, run_id)
    assert run is not None
    return run


def test_deleting_the_session_scrubs_its_run_and_the_job_then_leaves_it_alone(
    auth_client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run older than the window is protected while a session references it. Deleting the
    session scrubs it at once (DATA_MODEL.md "Deletion and retention"); the now-unlinked,
    already-scrubbed run keeps that `scrubbed_at`, and dry-run and real runs agree on every
    count before and after."""
    athlete_id = athlete_id_of(auth_client)
    linked = seed_aged_run(db_session, athlete_id, age=timedelta(days=40), text=f"linked {SECRET}")
    created = api_create_session(auth_client, parse_run_id=str(linked))
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30, dry_run=True) == 0
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 0
    assert fetch_run(db_session, linked).input_text == f"linked {SECRET}"

    deleted_at = NOW - timedelta(days=5)
    monkeypatch.setattr("app.services.sessions.utcnow", lambda: deleted_at)
    assert auth_client.delete(f"{SESSIONS_URL}/{created['id']}").status_code == 204
    run = fetch_run(db_session, linked)
    assert run.input_text is None and run.raw_output is None and run.errors is None
    assert run.scrubbed_at == deleted_at
    assert db_session.scalar(select(func.count()).select_from(TrainingSession)) == 0

    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30, dry_run=True) == 0
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 0
    assert fetch_run(db_session, linked).scrubbed_at == deleted_at  # not re-stamped

    unlinked = seed_aged_run(db_session, athlete_id, age=timedelta(days=40), text=f"draft {SECRET}")
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30, dry_run=True) == 1
    assert fetch_run(db_session, unlinked).input_text == f"draft {SECRET}"
    assert scrub_stale_parse_runs(db_session, now=NOW, retention_days=30) == 1
    assert fetch_run(db_session, unlinked).scrubbed_at == NOW
    assert fetch_run(db_session, linked).scrubbed_at == deleted_at
    for run_id in (linked, unlinked):
        for column, value in (
            db_session.execute(select(ParseRun.__table__).where(ParseRun.id == run_id))
            .mappings()
            .one()
            .items()
        ):
            assert SECRET not in str(value), f"parse_runs.{column} still holds athlete text"


# --- the knowledge-base picker contract (AC2.6) ---------------------------------------------


def test_every_picker_item_maps_with_its_base_unit(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """Every id the picker offers produces exposures once the activity carries the quantity
    the item's `base_unit` asks for: the picker never offers an id the engine cannot map."""
    res = auth_client.get(KB_ACTIVITIES_URL)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert len(items) == len(kb.activities) > 20
    assert len({i["id"] for i in items}) == len(items)
    quantity_for = {
        "minutes": {"duration_min": 10},
        "reps": {"sets": 3, "reps": 8},
        "sets": {"sets": 3, "reps": 8},  # KB 0.7.0; `ParsedActivity` wants sets and reps together
        "count": {"count": 20, "count_unit": "reps"},
    }
    for item in items:
        overrides: dict[str, Any] = {"duration_min": None, **quantity_for[item["base_unit"]]}
        activity = make_activity(
            name_raw=item["name"],
            canonical_id=item["id"],
            kind=item["kind"],
            intensity="moderate",
            **overrides,
        )
        parsed = ParsedSession.model_validate(make_session([activity], sport=item["sport"]))
        result = compute_regional_exposure(parsed, kb)
        assert result.unmapped == [], item["id"]
        (factors,) = result.activity_factors
        assert factors.canonical_id == item["id"]
        assert factors.base_unit == item["base_unit"]
        assert result.exposures, item["id"]
        assert all(e.value > 0 and 0 < e.confidence <= 1 for e in result.exposures)
        assert {e.region_id for e in result.exposures} <= set(kb.body_regions)
        assert {e.load_type for e in result.exposures} <= set(kb.load_types)
        assert set(result.region_totals) == set(kb.activities[item["id"]].regions)


# --- safety: server-authored text and no risk-like keys --------------------------------------


@pytest.fixture()
def mixed_week(auth_client: TestClient) -> list[dict[str, Any]]:
    """Mapped, unmapped (all three codes), a run and a lift, with assumptions on each."""
    return [
        create_on(
            auth_client,
            MONDAY,
            duration_min=90,
            session_rpe=7,
            activities=[
                make_activity(assumptions=["Assumed 5 min."]),
                make_activity(name_raw="mystery drill", canonical_id=None),
                make_activity(name_raw="ghost drill", canonical_id="nope"),
                make_activity(
                    name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10
                ),
            ],
        ),
        create_on(
            auth_client,
            MONDAY + D(days=2),
            sport="running",
            activities=[
                make_activity(
                    name_raw="easy run",
                    canonical_id="easy_run",
                    kind="conditioning",
                    duration_min=30,
                    intensity=None,
                    rpe=None,
                )
            ],
        ),
    ]


def test_every_server_authored_string_in_load_responses_passes_the_safety_checker(
    auth_client: TestClient, mixed_week: list[dict[str, Any]], kb: KnowledgeBase
) -> None:
    bodies: list[tuple[str, Any]] = [
        ("weekly", week(auth_client, MONDAY)),
        ("recompute", api_recompute(auth_client, force=True).json()),
        ("kb", auth_client.get(KB_ACTIVITIES_URL).json()),
    ]
    bodies += [
        (f"explain[{i}]", explanation(auth_client, s["id"])) for i, s in enumerate(mixed_week)
    ]
    strings: list[tuple[str, str]] = []
    for name, body in bodies:
        collect_strings(body, strings, name)
    texts = {text for _, text in strings}
    assert len(texts) > 40
    assert FORMULA_TEXT in texts
    assert {"no confident knowledge-base match", "unknown canonical_id 'nope'"} <= texts
    assert "missing quantity for base unit 'count'" in texts
    assert {"Estimated", "Estimated relative exposure", "AU"} <= texts
    for path, text in strings:
        assert find_violations(text) == [], (path, text)
    # ... and the knowledge-base copy those names and descriptions come from
    for entry in (*kb.activities.values(), *kb.body_regions.values(), *kb.load_types.values()):
        assert find_violations(entry.name) == [], entry.id
        assert find_violations(getattr(entry, "description", "")) == [], entry.id


def test_load_responses_and_schemas_carry_no_risk_ratio_or_acwr_keys(
    auth_client: TestClient, mixed_week: list[dict[str, Any]]
) -> None:
    """LOAD_MODEL.md section 2: no acute:chronic ratio and no risk score is produced."""
    keys: set[str] = set()
    collect_keys(week(auth_client, MONDAY), keys)
    collect_keys(api_recompute(auth_client).json(), keys)
    collect_keys(auth_client.get(KB_ACTIVITIES_URL).json(), keys)
    for created in mixed_week:
        collect_keys(explanation(auth_client, created["id"]), keys)
    assert {"ewma_7", "ewma_28", "monotony", "strain", "change_vs_4_week_average_pct"} <= keys
    assert {k for k in keys if RISK_LIKE.search(k)} == set()

    spec = auth_client.get("/openapi.json").json()
    schemas = spec["components"]["schemas"]
    assert set(LOAD_SCHEMAS) <= set(schemas)
    for name in LOAD_SCHEMAS:
        schema_keys: set[str] = set()
        collect_keys(schemas[name].get("properties", {}), schema_keys)
        assert {k for k in schema_keys if RISK_LIKE.search(k)} == set(), name
        assert not RISK_LIKE.search(name)


def test_weekly_and_explain_logs_never_contain_athlete_text_for_unmapped_names(
    auth_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Unmapped names are the athlete's own words; they travel in the response, not the logs."""
    with caplog.at_level(logging.DEBUG):
        created = create_on(
            auth_client,
            MONDAY,
            activities=[
                make_activity(name_raw=f"mystery {SECRET}", canonical_id=None),
                make_activity(name_raw=f"ghost {SECRET}", canonical_id="nope"),
            ],
        )
        body = week(auth_client, MONDAY)
        assert [u["name_raw"] for u in body["unmapped"]] == [
            f"mystery {SECRET}",
            f"ghost {SECRET}",
        ]
        assert explanation(auth_client, created["id"])["activities"][0]["name_raw"] == (
            f"mystery {SECRET}"
        )
    assert "unmapped=2" in caplog.text
    assert SECRET not in caplog.text and "kumquat" not in caplog.text
