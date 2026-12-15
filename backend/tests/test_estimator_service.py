"""`estimate_activity`: drawing the samples, the retry, the extra samples, the call budget and
what is recorded (`app.parser.estimator.service`; decisions D1, D5, D6, D8 of
docs/research/ai-load-rules-proposal.md section 10). The provider is always
`FakeEstimatorClient`: no network, no database."""

import copy
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import (
    UNIT_SCALE,
    Cell,
    profile_confidence,
    profile_values,
    validate_profile,
)
from app.parser.estimator.client import (
    EstimatorClientError,
    EstimatorResponse,
    FakeEstimatorClient,
)
from app.parser.estimator.prompt import (
    build_system_prompt,
    build_user_message,
    sample_json_schema,
)
from app.parser.estimator.service import (
    ATTEMPTS_PER_SAMPLE,
    EstimateOutcome,
    estimate_activity,
    expected_dose,
    scrub_model_text,
)
from app.safety.language import find_violations
from app.schemas.ai_estimate import SampleAgreement
from app.schemas.common import Intensity
from tests.ai_estimator_helpers import (
    METABOLIC,
    WHOLE_BODY,
    default_cells,
    first_load_type,
    make_descriptor,
    make_payload,
    refusal_payload,
    regions_with_structures,
)

DESCRIPTOR = make_descriptor()
UNSAFE_TEXT = "This drill prevents injury and puts the knee at high risk."


def good(kb: KnowledgeBase, **levels: int) -> dict[str, Any]:
    """A valid answer for `DESCRIPTOR`; `a=` / `b=` override the two regional levels."""
    return make_payload(cells_with(kb, **levels), dose=expected_dose(DESCRIPTOR))


def cells_with(kb: KnowledgeBase, a: int = 4, b: int = 2, w: int = 2) -> dict[Cell, int]:
    regions = regions_with_structures(kb)
    load_type = first_load_type(kb)
    return {(regions[0], load_type): a, (regions[1], load_type): b, (WHOLE_BODY, METABOLIC): w}


def no_region(kb: KnowledgeBase) -> dict[str, Any]:
    """An answer that fits the schema and fails the plausibility check (no level above 0)."""
    return make_payload({cell: 0 for cell in default_cells(kb)}, dose=expected_dose(DESCRIPTOR))


def error(code: str = "timeout", **usage: int) -> EstimatorClientError:
    return EstimatorClientError(code, usage=usage or None)


def statuses(outcome: EstimateOutcome) -> list[str]:
    return [sample["status"] for sample in outcome.samples]


def levels(outcome: EstimateOutcome) -> dict[Cell, int]:
    assert outcome.profile is not None
    return {(cell.region_id, cell.load_type): cell.level for cell in outcome.profile.cells}


# --- three agreeing samples ----------------------------------------------------------------------


def test_three_agreeing_samples_give_a_ready_profile_with_three_calls(kb: KnowledgeBase) -> None:
    assert ATTEMPTS_PER_SAMPLE == 2
    client = FakeEstimatorClient([good(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert outcome.failure_code is None
    assert len(client.calls) == 3
    assert outcome.calls == 3
    assert outcome.extra_samples_taken is False
    assert levels(outcome) == cells_with(kb)
    assert outcome.profile is not None
    assert outcome.profile.base_unit == "minutes"
    assert outcome.profile.unit_scale_class == "standard"
    assert outcome.profile.unit_scale == UNIT_SCALE["minutes"]["standard"]
    assert outcome.profile.anchor_id is None
    assert validate_profile(outcome.profile, kb) == []
    assert outcome.agreement == SampleAgreement(
        samples=3, cells=3, identical_share=1.0, max_range=0
    )
    # fit `none` 0.5 x full agreement 1.0 x no clamps 1.0
    assert outcome.confidence == pytest.approx(0.5)
    assert outcome.events == []
    assert outcome.clamps == 0
    assert outcome.arithmetic_mismatches == 0
    assert statuses(outcome) == ["ok", "ok", "ok"]


def test_every_call_sends_the_same_fixed_request(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([good(kb), good(kb), good(kb)])
    estimate_activity(DESCRIPTOR, kb, client)
    expected = {
        "system": build_system_prompt(kb),
        "user": build_user_message(DESCRIPTOR, kb),
        "json_schema": sample_json_schema(kb),
    }
    assert client.calls == [expected, expected, expected]


def test_a_one_level_disagreement_takes_the_median_without_extra_samples(
    kb: KnowledgeBase,
) -> None:
    client = FakeEstimatorClient([good(kb, a=3), good(kb, a=4), good(kb, a=4)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert len(client.calls) == 3
    assert outcome.extra_samples_taken is False
    assert levels(outcome) == cells_with(kb, a=4)
    assert outcome.agreement is not None
    assert outcome.agreement.max_range == 1
    # Two of three cells identical: 0.5 x (0.6 + 0.4 x 2/3)
    assert outcome.confidence == pytest.approx(0.5 * (0.6 + 0.4 * 2 / 3))


def test_expected_dose_is_the_descriptors_dose() -> None:
    descriptor = make_descriptor(
        base_unit="reps", base_units=36.0, minutes=None, sets=3, reps=12, intensity="very_high"
    )
    dose = expected_dose(descriptor)
    assert (dose.base_unit, dose.base_units, dose.intensity, dose.intensity_multiplier) == (
        "reps",
        36.0,
        Intensity.VERY_HIGH,
        1.6,
    )


# --- extra samples (D5) --------------------------------------------------------------------------


def test_a_two_level_disagreement_draws_exactly_the_extra_samples(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient(
        [good(kb, a=2), good(kb, a=2), good(kb, a=4), good(kb, a=4), good(kb, a=4), good(kb)]
    )
    outcome = estimate_activity(DESCRIPTOR, kb, client, samples=3, extra_samples=2)
    assert outcome.status == "ready"
    assert len(client.calls) == 5
    assert outcome.calls == 5
    assert outcome.extra_samples_taken is True
    assert statuses(outcome) == ["ok"] * 5
    # Median of 2, 2, 4, 4, 4.
    assert levels(outcome) == cells_with(kb, a=4)
    assert outcome.agreement == SampleAgreement(
        samples=5, cells=3, identical_share=2 / 3, max_range=2
    )
    events = [(event.check, event.code, event.sample) for event in outcome.events]
    assert events == [("agreement", "extra_samples_taken", None)]

    expected = profile_confidence("none", outcome.agreement, extra_samples_taken=True, clamps=0)
    assert outcome.confidence == pytest.approx(expected)
    assert outcome.confidence == pytest.approx(0.5 * (0.6 + 0.4 * 2 / 3) * 0.8)

    agreeing = estimate_activity(
        DESCRIPTOR, kb, FakeEstimatorClient([good(kb), good(kb), good(kb)])
    )
    assert agreeing.confidence is not None
    assert outcome.confidence < agreeing.confidence
    # A one-level disagreement, with the same share of identical cells, is penalised less.
    mild = estimate_activity(
        DESCRIPTOR, kb, FakeEstimatorClient([good(kb, a=3), good(kb, a=4), good(kb, a=4)])
    )
    assert mild.confidence is not None
    assert outcome.confidence < mild.confidence


@pytest.mark.parametrize("extra", [0, 1, 2, 4])
def test_the_number_of_extra_samples_is_the_parameter(kb: KnowledgeBase, extra: int) -> None:
    queue = [good(kb, a=2), good(kb, a=2), good(kb, a=5)] + [good(kb, a=2)] * 6
    client = FakeEstimatorClient(queue)
    outcome = estimate_activity(DESCRIPTOR, kb, client, samples=3, extra_samples=extra)
    assert outcome.status == "ready"
    assert len(client.calls) == 3 + extra
    assert outcome.extra_samples_taken is (extra > 0)
    assert levels(outcome) == cells_with(kb, a=2)


def test_a_cell_one_sample_omits_counts_as_a_disagreement(kb: KnowledgeBase) -> None:
    """A level-2 cell that one sample leaves out is a spread of two levels."""
    without_b = make_payload(
        {
            cell: level
            for cell, level in cells_with(kb).items()
            if level != 2 or cell[0] == WHOLE_BODY
        },
        dose=expected_dose(DESCRIPTOR),
    )
    client = FakeEstimatorClient([good(kb), good(kb), without_b, good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert len(client.calls) == 5
    assert outcome.extra_samples_taken is True
    assert levels(outcome) == cells_with(kb)


def test_disagreement_on_cannot_estimate_draws_extra_samples(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([good(kb), good(kb), refusal_payload(), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert len(client.calls) == 5
    assert outcome.extra_samples_taken is True
    assert outcome.status == "ready"
    assert levels(outcome) == cells_with(kb)


# --- retry of one sample slot --------------------------------------------------------------------


def test_one_schema_invalid_answer_is_retried_once(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([{"unexpected": "shape"}, good(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert len(client.calls) == 4
    assert outcome.calls == 4
    assert statuses(outcome) == ["invalid", "ok", "ok", "ok"]
    assert outcome.samples[0]["code"] == "schema"
    assert outcome.samples[0]["errors"] >= 1
    assert outcome.agreement is not None
    assert outcome.agreement.samples == 3
    assert outcome.confidence == pytest.approx(0.5)


def test_one_answer_that_fails_the_checks_is_retried_once(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([good(kb), no_region(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert len(client.calls) == 4
    assert statuses(outcome) == ["ok", "invalid", "ok", "ok"]
    assert outcome.samples[1]["code"] == "no_region"
    assert [(e.check, e.code, e.sample) for e in outcome.events] == [
        ("plausibility", "no_region", 1)
    ]
    assert levels(outcome) == cells_with(kb)


def test_one_provider_error_is_retried_once(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([good(kb), good(kb), error("timeout"), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert len(client.calls) == 4
    assert statuses(outcome) == ["ok", "ok", "error", "ok"]
    assert outcome.samples[2] == {"index": 2, "status": "error", "code": "timeout"}


def test_a_slot_is_drawn_at_most_twice(kb: KnowledgeBase) -> None:
    """Two bad answers for the same slot: no third attempt, and the estimate fails because
    fewer than `samples` answers passed."""
    client = FakeEstimatorClient([no_region(kb), no_region(kb), good(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "failed"
    assert outcome.failure_code == "check_failed"
    assert outcome.profile is None
    assert outcome.confidence is None
    assert len(client.calls) == 4
    assert statuses(outcome) == ["invalid", "invalid", "ok", "ok"]


# --- failures (D6) -------------------------------------------------------------------------------


def test_all_provider_errors_fail_with_provider_failed(kb: KnowledgeBase) -> None:
    codes = ["timeout", "rate_limited", "http_500", "stop_refusal", "not_configured", "http_529"]
    client = FakeEstimatorClient([error(code) for code in codes] + [good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "failed"
    assert outcome.failure_code == "provider_failed"
    assert outcome.profile is None
    assert outcome.confidence is None
    assert outcome.agreement is None
    assert len(client.calls) == 3 * ATTEMPTS_PER_SAMPLE
    assert outcome.calls == 6
    assert outcome.samples == [
        {"index": index, "status": "error", "code": code} for index, code in enumerate(codes)
    ]


def test_invalid_answers_fail_with_check_failed(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient(
        [no_region(kb), {"bad": 1}, no_region(kb), no_region(kb), {}, no_region(kb), good(kb)]
    )
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "failed"
    assert outcome.failure_code == "check_failed"
    assert outcome.profile is None
    assert len(client.calls) == 6
    assert statuses(outcome) == ["invalid"] * 6
    assert [sample["code"] for sample in outcome.samples] == [
        "no_region",
        "schema",
        "no_region",
        "no_region",
        "schema",
        "no_region",
    ]


def test_estimate_activity_does_not_raise_for_provider_failures(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([error("request_failed")] * 6)
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert (outcome.status, outcome.failure_code) == ("failed", "provider_failed")


# --- call budget ---------------------------------------------------------------------------------


@pytest.mark.parametrize("budget", [0, 1, 2])
def test_budget_below_the_sample_count_fails_with_daily_cap(kb: KnowledgeBase, budget: int) -> None:
    client = FakeEstimatorClient([good(kb)] * 6)
    outcome = estimate_activity(DESCRIPTOR, kb, client, call_budget=budget)
    assert outcome.status == "failed"
    assert outcome.failure_code == "daily_cap"
    assert outcome.profile is None
    assert outcome.confidence is None
    assert len(client.calls) == budget
    assert outcome.calls == budget
    assert len(outcome.samples) == budget


@pytest.mark.parametrize("budget", range(0, 9))
def test_calls_never_exceed_the_budget(kb: KnowledgeBase, budget: int) -> None:
    # Disagreeing answers, so the estimate wants three samples and two more.
    queue = [good(kb, a=2), good(kb, a=2), good(kb, a=5)] + [good(kb, a=2)] * 8
    client = FakeEstimatorClient(queue)
    outcome = estimate_activity(DESCRIPTOR, kb, client, call_budget=budget)
    assert len(client.calls) <= budget
    assert outcome.calls == len(client.calls) == min(budget, 5)
    if budget < 3:
        assert (outcome.status, outcome.failure_code) == ("failed", "daily_cap")


@pytest.mark.parametrize("budget", range(0, 7))
def test_calls_never_exceed_the_budget_with_failing_answers(kb: KnowledgeBase, budget: int) -> None:
    queue: list[Any] = [error(), no_region(kb), {"bad": 1}, error(), no_region(kb), error()]
    client = FakeEstimatorClient(queue)
    outcome = estimate_activity(DESCRIPTOR, kb, client, call_budget=budget)
    assert outcome.status == "failed"
    assert len(client.calls) == outcome.calls == budget
    if budget < 6:
        assert outcome.failure_code == "daily_cap"


def test_budget_running_out_during_a_retry_is_a_daily_cap_failure(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([no_region(kb), good(kb), good(kb), good(kb)])
    outcome = estimate_activity(DESCRIPTOR, kb, client, call_budget=3)
    assert (outcome.status, outcome.failure_code) == ("failed", "daily_cap")
    assert len(client.calls) == 3
    assert statuses(outcome) == ["invalid", "ok", "ok"]


def test_a_budget_that_covers_the_estimate_changes_nothing(kb: KnowledgeBase) -> None:
    unlimited = estimate_activity(
        DESCRIPTOR, kb, FakeEstimatorClient([good(kb), good(kb), good(kb)])
    )
    capped = estimate_activity(
        DESCRIPTOR, kb, FakeEstimatorClient([good(kb), good(kb), good(kb)]), call_budget=3
    )
    assert capped == unlimited
    assert capped.status == "ready"


# --- cannot estimate -----------------------------------------------------------------------------


def test_three_refusals_give_cannot_estimate(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([refusal_payload()] * 3)
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "cannot_estimate"
    assert outcome.failure_code is None
    assert outcome.profile is None
    assert outcome.confidence is None
    assert len(client.calls) == 3
    assert outcome.extra_samples_taken is False
    assert statuses(outcome) == ["ok", "ok", "ok"]


def test_a_majority_of_refusals_gives_cannot_estimate(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient(
        [refusal_payload(), good(kb), refusal_payload(), refusal_payload(), good(kb)]
    )
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "cannot_estimate"
    assert outcome.profile is None
    assert outcome.confidence is None
    assert len(client.calls) == 5
    assert outcome.extra_samples_taken is True


def test_a_minority_of_refusals_still_gives_a_profile(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient(
        [refusal_payload(), good(kb), good(kb), good(kb), refusal_payload()]
    )
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert levels(outcome) == cells_with(kb)
    assert outcome.agreement is not None
    assert outcome.agreement.samples == 3


def test_samples_without_a_common_cell_give_cannot_estimate(kb: KnowledgeBase) -> None:
    regions = regions_with_structures(kb)
    load_type = first_load_type(kb)
    dose = expected_dose(DESCRIPTOR)
    queue = [make_payload({(regions[n], load_type): 1}, dose=dose) for n in range(3)]
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queue))
    assert outcome.status == "cannot_estimate"
    assert outcome.profile is None


# --- what is recorded ----------------------------------------------------------------------------


def test_every_raw_sample_is_recorded_with_its_status(kb: KnowledgeBase) -> None:
    first = EstimatorResponse(
        payload=good(kb),
        usage={"input_tokens": 900, "output_tokens": 80},
        response_id="msg_1",
        latency_ms=1200,
    )
    queue: list[Any] = [error("http_500"), first, {"bad": 1}, good(kb), no_region(kb), good(kb)]
    client = FakeEstimatorClient(queue)
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert len(outcome.samples) == len(client.calls) == 6
    assert [sample["index"] for sample in outcome.samples] == list(range(6))
    assert statuses(outcome) == ["error", "ok", "invalid", "ok", "invalid", "ok"]
    assert outcome.samples[0] == {"index": 0, "status": "error", "code": "http_500"}
    assert outcome.samples[1] == {
        "index": 1,
        "status": "ok",
        "payload": good(kb),
        "usage": {"input_tokens": 900, "output_tokens": 80},
        "stop_reason": "end_turn",
        "response_id": "msg_1",
        "latency_ms": 1200,
    }
    assert outcome.samples[2]["payload"] == {"bad": 1}
    assert outcome.samples[2]["code"] == "schema"
    assert outcome.samples[4]["payload"] == no_region(kb)
    assert outcome.samples[4]["code"] == "no_region"
    # Events point at the recorded sample they came from.
    assert [(e.check, e.code, e.sample) for e in outcome.events] == [
        ("plausibility", "no_region", 4)
    ]


def test_usage_is_summed_over_answers_and_errors(kb: KnowledgeBase) -> None:
    queue: list[Any] = [
        EstimatorResponse(
            payload=good(kb),
            usage={"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 800},
        ),
        error("stop_max_tokens", input_tokens=200, output_tokens=16000),
        EstimatorResponse(
            payload=good(kb),
            usage={"input_tokens": 200, "output_tokens": 90, "cache_read_input_tokens": 800},
        ),
        error("timeout"),
        EstimatorResponse(
            payload=good(kb),
            usage={"input_tokens": 200, "output_tokens": 110, "cache_read_input_tokens": 800},
        ),
    ]
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queue))
    assert outcome.status == "ready"
    assert outcome.calls == 5
    assert outcome.usage == {
        "input_tokens": 1600,
        "output_tokens": 16300,
        "cache_creation_input_tokens": 800,
        "cache_read_input_tokens": 1600,
    }


def test_usage_of_the_fake_default_is_one_token_per_call(kb: KnowledgeBase) -> None:
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient([good(kb)] * 3))
    assert outcome.usage == {"input_tokens": 3, "output_tokens": 3}


# --- model text ----------------------------------------------------------------------------------


def test_scrub_model_text_blanks_only_what_fails_the_check(kb: KnowledgeBase) -> None:
    assert find_violations(UNSAFE_TEXT)
    payload = good(kb)
    payload["understood_as"] = UNSAFE_TEXT
    payload["cannot_estimate_reason"] = "A plain reason."
    payload["regions"][0]["basis"] = "you should rest, this is dangerous"
    payload["regions"][1]["basis"] = "prime mover of the push"
    original = copy.deepcopy(payload)

    cleaned, blanked = scrub_model_text(payload)
    assert blanked == 2
    assert cleaned["understood_as"] == ""
    assert cleaned["cannot_estimate_reason"] == "A plain reason."
    assert cleaned["regions"][0]["basis"] == ""
    assert cleaned["regions"][1]["basis"] == "prime mover of the push"
    # Nothing but the text changes, and the caller's object is left as it was.
    assert payload == original
    expected = copy.deepcopy(original)
    expected["understood_as"] = ""
    expected["regions"][0]["basis"] = ""
    assert cleaned == expected


def test_scrub_model_text_leaves_safe_text_alone(kb: KnowledgeBase) -> None:
    payload = good(kb)
    cleaned, blanked = scrub_model_text(payload)
    assert blanked == 0
    assert cleaned == payload


def test_scrub_model_text_tolerates_a_malformed_payload() -> None:
    for payload in (
        {},
        {"regions": "x"},
        {"regions": [1, None, {"basis": 3}]},
        {"understood_as": 5},
    ):
        cleaned, blanked = scrub_model_text(payload)
        assert blanked == 0
        assert cleaned == payload


def test_unsafe_model_text_is_blanked_in_the_stored_sample(kb: KnowledgeBase) -> None:
    unsafe = good(kb)
    unsafe["understood_as"] = UNSAFE_TEXT
    unsafe["regions"][0]["basis"] = "risk of injury to the shoulder"
    refusing = refusal_payload(expected_dose(DESCRIPTOR))
    refusing["cannot_estimate_reason"] = "You have a tear; diagnosis needed."
    client = FakeEstimatorClient([good(kb), unsafe, good(kb), good(kb), refusing])
    outcome = estimate_activity(DESCRIPTOR, kb, client)

    # One refusal among the first three answers would not be drawn; here the first three are
    # estimates, so exactly three calls are made and the unsafe one is the second.
    assert len(client.calls) == 3
    assert outcome.status == "ready"
    stored = outcome.samples[1]["payload"]
    assert stored["understood_as"] == ""
    assert stored["regions"][0]["basis"] == ""
    assert stored["regions"][1]["basis"] == unsafe["regions"][1]["basis"]
    assert stored["regions"][0]["level"] == unsafe["regions"][0]["level"]
    wording = [event for event in outcome.events if event.check == "wording"]
    assert [(e.code, e.sample, e.got) for e in wording] == [("text_blanked", 1, 2.0)]
    # The blanked answer still counts: its levels are data, its wording is not.
    assert statuses(outcome) == ["ok", "ok", "ok"]
    assert levels(outcome) == cells_with(kb)

    for sample in outcome.samples:
        payload = sample["payload"]
        texts = [payload["understood_as"], payload["cannot_estimate_reason"]]
        texts += [row["basis"] for row in payload["regions"]]
        for text in texts:
            assert find_violations(text) == []
    assert UNSAFE_TEXT not in repr(outcome)


def test_unsafe_refusal_reason_is_blanked_in_the_stored_sample(kb: KnowledgeBase) -> None:
    refusing = refusal_payload(expected_dose(DESCRIPTOR))
    refusing["cannot_estimate_reason"] = "You have a tear; diagnosis needed."
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient([refusing] * 3))
    assert outcome.status == "cannot_estimate"
    for sample in outcome.samples:
        assert sample["payload"]["cannot_estimate_reason"] == ""
    assert [(e.check, e.code, e.sample, e.got) for e in outcome.events] == [
        ("wording", "text_blanked", 0, 1.0),
        ("wording", "text_blanked", 1, 1.0),
        ("wording", "text_blanked", 2, 1.0),
    ]


def test_events_hold_codes_and_ids_never_text(kb: KnowledgeBase) -> None:
    unsafe = good(kb)
    unsafe["understood_as"] = UNSAFE_TEXT
    queue = [unsafe, no_region(kb), good(kb, a=1), good(kb, a=5), good(kb), good(kb)]
    outcome = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queue))
    assert outcome.events
    for event in outcome.events:
        dumped = event.model_dump()
        assert set(dumped) == {
            "sample",
            "check",
            "code",
            "region_id",
            "load_type",
            "structure_id",
            "expected",
            "got",
        }
        assert dumped["code"].replace("_", "").isalnum()


# --- the model's numbers are never the estimate (D1) ---------------------------------------------


def test_the_profile_never_holds_the_models_own_numbers(kb: KnowledgeBase) -> None:
    def wrong(payload: dict[str, Any]) -> dict[str, Any]:
        for row in payload["model_values"]:
            row["value"] = 987654.0
        return payload

    client = FakeEstimatorClient([wrong(good(kb)), wrong(good(kb)), wrong(good(kb))])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    cells = cells_with(kb)
    assert outcome.arithmetic_mismatches == 3 * len(cells)
    mismatches = [
        e for e in outcome.events if (e.check, e.code) == ("arithmetic", "value_mismatch")
    ]
    assert len(mismatches) == 3 * len(cells)
    assert all(event.got == 987654.0 for event in mismatches)

    assert outcome.profile is not None
    dumped = outcome.profile.model_dump()
    assert set(dumped) == {
        "base_unit",
        "unit_scale_class",
        "unit_scale",
        "anchor_id",
        "anchor_fit",
        "cells",
        "structure_emphasis",
    }
    for cell in dumped["cells"]:
        assert set(cell) == {"region_id", "load_type", "level", "rule"}
    assert "987654" not in outcome.profile.model_dump_json()

    # Same levels with right and with wrong model numbers: the same profile, and the same
    # values once the engine computes them.
    honest = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient([good(kb)] * 3))
    assert honest.profile == outcome.profile
    assert honest.confidence == outcome.confidence
    values = profile_values(outcome.profile, DESCRIPTOR.base_units, 1.0)
    assert values == {
        cell: DESCRIPTOR.base_units * 1.0 * outcome.profile.unit_scale * (level / 5)
        for cell, level in cells.items()
    }


def test_the_programs_dose_wins_over_the_models_stated_inputs(kb: KnowledgeBase) -> None:
    """The model says it used other inputs: recorded, and the profile carries no dose at all,
    so the engine's later computation uses the session's own."""
    descriptor = make_descriptor(base_units=30.0, minutes=30.0, intensity="moderate")
    other = make_payload(cells_with(kb), dose=expected_dose(make_descriptor(base_units=300.0)))
    outcome = estimate_activity(descriptor, kb, FakeEstimatorClient([other, other, other]))
    assert outcome.status == "ready"
    assert [(e.check, e.code, e.expected, e.got) for e in outcome.events] == [
        ("dose", "base_units_mismatch", 30.0, 300.0)
    ] * 3
    assert outcome.arithmetic_mismatches == 0
    assert outcome.profile is not None
    assert "300" not in outcome.profile.model_dump_json()
    assert "base_units" not in outcome.profile.model_dump()


def test_clamps_are_counted_and_lower_confidence(kb: KnowledgeBase) -> None:
    client = FakeEstimatorClient([good(kb, a=9), good(kb, a=5), good(kb, a=5)])
    outcome = estimate_activity(DESCRIPTOR, kb, client)
    assert outcome.status == "ready"
    assert levels(outcome) == cells_with(kb, a=5)
    assert outcome.clamps == 1
    assert outcome.extra_samples_taken is False
    assert outcome.confidence == pytest.approx(0.5 * 1.0 * 0.8)


def test_profile_for_another_base_unit(kb: KnowledgeBase) -> None:
    descriptor = make_descriptor(
        base_unit="count", base_units=60.0, minutes=None, count=60, count_unit="throws"
    )
    payload = make_payload(cells_with(kb), dose=expected_dose(descriptor), scale_class="high")
    outcome = estimate_activity(descriptor, kb, FakeEstimatorClient([payload] * 3))
    assert outcome.status == "ready"
    assert outcome.events == []
    assert outcome.profile is not None
    assert outcome.profile.base_unit == "count"
    assert outcome.profile.unit_scale_class == "high"
    assert outcome.profile.unit_scale == UNIT_SCALE["count"]["high"]


# --- determinism ---------------------------------------------------------------------------------


def test_the_same_queued_answers_give_an_equal_outcome_twice(kb: KnowledgeBase) -> None:
    def queue() -> list[Any]:
        unsafe = good(kb, a=5)
        unsafe["understood_as"] = UNSAFE_TEXT
        return [
            good(kb, a=2),
            error("timeout", input_tokens=5),
            unsafe,
            no_region(kb),
            good(kb, a=3, b=9),
            good(kb, a=3),
            refusal_payload(),
        ]

    first = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queue()))
    second = estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queue()))
    assert first == second
    assert first.status == "ready"
    assert first.calls == 7
    assert first.extra_samples_taken is True
    assert first.profile is not None
    assert second.profile is not None
    assert first.profile.model_dump_json() == second.profile.model_dump_json()
    assert first.confidence == second.confidence
    assert first.samples == second.samples
    assert first.events == second.events


def test_estimate_activity_leaves_the_queued_payloads_untouched(kb: KnowledgeBase) -> None:
    unsafe = good(kb)
    unsafe["understood_as"] = UNSAFE_TEXT
    queued = [unsafe, good(kb), good(kb)]
    before = copy.deepcopy(queued)
    estimate_activity(DESCRIPTOR, kb, FakeEstimatorClient(queued))
    assert queued == before
