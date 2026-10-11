"""`parse_session`: athlete text -> validated `ParsedSession` (or `ParseFailure`).

Flow (see docs/PARSER_CONTRACT.md):
1. Build the system prompt and a user message with the text inside `<athlete_log>` tags.
2. Call the client with tool-use against the `ParsedSession` JSON schema plus an optional
   `extras` key (`SessionExtras`: matches, weather context; `app.parser.extras`).
3. Unwrap a `{"session": {...}, "extras": ...}` envelope when the required session keys are
   absent at the top level (`extras.unwrap_envelope`; recorded on the attempt, never adds
   data). Validate the `ParsedSession` part. On failure retry once (fallback model), quoting the
   validation errors and the previous output as delimited data. Each attempt records the model
   it went to. The `extras` part never causes a retry or a failure.
4. Second failure -> `ParseFailure` with the raw output preserved.
5. Replace unknown knowledge-base ids with null (lower confidence, add an assumption).
6. Enforce the athlete's confirmed vocabulary (the saved mapping wins over the model).
7. Validate `extras` leniently: invalid parts are dropped, recorded in `extras_errors`, and the
   first activity gets an assumption asking the athlete to add them.
8. Scrub `notes` / `assumptions` / `clarification` that break the safety language rules.

`parse_or_resolve` puts the zero-call vocabulary path (`app.parser.vocabulary.resolve_exact`)
in front of `parse_session`; its draft gets the same safety scrub (step 8). Nothing here logs
the athlete's text; log lines carry lengths and ids only.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from app.knowledge.models import KnowledgeBase
from app.parser.client import LLMClient
from app.parser.context import AthleteContext
from app.parser.extras import (
    add_extras_assumptions,
    split_tool_output,
    tool_json_schema,
    unwrap_envelope,
    validate_extras,
)
from app.parser.prompt import (
    build_retry_message,
    build_system_prompt,
    build_user_message,
    render_raw_output,
)
from app.parser.vocabulary import enforce, find_phrases, resolve_exact
from app.safety.language import find_violations
from app.schemas.parsed_session import ParsedSession, ParseFailure
from app.schemas.tennis import SessionExtras

PROMPT_VERSION = "1.2.2"
TOOL_NAME = "record_parsed_session"
VOCABULARY_MODEL = "none:vocabulary"
"""`ParseOutcome.model` on the vocabulary path (no model was called)."""
UNKNOWN_ID_CONFIDENCE_PENALTY = 0.2
MAX_ASSUMPTIONS = 10
_NAME_IN_ASSUMPTION_MAX_CHARS = 80

ParsePath = Literal["llm", "vocabulary"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParseAttempt:
    raw_output: dict[str, Any] | None
    """What the client returned, unvalidated. None when it was not a JSON object."""
    errors: list[str]
    """Validation errors; empty on success."""
    latency_ms: int
    model: str
    """Model id the request went to (`client.model_for(use_fallback)`)."""
    envelope_unwrapped: bool = False
    """The model wrapped the session in `{"session": {...}, "extras": ...}` and it was unwrapped
    before validation (`extras.unwrap_envelope`). `raw_output` keeps what the model sent."""


@dataclass(frozen=True)
class ParseOutcome:
    result: ParsedSession | ParseFailure
    attempts: list[ParseAttempt]
    """1 or 2 attempts on the LLM path; empty on the vocabulary path."""
    prompt_version: str
    kb_version: str
    model: str
    """Model of the last attempt (the fallback model when the retry used one), or
    `VOCABULARY_MODEL` when no model was called."""
    safety_scrubbed: list[str]
    """Paths removed by the safety scrub, e.g. "notes", "activities[0].assumptions[1]"."""
    vocabulary_enforced: list[str] = field(default_factory=list)
    """Paths changed by the confirmed vocabulary, e.g. "activities[1].canonical_id"."""
    path: ParsePath = "llm"
    """"vocabulary" when `parse_or_resolve` built the draft without a model call."""
    extras: SessionExtras | None = None
    """Matches and weather context proposed from the text (LLM path, success only). None when
    the text reported neither, on a failure, and on the vocabulary path."""
    extras_errors: list[str] = field(default_factory=list)
    """Why parts of the model's `extras` were dropped (paths and messages, no athlete text)."""

    @property
    def status(self) -> Literal["success", "failure"]:
        return "success" if isinstance(self.result, ParsedSession) else "failure"

    @property
    def latency_ms(self) -> int:
        return sum(a.latency_ms for a in self.attempts)

    @property
    def envelope_unwraps(self) -> int:
        """How many attempts had their `{"session": ...}` envelope unwrapped."""
        return sum(1 for a in self.attempts if a.envelope_unwrapped)


def format_validation_errors(exc: ValidationError) -> list[str]:
    """`activities.2.load_kg: Value error, load_kg requires sets and reps` style lines."""
    lines: list[str] = []
    for err in exc.errors(include_url=False, include_context=False, include_input=False):
        loc = ".".join(str(part) for part in err["loc"]) or "<root>"
        lines.append(f"{loc}: {err['msg']}")
    return lines


@dataclass(frozen=True)
class _AttemptResult:
    attempt: ParseAttempt
    session: ParsedSession | None
    raw: object
    extras_raw: object = None
    """The unvalidated `extras` value of a successful attempt (None when absent)."""


def _run_attempt(
    client: LLMClient,
    *,
    system: str,
    user: str,
    json_schema: dict[str, Any],
    use_fallback: bool,
) -> _AttemptResult:
    model = client.model_for(use_fallback)  # resolved before the request so a raise knows it
    started = time.perf_counter()
    raw: object = client.complete_structured(
        system=system,
        user=user,
        tool_name=TOOL_NAME,
        json_schema=json_schema,
        use_fallback=use_fallback,
    )
    latency_ms = max(0, round((time.perf_counter() - started) * 1000))

    if not isinstance(raw, dict):
        errors = [f"<root>: model output was not a JSON object (got {type(raw).__name__})"]
        return _AttemptResult(ParseAttempt(None, errors, latency_ms, model), None, raw)

    raw_output: dict[str, Any] = dict(raw)
    unwrapped = unwrap_envelope(raw_output)
    session_part, extras_raw = split_tool_output(raw_output if unwrapped is None else unwrapped)
    was_unwrapped = unwrapped is not None
    try:
        session = ParsedSession.model_validate(session_part)
    except ValidationError as exc:
        errors = format_validation_errors(exc)
        return _AttemptResult(
            ParseAttempt(raw_output, errors, latency_ms, model, was_unwrapped), None, raw
        )
    return _AttemptResult(
        ParseAttempt(raw_output, [], latency_ms, model, was_unwrapped), session, raw, extras_raw
    )


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def apply_kb_constraint(session: ParsedSession, kb: KnowledgeBase) -> ParsedSession:
    """Null out ids the knowledge base does not know; lower confidence; add an assumption."""
    data = session.model_dump()
    changed = False
    for item in data["activities"]:
        canonical_id = item["canonical_id"]
        if canonical_id is None or canonical_id in kb.activities:
            continue
        changed = True
        item["canonical_id"] = None
        item["confidence"] = round(
            max(0.0, float(item["confidence"]) - UNKNOWN_ID_CONFIDENCE_PENALTY), 3
        )
        name = _truncate(str(item["name_raw"]), _NAME_IN_ASSUMPTION_MAX_CHARS)
        note = f"'{name}' had no knowledge-base match; mapping removed"
        assumptions: list[str] = list(item["assumptions"])
        if len(assumptions) >= MAX_ASSUMPTIONS:
            assumptions[-1] = note
        else:
            assumptions.append(note)
        item["assumptions"] = assumptions
    if not changed:
        return session
    return ParsedSession.model_validate(data)


def scrub_unsafe_text(session: ParsedSession) -> tuple[ParsedSession, list[str]]:
    """Remove free-text fields that violate docs/SAFETY_AND_LANGUAGE.md. Returns the paths."""
    scrubbed: list[str] = []
    data = session.model_dump()

    if data["notes"] and find_violations(data["notes"]):
        data["notes"] = None
        scrubbed.append("notes")

    for i, item in enumerate(data["activities"]):
        kept: list[str] = []
        for j, assumption in enumerate(item["assumptions"]):
            if find_violations(assumption):
                scrubbed.append(f"activities[{i}].assumptions[{j}]")
            else:
                kept.append(assumption)
        item["assumptions"] = kept

    clarification = data["clarification"]
    if clarification is not None:
        texts = [clarification["question"], clarification["reason"], *clarification["options"]]
        if any(find_violations(t) for t in texts):
            data["clarification"] = None
            scrubbed.append("clarification")

    if not scrubbed:
        return session, []
    return ParsedSession.model_validate(data), scrubbed


def parse_session(
    text: str,
    athlete_context: AthleteContext,
    client: LLMClient,
    kb: KnowledgeBase,
) -> ParseOutcome:
    """Turn athlete text into a `ParsedSession`; never raises on bad model output.

    Always one LLM call (two on a validation retry). Client errors (`LLMClientError`, or
    `RuntimeError` from an exhausted fake) propagate.
    """
    system = build_system_prompt(athlete_context, kb)
    json_schema = tool_json_schema()
    attempts: list[ParseAttempt] = []

    first = _run_attempt(
        client,
        system=system,
        user=build_user_message(text),
        json_schema=json_schema,
        use_fallback=False,
    )
    attempts.append(first.attempt)
    session = first.session
    extras_raw = first.extras_raw

    if session is None:
        second = _run_attempt(
            client,
            system=system,
            user=build_retry_message(text, first.raw, first.attempt.errors),
            json_schema=json_schema,
            use_fallback=True,
        )
        attempts.append(second.attempt)
        session = second.session
        extras_raw = second.extras_raw
        if session is None:
            logger.info(
                "parse_session failed validation twice: unwrapped=%d text_len=%d kb=%s prompt=%s",
                sum(1 for a in attempts if a.envelope_unwrapped),
                len(text),
                kb.version,
                PROMPT_VERSION,
            )
            failure = ParseFailure(
                raw_text=render_raw_output(second.raw), errors=second.attempt.errors
            )
            return ParseOutcome(
                result=failure,
                attempts=attempts,
                prompt_version=PROMPT_VERSION,
                kb_version=kb.version,
                model=attempts[-1].model,
                safety_scrubbed=[],
            )

    session = apply_kb_constraint(session, kb)
    enforced: list[str] = []
    if athlete_context.vocabulary:
        matches = find_phrases(text, athlete_context.vocabulary)
        session, enforced = enforce(session, matches, kb)
    extras = validate_extras(extras_raw, text)
    session = add_extras_assumptions(session, extras, MAX_ASSUMPTIONS)
    session, scrubbed = scrub_unsafe_text(session)
    scrubbed.extend(extras.scrubbed)
    logger.info(
        "parse_session ok: attempts=%d activities=%d enforced=%d scrubbed=%d matches=%d "
        "extras_errors=%d unwrapped=%d text_len=%d kb=%s prompt=%s",
        len(attempts),
        len(session.activities),
        len(enforced),
        len(scrubbed),
        len(extras.extras.matches) if extras.extras else 0,
        len(extras.errors),
        sum(1 for a in attempts if a.envelope_unwrapped),
        len(text),
        kb.version,
        PROMPT_VERSION,
    )
    return ParseOutcome(
        result=session,
        attempts=attempts,
        prompt_version=PROMPT_VERSION,
        kb_version=kb.version,
        model=attempts[-1].model,
        safety_scrubbed=scrubbed,
        vocabulary_enforced=enforced,
        extras=extras.extras,
        extras_errors=list(extras.errors),
    )


def parse_or_resolve(
    text: str,
    athlete_context: AthleteContext,
    client: LLMClient,
    kb: KnowledgeBase,
) -> ParseOutcome:
    """Vocabulary first, then the LLM: an exact confirmed phrase never reaches the model.

    Repeat phrases ("same as last time") are the backend's job (`vocabulary.detect_repeat`
    before calling this). On the vocabulary path the outcome has no attempts, `model`
    `VOCABULARY_MODEL`, `latency_ms` 0, `path` "vocabulary" and `extras` None.
    """
    draft = (
        resolve_exact(text, athlete_context.vocabulary, kb) if athlete_context.vocabulary else None
    )
    if draft is None:
        return parse_session(text, athlete_context, client, kb)
    # The draft quotes the athlete's saved phrase ("Matched your saved phrase '...'"), so it
    # goes through the same safety scrub as a model draft.
    draft, scrubbed = scrub_unsafe_text(draft)
    logger.info(
        "parse resolved by vocabulary: text_len=%d scrubbed=%d kb=%s prompt=%s",
        len(text),
        len(scrubbed),
        kb.version,
        PROMPT_VERSION,
    )
    return ParseOutcome(
        result=draft,
        attempts=[],
        prompt_version=PROMPT_VERSION,
        kb_version=kb.version,
        model=VOCABULARY_MODEL,
        safety_scrubbed=scrubbed,
        vocabulary_enforced=[],
        path="vocabulary",
    )
