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

import json
import logging
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Protocol

import anthropic

TOOL_DESCRIPTION = (
    "Record the athlete's training log as a structured session. Structure only: never load "
    "numbers, risk statements, diagnoses or advice. Leave unknown fields null."
)
NARRATIVE_TOOL_NAME = "write_weekly_narrative"
NARRATIVE_TOOL_DESCRIPTION = (
    "Write the athlete's week in words from the facts given, in plain second person. Every "
    "paragraph cites the session ids it describes; every number is copied from the facts. "
    "Descriptive only: no advice, no medical content, no forecasts, no judgements."
)
COACH_QA_TOOL_NAME = "answer_coach_question"
COACH_QA_TOOL_DESCRIPTION = (
    "Answer the athlete's question about their own logged training from the facts given. Every "
    "paragraph cites the fact ids it uses; every number is copied from a cited fact. "
    "Descriptive only: no advice, no medical content, no forecasts."
)
_TOOL_DESCRIPTIONS = {
    NARRATIVE_TOOL_NAME: NARRATIVE_TOOL_DESCRIPTION,
    COACH_QA_TOOL_NAME: COACH_QA_TOOL_DESCRIPTION,
}
"""Per-tool descriptions; tools not listed (the parser's `record_parsed_session`) use
`TOOL_DESCRIPTION`. A wording change here changes the prompt: bump the matching prompt version
(narrative 1.1.1 introduced `NARRATIVE_TOOL_DESCRIPTION`)."""
MAX_OUTPUT_TOKENS = 4096

logger = logging.getLogger(__name__)

SYSTEM_CACHE_BOUNDARY = "\n\n## Athlete context\n"
"""Where the parse prompt stops being the same for every request (`app/parser/prompt.py`):
everything before this heading is fixed rules; the athlete's context and the knowledge-base
slice for their sports follow. The narrative and Ask Zamor system prompts have no such heading
and are fixed as a whole."""

_EPHEMERAL: dict[str, str] = {"type": "ephemeral"}


def cached_system_blocks(system: str) -> list[dict[str, Any]]:
    """Pure: the system prompt as text blocks with one prompt-cache breakpoint.

    Prompt caching is a prefix match over tools, then system, then messages, so the breakpoint
    sits at the end of the part that never changes between requests: a later request with the
    same tool schema and the same fixed rules reads that prefix from the cache at a tenth of the
    input price instead of paying for it again (cache lifetime 5 minutes, refreshed on each
    read). The blocks concatenate back to exactly `system`: the model sees the same text.
    A prefix shorter than the model's minimum (4096 tokens on Haiku 4.5, 512 on Haiku 5.5) is
    simply not cached; the marker is then harmless.
    """
    cut = system.find(SYSTEM_CACHE_BOUNDARY)
    if cut <= 0:
        return [{"type": "text", "text": system, "cache_control": _EPHEMERAL}]
    return [
        {"type": "text", "text": system[:cut], "cache_control": _EPHEMERAL},
        {"type": "text", "text": system[cut:]},
    ]


_OPEN_TAG = "<athlete_log>"
_CLOSE_TAG = "</athlete_log>"
_STUB_NAME_MAX_CHARS = 120
_STUB_MAX_DURATION_MIN = 600.0
_STUB_IDS_PER_PARAGRAPH = 10
_STUB_MAX_PARAGRAPHS = 4
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
_TOTAL_LOAD = re.compile(r'"total_session_rpe_load":\s*(\d+(?:\.\d+)?)')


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


def _format_total(total: str) -> str:
    value = float(total)
    return str(int(value)) if value.is_integer() else f"{value:.1f}"


def stub_narrative(user: str) -> dict[str, Any]:
    """Deterministic `write_weekly_narrative` draft: one sentence citing every session id.

    Session ids are the UUIDs found in the user message (the facts block), the total is the
    `total_session_rpe_load` fact. Raises `LLMClientError` when no id is present (the backend
    never asks for an empty week). Ids beyond the tool schema's 10-per-paragraph cap go into
    further paragraphs (at most 4 paragraphs, so at most 40 ids).
    """
    ids = list(dict.fromkeys(m.group(0).lower() for m in _UUID.finditer(user)))
    if not ids:
        raise LLMClientError("stub narrator found no session ids in the facts")
    total_match = _TOTAL_LOAD.search(user)
    total = _format_total(total_match.group(1)) if total_match else "0"
    noun = "session" if len(ids) == 1 else "sessions"
    chunks = [
        ids[i : i + _STUB_IDS_PER_PARAGRAPH] for i in range(0, len(ids), _STUB_IDS_PER_PARAGRAPH)
    ][:_STUB_MAX_PARAGRAPHS]
    paragraphs: list[dict[str, Any]] = [
        {
            "text": (
                f"This week you logged {len(ids)} {noun}, an estimated total of {total} AU. "
                "(Written by the stub narrator.)"
            ),
            "session_ids": chunks[0],
        }
    ]
    paragraphs.extend(
        {
            "text": "These sessions are part of the estimated total above. "
            "(Written by the stub narrator.)",
            "session_ids": chunk,
        }
        for chunk in chunks[1:]
    )
    return {"paragraphs": paragraphs}


def stub_coach_answer(user: str) -> dict[str, Any]:
    """Deterministic `answer_coach_question` draft for dev and e2e.

    Cites the first `week_summary` fact found among the JSON fact lines of the user message and
    repeats only its label, so the draft always passes number grounding. Without a week summary
    it answers `not_in_data`.
    """
    for line in user.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            fact = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(fact, dict) and fact.get("kind") == "week_summary" and "id" in fact:
            return {
                "status": "answered",
                "paragraphs": [
                    {
                        "text": f"{fact.get('label', 'Weekly summary')}: the cited summary has "
                        "the details. (Written by the stub coach.)",
                        "citations": [str(fact["id"])],
                    }
                ],
            }
    return {"status": "not_in_data", "paragraphs": []}


class StubLLMClient:
    """Deterministic, network-free client for local dev and end-to-end tests.

    Output is intentionally low-confidence and asks the athlete to check every field. It never
    proposes matches or weather: its output has no `extras` key, which the parser reads as null.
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
        if tool_name == NARRATIVE_TOOL_NAME:
            return stub_narrative(user)
        if tool_name == COACH_QA_TOOL_NAME:
            return stub_coach_answer(user)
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
        "system": cached_system_blocks(system),
        "messages": [{"role": "user", "content": user}],
        "tools": [
            {
                "name": tool_name,
                "description": _TOOL_DESCRIPTIONS.get(tool_name, TOOL_DESCRIPTION),
                "input_schema": json_schema,
            }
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
        workspace_id: str | None = None,
    ) -> None:
        self.model = model
        self.fallback_model = fallback_model
        # An organisation-level key must name its workspace on every request.
        headers = {"anthropic-workspace-id": workspace_id} if workspace_id else None
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=timeout_s, max_retries=2, default_headers=headers
        )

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
        _log_usage(kwargs["model"], tool_name, getattr(response, "usage", None))
        return extract_tool_input(response.content)


def _log_usage(model: str, tool_name: str, usage: object) -> None:
    """Token counts only (never prompt or athlete text), so cache hits can be checked in logs."""
    if usage is None:
        return
    logger.info(
        "llm_usage model=%s tool=%s input=%s cache_read=%s cache_write=%s output=%s",
        model,
        tool_name,
        getattr(usage, "input_tokens", None),
        getattr(usage, "cache_read_input_tokens", None),
        getattr(usage, "cache_creation_input_tokens", None),
        getattr(usage, "output_tokens", None),
    )
