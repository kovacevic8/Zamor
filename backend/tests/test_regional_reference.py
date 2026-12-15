"""The regional reference (2026-12-02; docs/LOAD_MODEL.md section 6.15, docs/API.md): what a
region's level and colour are scaled against. The largest region values of the shown week and
of the logged weeks among the 4 before it; maxima of stored exposures, nothing recomputed.

Hand-computed expectations use the conftest activity (5 min side-to-side, intensity high)
against the KB: scaled = 5 x 1.3 x 1.3 = 8.45; quadriceps = 8.45 x (0.8 + 1.0) = 15.21.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.load_engine.aggregate import regional_reference
from tests.conftest import api_create_session, make_activity

WEEKLY_URL = "/api/v1/load/weekly"
EXPLAIN_URL = "/api/v1/load/sessions"
MONDAY = date(2026, 10, 5)
D = timedelta


def create_on(client: TestClient, day: date, **overrides: Any) -> dict[str, Any]:
    return api_create_session(client, session_date=day.isoformat(), **overrides)


def weekly(client: TestClient, start: date) -> dict[str, Any]:
    res = client.get(WEEKLY_URL, params={"start": start.isoformat()})
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def mapped_max(body: dict[str, Any]) -> float:
    return max((r["total"] for r in body["regions"] if r["region_id"] != "whole_body"), default=0.0)


def test_pure_function_with_no_sessions_is_all_zero() -> None:
    reference = regional_reference([], [], MONDAY)
    assert reference.weeks == 0
    assert reference.region == 0 and reference.region_day == 0 and reference.whole_body == 0
    assert reference.by_load_type == {} and reference.whole_body_by_load_type == {}


def test_empty_week_and_history(auth_client: TestClient) -> None:
    reference = weekly(auth_client, MONDAY)["regional_reference"]
    assert reference["weeks"] == 0
    assert reference["region"] == 0


def test_without_an_earlier_week_the_reference_is_this_weeks_largest_region(
    auth_client: TestClient,
) -> None:
    """No completed logged week: regions can only be compared with each other (`weeks` 0)."""
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    reference = body["regional_reference"]
    assert reference["weeks"] == 0
    assert reference["region"] == pytest.approx(mapped_max(body))
    assert reference["region"] > 0
    # one session on one day: the largest region-day is the largest region
    assert reference["region_day"] == pytest.approx(reference["region"])


def test_a_light_week_is_scaled_against_the_heavier_earlier_week(auth_client: TestClient) -> None:
    """Last week: three sessions; this week: one. This week's largest region is a third of the
    reference, so it no longer reads as the top of the scale. No exposure value changes."""
    for offset in (0, 2, 4):
        create_on(auth_client, MONDAY - D(days=7) + D(days=offset))
    create_on(auth_client, MONDAY)
    earlier = weekly(auth_client, MONDAY - D(days=7))
    body = weekly(auth_client, MONDAY)
    reference = body["regional_reference"]
    assert reference["weeks"] == 1
    assert reference["region"] == pytest.approx(mapped_max(earlier))
    assert mapped_max(body) / reference["region"] == pytest.approx(1 / 3)
    # the largest single day is one session's worth in either week
    assert reference["region_day"] == pytest.approx(mapped_max(body))
    # per load type: never above the region reference, and present for the region's load types
    assert reference["by_load_type"]
    assert all(0 < v <= reference["region"] + 1e-9 for v in reference["by_load_type"].values())


def test_this_week_sets_the_reference_when_it_is_the_larger(auth_client: TestClient) -> None:
    create_on(auth_client, MONDAY - D(days=7))
    for offset in (0, 1):
        create_on(auth_client, MONDAY + D(days=offset))
    body = weekly(auth_client, MONDAY)
    assert body["regional_reference"]["weeks"] == 1
    assert body["regional_reference"]["region"] == pytest.approx(mapped_max(body))


def test_only_the_four_weeks_before_count_and_only_logged_ones(auth_client: TestClient) -> None:
    for offset in (0, 1, 2):
        create_on(auth_client, MONDAY - D(days=35) + D(days=offset))  # 5 weeks back: too old
    create_on(auth_client, MONDAY - D(days=21))  # 3 weeks back
    create_on(auth_client, MONDAY - D(days=7))  # last week
    create_on(auth_client, MONDAY + D(days=7))  # the week after: never counts
    create_on(auth_client, MONDAY)
    body = weekly(auth_client, MONDAY)
    reference = body["regional_reference"]
    assert reference["weeks"] == 2
    assert reference["region"] == pytest.approx(mapped_max(body))


def test_whole_body_has_its_own_reference_and_never_sets_the_regions(
    auth_client: TestClient,
) -> None:
    create_on(
        auth_client,
        MONDAY,
        activities=[make_activity(name_raw="easy jog", canonical_id="easy_run", duration_min=30)],
    )
    body = weekly(auth_client, MONDAY)
    reference = body["regional_reference"]
    whole_body = next((r["total"] for r in body["regions"] if r["region_id"] == "whole_body"), 0)
    assert reference["whole_body"] == pytest.approx(whole_body)
    assert reference["region"] == pytest.approx(mapped_max(body))


def test_session_explanation_carries_its_weeks_reference(auth_client: TestClient) -> None:
    for offset in (0, 2):
        create_on(auth_client, MONDAY - D(days=7) + D(days=offset))
    created = create_on(auth_client, MONDAY + D(days=3))  # a Thursday
    res = auth_client.get(f"{EXPLAIN_URL}/{created['id']}")
    assert res.status_code == 200, res.text
    assert res.json()["regional_reference"] == weekly(auth_client, MONDAY)["regional_reference"]
    assert res.json()["regional_reference"]["weeks"] == 1


def test_the_engines_own_weekly_output_leaves_the_reference_null() -> None:
    from app.knowledge.loader import load_knowledge_base
    from app.load_engine.aggregate import weekly_summary

    kb = load_knowledge_base()
    summary = weekly_summary([], MONDAY, kb=kb, kb_version=kb.version, engine_version="x")
    assert summary.regional_reference is None
