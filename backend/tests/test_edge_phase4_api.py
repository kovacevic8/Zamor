"""Phase 4 T6a API edge cases (docs/API.md Phase 4 sections, docs/LOAD_MODEL.md 6.1, 7, 8, 9).

Only what the per-feature suites (`test_matches.py`, `test_tournaments.py`, `test_equipment.py`,
`test_session_weather.py`, `test_load_api_phase4.py`) do not already pin down: a surface PATCH
through the API rescaling only tennis impact/deceleration, rows stored by KB 0.1.0 / engine
0.2.4, handedness never making anything stale, cascades seen from the tournament side, score
normalisation round trips, the 10-match cap across both entry points, the 31-day boundary across
month/year/leap-day edges, brief windows viewed before/after a tournament, equipment usage
boundaries (timezone, backdated events, several items), weather never moving any number, a
generated 401 sweep and a 404 matrix over every Phase 4 route, log hygiene across the whole
Phase 4 flow and a minor's data behaving exactly like an adult's.

The service clocks (`tournaments`, `equipment`, `auth`) are frozen at NOW. No network, no LLM.
"""

import logging
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import LoadEstimateRow, Match, TrainingSession
from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from tests.conftest import (
    SESSIONS_URL,
    FakeLLMProvider,
    api_create_session,
    api_explain,
    api_parse,
    api_patch_session,
    api_recompute,
    api_weekly,
    make_activity,
    make_client,
    make_create_payload,
    make_session,
    signup,
)

NOW = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)  # today (UTC athlete) = Thursday 2026-10-15
MONDAY = date(2026, 10, 5)
D = timedelta
MATCHES_URL = "/api/v1/matches"
TOURNAMENTS_URL = "/api/v1/tournaments"
EQUIPMENT_URL = "/api/v1/equipment"
PROFILE_URL = "/api/v1/auth/profile"
# KB 0.5.0 / engine 0.5.1: upper_arm and hand join the upper-limb regions of the side split.
UPPER = ("elbow", "forearm_wrist", "hand", "shoulder", "upper_arm")
EN, EM, MINUS = chr(0x2013), chr(0x2014), chr(0x2212)

FOOTWORK = make_activity(
    name_raw="footwork", canonical_id="tennis_footwork_drill", duration_min=10, intensity="moderate"
)
SERVES_100 = make_activity(
    name_raw="serves",
    canonical_id="tennis_serve_practice",
    duration_min=None,
    count=100,
    count_unit="serves",
    intensity="moderate",
)
SQUAT = make_activity(
    name_raw="squats",
    canonical_id="back_squat",
    kind="strength",
    duration_min=None,
    sets=3,
    reps=10,
    intensity="moderate",
)


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in ("tournaments", "equipment", "auth"):
        monkeypatch.setattr(f"app.services.{module}.utcnow", lambda: NOW)


# --- helpers ---------------------------------------------------------------------------------


def _ok(res: Any, status: int = 200) -> dict[str, Any]:
    assert res.status_code == status, res.text
    body: dict[str, Any] = res.json()
    return body


def _session(client: TestClient, day: date | str, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=str(day), **overrides)


def _create_with_extras(client: TestClient, extras: dict[str, Any], **session: Any) -> Any:
    payload = make_create_payload(**session)
    payload["extras"] = extras
    return client.post(SESSIONS_URL, json=payload)


def _add_match(client: TestClient, session_id: str, **overrides: Any) -> dict[str, Any]:
    body = {"score": "6-4 6-3", "result": "won", **overrides}
    return _ok(client.post(f"{SESSIONS_URL}/{session_id}/matches", json=body), 201)


def _tournament(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload = {"name": "Club Open", "start_date": "2026-10-20", "end_date": "2026-10-25"}
    payload.update(overrides)
    return _ok(client.post(TOURNAMENTS_URL, json=payload), 201)


def _tournament_detail(client: TestClient, tournament_id: str) -> dict[str, Any]:
    return _ok(client.get(f"{TOURNAMENTS_URL}/{tournament_id}"))


def _equipment(client: TestClient, **overrides: Any) -> dict[str, Any]:
    payload = {"kind": "racket", "name": "Blue racket", **overrides}
    return _ok(client.post(EQUIPMENT_URL, json=payload), 201)


def _event(client: TestClient, equipment_id: str, kind: str, day: str, **extra: Any) -> Any:
    return client.post(
        f"{EQUIPMENT_URL}/{equipment_id}/events", json={"kind": kind, "date": day, **extra}
    )


def _usage(client: TestClient, equipment_id: str) -> Any:
    return _ok(client.get(f"{EQUIPMENT_URL}/{equipment_id}"))["usage_minutes_since_last_event"]


def _weekly(client: TestClient, start: date = MONDAY) -> dict[str, Any]:
    return _ok(api_weekly(client, start))


def _regions(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["region_id"]: r for r in body["regions"]}


def _set_handedness(client: TestClient, value: str | None) -> None:
    _ok(client.patch(PROFILE_URL, json={"handedness": value}))


def _estimate_row(db: Session, session_id: str) -> LoadEstimateRow:
    db.expire_all()
    row = db.scalar(
        select(LoadEstimateRow).where(LoadEstimateRow.session_id == uuid.UUID(session_id))
    )
    assert row is not None
    return row


# === engine 0.3.0 through the API ============================================================


def test_surface_patch_recomputes_and_changes_only_tennis_impact(
    auth_client: TestClient,
) -> None:
    """Section 7: hard -> clay rescales the tennis contributions of impact (x0.9) only (engine
    0.3.2: deceleration is x1.0); the strength contribution, every other load type, the
    session-RPE load, the confidence, the source and the serve count stay as they were."""
    created = _session(
        auth_client, MONDAY, activities=[FOOTWORK, SERVES_100, SQUAT], surface="hard",
        duration_min=60, session_rpe=6,
    )  # fmt: skip
    before = _ok(api_explain(auth_client, created["id"]))["estimate"]
    patched = _ok(api_patch_session(auth_client, created["id"], {"surface": "clay"}))
    assert [(c["field"], c["before"], c["after"]) for c in patched["corrections"]] == [
        ("surface", "hard", "clay")
    ]
    after = _ok(api_explain(auth_client, created["id"]))["estimate"]

    assert after["stale"] is False
    assert after["session_rpe_load"] == before["session_rpe_load"] == 360
    # the confidence is unchanged up to float noise: it is a value-weighted mean of the same
    # exposure confidences, and the surface changes the weights (section 7.4)
    assert after["confidence"] == pytest.approx(before["confidence"], abs=1e-12)
    assert after["source"] == before["source"]
    assert after["regional"]["serve_count"] == before["regional"]["serve_count"] == 100
    multiplier = {"impact": 0.9}
    changed: set[tuple[str, str]] = set()
    pairs = zip(before["regional"]["exposures"], after["regional"]["exposures"], strict=True)
    for old, new in pairs:
        assert (old["region_id"], old["load_type"]) == (new["region_id"], new["load_type"])
        for c_old, c_new in zip(old["contributions"], new["contributions"], strict=True):
            tennis = c_old["canonical_id"] != "back_squat"
            m = multiplier.get(old["load_type"], 1.0) if tennis else 1.0
            assert c_new["value"] == pytest.approx(c_old["value"] * m)
            if m != 1.0:
                changed.add((old["region_id"], old["load_type"]))
    # only lower-limb regions moved (the serve's knee/calves impact included; KB 0.5.0 adds the
    # lower-limb regions foot and shin, which carry footwork and serve-landing impact)
    assert {region for region, _ in changed} <= {
        "ankle_foot", "calves", "foot", "hip_adductors", "hip_glutes", "knee", "quadriceps", "shin",
    }  # fmt: skip
    assert {"ankle_foot", "foot", "shin"} <= {region for region, _ in changed}
    assert {load_type for _, load_type in changed} == {"impact"}
    for region in UPPER:
        assert (
            after["regional"]["region_totals"][region]
            == (before["regional"]["region_totals"][region])
        )
    factors = after["regional"]["activity_factors"]
    assert [f["surface"] for f in factors] == ["clay", "clay", None]

    # Clearing the surface gives exactly the hard-court numbers back (x1.0).
    _ok(api_patch_session(auth_client, created["id"], {"surface": None}))
    cleared = _ok(api_explain(auth_client, created["id"]))["estimate"]
    assert [e["value"] for e in cleared["regional"]["exposures"]] == [
        e["value"] for e in before["regional"]["exposures"]
    ]
    assert [f["surface"] for f in cleared["regional"]["activity_factors"]] == [None, None, None]


def _make_pre_0_3_0(row: LoadEstimateRow, kb_version: str, engine_version: str) -> None:
    """Rewrite a stored row as an older engine would have stored it: no serve fields, no
    surface or share factors."""
    regional = dict(row.regional)
    for key in ("serve_count", "serve_confidence", "serve_source"):
        regional.pop(key, None)
    regional["kb_version"] = kb_version
    regional["activity_factors"] = [
        {
            k: v
            for k, v in factor.items()
            if k not in {"surface", "surface_multipliers", "dominant_side_share"}
        }
        for factor in regional["activity_factors"]
    ]
    row.regional = regional
    row.kb_version = kb_version
    row.engine_version = engine_version


@pytest.mark.parametrize(
    ("kb_version", "engine_version"),
    [
        ("0.1.0", "0.2.4"),
        ("0.1.0", ENGINE_VERSION),
        ("0.2.0", "0.2.4"),
        ("0.3.0", ENGINE_VERSION),  # KB 0.3.0 -> 0.4.0 (Phase 7): current engine, old KB
        ("0.4.0", ENGINE_VERSION),  # KB 0.4.0 -> 0.5.0 (region coverage): current engine, old KB
        ("0.4.0", "0.5.0"),  # the versions every row had before KB 0.5.0 / engine 0.5.1
        ("0.5.0", "0.5.1"),  # the versions every row had before KB 0.6.0 / engine 0.6.0
        ("0.6.0", "0.6.0"),  # engine 0.6.0 -> 0.7.0 (AI-estimate fields): old engine
        ("0.6.0", "0.7.0"),  # the versions every row had before KB 0.7.0 / engine 0.8.0
        ("0.7.0", "0.7.0"),  # engine 0.7.0 -> 0.8.0 alone: current KB, old engine
    ],
)
def test_rows_from_kb_0_1_0_or_engine_0_2_4_are_stale_until_recomputed(
    auth_client: TestClient,
    db_session: Session,
    kb: KnowledgeBase,
    kb_version: str,
    engine_version: str,
) -> None:
    """Section 6.1 / 9.1: an old row is served as stored (0 serves, no side split) and counted
    stale; `recompute` (not forced) rewrites it with the 0.3.0 fields."""
    _set_handedness(auth_client, "right")
    created = _session(auth_client, MONDAY, activities=[SERVES_100], duration_min=30, session_rpe=5)
    row = _estimate_row(db_session, created["id"])
    _make_pre_0_3_0(row, kb_version, engine_version)
    db_session.commit()

    body = _weekly(auth_client)
    assert body["stale_estimates"] == 1
    assert body["serves"]["total"] == 0 and body["serves"]["confidence"] is None
    assert all(_regions(body)[r]["side_split"] is None for r in UPPER)
    detail = _ok(api_explain(auth_client, created["id"]))
    assert detail["estimate"]["stale"] is True
    assert detail["estimate"]["regional"]["serve_count"] == 0
    assert detail["side_split"] == {}
    assert _estimate_row(db_session, created["id"]).engine_version == engine_version  # no write

    assert _ok(api_recompute(auth_client)) == {
        "recomputed": 1,
        "skipped": 0,
        "kb_version": kb.version,
        "engine_version": ENGINE_VERSION,
        "ai_estimates_scheduled": 0,  # 2026-12-03, additive: estimator off
        "ai_estimates_deferred": 0,
    }
    body = _weekly(auth_client)
    assert body["stale_estimates"] == 0
    assert body["serves"]["total"] == 100
    shoulder = _regions(body)["shoulder"]["side_split"]
    assert shoulder is not None and shoulder["dominant_pct"] == pytest.approx(90.0)
    stored = _estimate_row(db_session, created["id"])
    # recompute stamps the row with the shipped versions (version.yaml via the loader, and
    # ENGINE_VERSION), so it is no longer stale and the test survives the next KB bump
    assert (stored.kb_version, stored.engine_version) == (kb.version, ENGINE_VERSION)
    assert (stored.kb_version, stored.engine_version) != (kb_version, engine_version)


def test_handedness_changes_never_mark_an_estimate_stale(
    auth_client: TestClient, db_session: Session
) -> None:
    """docs/API.md `PATCH /auth/profile` and LOAD_MODEL.md 8.1: the split is computed on read;
    no row is rewritten, nothing becomes stale, and the next read uses the new value."""
    created = _session(auth_client, MONDAY, activities=[SERVES_100], duration_min=30, session_rpe=5)
    row = _estimate_row(db_session, created["id"])
    stamp = (row.computed_at, row.updated_at, dict(row.regional))
    assert all(r["side_split"] is None for r in _weekly(auth_client)["regions"])

    for value, side in (("left", "left"), ("right", "right"), (None, None)):
        _set_handedness(auth_client, value)
        body = _weekly(auth_client)
        assert body["stale_estimates"] == 0
        assert [s["stale"] for s in body["sessions"]] == [False]
        split = _regions(body)["shoulder"]["side_split"]
        assert (split["dominant_side"] if split else None) == side
        detail = _ok(api_explain(auth_client, created["id"]))
        assert detail["estimate"]["stale"] is False
        assert sorted(detail["side_split"]) == (list(UPPER) if side else [])
        again = _estimate_row(db_session, created["id"])
        assert (again.computed_at, again.updated_at, again.regional) == stamp
    assert _ok(api_recompute(auth_client))["recomputed"] == 0


# === matches: cascades seen from the tournament ===============================================


def test_session_delete_removes_its_matches_from_the_tournament_and_the_brief(
    auth_client: TestClient, db_session: Session
) -> None:
    past = _tournament(auth_client, name="Sept", start_date="2026-09-01", end_date="2026-09-03")
    day = _session(auth_client, "2026-09-02")
    linked_elsewhere = _session(auth_client, "2026-08-20")  # linked by id, outside the dates
    _add_match(auth_client, day["id"], tournament_id=past["id"])
    _add_match(auth_client, day["id"])  # unlinked, inside the dates
    _add_match(auth_client, linked_elsewhere["id"], tournament_id=past["id"], result="lost",
               score="2-6 2-6")  # fmt: skip
    upcoming = _tournament(auth_client)
    assert _tournament_detail(auth_client, past["id"])["sessions"][0]["match_count"] == 2
    assert _tournament_detail(auth_client, upcoming["id"])["brief"]["previous_tournament"][
        "result_summary"
    ] == {"won": 2, "lost": 1, "retired": 0, "walkover": 0, "unfinished": 0}

    assert auth_client.delete(f"{SESSIONS_URL}/{day['id']}").status_code == 204
    detail = _tournament_detail(auth_client, past["id"])
    assert detail["sessions"] == []
    assert [m["session_id"] for m in detail["matches"]] == [linked_elsewhere["id"]]
    previous = _tournament_detail(auth_client, upcoming["id"])["brief"]["previous_tournament"]
    assert previous["matches"] == 1
    assert previous["result_summary"]["won"] == 0 and previous["result_summary"]["lost"] == 1
    db_session.expire_all()
    assert len(db_session.scalars(select(Match)).all()) == 1


def test_tournament_delete_unlinks_and_the_match_is_then_grouped_by_date(
    auth_client: TestClient,
) -> None:
    """ON DELETE SET NULL: the unlinked match now belongs to any tournament whose dates cover
    its session, and the deleted tournament is no longer anyone's `previous_tournament`."""
    a = _tournament(auth_client, name="A", start_date="2026-09-10", end_date="2026-09-12")
    b = _tournament(auth_client, name="B", start_date="2026-09-01", end_date="2026-09-30")
    later = _tournament(auth_client, name="Later", start_date="2026-10-20", end_date="2026-10-21")
    session = _session(auth_client, "2026-09-11")
    match = _add_match(auth_client, session["id"], tournament_id=a["id"])
    # Linked to A: B (which covers the date) does not list it.
    assert _tournament_detail(auth_client, b["id"])["matches"] == []
    assert (
        _tournament_detail(auth_client, later["id"])["brief"]["previous_tournament"]["id"]
        == (b["id"])
    )

    assert auth_client.delete(f"{TOURNAMENTS_URL}/{a['id']}").status_code == 204
    b_matches = _tournament_detail(auth_client, b["id"])["matches"]
    assert [(m["id"], m["tournament_id"]) for m in b_matches] == [(match["id"], None)]
    # A ended before B, so B stays the latest previous; deleting B leaves none.
    assert auth_client.delete(f"{TOURNAMENTS_URL}/{b['id']}").status_code == 204
    assert _tournament_detail(auth_client, later["id"])["brief"]["previous_tournament"] is None
    stored = _ok(auth_client.get(f"{SESSIONS_URL}/{session['id']}"))["matches"]
    assert [(m["id"], m["tournament_id"]) for m in stored] == [(match["id"], None)]


# === score normalisation round trips =========================================================

ROUND_TRIPS = [
    (f"6{EN}4, 7{EN}6 (5) ret", "won", "6-4 7-6(5) ret"),
    (f"6{EM}4 6{MINUS}3", "won", "6-4 6-3"),
    (" 6-4,6-3 ", "won", "6-4 6-3"),
    ("7-6( 5 ) 6 - 4", "won", "7-6(5) 6-4"),
    ("6-4 3-6 RET", "retired", "6-4 3-6 ret"),
    ("Ret", "retired", "ret"),
    ("W/O", "walkover", "w/o"),
    ("4-6 6-7(10) 7-6(12) 6-0 13-11", "lost", "4-6 6-7(10) 7-6(12) 6-0 13-11"),
]


@pytest.mark.parametrize(("raw", "result", "stored"), ROUND_TRIPS)
def test_score_normalisation_round_trips_through_every_entry_point(
    auth_client: TestClient, raw: str, result: str, stored: str
) -> None:
    session = _session(auth_client, "2026-09-02")
    posted = _add_match(auth_client, session["id"], score=raw, result=result)
    assert posted["score"] == stored

    via_extras = _ok(
        _create_with_extras(
            auth_client, {"matches": [{"score": raw, "result": result}]}, session_date="2026-09-03"
        ),
        201,
    )
    assert via_extras["matches"][0]["score"] == stored

    other = _add_match(auth_client, session["id"])
    patched = _ok(
        auth_client.patch(f"{MATCHES_URL}/{other['id']}", json={"score": raw, "result": result})
    )
    assert patched["score"] == stored

    # The stored form is a fixed point: sending it back changes nothing.
    again = _ok(auth_client.patch(f"{MATCHES_URL}/{posted['id']}", json={"score": stored}))
    assert again["score"] == stored
    listed = _ok(auth_client.get(f"{SESSIONS_URL}/{session['id']}"))["matches"]
    assert [m["score"] for m in listed] == [stored, stored]


# === the 10-match cap through both entry points ===============================================


def test_ten_matches_via_extras_then_post_is_refused_until_one_is_deleted(
    auth_client: TestClient, db_session: Session
) -> None:
    ten = [{"score": f"6-{i % 5}", "result": "won"} for i in range(10)]
    created = _ok(_create_with_extras(auth_client, {"matches": ten}), 201)
    assert [m["position"] for m in created["matches"]] == list(range(10))
    assert created["match_count"] == 10

    res = auth_client.post(
        f"{SESSIONS_URL}/{created['id']}/matches", json={"score": "6-0", "result": "won"}
    )
    assert res.status_code == 422 and res.json()["detail"]["code"] == "too_many_matches"
    db_session.expire_all()
    assert len(db_session.scalars(select(Match)).all()) == 10

    assert auth_client.delete(f"{MATCHES_URL}/{created['matches'][3]['id']}").status_code == 204
    appended = _add_match(auth_client, created["id"], score="6-0")
    assert appended["position"] == 10  # positions of deleted matches are not reused
    res = auth_client.post(
        f"{SESSIONS_URL}/{created['id']}/matches", json={"score": "6-1", "result": "won"}
    )
    assert res.status_code == 422


def test_a_foreign_tournament_among_own_ones_in_extras_saves_nothing_at_all(
    auth_client: TestClient, other_client: TestClient, db_session: Session
) -> None:
    mine = _tournament(auth_client)
    theirs = _tournament(other_client)
    extras = {
        "matches": [
            {"score": "6-1 6-1", "result": "won", "tournament_id": mine["id"]},
            {"score": "6-2 6-2", "result": "won", "tournament_id": theirs["id"]},
        ],
        "temperature_band": "hot",
        "indoor": True,
    }
    res = _create_with_extras(auth_client, extras, session_date="2026-10-21")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "not_found"
    db_session.expire_all()
    assert db_session.scalars(select(TrainingSession)).all() == []
    assert db_session.scalars(select(Match)).all() == []
    assert db_session.scalars(select(LoadEstimateRow)).all() == []
    assert _tournament_detail(auth_client, mine["id"])["matches"] == []
    assert _ok(auth_client.get(SESSIONS_URL))["total"] == 0


# === tournament date range boundaries ========================================================


@pytest.mark.parametrize(
    ("start", "end", "status"),
    [
        ("2028-02-01", "2028-03-03", 201),  # leap year: 31 days
        ("2028-02-01", "2028-03-04", 422),  # 32 days
        ("2026-12-15", "2027-01-15", 201),  # across the year: 31 days
        ("2026-12-15", "2027-01-16", 422),
        ("2026-01-31", "2026-03-03", 201),  # across February 2026 (28 days): 31 days
        ("2026-01-31", "2026-03-04", 422),
    ],
)
def test_tournament_31_day_boundary_across_months_years_and_leap_days(
    auth_client: TestClient, start: str, end: str, status: int
) -> None:
    span = (date.fromisoformat(end) - date.fromisoformat(start)).days
    assert (span <= 31) == (status == 201)
    res = auth_client.post(
        TOURNAMENTS_URL, json={"name": "T", "start_date": start, "end_date": end}
    )
    assert res.status_code == status, res.text


def test_tournament_patch_to_exactly_31_days_is_allowed_and_32_is_not(
    auth_client: TestClient,
) -> None:
    created = _tournament(auth_client, start_date="2026-10-01", end_date="2026-10-02")
    url = f"{TOURNAMENTS_URL}/{created['id']}"
    assert _ok(auth_client.patch(url, json={"end_date": "2026-11-01"}))["end_date"] == "2026-11-01"
    res = auth_client.patch(url, json={"start_date": "2026-09-30"})  # merged: 32 days
    assert res.status_code == 422 and res.json()["detail"]["code"] == "invalid_range"
    # moving both dates together keeps the length legal
    body = _ok(auth_client.patch(url, json={"start_date": "2026-11-01", "end_date": "2026-12-02"}))
    assert (body["start_date"], body["end_date"]) == ("2026-11-01", "2026-12-02")
    # end before start in one request
    res = auth_client.patch(url, json={"start_date": "2026-12-03", "end_date": "2026-12-02"})
    assert res.status_code == 422


# === brief windows viewed before and after the tournament ======================================


def _seed_window_edges(client: TestClient) -> None:
    for day, minutes in (
        ("2026-09-02", 11), ("2026-09-03", 13), ("2026-09-23", 17), ("2026-09-24", 19),
        ("2026-09-30", 23), ("2026-10-01", 29), ("2026-10-15", 31), ("2026-10-16", 37),
    ):  # fmt: skip
        _session(client, day, duration_min=minutes, session_rpe=1, surface="hard")


def test_brief_viewed_after_the_tournament_still_describes_the_days_before_it(
    auth_client: TestClient,
) -> None:
    _seed_window_edges(auth_client)
    t = _tournament(auth_client, start_date="2026-10-01", end_date="2026-10-05")
    brief = _tournament_detail(auth_client, t["id"])["brief"]
    # today 10-15 is after the end: as_of = the day before the start
    assert (brief["today"], brief["as_of"], brief["days_until_start"]) == (
        "2026-10-15", "2026-09-30", -14,
    )  # fmt: skip
    # 7 days 09-24..09-30: 19 + 23 (RPE 1 -> AU = minutes); 09-23 and 10-01 are outside
    assert (brief["last_7_days"]["start"], brief["last_7_days"]["end"]) == (
        "2026-09-24", "2026-09-30",
    )  # fmt: skip
    assert brief["last_7_days"]["total_session_rpe_load"] == 19 + 23
    # 28 days 09-03..09-30: 13 + 17 + 19 + 23; 09-02 is outside
    assert brief["last_28_days"]["start"] == "2026-09-03"
    assert brief["last_28_days"]["total_session_rpe_load"] == 13 + 17 + 19 + 23
    assert brief["surface_exposure_28d"] == {"hard": 13 + 17 + 19 + 23}


def test_brief_viewed_the_day_before_the_start_includes_today(auth_client: TestClient) -> None:
    _seed_window_edges(auth_client)
    t = _tournament(auth_client, start_date="2026-10-16", end_date="2026-10-18")
    brief = _tournament_detail(auth_client, t["id"])["brief"]
    assert (brief["as_of"], brief["days_until_start"]) == ("2026-10-15", 1)
    # 7 days 10-09..10-15: only 10-15 (31); 10-16 (the start, in the future) is not included
    assert brief["last_7_days"]["sessions"] == 1
    assert brief["last_7_days"]["total_session_rpe_load"] == 31
    # 28 days 09-18..10-15: 23, 24 Sep, 30 Sep, 1 Oct, 15 Oct
    assert brief["last_28_days"]["total_session_rpe_load"] == 17 + 19 + 23 + 29 + 31


def test_brief_viewed_during_the_tournament_ignores_its_own_days(auth_client: TestClient) -> None:
    _seed_window_edges(auth_client)
    t = _tournament(auth_client, start_date="2026-10-15", end_date="2026-10-20")
    brief = _tournament_detail(auth_client, t["id"])["brief"]
    assert (brief["as_of"], brief["days_until_start"]) == ("2026-10-14", 0)
    assert brief["last_7_days"]["sessions"] == 0  # 10-08..10-14 is empty
    detail = _tournament_detail(auth_client, t["id"])
    assert [s["session_date"] for s in detail["sessions"]] == ["2026-10-15", "2026-10-16"]


# === equipment usage boundaries ===============================================================


def test_usage_counts_from_the_day_after_the_event(auth_client: TestClient) -> None:
    racket = _equipment(auth_client)
    assert _event(auth_client, racket["id"], "restrung", "2026-10-01").status_code == 201
    _session(auth_client, "2026-10-01", duration_min=50)  # same day: not counted
    assert _usage(auth_client, racket["id"]) == 0
    _session(auth_client, "2026-10-02", duration_min=40)  # the day after: counted
    assert _usage(auth_client, racket["id"]) == 40
    _session(auth_client, "2026-09-30", duration_min=70)  # logged later, dated before
    assert _usage(auth_client, racket["id"]) == 40


def test_the_latest_event_by_date_wins_even_when_recorded_earlier(auth_client: TestClient) -> None:
    racket = _equipment(auth_client)
    for day, minutes in (("2026-09-05", 10), ("2026-09-15", 20), ("2026-09-25", 30)):
        _session(auth_client, day, duration_min=minutes)
    _event(auth_client, racket["id"], "restrung", "2026-09-20")
    # a backdated replacement recorded afterwards does not move the anchor back
    _event(auth_client, racket["id"], "replaced", "2026-09-01")
    assert _usage(auth_client, racket["id"]) == 30
    # two resets on the same date: still that date
    _event(auth_client, racket["id"], "started_using", "2026-09-20")
    assert _usage(auth_client, racket["id"]) == 30
    # a `retired` event dated later than every reset neither resets nor nulls the count
    _event(auth_client, racket["id"], "retired", "2026-10-10")
    detail = _ok(auth_client.get(f"{EQUIPMENT_URL}/{racket['id']}"))
    assert detail["usage_minutes_since_last_event"] == 30
    assert detail["last_event"]["kind"] == "retired" and detail["active"] is True


def test_deleting_the_only_reset_event_makes_usage_null(auth_client: TestClient) -> None:
    racket = _equipment(auth_client)
    _session(auth_client, "2026-10-02", duration_min=40)
    event = _ok(_event(auth_client, racket["id"], "started_using", "2026-10-01"), 201)
    assert _usage(auth_client, racket["id"]) == 40
    assert auth_client.delete(f"{EQUIPMENT_URL}/events/{event['id']}").status_code == 204
    detail = _ok(auth_client.get(f"{EQUIPMENT_URL}/{racket['id']}"))
    assert detail["usage_minutes_since_last_event"] is None
    assert detail["last_event"] is None and detail["events"] == []


def test_the_list_computes_each_items_usage_from_its_own_anchor(auth_client: TestClient) -> None:
    for day, minutes in (("2026-09-05", 10), ("2026-09-15", 20), ("2026-09-25", 30)):
        _session(auth_client, day, duration_min=minutes)
    racket = _equipment(auth_client)
    strings = _equipment(auth_client, kind="strings", name="Poly")
    shoes = _equipment(auth_client, kind="shoes", name="Clay shoes")
    _event(auth_client, racket["id"], "started_using", "2026-09-01")
    _event(auth_client, strings["id"], "restrung", "2026-09-20")
    _event(auth_client, shoes["id"], "replaced", "2026-10-01")
    listed = {i["id"]: i for i in _ok(auth_client.get(EQUIPMENT_URL))["items"]}
    assert listed[racket["id"]]["usage_minutes_since_last_event"] == 60
    assert listed[strings["id"]]["usage_minutes_since_last_event"] == 30
    assert listed[shoes["id"]]["usage_minutes_since_last_event"] == 0
    # the list and the detail agree
    for item_id, item in listed.items():
        assert _usage(auth_client, item_id) == item["usage_minutes_since_last_event"]


@pytest.mark.parametrize("sport", ["running", "strength", "other", "soccer"])
def test_non_tennis_sessions_never_count_as_equipment_minutes(
    auth_client: TestClient, sport: str
) -> None:
    racket = _equipment(auth_client)
    _event(auth_client, racket["id"], "started_using", "2026-09-01")
    _session(auth_client, "2026-09-10", sport=sport, duration_min=45)
    _session(auth_client, "2026-09-11", duration_min=15)  # tennis
    assert _usage(auth_client, racket["id"]) == 15


def test_event_dates_use_the_athletes_timezone(fastapi_app: FastAPI) -> None:
    """NOW is 2026-10-15 12:00 UTC: already 10-16 in Kiritimati (UTC+14), still 10-15 in
    Honolulu (UTC-10)."""
    with make_client(fastapi_app) as east:
        _ok(signup(east, email="east@example.com", timezone="Pacific/Kiritimati"), 201)
        item = _equipment(east)
        assert _event(east, item["id"], "restrung", "2026-10-16").status_code == 201
        res = _event(east, item["id"], "restrung", "2026-10-17")
        assert res.status_code == 422 and res.json()["detail"]["code"] == "date_in_future"
    with make_client(fastapi_app) as west:
        _ok(signup(west, email="west@example.com", timezone="Pacific/Honolulu"), 201)
        item = _equipment(west)
        assert _event(west, item["id"], "restrung", "2026-10-15").status_code == 201
        assert _event(west, item["id"], "restrung", "2026-10-16").status_code == 422


# === weather never moves a number ==============================================================


def test_weather_only_patches_leave_every_load_number_untouched(
    auth_client: TestClient, db_session: Session
) -> None:
    created = _session(
        auth_client, MONDAY, activities=[FOOTWORK, SERVES_100], duration_min=60, session_rpe=7,
        surface="clay",
    )  # fmt: skip
    _session(auth_client, MONDAY - D(days=7), duration_min=30, session_rpe=4)
    _set_handedness(auth_client, "right")
    weekly_before = _weekly(auth_client)
    explain_before = _ok(api_explain(auth_client, created["id"]))
    row = _estimate_row(db_session, created["id"])
    stored_before = (row.session_rpe_load, row.confidence, row.source, dict(row.regional))

    for patch in (
        {"temperature_band": "hot", "humidity_band": "high", "indoor": False},
        {"temperature_band": "cool"},
        {"indoor": True},
        {"temperature_band": None, "humidity_band": None, "indoor": None},
    ):
        _ok(api_patch_session(auth_client, created["id"], patch))
        assert _weekly(auth_client) == weekly_before
        explain = _ok(api_explain(auth_client, created["id"]))
        assert {k: v for k, v in explain["estimate"].items() if k != "computed_at"} == {
            k: v for k, v in explain_before["estimate"].items() if k != "computed_at"
        }
        row = _estimate_row(db_session, created["id"])
        assert (row.session_rpe_load, row.confidence, row.source, row.regional) == stored_before

    detail = _ok(auth_client.get(f"{SESSIONS_URL}/{created['id']}"))
    weather = [c for c in detail["corrections"] if c["field"] != "notes"]
    assert [(c["field"], c["before"], c["after"]) for c in weather] == [
        ("temperature_band", None, "hot"),
        ("humidity_band", None, "high"),
        ("indoor", None, False),
        ("temperature_band", "hot", "cool"),
        ("indoor", False, True),
        ("temperature_band", "cool", None),
        ("humidity_band", "high", None),
        ("indoor", True, None),
    ]


def test_weather_and_surface_in_one_patch_move_only_what_the_surface_moves(
    auth_client: TestClient,
) -> None:
    hard = _session(auth_client, MONDAY, activities=[FOOTWORK], surface="hard")
    twin = _session(auth_client, MONDAY, activities=[FOOTWORK], surface="hard")
    _ok(api_patch_session(auth_client, hard["id"], {"surface": "grass"}))
    _ok(api_patch_session(
        auth_client, twin["id"], {"surface": "grass", "temperature_band": "hot", "indoor": True}
    ))  # fmt: skip
    a = _ok(api_explain(auth_client, hard["id"]))["estimate"]
    b = _ok(api_explain(auth_client, twin["id"]))["estimate"]
    assert a["regional"] == b["regional"]
    assert (a["session_rpe_load"], a["confidence"]) == (b["session_rpe_load"], b["confidence"])


# === 401 sweep and 404 matrix over every Phase 4 route ===========================================

PHASE4_PATH = re.compile(
    r"^/api/v1/(?:matches|tournaments|equipment|auth/profile|sessions/\{[^}]+\}/matches)"
)


def _phase4_routes(client: TestClient) -> list[tuple[str, str]]:
    spec = _ok(client.get("/openapi.json"))
    return sorted(
        (method.upper(), path)
        for path, item in spec["paths"].items()
        if PHASE4_PATH.match(path)
        for method in item
        if method in {"get", "post", "patch", "put", "delete"}
    )


def test_every_phase4_route_is_401_first_without_a_cookie(client: TestClient) -> None:
    routes = _phase4_routes(client)
    # matches 3, tournaments 5, equipment 7, profile 1: a new route must join this sweep
    assert len(routes) == 16, routes
    some = str(uuid.uuid4())
    for method, path in routes:
        url = re.sub(r"\{[^}]+\}", some, path)
        for body in (None, {}, {"junk": True}):
            res = client.request(method, url, json=body)
            assert res.status_code == 401, (method, path, body)
            assert res.json()["detail"]["code"] == "not_authenticated"
        bad_id = re.sub(r"\{[^}]+\}", "not-a-uuid", path)
        assert client.request(method, bad_id, json={}).status_code == 401, (method, path)


def test_every_phase4_route_with_an_id_is_404_for_another_athlete_and_unknown_ids(
    auth_client: TestClient, other_client: TestClient
) -> None:
    session = _session(auth_client, "2026-10-01")
    match = _add_match(auth_client, session["id"])
    tournament = _tournament(auth_client)
    item = _equipment(auth_client)
    event = _ok(_event(auth_client, item["id"], "restrung", "2026-10-01"), 201)
    ids = {
        "session_id": session["id"],
        "match_id": match["id"],
        "tournament_id": tournament["id"],
        "equipment_id": item["id"],
        "event_id": event["id"],
    }
    bodies: dict[tuple[str, str], dict[str, Any] | None] = {
        ("POST", "/api/v1/sessions/{session_id}/matches"): {"score": "6-0", "result": "won"},
        ("PATCH", "/api/v1/matches/{match_id}"): {"self_rating": 3},
        ("DELETE", "/api/v1/matches/{match_id}"): None,
        ("GET", "/api/v1/tournaments/{tournament_id}"): None,
        ("PATCH", "/api/v1/tournaments/{tournament_id}"): {"name": "Mine"},
        ("DELETE", "/api/v1/tournaments/{tournament_id}"): None,
        ("GET", "/api/v1/equipment/{equipment_id}"): None,
        ("PATCH", "/api/v1/equipment/{equipment_id}"): {"name": "Mine"},
        ("DELETE", "/api/v1/equipment/{equipment_id}"): None,
        ("POST", "/api/v1/equipment/{equipment_id}/events"): {
            "kind": "retired",
            "date": "2026-10-02",
        },
        ("DELETE", "/api/v1/equipment/events/{event_id}"): None,
    }
    with_ids = [r for r in _phase4_routes(auth_client) if "{" in r[1]]
    assert sorted(bodies) == with_ids  # every id route is in this matrix
    for (method, path), body in bodies.items():
        url = re.sub(r"\{([^}]+)\}", lambda m: ids[m.group(1)], path)
        res = other_client.request(method, url, json=body)
        assert res.status_code == 404, (method, path, res.text)
        assert res.json()["detail"]["code"] == "not_found"
        unknown = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
        res = auth_client.request(method, unknown, json=body)
        assert res.status_code == 404, (method, path, "unknown")
    # nothing of Ana's changed or leaked
    assert _ok(auth_client.get(f"{SESSIONS_URL}/{session['id']}"))["matches"] == [match]
    assert _tournament_detail(auth_client, tournament["id"])["name"] == "Club Open"
    assert [e["id"] for e in _ok(auth_client.get(f"{EQUIPMENT_URL}/{item['id']}"))["events"]] == [
        event["id"]
    ]
    assert _ok(other_client.get(TOURNAMENTS_URL))["total"] == 0
    assert _ok(other_client.get(EQUIPMENT_URL))["items"] == []


# === logs across the whole Phase 4 flow ==========================================================


def test_logs_never_carry_scores_opponents_names_details_or_notes(
    auth_client: TestClient, fake_llm: FakeLLMProvider, caplog: pytest.LogCaptureFixture
) -> None:
    score = "7-6(13) 6-7(11) 10-8"
    with caplog.at_level(logging.DEBUG):
        text = f"won {score} vs OPP-SENTINEL-A, hot day"
        extras = {
            "matches": [{"score": score, "result": "won", "opponent_level": "OPP-SENTINEL-A"}],
            "temperature_band": "hot",
        }
        api_parse(auth_client, fake_llm, text, [{**make_session(), "extras": extras}])
        tournament = _tournament(auth_client, name="TNAME-SENTINEL", location="TLOC-SENTINEL")
        payload = make_create_payload(session_date="2026-10-21", notes="SNOTE-SENTINEL")
        payload["extras"] = {
            "matches": [
                {
                    "score": score,
                    "result": "won",
                    "opponent_level": "OPP-SENTINEL-B",
                    "self_rating": 9,
                    "tournament_id": tournament["id"],
                }
            ],
            "temperature_band": "warm",
            "humidity_band": "high",
        }
        session = _ok(auth_client.post(SESSIONS_URL, json=payload), 201)
        match_id = session["matches"][0]["id"]
        auth_client.patch(f"{MATCHES_URL}/{match_id}", json={"opponent_level": "OPP-SENTINEL-C"})
        api_patch_session(auth_client, session["id"], {"indoor": True, "notes": "SNOTE-2-SENTINEL"})
        _tournament_detail(auth_client, tournament["id"])
        auth_client.get(TOURNAMENTS_URL)
        item = _equipment(
            auth_client,
            name="EQ-SENTINEL",
            details={"model": "EQMODEL-SENTINEL", "string_type": "EQSTRING-SENTINEL"},
        )
        _event(auth_client, item["id"], "restrung", "2026-10-01", note="EQNOTE-SENTINEL")
        auth_client.get(EQUIPMENT_URL)
        auth_client.patch(f"{EQUIPMENT_URL}/{item['id']}", json={"name": "EQ-2-SENTINEL"})
        _set_handedness(auth_client, "left")
        _weekly(auth_client, date(2026, 10, 19))
        api_explain(auth_client, session["id"])
        auth_client.delete(f"{SESSIONS_URL}/{session['id']}")
    assert caplog.records  # the flow did log
    assert "SENTINEL" not in caplog.text
    for fragment in (score, "7-6(13)", "6-7(11)", "10-8"):
        assert fragment not in caplog.text, fragment


# === minors: identical behaviour, nothing exposed =================================================

VOLATILE = {
    "id", "session_id", "tournament_id", "equipment_id", "parse_run_id", "created_at",
    "updated_at", "computed_at", "activity_id",
    "rpe_rated_at",  # 2026-12-04: a server timestamp, like `created_at`
}  # fmt: skip


def _strip(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _strip(v) for k, v in node.items() if k not in VOLATILE}
    if isinstance(node, list):
        return [_strip(v) for v in node]
    return node


def _phase4_script(client: TestClient) -> tuple[dict[str, Any], dict[str, str]]:
    """The same Phase 4 actions for any athlete; returns the responses (ids stripped) and the
    created ids."""
    _set_handedness(client, "right")
    tournament = _tournament(client, surface="clay")
    session = _ok(
        _create_with_extras(
            client,
            {
                "matches": [{"score": "6-4 6-4", "result": "won", "opponent_level": "4.0",
                             "tournament_id": tournament["id"]}],
                "temperature_band": "warm",
            },
            session_date="2026-10-21",
            activities=[SERVES_100, FOOTWORK],
            duration_min=90,
            session_rpe=6,
            surface="clay",
        ),
        201,
    )  # fmt: skip
    _session(client, "2026-10-12", activities=[SERVES_100], duration_min=30, session_rpe=4,
             surface="clay")  # fmt: skip
    match = _add_match(client, session["id"], score="3-6 4-6", result="lost", self_rating=4)
    item = _equipment(client, details={"tension": 24, "tension_unit": "kg"})
    _ok(_event(client, item["id"], "restrung", "2026-10-11"), 201)
    responses = {
        "session": _ok(client.get(f"{SESSIONS_URL}/{session['id']}")),
        "tournament": _tournament_detail(client, tournament["id"]),
        "equipment": _ok(client.get(EQUIPMENT_URL)),
        "weekly": _weekly(client, date(2026, 10, 19)),
        "explain": _ok(api_explain(client, session["id"])),
        "patched_match": _ok(client.patch(f"{MATCHES_URL}/{match['id']}", json={"self_rating": 5})),
    }
    ids = {
        "session": session["id"],
        "match": match["id"],
        "tournament": tournament["id"],
        "equipment": item["id"],
    }
    return _strip(responses), ids


def test_a_minors_phase4_data_behaves_exactly_like_an_adults(
    fastapi_app: FastAPI, auth_client: TestClient, other_client: TestClient
) -> None:
    adult_view, _ = _phase4_script(auth_client)
    with make_client(fastapi_app) as minor:
        res = signup(minor, email="kid@example.com", display_name="Kid", date_of_birth="2012-03-01")
        assert _ok(res, 201)["athlete"]["is_minor"] is True
        minor_view, ids = _phase4_script(minor)
        assert minor_view == adult_view

        # Another adult (and the first adult) can reach none of it.
        for client in (other_client, auth_client):
            for url in (
                f"{SESSIONS_URL}/{ids['session']}",
                f"{TOURNAMENTS_URL}/{ids['tournament']}",
                f"{EQUIPMENT_URL}/{ids['equipment']}",
                f"/api/v1/load/sessions/{ids['session']}",
            ):
                assert client.get(url).status_code == 404, url
            res = client.patch(f"{MATCHES_URL}/{ids['match']}", json={"self_rating": 1})
            assert res.status_code == 404
        assert _ok(other_client.get(TOURNAMENTS_URL))["total"] == 0
        assert _ok(other_client.get(EQUIPMENT_URL))["items"] == []
        # the minor's own reads are unchanged by those attempts
        mine = _ok(minor.get(f"{SESSIONS_URL}/{ids['session']}"))["matches"]
        assert [m["self_rating"] for m in mine] == [None, 5]
