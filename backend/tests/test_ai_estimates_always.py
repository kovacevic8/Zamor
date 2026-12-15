"""Policy `always` (owner decision of 2026-12-04, docs/LOAD_MODEL.md section 14.16): every
logged activity with a stated quantity is sent to the estimator. An activity the table knows
keeps the table's dose, unit scale and modifiers; a stored profile may move each of its levels
by at most one; a failed estimate leaves the table's numbers.

The conftest activity (5 min side-to-side, intensity high) against the knowledge base:
scaled = 5 x 1.3 x 1.3 = 8.45 AU; quadriceps = 8.45 x (muscular 0.8 + deceleration 1.0) = 15.21.
With quadriceps muscular moved from level 4 to 5: 8.45 x (1.0 + 1.0) = 16.9.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.ai_estimates import get_estimator_client
from app.core.config import get_settings
from app.db.models import AiActivityProfileRow
from app.knowledge.loader import get_knowledge_base
from app.load_engine.ai_profile import ExpectedDose
from app.load_engine.regional import INTENSITY_MULTIPLIER
from app.parser.estimator.client import (
    EstimatorClientError,
    EstimatorResponse,
    extract_activity,
    stub_cannot_estimate_payload,
    stub_test_payload,
)
from app.schemas.common import Intensity
from tests.ai_estimator_helpers import make_payload
from tests.conftest import (
    api_create_session,
    api_explain,
    api_patch_activity,
    api_recompute,
    make_activity,
)

TABLE_ID = "tennis_side_to_side_drill"
QUADS_MUSCULAR = ("quadriceps", "muscular")


class TableEstimator:
    """Answers a table activity with the table's own levels plus `moves` (cell -> level), and
    any other activity with the stub's test profile."""

    model = "test-estimator"
    effort = "medium"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.moves: dict[tuple[str, str], int] = {}
        self.mode = "table"

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        sent = extract_activity(user)
        self.calls.append(sent)
        if self.mode == "error":
            raise EstimatorClientError("timeout")
        if self.mode == "refuse":
            return EstimatorResponse(payload=stub_cannot_estimate_payload(user))
        table_id = sent.get("table_id")
        if table_id is None:
            return EstimatorResponse(payload=stub_test_payload(user))
        definition = get_knowledge_base().activities[table_id]
        cells = {
            (region, load_type): round(weight * 5)
            for region, weights in definition.regions.items()
            for load_type, weight in weights.items()
        }
        cells.update(self.moves)
        intensity = Intensity(sent["intensity"])
        dose = ExpectedDose(
            base_unit=sent["base_unit"],
            base_units=float(sent["base_units"]),
            intensity=intensity,
            intensity_multiplier=INTENSITY_MULTIPLIER[intensity],
        )
        anchor = "none" if self.mode == "wrong_anchor" else table_id
        fit = "none" if self.mode == "wrong_anchor" else "exact"
        return EstimatorResponse(
            payload=make_payload(cells, dose=dose, anchor_id=anchor, anchor_fit=fit)
        )


@pytest.fixture()
def always(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "always")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("AI_ESTIMATE_POLICY")
    get_settings.cache_clear()


@pytest.fixture()
def estimator(fastapi_app: FastAPI) -> TableEstimator:
    double = TableEstimator()
    fastapi_app.dependency_overrides[get_estimator_client] = lambda: double
    return double


def create(client: TestClient, activities: list[dict[str, Any]], **kwargs: Any) -> str:
    return str(api_create_session(client, activities=activities, **kwargs)["id"])


def explanation(client: TestClient, session_id: str) -> dict[str, Any]:
    res = api_explain(client, session_id)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def region_totals(body: dict[str, Any]) -> dict[str, float]:
    totals: dict[str, float] = body["estimate"]["regional"]["region_totals"]
    return totals


def table_numbers(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """The same session computed with the policy off."""
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "off")
    get_settings.cache_clear()
    body = explanation(client, create(client, [make_activity()], session_date="2026-09-01"))
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "always")
    get_settings.cache_clear()
    return body


def test_a_confirming_profile_changes_no_number(
    always: None,
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    db_session: Session,
    estimator: TableEstimator,
) -> None:
    session_id = create(auth_client, [make_activity()])
    assert len(estimator.calls) == 3
    assert estimator.calls[0]["table_id"] == TABLE_ID
    body = explanation(auth_client, session_id)
    activity = body["activities"][0]
    assert activity["estimate_state"] == "table"
    adjustment = activity["factors"]["ai_adjustment"]
    assert adjustment["changed"] == []
    assert adjustment["sample_count"] == 3
    baseline = table_numbers(auth_client, monkeypatch)
    assert region_totals(body) == region_totals(baseline)
    assert body["estimate"]["confidence"] == baseline["estimate"]["confidence"]
    assert body["estimate"]["source"] == "reported"
    assert body["estimate"]["estimator_version"] is not None
    assert body["estimate"]["regional"]["unmapped"] == []
    assert body["estimate"]["regional"]["ai_estimates"] == []


def test_a_level_moved_by_one_changes_only_that_cell(
    always: None,
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    estimator: TableEstimator,
) -> None:
    estimator.moves = {QUADS_MUSCULAR: 5}
    session_id = create(auth_client, [make_activity()])
    body = explanation(auth_client, session_id)
    baseline = table_numbers(auth_client, monkeypatch)
    totals, before = region_totals(body), region_totals(baseline)
    assert before["quadriceps"] == pytest.approx(15.21)
    assert totals["quadriceps"] == pytest.approx(16.9)
    assert {k: v for k, v in totals.items() if k != "quadriceps"} == pytest.approx(
        {k: v for k, v in before.items() if k != "quadriceps"}
    )
    factors = body["activities"][0]["factors"]
    assert factors["ai_adjustment"]["changed"] == [
        {"region_id": "quadriceps", "load_type": "muscular", "table_level": 4, "level": 5}
    ]
    # The table's dose and unit scale are kept.
    assert factors["scaled_units"] == pytest.approx(8.45)
    assert factors["unit_scale"] == baseline["activities"][0]["factors"]["unit_scale"]
    # A moved level lowers confidence and makes the source `ai_estimated`.
    assert body["estimate"]["confidence"] < baseline["estimate"]["confidence"]
    assert body["estimate"]["source"] == "ai_estimated"
    assert "at most one" in body["formula"]


def test_a_move_of_two_levels_is_bounded_to_one(
    always: None, auth_client: TestClient, db_session: Session, estimator: TableEstimator
) -> None:
    estimator.moves = {QUADS_MUSCULAR: 2}  # the table says 4
    session_id = create(auth_client, [make_activity()])
    changed = explanation(auth_client, session_id)["activities"][0]["factors"]["ai_adjustment"][
        "changed"
    ]
    assert changed == [
        {"region_id": "quadriceps", "load_type": "muscular", "table_level": 4, "level": 3}
    ]
    row = db_session.scalar(select(AiActivityProfileRow))
    assert row is not None
    assert any(event["check"] == "anchor_bound" for event in row.checks)


def test_another_anchor_is_overridden_by_the_table_entry(
    always: None, auth_client: TestClient, db_session: Session, estimator: TableEstimator
) -> None:
    estimator.mode = "wrong_anchor"
    session_id = create(auth_client, [make_activity()])
    row = db_session.scalar(select(AiActivityProfileRow))
    assert row is not None and row.profile is not None
    assert row.profile["anchor_id"] == TABLE_ID
    assert row.profile["anchor_fit"] == "exact"
    assert any(event["code"] == "anchor_forced" for event in row.checks)
    adjustment = explanation(auth_client, session_id)["activities"][0]["factors"]["ai_adjustment"]
    assert adjustment["changed"] == []


@pytest.mark.parametrize("mode", ["error", "refuse"])
def test_a_failed_estimate_leaves_the_table_numbers(
    always: None,
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    db_session: Session,
    estimator: TableEstimator,
    mode: str,
) -> None:
    estimator.mode = mode
    session_id = create(auth_client, [make_activity()])
    row = db_session.scalar(select(AiActivityProfileRow))
    assert row is not None
    assert row.status == "failed"
    body = explanation(auth_client, session_id)
    baseline = table_numbers(auth_client, monkeypatch)
    assert body["activities"][0]["estimate_state"] == "table"
    assert body["activities"][0]["factors"]["ai_adjustment"] is None
    assert region_totals(body) == region_totals(baseline)
    assert body["estimate"]["regional"]["unmapped"] == []
    assert body["estimate"]["estimator_version"] is None


def test_minutes_rescale_without_a_call_and_new_sets_ask_again(
    always: None, auth_client: TestClient, estimator: TableEstimator
) -> None:
    estimator.moves = {QUADS_MUSCULAR: 5}
    session_id = create(auth_client, [make_activity()])
    calls = len(estimator.calls)
    assert api_patch_activity(auth_client, session_id, 0, {"duration_min": 10}).status_code == 200
    assert len(estimator.calls) == calls
    body = explanation(auth_client, session_id)
    assert region_totals(body)["quadriceps"] == pytest.approx(33.8)
    assert body["activities"][0]["factors"]["ai_adjustment"]["changed"]


def test_unknown_and_table_activities_are_both_estimated(
    always: None, auth_client: TestClient, db_session: Session, estimator: TableEstimator
) -> None:
    unknown = make_activity(name_raw="sled pushes", canonical_id=None, kind="strength",
                            duration_min=10, intensity="moderate")  # fmt: skip
    session_id = create(auth_client, [make_activity(), unknown])
    assert len(estimator.calls) == 6
    rows = explanation(auth_client, session_id)["activities"]
    assert rows[0]["estimate_state"] == "table"
    assert rows[0]["factors"]["ai_adjustment"] is not None
    assert rows[1]["estimate_state"] == "ai_estimated"
    assert db_session.scalars(select(AiActivityProfileRow)).all().__len__() == 2


def test_a_table_activity_without_its_quantity_is_not_sent(
    always: None, auth_client: TestClient, estimator: TableEstimator
) -> None:
    session_id = create(auth_client, [make_activity(duration_min=None)])
    assert estimator.calls == []
    row = explanation(auth_client, session_id)["activities"][0]
    assert row["not_estimated_reason"] == "missing_quantity"


def test_recompute_requests_estimates_for_past_table_activities(
    monkeypatch: pytest.MonkeyPatch, auth_client: TestClient, estimator: TableEstimator
) -> None:
    session_id = create(auth_client, [make_activity()])
    assert estimator.calls == []
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "always")
    get_settings.cache_clear()
    try:
        res = api_recompute(auth_client).json()
        assert res["ai_estimates_scheduled"] == 1
        assert len(estimator.calls) == 3
        factors = explanation(auth_client, session_id)["activities"][0]["factors"]
        assert factors["ai_adjustment"] is not None
        again = api_recompute(auth_client).json()
        assert again["recomputed"] == 0
        assert len(estimator.calls) == 3
    finally:
        monkeypatch.delenv("AI_ESTIMATE_POLICY")
        get_settings.cache_clear()


def test_unmatched_policy_never_sends_a_table_activity(
    monkeypatch: pytest.MonkeyPatch, auth_client: TestClient, estimator: TableEstimator
) -> None:
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "unmatched")
    get_settings.cache_clear()
    try:
        session_id = create(auth_client, [make_activity()])
        assert estimator.calls == []
        factors = explanation(auth_client, session_id)["activities"][0]["factors"]
        assert factors["ai_adjustment"] is None
    finally:
        monkeypatch.delenv("AI_ESTIMATE_POLICY")
        get_settings.cache_clear()
