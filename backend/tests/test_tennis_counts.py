"""Weekly tennis counts (2026-12-02; docs/LOAD_MODEL.md section 9.4, docs/API.md "GET
/load/weekly"): sets from the stated match scores, match minutes, and a labelled sets-based
serve estimate that a stated count always overrides. Counts only: no AU, no limit.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.load_engine.tennis_counts import (
    SERVES_FROM_SETS_CONFIDENCE,
    SERVES_PER_SET_ESTIMATE,
    TennisSession,
    estimated_match_serves,
    match_serves_stated,
    sets_in_score,
    weekly_tennis_counts,
)
from app.schemas.parsed_session import ParsedActivity
from tests.conftest import api_create_session, make_activity, make_create_payload

WEEKLY_URL = "/api/v1/load/weekly"
MONDAY = date(2026, 10, 5)
D = timedelta
LATER = datetime(2026, 10, 20, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def later(fastapi_app: FastAPI) -> None:
    fastapi_app.dependency_overrides[get_now] = lambda: LATER


def activity(**overrides: Any) -> ParsedActivity:
    return ParsedActivity.model_validate(make_activity(**overrides))


def match_activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "match",
        "canonical_id": "tennis_match",
        "kind": "match",
        "duration_min": 90,
        "intensity": None,
    }
    return make_activity(**{**base, **overrides})


SERVE_PRACTICE: dict[str, Any] = {
    "name_raw": "serves",
    "canonical_id": "tennis_serve_practice",
    "kind": "sport_drill",
    "duration_min": None,
    "count": 60,
    "count_unit": "serves",
}


def weekly(client: TestClient, start: date) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


# --- pure functions ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ("6-4 7-6(5)", 2),
        ("6-4 3-6 7-5", 3),
        ("6-4 2-1 ret", 2),  # the set that was stopped was started
        ("6-4 6-7(8) 7-6(5) 3-6 10-8", 5),
        ("ret", 0),
        ("w/o", 0),
        ("", 0),
        (None, 0),
    ],
)
def test_sets_in_score(score: str | None, expected: int) -> None:
    assert sets_in_score(score) == expected


def test_a_stated_serve_count_always_wins_over_the_estimate() -> None:
    assert SERVES_PER_SET_ESTIMATE == 40
    assert estimated_match_serves(3, 0) == 120
    assert estimated_match_serves(3, 95) == 0  # stated: no estimate
    assert estimated_match_serves(0, 0) == 0  # no sets: nothing to estimate from


def test_match_serves_stated_reads_only_match_activities_with_a_serve_unit() -> None:
    activities = [
        activity(**match_activity(count=95, count_unit="serves")),
        activity(**match_activity(count=20, count_unit="games")),  # not serves
        activity(**SERVE_PRACTICE),
    ]
    assert match_serves_stated(activities) == 95


def test_weekly_counts_of_an_empty_week_are_zero() -> None:
    counts = weekly_tennis_counts([], None)
    assert counts.sets == 0
    assert counts.matches == 0
    assert counts.match_minutes == 0
    assert counts.match_minutes_source is None
    assert counts.serves_estimated_from_sets == 0
    assert counts.serves_estimate_confidence is None
    assert counts.serves_estimate_source is None
    assert counts.previous_week_sets is None
    assert counts.previous_week_match_minutes is None


def test_weekly_counts_add_sets_and_minutes_and_estimate_only_where_nothing_was_stated() -> None:
    week = [
        # 3 sets, 110 minutes, no serve count: estimated 120
        TennisSession([activity(**match_activity(duration_min=110))], ["6-4 3-6 7-5"]),
        # 2 sets with a stated count: no estimate for this session
        TennisSession(
            [activity(**match_activity(duration_min=70, count=88, count_unit="serves"))],
            ["6-2 6-3"],
        ),
        # a match without a score and without a duration: counted as such, nothing guessed
        TennisSession(
            [activity(**match_activity(duration_min=None, count=5, count_unit="games"))], [None]
        ),
        # serve practice is not a match: no sets, no match minutes
        TennisSession([activity(**SERVE_PRACTICE)], []),
    ]
    previous = [TennisSession([activity(**match_activity(duration_min=45))], ["6-0 6-0", "w/o"])]
    counts = weekly_tennis_counts(week, previous)
    assert counts.sets == 5
    assert counts.matches == 3
    assert counts.matches_without_score == 1
    assert counts.match_minutes == 180
    assert counts.match_activities_without_minutes == 1
    assert counts.match_minutes_source == "reported"
    assert counts.serves_estimated_from_sets == 120
    assert counts.sets_behind_serve_estimate == 3
    assert counts.serves_per_set_assumed == 40
    assert counts.serves_estimate_confidence == SERVES_FROM_SETS_CONFIDENCE
    assert counts.serves_estimate_source == "reported"
    assert counts.serves_estimate_label == "Estimated"
    assert counts.label == "Reported"
    assert counts.previous_week_sets == 2
    assert counts.previous_week_match_minutes == 45


# --- GET /load/weekly ---------------------------------------------------------------------------


def create_match_session(client: TestClient, day: date, score: str | None, **act: Any) -> None:
    match: dict[str, Any] = {"result": "won"}
    if score is not None:
        match["score"] = score
    payload = make_create_payload(
        activities=[match_activity(**act)],
        session_date=day.isoformat(),
        duration_min=act.get("duration_min") or 90,
        session_rpe=6,
    )
    payload["extras"] = {"matches": [match]}
    res = client.post("/api/v1/sessions", json=payload)
    assert res.status_code == 201, res.text


def test_weekly_carries_the_tennis_counts_and_leaves_stated_serves_alone(
    auth_client: TestClient,
) -> None:
    create_match_session(auth_client, MONDAY - D(days=7), "6-1 6-1", duration_min=50)
    create_match_session(auth_client, MONDAY, "6-4 3-6 7-5", duration_min=110)
    create_match_session(
        auth_client, MONDAY + D(days=2), "6-2 6-3", duration_min=70, count=88, count_unit="serves"
    )
    body = weekly(auth_client, MONDAY)
    tennis = body["tennis"]
    assert tennis["sets"] == 5
    assert tennis["matches"] == 2
    assert tennis["matches_without_score"] == 0
    assert tennis["match_minutes"] == 180
    assert tennis["serves_estimated_from_sets"] == 120
    assert tennis["sets_behind_serve_estimate"] == 3
    assert tennis["serves_per_set_assumed"] == 40
    assert tennis["previous_week_sets"] == 2
    assert tennis["previous_week_match_minutes"] == 50
    # the stated total is the athlete's count only: the estimate is never added into it
    assert body["serves"]["total"] == 88
    assert body["serves"]["label"] == "Reported"


def test_weekly_without_tennis_reports_zeros_and_no_previous_week(auth_client: TestClient) -> None:
    api_create_session(auth_client, session_date=MONDAY.isoformat(), duration_min=30, session_rpe=4)
    tennis = weekly(auth_client, MONDAY)["tennis"]
    assert tennis["sets"] == 0
    assert tennis["match_minutes"] == 0
    assert tennis["serves_estimated_from_sets"] == 0
    assert tennis["serves_estimate_confidence"] is None
    assert tennis["previous_week_sets"] is None


# --- games played (2026-12-04, migration 0030) --------------------------------------------------


def test_games_played_sums_the_entered_numbers_and_counts_matches_without_one() -> None:
    week = [
        TennisSession(
            [activity(**match_activity(duration_min=110))], ["6-4 3-6 7-5", "6-0 6-0"], [31, None]
        ),
        # A walkover the athlete entered as 0 games is an entered number, not a missing one.
        TennisSession([activity(**match_activity(duration_min=20))], ["w/o"], [0]),
        # The older two-argument form: nothing entered for its match.
        TennisSession([activity(**match_activity(duration_min=60))], ["6-2 6-2"]),
    ]
    previous = [TennisSession([activity(**match_activity(duration_min=45))], ["6-0 6-0"], [12])]
    counts = weekly_tennis_counts(week, previous)
    assert counts.matches == 4
    assert counts.games_played == 31  # 31 + 0; never 31 + (6+0+6+0) + (6+2+6+2) from scores
    assert counts.matches_without_games == 2
    assert counts.previous_week_games_played == 12
    # Sets are still read from the scores, untouched by the games.
    assert counts.sets == 3 + 2 + 0 + 2

    alone = weekly_tennis_counts(week, None)
    assert alone.previous_week_games_played is None
    empty = weekly_tennis_counts([], [])
    assert (empty.games_played, empty.matches_without_games) == (0, 0)


def test_weekly_carries_the_games_the_athlete_entered(auth_client: TestClient) -> None:
    create_match_session(auth_client, MONDAY - D(days=7), "6-1 6-1", duration_min=50)
    create_match_session(auth_client, MONDAY, "6-4 3-6 7-5", duration_min=110)
    create_match_session(auth_client, MONDAY + D(days=2), "6-2 6-3", duration_min=70)
    tennis = weekly(auth_client, MONDAY)["tennis"]
    # Nothing entered yet: zero, with both matches of the week counted as without games.
    assert (tennis["games_played"], tennis["matches_without_games"]) == (0, 2)
    assert tennis["previous_week_games_played"] == 0

    sessions = auth_client.get("/api/v1/sessions", params={"limit": 10}).json()["items"]
    by_date = {item["session_date"]: item["id"] for item in sessions}
    for day, games in ((MONDAY - D(days=7), 14), (MONDAY, 31)):
        detail = auth_client.get(f"/api/v1/sessions/{by_date[day.isoformat()]}").json()
        res = auth_client.patch(
            f"/api/v1/matches/{detail['matches'][0]['id']}", json={"games_played": games}
        )
        assert res.status_code == 200, res.text
    tennis = weekly(auth_client, MONDAY)["tennis"]
    assert (tennis["games_played"], tennis["matches_without_games"]) == (31, 1)
    assert tennis["previous_week_games_played"] == 14
    assert tennis["sets"] == 5  # unchanged by the games


def test_the_engines_own_output_has_no_tennis_counts() -> None:
    from app.knowledge.loader import load_knowledge_base
    from app.load_engine.aggregate import weekly_summary

    kb = load_knowledge_base()
    summary = weekly_summary([], MONDAY, kb=kb, kb_version=kb.version, engine_version="x")
    assert summary.tennis is None
