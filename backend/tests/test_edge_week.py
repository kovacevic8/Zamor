"""`GET /api/v1/load/weekly` edge cases (docs/LOAD_MODEL.md section 6, docs/API.md
"GET /load/weekly"): the window is seven days from `start` whatever the weekday, boundary days,
single-day and RPE-less weeks, far-away and type-limit `start` values, session references and
reason codes (6.11), the whole-body region, EWMA and the comparison descriptors fed by history,
and percentages under float noise with many contributors (AC2.2).

Every date is injected (`session_date` on create, `start` on read); nothing depends on the wall
clock. Hand-computed expectations use KB 0.1.0 weights, quoted next to each assertion.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.knowledge.models import KnowledgeBase
from app.load_engine.rolling import ewma, weekly_monotony, weekly_strain
from tests.conftest import (
    api_create_session,
    api_explain,
    api_weekly,
    make_activity,
    signup,
)

MONDAY = date(2026, 10, 5)
WEDNESDAY = date(2026, 10, 7)
D = timedelta
REASON_CODES = {"no_match", "unknown_id", "missing_quantity"}
SESSION_REF_KEYS = {
    "canonical_ids",
    "matched_activities",  # 2026-12-02, additive: "N of M activities matched"
    "ai_estimated_activities",  # 2026-12-03, additive: 0 with the AI estimator off
    "session_id",
    "session_date",
    "sport",
    "session_rpe_load",
    "confidence",
    "source",
    "stale",
    "unmapped",
}
UNMAPPED_REF_KEYS = {
    "session_id",
    "session_date",
    "activity_position",
    "name_raw",
    "reason",
    "reason_code",
    "ai_state",  # 2026-12-03, additive: null with the AI estimator off
    "ai_reason_code",
}


def iso(day: date) -> str:
    return day.isoformat()


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=iso(day), **overrides)


def week(client: TestClient, start: date) -> dict[str, Any]:
    res = api_weekly(client, start)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def region(body: dict[str, Any], region_id: str) -> dict[str, Any]:
    matches = [r for r in body["regions"] if r["region_id"] == region_id]
    assert len(matches) == 1, f"expected one summary for {region_id}"
    summary: dict[str, Any] = matches[0]
    return summary


def assert_week_invariants(body: dict[str, Any]) -> None:
    """Properties every weekly body must satisfy (LOAD_MODEL.md 6.4, 6.8, 6.9, 6.11)."""
    assert len(body["days"]) == 7
    start = date.fromisoformat(body["start"])
    assert [d["date"] for d in body["days"]] == [iso(start + D(days=i)) for i in range(7)]
    assert body["end"] == iso(start + D(days=6))
    assert body["total_session_rpe_load"] == pytest.approx(
        sum(d["session_rpe_load"] for d in body["days"])
    )
    assert body["days_logged"] == sum(1 for d in body["days"] if d["logged"])
    assert body["completeness"] == pytest.approx(body["days_logged"] / 7)
    assert all(d["session_rpe_load"] >= 0 for d in body["days"])
    assert all(d["logged"] == (d["sessions"] > 0) for d in body["days"])
    if body["sport_mix"]:
        assert sum(s["pct"] for s in body["sport_mix"]) == pytest.approx(100.0, abs=0.1)
        assert sum(s["session_rpe_load"] for s in body["sport_mix"]) == pytest.approx(
            body["total_session_rpe_load"]
        )
    for summary in body["regions"]:
        assert summary["total"] > 0
        assert sum(summary["by_load_type"].values()) == pytest.approx(summary["total"])
        assert sum(c["value"] for c in summary["top_contributors"]) == pytest.approx(
            summary["total"]
        )
        # by_day (LOAD_MODEL.md 6.12): aligned with `days`, non-negative, sums to the total
        assert [d["date"] for d in summary["by_day"]] == [d["date"] for d in body["days"]]
        assert all(d["total"] >= 0 for d in summary["by_day"])
        assert sum(d["total"] for d in summary["by_day"]) == pytest.approx(
            summary["total"], abs=1e-6
        )
        for day, region_day in zip(body["days"], summary["by_day"], strict=True):
            assert day["sessions"] > 0 or region_day["total"] == 0
        assert sum(c["pct"] for c in summary["top_contributors"]) == pytest.approx(100.0, abs=0.1)
        assert all(c["value"] >= 0 and c["pct"] >= 0 for c in summary["top_contributors"])
        assert all(c["sessions"] >= 1 for c in summary["top_contributors"])
        order = [(-c["value"], c["canonical_id"]) for c in summary["top_contributors"]]
        assert order == sorted(order)
        assert 0 <= summary["confidence"] <= 1
    region_order = [(-r["total"], r["region_id"]) for r in body["regions"]]
    assert region_order == sorted(region_order)
    refs = body["sessions"]
    assert all(set(r) == SESSION_REF_KEYS for r in refs)
    assert len(refs) == sum(d["sessions"] for d in body["days"])
    ref_order = [(r["session_date"], r["session_id"]) for r in refs]
    assert ref_order == sorted(ref_order) and len(set(ref_order)) == len(ref_order)
    for day in body["days"]:
        assert sum(1 for r in refs if r["session_date"] == day["date"]) == day["sessions"]
    assert sum(r["session_rpe_load"] or 0 for r in refs) == pytest.approx(
        body["total_session_rpe_load"]
    )
    assert sum(r["unmapped"] for r in refs) == len(body["unmapped"])
    # Launch final L4: the sessions behind a contributor are the refs naming its canonical id.
    for ref in refs:
        assert ref["canonical_ids"] == sorted(set(ref["canonical_ids"]))
    for summary in body["regions"]:
        for contributor in summary["top_contributors"]:
            behind = [r for r in refs if contributor["canonical_id"] in r["canonical_ids"]]
            assert len(behind) >= contributor["sessions"]
    previous = body["previous_week"]
    if previous is not None:
        assert previous["start"] == iso(start - D(days=7))
        assert previous["end"] == iso(start - D(days=1))
        assert previous["total_session_rpe_load"] >= 0
        assert previous["logged"] == (previous["sessions"] > 0)
        assert previous["days_logged"] <= previous["sessions"]
        totals = [(-r["total"], r["region_id"]) for r in previous["regions"]]
        assert totals == sorted(totals) and all(r["total"] > 0 for r in previous["regions"])
    assert sum(1 for r in refs if r["stale"]) == body["stale_estimates"]
    assert all(set(u) == UNMAPPED_REF_KEYS for u in body["unmapped"])
    assert all(u["reason_code"] in REASON_CODES for u in body["unmapped"])
    assert {u["session_id"] for u in body["unmapped"]} <= {r["session_id"] for r in refs}
    assert body["unit"] == "AU" and body["label"] == "Estimated"


# --- the window: seven days from `start`, whatever the weekday ------------------------------


def test_window_is_seven_days_from_start_whatever_the_weekday(auth_client: TestClient) -> None:
    """`start` on a Wednesday: the week is Wed..Tue. `start` and `start+6` are in, `start-1`
    is history (the previous seven days) and `start+7` is in neither."""
    create_on(auth_client, WEDNESDAY - D(days=1), duration_min=30, session_rpe=4)  # 120
    first = create_on(auth_client, WEDNESDAY, duration_min=60, session_rpe=5)  # 300
    last = create_on(auth_client, WEDNESDAY + D(days=6), duration_min=45, session_rpe=6)  # 270
    create_on(auth_client, WEDNESDAY + D(days=7), duration_min=100, session_rpe=9)  # 900

    body = week(auth_client, WEDNESDAY)
    assert_week_invariants(body)
    assert body["start"] == "2026-10-07" and body["end"] == "2026-10-13"
    assert [d["date"] for d in body["days"]] == [
        "2026-10-07",
        "2026-10-08",
        "2026-10-09",
        "2026-10-10",
        "2026-10-11",
        "2026-10-12",
        "2026-10-13",
    ]
    assert [d["session_rpe_load"] for d in body["days"]] == [300, 0, 0, 0, 0, 0, 270]
    assert [d["sessions"] for d in body["days"]] == [1, 0, 0, 0, 0, 0, 1]
    assert body["total_session_rpe_load"] == 570
    assert body["days_logged"] == 2
    assert [r["session_id"] for r in body["sessions"]] == [first["id"], last["id"]]
    # the "previous week" is start-7 .. start-1 (Wed .. Tue): just the 120-AU Tuesday
    assert body["change_vs_previous_week_pct"] == pytest.approx((570 - 120) / 120 * 100)
    assert body["change_vs_4_week_average_pct"] == pytest.approx((570 - 120) / 120 * 100)
    # Engine 0.8.0 (LOAD_MODEL.md 6.6): the EWMA is fed the logged days only, from the earliest
    # history day (start-1) to the week end: 120, 300, then 270; the five days between are not
    # logged and are skipped, not read as 0. lambda_7 = 0.25:
    # 120 -> 0.25 x 300 + 0.75 x 120 = 165 -> 0.25 x 270 + 0.75 x 165 = 191.25
    # (until 0.8.0, with zeros for the empty days: 96.866455078125)
    fed = [120, 300, 270]
    assert body["ewma_7"] == pytest.approx(191.25)
    assert body["ewma_7"] == pytest.approx(ewma(fed, 7)[-1])
    assert body["ewma_28"] == pytest.approx(ewma(fed, 28)[-1])
    assert body["ewma_days_fed"] == 3

    # the session on start+7 belongs to the following window only
    following = week(auth_client, WEDNESDAY + D(days=7))
    assert following["days"][0]["session_rpe_load"] == 900
    assert following["total_session_rpe_load"] == 900
    assert following["change_vs_previous_week_pct"] == pytest.approx((900 - 570) / 570 * 100)


def test_single_logged_day_monotony_is_one_over_root_six(auth_client: TestClient) -> None:
    """Missing days count as 0 AU (6.4): one loaded day among seven gives monotony 1/sqrt(6)
    (mean 960/7; population SD (960/7) x sqrt(6)) and strain 960/sqrt(6)."""
    create_on(auth_client, MONDAY, duration_min=120, session_rpe=8)  # 960
    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    loads = [d["session_rpe_load"] for d in body["days"]]
    assert loads == [960, 0, 0, 0, 0, 0, 0]
    assert body["monotony"] == pytest.approx(1 / 6**0.5)
    assert body["monotony"] == pytest.approx(weekly_monotony(loads))
    assert body["strain"] == pytest.approx(960 / 6**0.5)
    assert body["strain"] == pytest.approx(weekly_strain(loads))
    assert body["days_logged"] == 1
    assert body["completeness"] == pytest.approx(1 / 7)


def test_week_where_every_session_lacks_rpe_has_zero_loads_and_undefined_monotony(
    auth_client: TestClient,
) -> None:
    """Sessions without duration or RPE are logged days with 0 AU (6.4): every daily total is
    0, so the SD is 0 and monotony/strain are null (6.5); the sport mix is empty (6.8); the
    regional exposure is still aggregated; the EWMA is null (6.6, engine 0.8.0: a day whose
    sessions all lack a load is skipped, so no day was fed; until 0.8.0 it was 0)."""
    ids = [
        create_on(auth_client, MONDAY, duration_min=60)["id"],  # duration, no RPE
        create_on(auth_client, MONDAY + D(days=1), duration_min=45)["id"],
        create_on(auth_client, MONDAY + D(days=2), session_rpe=6)["id"],  # RPE, no duration
    ]
    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    assert [d["session_rpe_load"] for d in body["days"]] == [0] * 7
    assert [d["logged"] for d in body["days"]] == [True, True, True, False, False, False, False]
    assert body["days_logged"] == 3
    assert body["completeness"] == pytest.approx(3 / 7)
    assert body["total_session_rpe_load"] == 0
    assert body["monotony"] is None and body["strain"] is None
    assert body["sport_mix"] == []
    assert [r["session_id"] for r in body["sessions"]] == ids
    assert [r["session_rpe_load"] for r in body["sessions"]] == [None, None, None]
    assert body["regions"], "regional exposure does not need a session-RPE load"
    assert region(body, "quadriceps")["sessions"] == 3
    assert body["confidence"] == pytest.approx(0.6)  # 0.8 x 0.75 for every drill
    # engine 0.8.0: the size of these sessions is unknown, so nothing is fed (not a 0)
    assert body["ewma_7"] is None and body["ewma_28"] is None
    assert body["ewma_days_fed"] == 0

    # The week after: a 0-AU baseline gives null descriptors (6.7), and the EWMA stays null.
    following = week(auth_client, MONDAY + D(days=7))
    assert following["change_vs_previous_week_pct"] is None
    assert following["change_vs_4_week_average_pct"] is None
    assert following["ewma_7"] is None and following["ewma_28"] is None


def test_rpe_less_session_counts_as_a_logged_zero_day_in_monotony(auth_client: TestClient) -> None:
    """Monday 960 AU plus a Tuesday without RPE: two logged days, but the daily series is
    [960, 0, ...], so monotony is the single-day 1/sqrt(6)."""
    monday = create_on(auth_client, MONDAY, duration_min=120, session_rpe=8)
    tuesday = create_on(auth_client, MONDAY + D(days=1), duration_min=60)
    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    assert [d["session_rpe_load"] for d in body["days"]] == [960, 0, 0, 0, 0, 0, 0]
    assert [d["logged"] for d in body["days"]][:2] == [True, True]
    assert body["days_logged"] == 2 and body["completeness"] == pytest.approx(2 / 7)
    assert body["monotony"] == pytest.approx(1 / 6**0.5)
    assert [(r["session_id"], r["session_rpe_load"]) for r in body["sessions"]] == [
        (monday["id"], 960),
        (tuesday["id"], None),
    ]
    assert body["sport_mix"] == [{"sport": "tennis", "session_rpe_load": 960, "pct": 100.0}]


# --- far-away and type-limit `start` values --------------------------------------------------


def test_start_far_in_the_past_or_future_is_an_empty_week_without_error(
    auth_client: TestClient,
) -> None:
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)  # 300

    past = week(auth_client, date(1900, 1, 1))
    assert_week_invariants(past)
    assert past["start"] == "1900-01-01" and past["end"] == "1900-01-07"
    assert [d["session_rpe_load"] for d in past["days"]] == [0] * 7
    assert past["days_logged"] == 0 and past["completeness"] == 0
    assert past["monotony"] is None and past["strain"] is None
    assert past["ewma_7"] is None and past["ewma_28"] is None  # no history before 1900
    assert past["change_vs_previous_week_pct"] is None
    assert past["change_vs_4_week_average_pct"] is None
    assert past["sessions"] == [] and past["regions"] == [] and past["unmapped"] == []
    assert past["sport_mix"] == [] and past["confidence"] is None

    future = week(auth_client, date(2999, 12, 27))
    assert_week_invariants(future)
    assert future["start"] == "2999-12-27" and future["end"] == "3000-01-02"
    assert future["days_logged"] == 0 and future["total_session_rpe_load"] == 0
    assert future["monotony"] is None and future["strain"] is None
    # the 2026 session is history and the only fed day. Engine 0.8.0: the days after it are
    # not logged and are skipped, so the average holds at its 300 AU instead of decaying to ~0
    assert future["ewma_7"] == pytest.approx(300.0)
    assert future["ewma_28"] == pytest.approx(300.0)
    assert future["ewma_days_fed"] == 1
    assert future["change_vs_previous_week_pct"] is None  # no logged day in 2999-12-20..26
    assert future["change_vs_4_week_average_pct"] is None
    assert future["sessions"] == [] and future["regions"] == []


def test_weekly_at_the_limits_of_the_date_type_is_not_a_server_error(
    fastapi_app: FastAPI,
) -> None:
    """A well-formed `start` the request validation accepts must get a structured answer
    (200, or a 422 with the documented shape), never an unhandled exception: docs/API.md
    "Errors" allows exactly two response shapes. The comparison windows reach back 28 days
    and the week reaches forward 6, so `start` values inside those margins of the `date`
    type's range are the ones to check."""
    with TestClient(
        fastapi_app, base_url="https://testserver", raise_server_exceptions=False
    ) as client:
        assert signup(client, email="edge@example.com", display_name="Edge").status_code == 201
        create_on(client, MONDAY, duration_min=60, session_rpe=5)
        failures: list[tuple[str, int]] = []
        for start in ("0001-01-01", "0001-01-28", "9999-12-26", "9999-12-31"):
            res = api_weekly(client, start)
            if res.status_code not in (200, 422):
                failures.append((start, res.status_code))
                continue
            body = res.json()
            if res.status_code == 422:
                assert isinstance(body["detail"], list)
            else:
                assert body["start"] == start
        assert failures == [], f"server errors for well-formed start values: {failures}"
        # Just outside those margins the endpoint answers normally.
        assert api_weekly(client, "0001-01-29").status_code == 200
        assert api_weekly(client, "9999-12-25").status_code == 200


# --- session references, reason codes and regions (6.11) --------------------------------------


def test_session_references_link_days_unmapped_and_regions_back_to_sessions(
    auth_client: TestClient,
) -> None:
    """`sessions[]` is one entry per session ordered by date then id, with that session's
    load, confidence, stale flag and unmapped count; `unmapped[]` carries one of the three
    stable reason codes per activity."""
    a = create_on(
        auth_client,
        MONDAY,
        duration_min=60,
        session_rpe=5,  # 300
        activities=[
            make_activity(),
            make_activity(name_raw="mystery drill", canonical_id=None),
            make_activity(name_raw="ghost drill", canonical_id="nope"),
        ],
    )
    b = create_on(
        auth_client,
        MONDAY,
        sport="strength",  # no duration / RPE: logged, 0 AU
        activities=[
            make_activity(
                name_raw="squats",
                canonical_id="back_squat",
                kind="strength",
                duration_min=None,
                intensity="moderate",
                sets=3,
                reps=8,
            )
        ],
    )
    c = create_on(
        auth_client,
        MONDAY + D(days=3),
        duration_min=30,
        session_rpe=6,  # 180
        activities=[
            make_activity(name_raw="serves", canonical_id="tennis_serve_practice", duration_min=10),
            make_activity(),
        ],
    )
    first_monday, second_monday = sorted([a["id"], b["id"]])

    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    refs = body["sessions"]
    assert [r["session_id"] for r in refs] == [first_monday, second_monday, c["id"]]
    assert len(refs) == sum(d["sessions"] for d in body["days"]) == 3
    assert [d["sessions"] for d in body["days"]] == [2, 0, 0, 1, 0, 0, 0]
    by_id = {r["session_id"]: r for r in refs}
    assert {k: v["unmapped"] for k, v in by_id.items()} == {a["id"]: 2, b["id"]: 0, c["id"]: 1}
    assert sum(r["unmapped"] for r in refs) == len(body["unmapped"]) == 3
    assert {k: v["session_rpe_load"] for k, v in by_id.items()} == {
        a["id"]: 300,
        b["id"]: None,
        c["id"]: 180,
    }
    assert {k: v["sport"] for k, v in by_id.items()} == {
        a["id"]: "tennis",
        b["id"]: "strength",
        c["id"]: "tennis",
    }
    assert {k: v["session_date"] for k, v in by_id.items()} == {
        a["id"]: iso(MONDAY),
        b["id"]: iso(MONDAY),
        c["id"]: iso(MONDAY + D(days=3)),
    }
    assert all(r["stale"] is False for r in refs) and body["stale_estimates"] == 0
    assert body["total_session_rpe_load"] == 480
    # each reference's confidence is the stored estimate's
    for ref in refs:
        estimate = api_explain(auth_client, ref["session_id"]).json()["estimate"]
        assert ref["confidence"] == estimate["confidence"]
        assert ref["session_rpe_load"] == estimate["session_rpe_load"]
    # unmapped: session order, then activity position; every code is from the fixed set
    assert [
        (u["session_id"], u["activity_position"], u["reason_code"]) for u in body["unmapped"]
    ] == [
        (a["id"], 1, "no_match"),
        (a["id"], 2, "unknown_id"),
        (c["id"], 0, "missing_quantity"),
    ]
    assert [u["reason"] for u in body["unmapped"]] == [
        "no confident knowledge-base match",
        "unknown canonical_id 'nope'",
        "missing quantity for base unit 'count'",
    ]
    assert [u["name_raw"] for u in body["unmapped"]] == ["mystery drill", "ghost drill", "serves"]
    assert {u["reason_code"] for u in body["unmapped"]} == REASON_CODES
    # regions link back too: quadriceps saw all three sessions, the squat only one
    quad = region(body, "quadriceps")
    assert quad["sessions"] == 3
    contributors = {x["canonical_id"]: x for x in quad["top_contributors"]}
    assert contributors["tennis_side_to_side_drill"]["sessions"] == 2
    assert contributors["back_squat"]["sessions"] == 1
    assert body["sport_mix"] == [
        {"sport": "tennis", "session_rpe_load": 480, "pct": 100.0},
        {"sport": "strength", "session_rpe_load": 0, "pct": 0.0},
    ]


def test_whole_body_region_carries_metabolic_load_for_a_run(
    auth_client: TestClient, kb: KnowledgeBase
) -> None:
    """A conditioning activity exposes `whole_body` through the `metabolic` load type."""
    create_on(
        auth_client,
        MONDAY,
        sport="running",
        duration_min=40,
        session_rpe=3,  # 120
        activities=[
            make_activity(
                name_raw="easy jog",
                canonical_id="easy_run",
                kind="conditioning",
                duration_min=30,
                intensity="low",
                confidence=0.9,
            )
        ],
    )
    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    # scaled = 30 min x low 0.75 x unit_scale 0.8 = 18.0; confidence = 0.9 x moderate 0.75 = 0.675
    # whole_body: metabolic 0.8 -> 14.4; calves: muscular 0.6 + impact 0.6 -> 21.6;
    # achilles tendon 0.6 -> 10.8;
    # hip_flexors 0.4, knee 0.4, quadriceps 0.4 -> 7.2 each (ties broken by region id).
    # KB 0.5.0: the old ankle_foot impact 0.6 (10.8) is shared as ankle_foot impact 0.2 -> 3.6
    # and foot impact 0.4 -> 7.2; foot also has tendon 0.4 -> 7.2, total 14.4;
    # shin: impact 0.4 + muscular 0.4 -> 14.4. foot, shin and whole_body tie at 14.4 (by id).
    assert [r["region_id"] for r in body["regions"]] == [
        "calves",
        "foot",
        "shin",
        "whole_body",
        "achilles",
        "hip_flexors",
        "knee",
        "quadriceps",
        "ankle_foot",
    ]
    assert [r["total"] for r in body["regions"]] == pytest.approx(
        [21.6, 14.4, 14.4, 14.4, 10.8, 7.2, 7.2, 7.2, 3.6]
    )
    whole_body = region(body, "whole_body")
    assert whole_body["name"] == "Whole body (systemic)"
    assert whole_body["name"] == kb.body_regions["whole_body"].name
    assert whole_body["by_load_type"] == pytest.approx({"metabolic": 14.4})
    assert whole_body["confidence"] == pytest.approx(0.675)
    assert whole_body["sessions"] == 1
    (contributor,) = whole_body["top_contributors"]
    assert contributor["canonical_id"] == "easy_run"
    assert contributor["name"] == "Easy run" == kb.activities["easy_run"].name
    assert contributor["value"] == pytest.approx(14.4)
    assert contributor["pct"] == pytest.approx(100.0)
    assert contributor["sessions"] == 1
    assert region(body, "calves")["by_load_type"] == pytest.approx(
        {"impact": 10.8, "muscular": 10.8}
    )
    assert body["sport_mix"] == [{"sport": "running", "session_rpe_load": 120, "pct": 100.0}]
    assert body["confidence"] == pytest.approx(0.675)


# --- AC2.2 under float noise: many contributors, three sports --------------------------------


def test_many_contributors_in_one_region_share_out_to_exactly_100_percent(
    auth_client: TestClient,
) -> None:
    """Nine knowledge-base activities over three sessions and three sports all load the
    quadriceps with awkward floating-point quantities; the contributor percentages, the
    load-type split and the sport mix stay consistent to float precision (AC2.2)."""
    create_on(
        auth_client,
        MONDAY,
        duration_min=90,
        session_rpe=7,  # 630
        activities=[
            make_activity(duration_min=7.3, intensity="high"),  # 7.3 x 1.3 x 1.3 = 12.337
            make_activity(
                name_raw="rallying",
                canonical_id="tennis_groundstroke_rally",
                duration_min=23.7,
                intensity="moderate",  # 23.7 x 1.0 x 1.0 = 23.7
            ),
            make_activity(
                name_raw="footwork",
                canonical_id="tennis_footwork_drill",
                duration_min=11.1,
                intensity="very_high",  # 11.1 x 1.6 x 1.2 = 21.312
            ),
        ],
    )
    create_on(
        auth_client,
        MONDAY + D(days=2),
        sport="strength",
        duration_min=50,
        session_rpe=6.5,  # 325
        activities=[
            make_activity(
                name_raw="back squat",
                canonical_id="back_squat",
                kind="strength",
                duration_min=None,
                intensity=None,
                rpe=8,  # high from the activity RPE: 3 sets x 1.3 x 3.0 = 11.7 (KB 0.7.0: sets)
                sets=3,
                reps=7,
            ),
            make_activity(
                name_raw="trap bar",
                canonical_id="trap_bar_deadlift",
                kind="strength",
                duration_min=None,
                intensity=None,  # high from the session RPE 6.5: 5 sets x 1.3 x 3.0 = 19.5
                sets=5,
                reps=3,
            ),
            make_activity(
                name_raw="split squats",
                canonical_id="bulgarian_split_squat",
                kind="strength",
                duration_min=None,
                intensity="low",  # 3 sets x 0.75 x 3.0 = 6.75
                sets=3,
                reps=9,
            ),
        ],
    )
    create_on(
        auth_client,
        MONDAY + D(days=5),
        sport="running",
        duration_min=37,
        session_rpe=4.5,  # 166.5
        activities=[
            make_activity(
                name_raw="easy run",
                canonical_id="easy_run",
                kind="conditioning",
                duration_min=37,
                intensity="low",  # 37 x 0.75 x 0.8 = 22.2
            ),
            make_activity(
                name_raw="intervals",
                canonical_id="interval_run",
                kind="conditioning",
                duration_min=12.5,
                intensity="very_high",  # 12.5 x 1.6 x 1.2 = 24.0
            ),
            make_activity(
                name_raw="sprints",
                canonical_id="flat_sprints",
                kind="conditioning",
                duration_min=None,
                intensity="very_high",  # 9 x 1.6 x 0.5 = 7.2
                count=9,
                count_unit="sprints",
            ),
        ],
    )

    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    assert body["unmapped"] == []
    assert body["total_session_rpe_load"] == pytest.approx(1121.5)

    # sport mix: 630 / 325 / 166.5 of 1121.5
    assert [(s["sport"], s["session_rpe_load"]) for s in body["sport_mix"]] == [
        ("tennis", 630),
        ("strength", 325),
        ("running", 166.5),
    ]
    assert [s["pct"] for s in body["sport_mix"]] == pytest.approx(
        [630 / 1121.5 * 100, 325 / 1121.5 * 100, 166.5 / 1121.5 * 100]
    )
    assert sum(s["pct"] for s in body["sport_mix"]) == pytest.approx(100.0, abs=1e-9)

    # quadriceps (KB 0.1.0 weights): scaled x (muscular + deceleration)
    #   footwork       21.312 x (0.6 + 0.8) = 29.8368
    #   rally          23.7   x (0.6 + 0.6) = 28.44
    #   side-to-side   12.337 x (0.8 + 1.0) = 22.2066
    #   trap_bar       19.5   x  0.8        = 15.6
    #   interval_run   24.0   x  0.6        = 14.4
    #   back_squat     11.7   x  1.0        = 11.7
    #   easy_run       22.2   x  0.4        =  8.88
    #   bulgarian       6.75  x  1.0        =  6.75
    #   flat_sprints    7.2   x  0.6        =  4.32
    #   total 142.1334; muscular 94.2068, deceleration 47.9266
    # (KB 0.7.0 measures the three lifts in sets; in reps they were 8.19, 6.075 and 4.68 and
    # the total 127.0284. Every other row is unchanged.)
    quad = region(body, "quadriceps")
    assert quad["total"] == pytest.approx(142.1334)
    assert quad["by_load_type"] == pytest.approx({"muscular": 94.2068, "deceleration": 47.9266})
    assert quad["sessions"] == 3
    expected = [
        ("tennis_footwork_drill", 29.8368),
        ("tennis_groundstroke_rally", 28.44),
        ("tennis_side_to_side_drill", 22.2066),
        ("trap_bar_deadlift", 15.6),
        ("interval_run", 14.4),
        ("back_squat", 11.7),
        ("easy_run", 8.88),
        ("bulgarian_split_squat", 6.75),
        ("flat_sprints", 4.32),
    ]
    assert [c["canonical_id"] for c in quad["top_contributors"]] == [i for i, _ in expected]
    assert [c["value"] for c in quad["top_contributors"]] == pytest.approx([v for _, v in expected])
    assert [c["pct"] for c in quad["top_contributors"]] == pytest.approx(
        [v / 142.1334 * 100 for _, v in expected]
    )
    assert all(c["sessions"] == 1 for c in quad["top_contributors"])
    assert all(c["pct"] > 0 for c in quad["top_contributors"])
    # AC2.2: 100 +- 0.1, and in fact float-noise tight; the same for every region
    assert sum(c["pct"] for c in quad["top_contributors"]) == pytest.approx(100.0, abs=1e-9)
    assert len(body["regions"]) >= 10
    for summary in body["regions"]:
        assert sum(c["pct"] for c in summary["top_contributors"]) == pytest.approx(100.0, abs=1e-9)
        assert sum(c["value"] for c in summary["top_contributors"]) == pytest.approx(
            summary["total"], rel=1e-12
        )
        assert sum(summary["by_load_type"].values()) == pytest.approx(summary["total"], rel=1e-12)


# --- EWMA and the comparison descriptors through the API (6.6, 6.7) --------------------------


def test_history_feeds_ewma_and_both_comparison_descriptors(auth_client: TestClient) -> None:
    """Every session before `start` is history: the EWMA runs from the earliest one, the
    previous-week descriptor uses start-7..start-1 and the 4-week average skips unlogged
    weeks (and ignores a fifth week back)."""
    create_on(auth_client, MONDAY, duration_min=120, session_rpe=8)  # 960
    create_on(auth_client, MONDAY + D(days=3), duration_min=60, session_rpe=5)  # 300
    create_on(auth_client, MONDAY - D(days=7), duration_min=120, session_rpe=7)  # 840, week -1
    # week -2 (start-14 .. start-8): nothing logged -> excluded from the mean
    create_on(auth_client, MONDAY - D(days=21), duration_min=100, session_rpe=7)  # 700, week -3
    create_on(auth_client, MONDAY - D(days=15), duration_min=100, session_rpe=5)  # 500, week -3
    create_on(auth_client, MONDAY - D(days=22), duration_min=160, session_rpe=9)  # 1440, week -4
    create_on(auth_client, MONDAY - D(days=29), duration_min=600, session_rpe=10)  # 6000, week -5

    body = week(auth_client, MONDAY)
    assert_week_invariants(body)
    assert body["total_session_rpe_load"] == 1260
    assert body["change_vs_previous_week_pct"] == pytest.approx(50.0)  # (1260 - 840) / 840
    # logged baseline weeks: 840, 700 + 500 = 1200, 1440 -> mean 1160; week -5 is outside
    assert body["change_vs_4_week_average_pct"] == pytest.approx((1260 - 1160) / 1160 * 100)
    assert body["change_vs_4_week_average_pct"] == pytest.approx(8.6207, rel=1e-5)
    # Engine 0.8.0 (LOAD_MODEL.md 6.6): the EWMA is fed the seven logged days in date order,
    # from start-29 (the earliest session) to start+6; the 29 days without a session are not
    # logged and are skipped. lambda_7 = 0.25:
    # 6000 -> 4860 -> 3820 -> 2990 -> 2452.5 -> 2079.375 -> 0.25 x 300 + 0.75 x 2079.375
    # = 1634.53125
    fed = [6000, 1440, 700, 500, 840, 960, 300]
    assert body["ewma_7"] == pytest.approx(1634.53125)
    assert body["ewma_7"] == pytest.approx(ewma(fed, 7)[-1])
    assert body["ewma_28"] == pytest.approx(ewma(fed, 28)[-1])
    assert body["ewma_days_fed"] == 7
    # ... which is not the week-only value (795 from 960 then 300): history changed it
    assert abs(body["ewma_7"] - 795.0) > 1
    assert abs(body["ewma_28"] - ewma([960, 300], 28)[-1]) > 1


def test_previous_week_without_sessions_gives_null_change_but_a_four_week_average(
    auth_client: TestClient,
) -> None:
    create_on(auth_client, MONDAY, duration_min=180, session_rpe=7)  # 1260
    create_on(auth_client, MONDAY - D(days=8), duration_min=100, session_rpe=5)  # 500, week -2
    body = week(auth_client, MONDAY)
    assert body["change_vs_previous_week_pct"] is None  # start-7 .. start-1 has no session
    assert body["change_vs_4_week_average_pct"] == pytest.approx((1260 - 500) / 500 * 100)

    # A previous-week session without a session-RPE load makes that week logged at 0 AU:
    # the previous-week descriptor is null (0 baseline). Engine 0.3.2 (LOAD_MODEL 6.7): a
    # logged week with a session-RPE total of 0 is missing data, not rest, so it is excluded
    # from the 4-week mean too: mean(500) = 500, (1260 - 500) / 500 x 100 = 152.
    create_on(auth_client, MONDAY - D(days=2), duration_min=60)
    body = week(auth_client, MONDAY)
    assert body["change_vs_previous_week_pct"] is None
    assert body["change_vs_4_week_average_pct"] == pytest.approx((1260 - 500) / 500 * 100)
