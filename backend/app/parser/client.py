"""LLM client boundary. All LLM calls go through this protocol so tests can use a fake.

Three implementations live here:

- `FakeLLMClient`: queued responses, records every call. Used by all tests. Never touches the
  network. Optional `model` / `fallback_model` names let tests check which model an attempt is
  attributed to.
- `StubLLMClient`: deterministic, no network, no key. Used for local dev and Playwright when
  `LLM_PROVIDER=stub`. It returns a low-confidence draft that always validates.
- `AnthropicClient`: the real provider. Model id and API key are passed in by the caller (from
  `app.core.config.Settings`); nothing is hard-coded here.

Every client answers `model_for(use_fallback)` with the model id a request goes to; the service
records it per attempt before sending, so the retry is attributed to the fallback model.

Request construction (`build_request_kwargs`), model choice (`choose_model`) and response
extraction (`extract_tool_input`) are pure helpers so they can be unit-tested without a network
call.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Protocol

import anthropic

TOOL_DESCRIPTION = (
    "Record the athlete's training log as a structured session. Structure only: never load "
    "numbers, risk statements, diagnoses or advice. Leave unknown fields null."
)
MAX_OUTPUT_TOKENS = 4096

_OPEN_TAG = "<athlete_log>"
_CLOSE_TAG = "</athlete_log>"
_STUB_NAME_MAX_CHARS = 120
_STUB_MAX_DURATION_MIN = 600.0


class LLMClientError(Exception):
    """The provider could not produce a tool call (transport, API, timeout, or no tool_use)."""


class LLMClient(Protocol):
    model: str
    """Primary model id. Use `model_for` to attribute a request to the model it went to."""

    def model_for(self, use_fallback: bool) -> str:
        """The model id a request with this `use_fallback` flag goes to."""
        ...

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        """Return the tool-call arguments the model produced (unvalidated)."""
        ...


def choose_model(model: str, fallback_model: str | None, use_fallback: bool) -> str:
    """Pure: the model a request goes to (the fallback only when asked for and configured)."""
    return fallback_model if use_fallback and fallback_model else model


class FakeLLMClient:
    """Deterministic test double: returns queued responses in order and records calls."""

    def __init__(
        self,
        responses: Sequence[dict[str, Any]],
        *,
        model: str = "fake",
        fallback_model: str | None = None,
    ) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.model = model
        self.fallback_model = fallback_model

    def model_for(self, use_fallback: bool) -> str:
        return choose_model(self.model, self.fallback_model, use_fallback)

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "system": system,
                "user": user,
                "tool_name": tool_name,
                "json_schema": json_schema,
                "use_fallback": use_fallback,
            }
        )
        if not self._responses:
            raise RuntimeError("FakeLLMClient has no more queued responses")
        return self._responses.pop(0)


# --- Stub client ---------------------------------------------------------------------------

_DELIMITED_TEXT = re.compile(
    re.escape(_OPEN_TAG) + r"\s*(.*?)\s*" + re.escape(_CLOSE_TAG), re.DOTALL
)
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_HOURS = re.compile(
    _NUMBER
    + r"\s*(?:hours?|hrs?|h)(?![a-z])(?:\s*(\d{1,2})(?:\s*(?:minutes?|mins?|m))?(?![a-z0-9]))?",
    re.IGNORECASE,
)
_MINUTES = re.compile(_NUMBER + r"\s*(?:minutes?|mins?)(?![a-z])", re.IGNORECASE)


def _stub_duration_min(text: str) -> float | None:
    """Deterministic duration extraction for the stub: `45 min`, `1.5 h`, `2 hours`, `1h30`."""
    hours = _HOURS.search(text)
    if hours:
        total = float(hours.group(1).replace(",", ".")) * 60.0
        if hours.group(2):
            total += float(hours.group(2))
    else:
        minutes = _MINUTES.search(text)
        if not minutes:
            return None
        total = float(minutes.group(1).replace(",", "."))
    if total <= 0:
        return None
    return min(round(total, 1), _STUB_MAX_DURATION_MIN)


def extract_delimited_text(user: str) -> str:
    """Return the athlete text between the `<athlete_log>` delimiters ('' if not found)."""
    match = _DELIMITED_TEXT.search(user)
    return match.group(1).strip() if match else ""


class StubLLMClient:
    """Deterministic, network-free client for local dev and end-to-end tests.

    Output is intentionally low-confidence and asks the athlete to check every field.
    """

    model = "stub"

    def model_for(self, use_fallback: bool) -> str:
        return self.model

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        text = extract_delimited_text(user)
        name_raw = text[:_STUB_NAME_MAX_CHARS].strip() or "logged session"
        duration = _stub_duration_min(text)
        return {
            "sport": "tennis",
            "session_date": None,
            "duration_min": duration,
            "session_rpe": None,
            "surface": None,
            "activities": [
                {
                    "name_raw": name_raw,
                    "canonical_id": None,
                    "kind": "sport_drill",
                    "duration_min": duration,
                    "confidence": 0.4,
                    "source": "reported",
                    "assumptions": [
                        "Stub parser used: no language model configured. Please check every field."
                    ],
                }
            ],
            "clarification": {
                "question": "What was this mostly?",
                "options": ["Hitting", "Fitness", "Mixed"],
                "activity_index": 0,
                "reason": "The mix decides which movement patterns apply.",
            },
            "overall_confidence": 0.4,
            "notes": None,
        }


# --- Anthropic client ----------------------------------------------------------------------


def build_request_kwargs(
    *,
    model: str,
    fallback_model: str | None,
    use_fallback: bool,
    system: str,
    user: str,
    tool_name: str,
    json_schema: dict[str, Any],
) -> dict[str, Any]:
    """Pure: the keyword arguments for `messages.create` (forced tool call, one user turn)."""
    return {
        "model": choose_model(model, fallback_model, use_fallback),
        "max_tokens": MAX_OUTPUT_TOKENS,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "tools": [
            {"name": tool_name, "description": TOOL_DESCRIPTION, "input_schema": json_schema}
        ],
        "tool_choice": {"type": "tool", "name": tool_name},
    }


def extract_tool_input(content: Iterable[object]) -> dict[str, Any]:
    """Pure: the `input` of the first `tool_use` block in a response's content.

    Works on SDK blocks and on any object exposing `type` / `input` attributes.
    """
    for block in content:
        if getattr(block, "type", None) != "tool_use":
            continue
        payload = getattr(block, "input", None)
        if isinstance(payload, Mapping):
            return dict(payload)
        raise LLMClientError("tool_use block input is not a JSON object")
    raise LLMClientError("model response contained no tool_use block")


class AnthropicClient:
    """Structured output via forced tool use on the Anthropic Messages API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        fallback_model: str | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        self.model = model
        self.fallback_model = fallback_model
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout_s, max_retries=2)

    def model_for(self, use_fallback: bool) -> str:
        return choose_model(self.model, self.fallback_model, use_fallback)

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
        use_fallback: bool = False,
    ) -> dict[str, Any]:
        kwargs = build_request_kwargs(
            model=self.model,
            fallback_model=self.fallback_model,
            use_fallback=use_fallback,
            system=system,
            user=user,
            tool_name=tool_name,
            json_schema=json_schema,
        )
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.APIStatusError as exc:
            raise LLMClientError(
                f"provider returned HTTP {exc.status_code} ({type(exc).__name__})"
            ) from exc
        except anthropic.APIError as exc:  # connection errors, timeouts, response validation
            raise LLMClientError(f"provider request failed ({type(exc).__name__})") from exc
        return extract_tool_input(response.content)
