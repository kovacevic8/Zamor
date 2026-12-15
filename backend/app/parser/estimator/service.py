"""The estimate of one activity: draw the samples, check them, merge them.

`estimate_activity` makes the provider calls (through an `EstimatorClient`) and hands every
answer to the pure checks and merge of `app.load_engine.ai_profile`. It returns data; it never
writes to the database and never computes a stored load value. Call pattern (D5, proposal
section 4): `samples` answers, the first one alone so later ones can read the provider's prompt
cache; when any cell differs by two levels or more between them, `extra_samples` more; the
median level per cell is the profile. A sample that fails transport, the stop-reason check, the
schema or the plausibility checks is drawn once more; without `samples` valid answers the
estimate fails and the activity stays not estimated (D6).

Model text (`understood_as`, `cannot_estimate_reason`, each `basis`) is kept only inside the
stored raw samples, which the athlete can export; it passes the safety-language check first and
is blanked when it fails. No API response shows it. Log lines carry counts and codes only.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from app.knowledge.models import KnowledgeBase
from app.load_engine.ai_profile import (
    CheckedSample,
    ExpectedDose,
    check_sample,
    combine_samples,
    needs_extra_samples,
    profile_confidence,
    validate_profile,
)
from app.load_engine.regional import INTENSITY_MULTIPLIER
from app.parser.estimator.client import EstimatorClient, EstimatorClientError
from app.parser.estimator.prompt import (
    ActivityDescriptor,
    build_system_prompt,
    build_user_message,
    sample_json_schema,
)
from app.safety.language import find_violations
from app.schemas.ai_estimate import (
    AiActivityProfile,
    CheckEvent,
    EstimatorSample,
    SampleAgreement,
)

logger = logging.getLogger(__name__)

ATTEMPTS_PER_SAMPLE = 2
"""A sample slot is drawn at most this many times (one retry)."""


@dataclass
class EstimateOutcome:
    """Everything one estimate produced, ready to be stored on a profile row."""

    status: str  # "ready" | "cannot_estimate" | "failed"
    failure_code: str | None = None
    profile: AiActivityProfile | None = None
    confidence: float | None = None
    agreement: SampleAgreement | None = None
    samples: list[dict[str, Any]] = field(default_factory=list)
    events: list[CheckEvent] = field(default_factory=list)
    calls: int = 0
    usage: dict[str, int] = field(default_factory=dict)
    extra_samples_taken: bool = False
    clamps: int = 0
    arithmetic_mismatches: int = 0


def scrub_model_text(payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """`payload` with every free-text field that fails the safety-language check blanked
    (docs/SAFETY_AND_LANGUAGE.md). Returns the cleaned copy and the number of fields blanked."""
    cleaned = dict(payload)
    blanked = 0
    for key in ("understood_as", "cannot_estimate_reason"):
        text = cleaned.get(key)
        if isinstance(text, str) and text and find_violations(text):
            cleaned[key] = ""
            blanked += 1
    regions = cleaned.get("regions")
    if isinstance(regions, list):
        rows: list[Any] = []
        for row in regions:
            if isinstance(row, dict):
                basis = row.get("basis")
                if isinstance(basis, str) and basis and find_violations(basis):
                    row = {**row, "basis": ""}
                    blanked += 1
            rows.append(row)
        cleaned["regions"] = rows
    return cleaned, blanked


def expected_dose(descriptor: ActivityDescriptor) -> ExpectedDose:
    return ExpectedDose(
        base_unit=descriptor.base_unit,
        base_units=descriptor.base_units,
        intensity=descriptor.intensity,
        intensity_multiplier=INTENSITY_MULTIPLIER[descriptor.intensity],
    )


def estimate_activity(
    descriptor: ActivityDescriptor,
    kb: KnowledgeBase,
    client: EstimatorClient,
    *,
    samples: int = 3,
    extra_samples: int = 2,
    call_budget: int | None = None,
) -> EstimateOutcome:
    """Estimate one activity. Never raises for a provider or model failure: the outcome says
    `failed` with a code. `call_budget` caps the provider calls of this estimate (the athlete's
    remaining daily allowance); running out is a `daily_cap` failure."""
    system = build_system_prompt(kb)
    user = build_user_message(descriptor, kb)
    schema = sample_json_schema(kb)
    dose = expected_dose(descriptor)
    outcome = EstimateOutcome(status="failed")
    checked: list[CheckedSample] = []
    provider_errors = 0
    rejected_answers = 0
    out_of_budget = False

    def add_usage(usage: dict[str, int]) -> None:
        for name, value in usage.items():
            outcome.usage[name] = outcome.usage.get(name, 0) + value

    def draw_one() -> CheckedSample | None:
        """One sample slot: up to `ATTEMPTS_PER_SAMPLE` calls until an answer passes."""
        nonlocal provider_errors, rejected_answers, out_of_budget
        for _ in range(ATTEMPTS_PER_SAMPLE):
            if call_budget is not None and outcome.calls >= call_budget:
                out_of_budget = True
                return None
            index = len(outcome.samples)
            outcome.calls += 1
            try:
                response = client.sample(system=system, user=user, json_schema=schema)
            except EstimatorClientError as exc:
                provider_errors += 1
                add_usage(exc.usage)
                outcome.samples.append({"index": index, "status": "error", "code": exc.code})
                continue
            add_usage(response.usage)
            payload, blanked = scrub_model_text(response.payload)
            record: dict[str, Any] = {
                "index": index,
                "status": "ok",
                "payload": payload,
                "usage": response.usage,
                "stop_reason": response.stop_reason,
                "response_id": response.response_id,
                "latency_ms": response.latency_ms,
            }
            outcome.samples.append(record)
            if blanked:
                outcome.events.append(
                    CheckEvent(
                        sample=index, check="wording", code="text_blanked", got=float(blanked)
                    )
                )
            try:
                sample = EstimatorSample.model_validate(payload)
            except ValidationError as exc:
                rejected_answers += 1
                record["status"] = "invalid"
                record["code"] = "schema"
                record["errors"] = len(exc.errors())
                continue
            result = check_sample(
                sample, kb, dose, index=index, required_anchor=descriptor.table_id
            )
            outcome.events.extend(result.events)
            if not result.valid:
                rejected_answers += 1
                record["status"] = "invalid"
                record["code"] = result.failure
                continue
            return result
        return None

    def draw(count: int) -> None:
        for _ in range(count):
            result = draw_one()
            if result is not None:
                checked.append(result)
            if out_of_budget:
                return

    def fail(code: str) -> EstimateOutcome:
        outcome.status = "failed"
        outcome.failure_code = code
        return _logged(outcome, client)

    # The first sample goes alone: concurrent first requests would not share a cache write.
    draw(samples)
    if len(checked) < samples:
        if out_of_budget:
            return fail("daily_cap")
        # An answer the checks rejected is a failed check; otherwise only the provider failed.
        return fail(
            "check_failed" if rejected_answers or not provider_errors else "provider_failed"
        )
    if extra_samples > 0 and needs_extra_samples(checked):
        outcome.extra_samples_taken = True
        outcome.events.append(CheckEvent(check="agreement", code="extra_samples_taken"))
        before = len(checked)
        draw(extra_samples)
        if len(checked) - before < extra_samples:
            # Fewer extra answers than asked for (provider failure, rejected answers or the
            # daily cap): the merge uses what there is and the disagreement penalty stays.
            outcome.events.append(
                CheckEvent(
                    check="agreement",
                    code="extra_samples_incomplete",
                    expected=float(extra_samples),
                    got=float(len(checked) - before),
                )
            )

    combined = combine_samples(checked, descriptor.base_unit, kb)
    outcome.agreement = combined.agreement
    outcome.clamps = combined.clamps
    outcome.arithmetic_mismatches = combined.arithmetic_mismatches
    if combined.cannot_estimate or combined.profile is None:
        outcome.status = "cannot_estimate"
        return _logged(outcome, client)
    if validate_profile(combined.profile, kb):
        return fail("check_failed")
    outcome.status = "ready"
    outcome.profile = combined.profile
    outcome.confidence = profile_confidence(
        combined.profile.anchor_fit,
        combined.agreement,
        extra_samples_taken=outcome.extra_samples_taken,
        clamps=combined.clamps,
    )
    return _logged(outcome, client)


def _logged(outcome: EstimateOutcome, client: EstimatorClient) -> EstimateOutcome:
    logger.info(
        "estimator outcome status=%s failure=%s model=%s calls=%d samples=%d events=%d "
        "clamps=%d arithmetic_mismatches=%d extra=%s input=%s output=%s",
        outcome.status,
        outcome.failure_code,
        client.model,
        outcome.calls,
        len(outcome.samples),
        len(outcome.events),
        outcome.clamps,
        outcome.arithmetic_mismatches,
        outcome.extra_samples_taken,
        outcome.usage.get("input_tokens"),
        outcome.usage.get("output_tokens"),
    )
    return outcome
