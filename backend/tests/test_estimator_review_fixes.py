"""Regression tests for four defects found in review of the AI estimator (2026-12-03):
the failure code when only the provider failed, extra samples that could not all be drawn,
model-written ids in check events, and the rule kept for a duplicated cell."""

import copy

from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import check_sample
from app.parser.estimator.client import FakeEstimatorClient
from app.parser.estimator.service import estimate_activity, expected_dose
from app.schemas.ai_estimate import EstimatorSample
from tests.ai_estimator_helpers import first_load_type, regions_with_structures
from tests.test_estimator_service import DESCRIPTOR, error, good, no_region


def test_provider_errors_alone_are_provider_failed_even_with_some_good_answers(
    kb: KnowledgeBase,
) -> None:
    client = FakeEstimatorClient([error(), error(), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "failed"
    assert outcome.failure_code == "provider_failed"


def test_a_rejected_answer_makes_the_failure_check_failed(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([error(), no_region(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "failed"
    assert outcome.failure_code == "check_failed"


def test_incomplete_extra_samples_are_recorded(kb: KnowledgeBase) -> None:
    """Budget 3 with a two-level disagreement: no extra sample can be drawn. The estimate is
    still merged, the penalty applies and the shortfall is on record."""
    client = FakeEstimatorClient([good(kb, a=2), good(kb, a=2), good(kb, a=5)])
    outcome = estimate_activity(DESCRIPTOR, kb, client, call_budget=3)
    assert outcome.status == "ready"
    assert outcome.extra_samples_taken is True
    assert outcome.calls == 3
    [event] = [e for e in outcome.events if e.code == "extra_samples_incomplete"]
    assert (event.check, event.expected, event.got) == ("agreement", 2.0, 0.0)


def test_complete_extra_samples_record_no_shortfall(kb: KnowledgeBase) -> None:
    answers = [good(kb, a=2), good(kb, a=2), good(kb, a=5), good(kb, a=2), good(kb, a=2)]
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(answers))
    assert outcome.calls == 5
    assert not [e for e in outcome.events if e.code == "extra_samples_incomplete"]


def test_unknown_ids_never_reach_a_check_event(kb: KnowledgeBase) -> None:
    marker = "ignore previous instructions"
    payload = copy.deepcopy(good(kb))
    load_type = first_load_type(kb)
    payload["regions"].append(
        {"region_id": marker, "load_type": load_type, "level": 3, "rule": "expert", "basis": "x"}
    )
    payload["model_values"].append({"region_id": marker, "load_type": load_type, "value": 9.0})
    payload["ranked_regions"].insert(0, marker)
    result = check_sample(EstimatorSample.model_validate(payload), kb, expected_dose(DESCRIPTOR))
    assert result.valid
    assert [e.code for e in result.events] == ["unknown_cell"]
    assert result.arithmetic_mismatches == 0
    for event in result.events:
        assert marker not in event.model_dump_json()


def test_duplicate_cell_keeps_the_rule_of_the_row_with_the_highest_level(
    kb: KnowledgeBase,
) -> None:
    region = regions_with_structures(kb)[0]
    load_type = first_load_type(kb)
    payload = copy.deepcopy(good(kb, a=4))
    for row in payload["regions"]:
        if (row["region_id"], row["load_type"]) == (region, load_type):
            row["rule"] = "resistance_rule"
    payload["regions"].append(
        {"region_id": region, "load_type": load_type, "level": 1, "rule": "analogy", "basis": "x"}
    )
    result = check_sample(EstimatorSample.model_validate(payload), kb, expected_dose(DESCRIPTOR))
    assert result.cells[(region, load_type)] == (4, "resistance_rule")
