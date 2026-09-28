"""LLM client boundary. All LLM calls go through this protocol so tests can use a fake.

Phase 1 (parser-engineer) implements `AnthropicClient` here using settings from
app.core.config. Tests must use `FakeLLMClient` and never call the network.
"""

from collections.abc import Sequence
from typing import Any, Protocol


class LLMClient(Protocol):
    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Return the tool-call arguments the model produced (unvalidated)."""
        ...


class FakeLLMClient:
    """Deterministic test double: returns queued responses in order and records calls."""

    def __init__(self, responses: Sequence[dict[str, Any]]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def complete_structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        self.calls.append(
            {"system": system, "user": user, "tool_name": tool_name, "json_schema": json_schema}
        )
        if not self._responses:
            raise RuntimeError("FakeLLMClient has no more queued responses")
        return self._responses.pop(0)
