"""`GET /load/weekly` disclosure fields (2026-12-02; docs/API.md "GET /load/weekly",
docs/LOAD_MODEL.md section 6.14; docs/research/app-data-audit.md findings B1, B3 and C1).

`sessions_without_load`, `four_week_baseline_weeks`, `four_week_logged_weeks` and
`first_session_date` say what the week's numbers rest on. They are counts and a date: no load
value changes, which the last test checks against the engine's own output.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.load_engine.aggregate import baseline_week_counts, weekly_summary
from tests.conftest import api_create_session

WEEKLY_URL = "/api/v1/load/weekly"
MONDAY = date(2026, 10, 5)
D = timedelta


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=day.isoformat(), **overrides)


def weekly(client: TestClient, start: date) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def test_empty_history_reports_zero_counts_and_no_first_date(auth_client: TestClient) -> None:
    body = weekly(auth_client, MONDAY)
    assert body["sessions_without_load"] == 0
    assert body["four_week_baseline_weeks"] == 0
    assert body["four_week_logged_weeks"] == 0
    assert body["first_session_date"] is None
    assert body["change_vs_4_week_average_pct"] is None


def test_sessions_without_duration_or_rpe_are_counted(auth_client: TestClient) -> None:
    """A session missing its duration, its RPE or both adds 0 AU and is counted as not counted;
    the total is the one complete session's."""
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)  # 300 AU
    create_on(auth_client, MONDAY + D(days=1))  # neither
    create_on(auth_client, MONDAY + D(days=2), duration_min=45)  # no RPE
    create_on(auth_client, MONDAY + D(days=2), session_rpe=6)  # no duration
    body = weekly(auth_client, MONDAY)
    assert body["sessions_without_load"] == 3
    assert body["total_session_rpe_load"] == 300
    assert body["days_logged"] == 3
    assert sum(1 for s in body["sessions"] if s["session_rpe_load"] is None) == 3


def test_baseline_week_counts_follow_the_engines_rules(auth_client: TestClient) -> None:
    """Of the 4 previous weeks: one with load, one logged without load, two empty. The weekly
    total's average rests on 1 week (logged and above 0), the region average on 2 (logged)."""
    create_on(auth_client, MONDAY - D(days=7), duration_min=60, session_rpe=7)  # 420 AU
    create_on(auth_client, MONDAY - D(days=14))  # logged, no load
    create_on(auth_client, MONDAY - D(days=35), duration_min=60, session_rpe=5)  # 5 weeks back
    create_on(auth_client, MONDAY, duration_min=60, session_rpe=5)  # 300 AU
    body = weekly(auth_client, MONDAY)
    assert body["four_week_baseline_weeks"] == 1
    assert body["four_week_logged_weeks"] == 2
    # with one qualifying week the "4-week average" is that week
    assert body["change_vs_4_week_average_pct"] == pytest.approx((300 - 420) / 420 * 100)
    assert body["change_vs_4_week_average_pct"] == body["change_vs_previous_week_pct"]


def test_four_logged_weeks_with_load_report_four(auth_client: TestClient) -> None:
    for k in range(1, 5):
        create_on(auth_client, MONDAY - D(days=7 * k), duration_min=60, session_rpe=5)
    body = weekly(auth_client, MONDAY)
    assert body["four_week_baseline_weeks"] == 4
    assert body["four_week_logged_weeks"] == 4


def test_first_session_date_is_the_earliest_session_up_to_the_week(
    auth_client: TestClient,
) -> None:
    create_on(auth_client, MONDAY - D(days=90), duration_min=30, session_rpe=4)
    create_on(auth_client, MONDAY + D(days=2), duration_min=30, session_rpe=4)
    create_on(auth_client, MONDAY + D(days=14), duration_min=30, session_rpe=4)  # later week
    assert weekly(auth_client, MONDAY)["first_session_date"] == (MONDAY - D(days=90)).isoformat()
    # a week before any session has no first date; a later session never counts
    assert weekly(auth_client, MONDAY - D(days=180))["first_session_date"] is None


def test_first_session_date_inside_the_week(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY + D(days=3), duration_min=30, session_rpe=4)
    assert weekly(auth_client, MONDAY)["first_session_date"] == (MONDAY + D(days=3)).isoformat()


def test_baseline_week_counts_without_history_is_zero() -> None:
    assert baseline_week_counts([], MONDAY) == (0, 0)


def test_the_engines_own_output_leaves_the_disclosure_fields_null() -> None:
    """They are set by the endpoint (like `previous_week`): the engine's output shape and every
    number in it are unchanged, so no stored estimate becomes stale."""
    from app.knowledge.loader import load_knowledge_base

    kb = load_knowledge_base()
    summary = weekly_summary([], MONDAY, kb=kb, kb_version=kb.version, engine_version="x")
    assert summary.sessions_without_load is None
    assert summary.four_week_baseline_weeks is None
    assert summary.four_week_logged_weeks is None
    assert summary.first_session_date is None


def test_session_refs_say_how_many_activities_were_matched(auth_client: TestClient) -> None:
    """One matched and one unmatched activity: 'N of M activities matched' is 1 of 2."""
    from tests.conftest import make_activity

    create_on(
        auth_client,
        MONDAY,
        activities=[
            make_activity(),
            make_activity(name_raw="mystery shadow drill", canonical_id=None),
        ],
    )
    (ref,) = weekly(auth_client, MONDAY)["sessions"]
    assert ref["matched_activities"] == 1
    assert ref["unmapped"] == 1
