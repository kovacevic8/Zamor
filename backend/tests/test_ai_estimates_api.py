"""The AI load estimator end to end through the API and the profile store (ADR 0003,
docs/research/ai-load-rules-proposal.md section 10, decisions D1 to D11).

No test here touches the network: the estimator client is a local double that answers with the
stub's deterministic test profile (`whole_body` metabolic level 2, `trunk_obliques` muscular
level 1, unit-scale class `low`). Hand-computed expectations for 10 minutes at moderate
intensity: scaled = 10 x 1.0 x 0.6 = 6.0 AU; whole_body = 6.0 x 2/5 = 2.4; trunk_obliques =
6.0 x 1/5 = 1.2.
"""

import json
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.ai_estimates import build_estimator_client, get_estimator_client
from app.core.config import Settings, get_settings
from app.db.base import utcnow
from app.db.models import AiActivityProfileRow, LoadEstimateRow
from app.knowledge.models import KnowledgeBase
from app.parser.estimator.client import (
    EstimatorClientError,
    EstimatorResponse,
    StubEstimatorClient,
    UnavailableEstimatorClient,
    extract_activity,
    stub_cannot_estimate_payload,
    stub_test_payload,
)
from app.services import ai_estimates
from app.services import load as load_service
from tests.conftest import (
    api_create_session,
    api_explain,
    api_patch_activity,
    api_patch_session,
    api_recompute,
    api_weekly,
    athlete_id_of,
    make_activity,
)

MONDAY = "2026-10-05"
SESSION_DATE = "2026-10-06"
SECRET_NOTE = "XYZZY-7371 pickled kumquat"


class RecordingEstimator:
    """Answers every call with the stub's test profile for the activity it was sent; a test can
    switch it to refuse, to fail, or to answer with inconsistent arithmetic."""

    model = "test-estimator"
    effort = "medium"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.mode = "profile"

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        self.calls.append({"system": system, "user": user})
        if self.mode == "error":
            raise EstimatorClientError("timeout")
        if self.mode == "refuse":
            return EstimatorResponse(payload=stub_cannot_estimate_payload(user))
        payload = stub_test_payload(user)
        if self.mode == "bad_arithmetic":
            for item in payload["model_values"]:
                item["value"] = item["value"] * 3 + 1
        if self.mode == "no_region":
            payload["regions"] = []
            payload["model_values"] = []
            payload["ranked_regions"] = []
        return EstimatorResponse(payload=payload, usage={"input_tokens": 10, "output_tokens": 5})


@pytest.fixture()
def policy_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "unmatched")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("AI_ESTIMATE_POLICY")
    get_settings.cache_clear()


@pytest.fixture()
def estimator(fastapi_app: FastAPI) -> RecordingEstimator:
    double = RecordingEstimator()
    fastapi_app.dependency_overrides[get_estimator_client] = lambda: double
    return double


def unknown_activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "sled pushes",
        "canonical_id": None,
        "kind": "strength",
        "duration_min": 10,
        "intensity": "moderate",
        "confidence": 0.8,
    }
    base.update(overrides)
    return base


def create(client: TestClient, activities: list[dict[str, Any]], **overrides: Any) -> str:
    body = api_create_session(
        client,
        activities=activities,
        session_date=overrides.pop("session_date", SESSION_DATE),
        **overrides,
    )
    return str(body["id"])


def profiles(db: Session) -> list[AiActivityProfileRow]:
    db.expire_all()
    return list(db.scalars(select(AiActivityProfileRow).order_by(AiActivityProfileRow.created_at)))


def explanation(client: TestClient, session_id: str) -> dict[str, Any]:
    res = api_explain(client, session_id)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def exposure_values(body: dict[str, Any]) -> dict[tuple[str, str], float]:
    return {
        (e["region_id"], e["load_type"]): e["value"]
        for e in body["estimate"]["regional"]["exposures"]
    }


# --- policy off (the default) ----------------------------------------------------------------


def test_policy_off_makes_no_call_and_stores_nothing(
    auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [make_activity(), unknown_activity()])
    body = explanation(auth_client, session_id)
    assert estimator.calls == []
    assert profiles(db_session) == []
    regional = body["estimate"]["regional"]
    assert regional["ai_estimates"] == []
    assert [u["reason_code"] for u in regional["unmapped"]] == ["no_match"]
    assert regional["unmapped"][0]["ai_state"] is None
    assert body["activities"][1]["estimate_state"] == "not_estimated"
    assert body["activities"][1]["not_estimated_reason"] == "no_match"
    assert body["estimate"]["estimator_version"] is None
    res = api_recompute(auth_client, force=True)
    assert res.json()["ai_estimates_scheduled"] == 0
    assert estimator.calls == []


def test_policy_value_is_normalised_and_unknown_values_are_rejected() -> None:
    assert Settings(ai_estimate_policy=" Always ").ai_estimate_policy == "always"  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Settings(ai_estimate_policy="everything")  # type: ignore[arg-type]


# --- policy unmatched: the happy path --------------------------------------------------------


def test_unmatched_activity_gets_a_checked_estimate_after_the_response(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [make_activity(), unknown_activity()])
    # Three samples, no extra ones (they agree), one stored profile.
    assert len(estimator.calls) == 3
    [row] = profiles(db_session)
    assert row.status == "ready"
    assert row.calls == 3
    assert row.model == get_settings().estimator_model
    assert len(row.samples) == 3

    body = explanation(auth_client, session_id)
    ai_row = body["activities"][1]
    values = {(e["region_id"], e["load_type"]): e["value"] for e in ai_row["exposures"]}
    assert values == pytest.approx(
        {("whole_body", "metabolic"): 2.4, ("trunk_obliques", "muscular"): 1.2}
    )
    assert ai_row["estimate_state"] == "ai_estimated"
    assert ai_row["ai"]["source"] == "ai_estimated"
    assert ai_row["ai"]["sample_count"] == 3
    assert ai_row["ai"]["scaled_units"] == pytest.approx(6.0)
    assert 0.0 < ai_row["ai"]["confidence"] <= 0.4  # never above the analogy evidence level
    assert body["activities"][0]["estimate_state"] == "table"
    estimate = body["estimate"]
    assert estimate["source"] == "ai_estimated"
    assert estimate["estimator_version"] == ai_estimates.estimator_version()
    assert estimate["estimator_model"] == get_settings().estimator_model
    assert estimate["regional"]["unmapped"] == []
    assert estimate["stale"] is False
    assert "level / 5" in body["formula"]


def test_table_activity_values_do_not_change_when_an_ai_estimate_attaches(
    policy_on: None, auth_client: TestClient, estimator: RecordingEstimator
) -> None:
    alone = create(auth_client, [make_activity()])
    both = create(auth_client, [make_activity(), unknown_activity()], session_date="2026-10-07")
    table_only = exposure_values(explanation(auth_client, alone))
    table_rows = {
        (e["region_id"], e["load_type"]): e["value"]
        for e in explanation(auth_client, both)["activities"][0]["exposures"]
    }
    assert table_rows == pytest.approx(table_only)


def test_only_the_activity_descriptor_is_sent(
    policy_on: None, auth_client: TestClient, estimator: RecordingEstimator
) -> None:
    create(
        auth_client,
        [unknown_activity()],
        notes=SECRET_NOTE,
        original_text=f"10 min sled pushes {SECRET_NOTE}",
    )
    assert estimator.calls
    athlete_id = athlete_id_of(auth_client)
    for call in estimator.calls:
        text = call["system"] + call["user"]
        assert SECRET_NOTE not in text
        assert athlete_id not in text
        assert "Ana" not in text
        assert "ana@example.com" not in text
        assert SESSION_DATE not in text
        sent = extract_activity(call["user"])
        assert sent["name"] == "sled pushes"
        assert set(sent) <= {
            "name", "sport", "kind", "base_unit", "base_units", "minutes", "sets", "reps",
            "count", "count_unit", "effort_rpe", "intensity", "intensity_source",
        }  # fmt: skip


def test_same_activity_again_reuses_the_stored_profile(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    first = create(auth_client, [unknown_activity()])
    calls = len(estimator.calls)
    second = create(
        auth_client, [unknown_activity(name_raw="  Sled   PUSHES ")], session_date="2026-10-08"
    )
    assert len(estimator.calls) == calls  # no new call: stored and reused (D5)
    assert len(profiles(db_session)) == 1
    assert exposure_values(explanation(auth_client, first)) == pytest.approx(
        exposure_values(explanation(auth_client, second))
    )


def test_editing_minutes_rescales_in_the_program_without_a_new_call(
    policy_on: None, auth_client: TestClient, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [unknown_activity()])
    calls = len(estimator.calls)
    res = api_patch_activity(auth_client, session_id, 0, {"duration_min": 20})
    assert res.status_code == 200, res.text
    assert len(estimator.calls) == calls
    values = exposure_values(explanation(auth_client, session_id))
    assert values[("whole_body", "metabolic")] == pytest.approx(4.8)
    assert values[("trunk_obliques", "muscular")] == pytest.approx(2.4)


def test_weekly_names_ai_contributors_generically(
    policy_on: None, auth_client: TestClient, estimator: RecordingEstimator
) -> None:
    create(auth_client, [make_activity(), unknown_activity(name_raw=f"sled {SECRET_NOTE}")])
    res = api_weekly(auth_client, MONDAY)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["sessions"][0]["ai_estimated_activities"] == 1
    assert body["source"] == "ai_estimated"
    ai_contributors = [
        c
        for region in body["regions"]
        for c in region["top_contributors"]
        if c["provenance"] == "ai"
    ]
    assert ai_contributors
    for contributor in ai_contributors:
        assert contributor["canonical_id"].startswith("ai:")
        assert SECRET_NOTE not in json.dumps(contributor)
    assert body["unmapped"] == []


# --- nothing is invented, failures leave the activity not estimated --------------------------


def test_no_stated_quantity_means_no_call(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [unknown_activity(kind="other", duration_min=None)])
    assert estimator.calls == []
    assert profiles(db_session) == []
    row = explanation(auth_client, session_id)["activities"][0]
    assert row["estimate_state"] == "not_estimated"
    assert row["not_estimated_reason"] == "missing_quantity"


def test_known_activity_without_quantity_is_never_sent_to_the_estimator(
    policy_on: None, auth_client: TestClient, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [make_activity(duration_min=None)])
    assert estimator.calls == []
    row = explanation(auth_client, session_id)["activities"][0]
    assert row["estimate_state"] == "not_estimated"
    assert row["not_estimated_reason"] == "missing_quantity"


@pytest.mark.parametrize(
    ("mode", "status", "reason", "calls"),
    [
        ("error", "failed", "provider_failed", 6),
        ("no_region", "failed", "check_failed", 6),
        ("refuse", "cannot_estimate", "cannot_estimate", 3),
    ],
)
def test_failed_estimate_leaves_the_activity_not_estimated(
    policy_on: None,
    auth_client: TestClient,
    db_session: Session,
    estimator: RecordingEstimator,
    mode: str,
    status: str,
    reason: str,
    calls: int,
) -> None:
    estimator.mode = mode
    session_id = create(auth_client, [make_activity(), unknown_activity()])
    assert len(estimator.calls) == calls
    [row] = profiles(db_session)
    assert row.status == status
    assert row.profile is None
    body = explanation(auth_client, session_id)
    assert body["activities"][1]["estimate_state"] == "not_estimated"
    assert body["activities"][1]["not_estimated_reason"] == reason
    assert body["activities"][1]["exposures"] == []
    assert body["activities"][0]["estimate_state"] == "table"
    assert body["estimate"]["estimator_version"] is None
    assert body["estimate"]["source"] == "reported"


def test_model_numbers_are_never_stored_as_the_estimate(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    """D1: the model's own (wrong) numbers are recorded as mismatches; the stored values are
    the engine's."""
    estimator.mode = "bad_arithmetic"
    session_id = create(auth_client, [unknown_activity()])
    [row] = profiles(db_session)
    assert row.status == "ready"
    assert any(event["check"] == "arithmetic" for event in row.checks)
    body = explanation(auth_client, session_id)
    values = exposure_values(body)
    assert values[("whole_body", "metabolic")] == pytest.approx(2.4)
    assert body["activities"][0]["ai"]["arithmetic_mismatches"] > 0
    stored = db_session.scalar(select(LoadEstimateRow))
    assert stored is not None
    assert "model_values" not in json.dumps(stored.regional)


def test_failed_estimate_is_not_retried_before_the_wait_is_over(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    estimator.mode = "error"
    session_id = create(auth_client, [unknown_activity()])
    calls = len(estimator.calls)
    estimator.mode = "profile"
    assert api_patch_session(auth_client, session_id, {"session_rpe": 5}).status_code == 200
    assert len(estimator.calls) == calls
    # Once the wait is over, the next write schedules it again.
    [row] = profiles(db_session)
    row.requested_at = utcnow() - timedelta(
        seconds=get_settings().estimator_retry_after_seconds + 5
    )
    db_session.commit()
    assert api_patch_session(auth_client, session_id, {"session_rpe": 6}).status_code == 200
    assert len(estimator.calls) == calls + 3
    assert explanation(auth_client, session_id)["activities"][0]["estimate_state"] == "ai_estimated"


# --- daily cap -------------------------------------------------------------------------------


def test_daily_cap_defers_estimates(
    policy_on: None,
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    db_session: Session,
    estimator: RecordingEstimator,
) -> None:
    monkeypatch.setenv("ESTIMATOR_DAILY_CALL_CAP", "5")  # one estimate (3 + 2) fits, not two
    get_settings.cache_clear()
    session_id = create(
        auth_client,
        [unknown_activity(), unknown_activity(name_raw="tyre flips")],
    )
    assert len(estimator.calls) == 3
    assert len(profiles(db_session)) == 1
    rows = explanation(auth_client, session_id)["activities"]
    assert rows[0]["estimate_state"] == "ai_estimated"
    assert rows[1]["estimate_state"] == "not_estimated"
    assert rows[1]["not_estimated_reason"] == "daily_cap"
    res = api_recompute(auth_client)
    assert res.json()["ai_estimates_scheduled"] == 0
    assert res.json()["ai_estimates_deferred"] == 1
    assert len(estimator.calls) == 3


# --- recompute (D4) and the stale rule -------------------------------------------------------


def test_recompute_estimates_past_sessions_when_the_policy_is_switched_on(
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    db_session: Session,
    estimator: RecordingEstimator,
) -> None:
    older = create(auth_client, [unknown_activity()], session_date="2026-09-01")
    newer = create(auth_client, [unknown_activity(name_raw="tyre flips")])
    assert estimator.calls == []
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "unmatched")
    get_settings.cache_clear()
    try:
        # A read never schedules or calls.
        assert explanation(auth_client, newer)["activities"][0]["estimate_state"] == "not_estimated"
        assert estimator.calls == []
        res = api_recompute(auth_client)
        assert res.status_code == 200, res.text
        assert res.json()["ai_estimates_scheduled"] == 2
        assert res.json()["recomputed"] == 2
        assert len(estimator.calls) == 6
        for session_id in (older, newer):
            row = explanation(auth_client, session_id)["activities"][0]
            assert row["estimate_state"] == "ai_estimated"
        # Most recent session first.
        first_sent = extract_activity(estimator.calls[0]["user"])
        assert first_sent["name"] == "tyre flips"
        # A second Recompute finds nothing left to do.
        again = api_recompute(auth_client).json()
        assert again["recomputed"] == 0
        assert again["ai_estimates_scheduled"] == 0
        assert len(estimator.calls) == 6
    finally:
        monkeypatch.delenv("AI_ESTIMATE_POLICY")
        get_settings.cache_clear()


def test_switching_the_policy_off_marks_ai_rows_stale_and_recompute_removes_ai_parts(
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    estimator: RecordingEstimator,
) -> None:
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "unmatched")
    get_settings.cache_clear()
    with_ai = create(auth_client, [make_activity(), unknown_activity()])
    table_only = create(auth_client, [make_activity()], session_date="2026-10-07")
    assert explanation(auth_client, with_ai)["estimate"]["stale"] is False
    monkeypatch.delenv("AI_ESTIMATE_POLICY")
    get_settings.cache_clear()

    assert explanation(auth_client, with_ai)["estimate"]["stale"] is True
    assert explanation(auth_client, table_only)["estimate"]["stale"] is False
    res = api_recompute(auth_client).json()
    assert res["recomputed"] == 1
    assert res["skipped"] == 1
    body = explanation(auth_client, with_ai)
    assert body["estimate"]["stale"] is False
    assert body["estimate"]["regional"]["ai_estimates"] == []
    assert body["estimate"]["estimator_version"] is None
    assert body["activities"][1]["estimate_state"] == "not_estimated"


def test_estimator_version_change_makes_only_ai_rows_stale(
    policy_on: None,
    monkeypatch: pytest.MonkeyPatch,
    auth_client: TestClient,
    estimator: RecordingEstimator,
) -> None:
    with_ai = create(auth_client, [unknown_activity()])
    table_only = create(auth_client, [make_activity()], session_date="2026-10-07")
    monkeypatch.setattr(ai_estimates, "RULEBOOK_VERSION", "9.9.9")
    assert explanation(auth_client, with_ai)["estimate"]["stale"] is True
    assert explanation(auth_client, table_only)["estimate"]["stale"] is False


# --- pending state ---------------------------------------------------------------------------


def test_pending_is_shown_until_the_run_finishes_and_times_out_on_read(
    policy_on: None,
    auth_client: TestClient,
    db_session: Session,
    kb: KnowledgeBase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the background run (here: replaced by nothing) the activity reads `ai_pending`;
    past the pending timeout the read reports it as not estimated."""
    monkeypatch.setattr(load_service, "run_ai_estimates", lambda *args, **kwargs: 0)
    session_id = create(auth_client, [unknown_activity()])
    [row] = profiles(db_session)
    assert row.status == "pending"
    assert explanation(auth_client, session_id)["activities"][0]["estimate_state"] == "ai_pending"

    stored = db_session.scalar(select(LoadEstimateRow))
    assert stored is not None
    stored.computed_at = utcnow() - timedelta(
        seconds=get_settings().estimator_pending_timeout_seconds + 5
    )
    db_session.commit()
    late = explanation(auth_client, session_id)["activities"][0]
    assert late["estimate_state"] == "not_estimated"
    assert late["not_estimated_reason"] == "provider_failed"

    # The real run, later: the session is recomputed with the new profile.
    monkeypatch.undo()
    monkeypatch.setenv("AI_ESTIMATE_POLICY", "unmatched")
    get_settings.cache_clear()
    athlete_id = uuid.UUID(athlete_id_of(auth_client))
    ran = load_service.run_ai_estimates(db_session, athlete_id, kb, RecordingEstimator())
    assert ran == 1
    assert explanation(auth_client, session_id)["activities"][0]["estimate_state"] == "ai_estimated"


# --- isolation, export, deletion -------------------------------------------------------------


def test_profiles_are_per_athlete(
    policy_on: None,
    auth_client: TestClient,
    other_client: TestClient,
    db_session: Session,
    estimator: RecordingEstimator,
) -> None:
    create(auth_client, [unknown_activity()])
    calls = len(estimator.calls)
    theirs = create(other_client, [unknown_activity()])
    assert len(estimator.calls) == calls + 3  # the other athlete's stored profile is not reused
    rows = profiles(db_session)
    assert len(rows) == 2
    assert {str(row.athlete_id) for row in rows} == {
        athlete_id_of(auth_client),
        athlete_id_of(other_client),
    }
    assert api_explain(auth_client, theirs).status_code == 404


def test_profile_reference_is_not_the_profile_key(
    policy_on: None, auth_client: TestClient, db_session: Session, estimator: RecordingEstimator
) -> None:
    session_id = create(auth_client, [unknown_activity()])
    [row] = profiles(db_session)
    ref = explanation(auth_client, session_id)["activities"][0]["ai"]["profile_ref"]
    assert ref == f"ai:{row.id.hex}"
    assert row.profile_key not in ref


# --- client selection ------------------------------------------------------------------------


def test_build_estimator_client_follows_the_provider_setting() -> None:
    stub = build_estimator_client(Settings(llm_provider="stub"))
    assert isinstance(stub, StubEstimatorClient)
    assert stub.test_profile is False
    assert isinstance(
        build_estimator_client(Settings(llm_provider="anthropic", anthropic_api_key=None)),
        UnavailableEstimatorClient,
    )


def test_default_stub_answers_cannot_estimate(
    policy_on: None, auth_client: TestClient, db_session: Session
) -> None:
    """`LLM_PROVIDER=stub` without `ESTIMATOR_STUB_PROFILE`: dev behaviour is unchanged."""
    session_id = create(auth_client, [unknown_activity()])
    [row] = profiles(db_session)
    assert row.status == "cannot_estimate"
    activity = explanation(auth_client, session_id)["activities"][0]
    assert activity["estimate_state"] == "not_estimated"
    assert activity["not_estimated_reason"] == "cannot_estimate"
