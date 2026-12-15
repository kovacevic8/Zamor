"""Provider boundary of the AI load estimator.

Three implementations:

- `FakeEstimatorClient`: queued answers, records every call. Used by all tests; never touches
  the network.
- `StubEstimatorClient`: deterministic, no network, no key (`LLM_PROVIDER=stub`). It answers
  `cannot_estimate` unless the fixed test profile was explicitly enabled
  (`ESTIMATOR_STUB_PROFILE=true`), so dev and end-to-end behaviour is unchanged by default.
- `AnthropicEstimatorClient`: the real provider. Model id, effort, key and timeout come from
  `app.core.config.Settings`.

API facts checked against Anthropic's documentation on 2026-12-03 (`claude-sonnet-5-5`):
structured output goes through `output_config.format` with a JSON schema and comes back as JSON
in the first text block; a forced `tool_choice` (`any` / `tool`) is rejected with a 400, as are
non-default `temperature`, `top_p`, `top_k`, and `thinking: {"type": "disabled"}`; depth is set
with `output_config.effort`; the output is only guaranteed to match the schema when
`stop_reason` is `end_turn` (not `refusal`, not `max_tokens`). No sampling parameter is sent.
The fixed system prompt carries one prompt-cache breakpoint; the schema and effort are constant
per configuration, so they do not invalidate it.

Server-side refusal fallback is deliberately not enabled: it would answer with another model,
and every stored profile records exactly one model (D5). A refusal is a failed estimate (D6).
"""

import json
import logging
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from app.load_engine.ai_profile import UNIT_SCALE, level_value, scaled_units
from app.load_engine.regional import INTENSITY_MULTIPLIER
from app.parser.estimator.prompt import CLOSE_TAG, OPEN_TAG
from app.schemas.ai_estimate import NO_ANCHOR
from app.schemas.common import Intensity

logger = logging.getLogger(__name__)

STOP_OK = "end_turn"


class EstimatorClientError(Exception):
    """The provider produced no usable answer. `code` is a stable, text-free reason."""

    def __init__(self, code: str, *, usage: dict[str, int] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.usage = usage or {}


@dataclass(frozen=True)
class EstimatorResponse:
    """One answer: the parsed JSON object, and what the call cost. No prompt text."""

    payload: dict[str, Any]
    stop_reason: str = STOP_OK
    usage: dict[str, int] = field(default_factory=dict)
    response_id: str | None = None
    latency_ms: int | None = None


class EstimatorClient(Protocol):
    model: str
    effort: str

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        """One fresh answer for the request. Raises `EstimatorClientError`."""
        ...


class FakeEstimatorClient:
    """Deterministic test double: returns queued answers in order and records every call.
    A queued `EstimatorClientError` is raised instead of returned."""

    def __init__(
        self,
        responses: Sequence[dict[str, Any] | EstimatorResponse | EstimatorClientError] = (),
        *,
        model: str = "fake-estimator",
        effort: str = "medium",
    ) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.model = model
        self.effort = effort

    def queue(self, *responses: dict[str, Any] | EstimatorResponse | EstimatorClientError) -> None:
        self._responses.extend(responses)

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        self.calls.append({"system": system, "user": user, "json_schema": json_schema})
        if not self._responses:
            raise RuntimeError("FakeEstimatorClient has no more queued responses")
        item = self._responses.pop(0)
        if isinstance(item, EstimatorClientError):
            raise item
        if isinstance(item, EstimatorResponse):
            return item
        return EstimatorResponse(payload=item, usage={"input_tokens": 1, "output_tokens": 1})


class UnavailableEstimatorClient:
    """Stand-in when the provider is `anthropic` and no API key is configured: every estimate
    fails with `provider_failed` and the activity stays not estimated (D6)."""

    model = "unavailable"
    effort = "medium"

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        raise EstimatorClientError("not_configured")


# --- stub --------------------------------------------------------------------------------------


def extract_activity(user: str) -> dict[str, Any]:
    """The activity object between the `<activity>` delimiters of a user message ({} if none)."""
    start = user.find(OPEN_TAG)
    end = user.find(CLOSE_TAG, start + 1)
    if start < 0 or end < 0:
        return {}
    try:
        payload = json.loads(user[start + len(OPEN_TAG) : end])
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _stated_inputs(activity: dict[str, Any], unit_scale_class: str) -> dict[str, Any]:
    return {
        "base_unit": activity.get("base_unit", "minutes"),
        "base_units": float(activity.get("base_units", 0.0)),
        "intensity": activity.get("intensity", "moderate"),
        "intensity_source": activity.get("intensity_source", "assumed"),
        "unit_scale_class": unit_scale_class,
    }


STUB_TEST_CELLS: tuple[tuple[str, str, int], ...] = (
    ("whole_body", "metabolic", 2),
    ("trunk_obliques", "muscular", 1),
)
"""The fixed test profile of `StubEstimatorClient(test_profile=True)`: a deliberately small,
generic profile. It is a wiring fixture, not an estimate of anything."""


def stub_test_payload(user: str) -> dict[str, Any]:
    """A deterministic answer that passes every check for the activity in `user`."""
    activity = extract_activity(user)
    stated = _stated_inputs(activity, "low")
    scaled = scaled_units(
        stated["base_units"],
        INTENSITY_MULTIPLIER[Intensity(stated["intensity"])],
        UNIT_SCALE[stated["base_unit"]]["low"],
    )
    return {
        "understood_as": "General activity (stub estimator test profile).",
        "cannot_estimate": False,
        "cannot_estimate_reason": "",
        "anchor_id": NO_ANCHOR,
        "anchor_fit": "none",
        "stated_inputs": stated,
        "regions": [
            {
                "region_id": region,
                "load_type": load_type,
                "level": level,
                "rule": "expert",
                "basis": "stub test profile",
            }
            for region, load_type, level in STUB_TEST_CELLS
        ],
        "structures": [],
        "model_values": [
            {"region_id": region, "load_type": load_type, "value": level_value(scaled, level)}
            for region, load_type, level in STUB_TEST_CELLS
        ],
        "ranked_regions": [region for region, _, _ in STUB_TEST_CELLS],
    }


def stub_cannot_estimate_payload(user: str) -> dict[str, Any]:
    return {
        "understood_as": "",
        "cannot_estimate": True,
        "cannot_estimate_reason": "Stub estimator: no language model configured.",
        "anchor_id": NO_ANCHOR,
        "anchor_fit": "none",
        "stated_inputs": _stated_inputs(extract_activity(user), "standard"),
        "regions": [],
        "structures": [],
        "model_values": [],
        "ranked_regions": [],
    }


class StubEstimatorClient:
    """Deterministic, network-free estimator for local dev and end-to-end tests."""

    model = "stub"
    effort = "medium"

    def __init__(self, *, test_profile: bool = False) -> None:
        self.test_profile = test_profile

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        payload = (
            stub_test_payload(user) if self.test_profile else stub_cannot_estimate_payload(user)
        )
        return EstimatorResponse(payload=payload)


# --- Anthropic ---------------------------------------------------------------------------------


def build_estimator_request_kwargs(
    *,
    model: str,
    effort: str,
    max_tokens: int,
    system: str,
    user: str,
    json_schema: dict[str, Any],
) -> dict[str, Any]:
    """Pure: the keyword arguments for `messages.create`.

    Structured output through `output_config.format`; adaptive thinking with the depth set by
    `output_config.effort`; one cache breakpoint at the end of the fixed system prompt. No
    tools, no `tool_choice`, no `temperature`, `top_p` or `top_k`: the model rejects them.
    """
    return {
        "model": model,
        "max_tokens": max_tokens,
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user}],
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": effort,
            "format": {"type": "json_schema", "schema": json_schema},
        },
    }


def usage_counts(usage: object) -> dict[str, int]:
    """Token counts of a response's `usage` (missing fields are left out). Never text."""
    counts: dict[str, int] = {}
    for name in (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    ):
        value = getattr(usage, name, None)
        if isinstance(value, int):
            counts[name] = value
    return counts


def extract_json_text(content: Iterable[object]) -> dict[str, Any]:
    """Pure: the JSON object in the first text block of a response's content."""
    for block in content:
        if getattr(block, "type", None) != "text":
            continue
        text = getattr(block, "text", None)
        if not isinstance(text, str):
            break
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise EstimatorClientError("invalid_json") from exc
        if not isinstance(payload, dict):
            raise EstimatorClientError("invalid_json")
        return payload
    raise EstimatorClientError("no_text_block")


class AnthropicEstimatorClient:
    """Structured output via `output_config.format` on the Anthropic Messages API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        effort: str = "medium",
        max_tokens: int = 16000,
        timeout_s: float = 60.0,
        workspace_id: str | None = None,
    ) -> None:
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        headers = {"anthropic-workspace-id": workspace_id} if workspace_id else None
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=timeout_s, max_retries=2, default_headers=headers
        )

    def sample(self, *, system: str, user: str, json_schema: dict[str, Any]) -> EstimatorResponse:
        kwargs = build_estimator_request_kwargs(
            model=self.model,
            effort=self.effort,
            max_tokens=self.max_tokens,
            system=system,
            user=user,
            json_schema=json_schema,
        )
        started = time.monotonic()
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.APITimeoutError as exc:
            raise EstimatorClientError("timeout") from exc
        except anthropic.RateLimitError as exc:
            raise EstimatorClientError("rate_limited") from exc
        except anthropic.APIStatusError as exc:
            raise EstimatorClientError(f"http_{exc.status_code}") from exc
        except anthropic.APIError as exc:  # connection errors, response validation
            raise EstimatorClientError("request_failed") from exc
        usage = usage_counts(getattr(response, "usage", None))
        latency_ms = int((time.monotonic() - started) * 1000)
        stop_reason = str(getattr(response, "stop_reason", None))
        logger.info(
            "estimator_usage model=%s effort=%s stop_reason=%s input=%s cache_read=%s "
            "cache_write=%s output=%s latency_ms=%d",
            self.model,
            self.effort,
            stop_reason,
            usage.get("input_tokens"),
            usage.get("cache_read_input_tokens"),
            usage.get("cache_creation_input_tokens"),
            usage.get("output_tokens"),
            latency_ms,
        )
        if stop_reason != STOP_OK:
            # `refusal` and `max_tokens` answers are not guaranteed to match the schema.
            raise EstimatorClientError(f"stop_{stop_reason}", usage=usage)
        try:
            payload = extract_json_text(response.content)
        except EstimatorClientError as exc:
            raise EstimatorClientError(exc.code, usage=usage) from exc
        return EstimatorResponse(
            payload=payload,
            stop_reason=stop_reason,
            usage=usage,
            response_id=getattr(response, "id", None),
            latency_ms=latency_ms,
        )
