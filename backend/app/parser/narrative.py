"""Weekly narrative: structured facts -> 2-4 cited paragraphs, or `SAFE_FALLBACK`.

`write_narrative(facts, client)` (docs/PARSER_CONTRACT.md "Weekly narrative"):
1. Render `NarrativeFacts` as JSON inside `<week_facts>` tags; call the client with tool-use
   against the `NarrativeDraft` schema.
2. Validate the draft; every cited session id must be one of the week's sessions.
3. On a validation or citation failure retry once (fallback model) with the problems quoted.
4. A second failure, or any paragraph the safety checker rejects (no retry: the model already
   produced forbidden wording once), yields `status: "fallback"` with one `SAFE_FALLBACK`
   paragraph citing every session of the week; `errors` says why.
5. `LLMClientError` propagates (the backend decides what to show).

The backend builds the facts (never the athlete's identity), never calls this for an empty
week, sets `generated_at`, and caches the report. Nothing here logs the facts or the text.
"""

import datetime as dt
import json
import logging
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.parser.client import NARRATIVE_TOOL_NAME, LLMClient
from app.parser.narrative_prompt import (
    NARRATIVE_PROMPT_VERSION,
    build_narrative_retry_message,
    build_narrative_system_prompt,
    build_narrative_user_message,
)
from app.parser.service import format_validation_errors
from app.safety.language import SAFE_FALLBACK, find_violations
from app.schemas.common import Sport
from app.schemas.load import SportShare
from app.schemas.wellness import VsUsual

__all__ = [
    "NARRATIVE_PROMPT_VERSION",
    "NARRATIVE_TOOL_NAME",
    "NarrativeDraft",
    "NarrativeFacts",
    "NarrativeParagraph",
    "NarrativeRegionFact",
    "NarrativeReport",
    "NarrativeSessionFact",
    "NarrativeWellness",
    "ReportParagraph",
    "WellnessMeans",
    "WellnessVsUsual",
    "render_facts",
    "write_narrative",
]

MAX_TOP_REGIONS = 5
MAX_DRAFT_PARAGRAPHS = 4
MAX_IDS_PER_PARAGRAPH = 10
MAX_PARAGRAPH_CHARS = 400

NarrativeStatus = Literal["ok", "fallback"]

logger = logging.getLogger(__name__)


# --- facts (built by the backend) ----------------------------------------------------------


class NarrativeSessionFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_date: dt.date
    sport: Sport
    session_rpe_load: float | None = Field(default=None, ge=0.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    unmapped: int = Field(default=0, ge=0)


class NarrativeRegionFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    total: float = Field(ge=0.0)
    change_vs_previous_week_pct: float | None = None


class WellnessMeans(BaseModel):
    """Mean of the week's check-ins per metric (1-7 scales)."""

    model_config = ConfigDict(extra="forbid")

    sleep_quality: float = Field(ge=1.0, le=7.0)
    fatigue: float = Field(ge=1.0, le=7.0)
    stress: float = Field(ge=1.0, le=7.0)
    soreness: float = Field(ge=1.0, le=7.0)


class WellnessVsUsual(BaseModel):
    """Per metric, the week compared with the athlete's own usual, as the API's descriptor.

    Same rule as the check-in API (`app.services.wellness.describe_vs_usual`, docs/API.md
    "Wellness"): "about your usual" within +-0.5 of the 28-day mean, else "above" / "below your
    usual"; null without a baseline. The backend fills it; the model only copies the words and
    never computes a comparison itself. Validates from a plain dict keyed by the four metrics.
    """

    model_config = ConfigDict(extra="forbid")

    sleep_quality: VsUsual | None = None
    fatigue: VsUsual | None = None
    stress: VsUsual | None = None
    soreness: VsUsual | None = None


class NarrativeWellness(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days_logged: int = Field(ge=0, le=7)
    means: WellnessMeans | None = None
    vs_usual: WellnessVsUsual | None = None


class NarrativeFacts(BaseModel):
    """Everything the narrative may talk about. No identity, no free text beyond KB names."""

    model_config = ConfigDict(extra="forbid")

    week_start: dt.date
    week_end: dt.date
    total_session_rpe_load: float = Field(ge=0.0)
    days_logged: int = Field(ge=0, le=7)
    completeness: float = Field(ge=0.0, le=1.0)
    change_vs_previous_week_pct: float | None = None
    change_vs_4_week_average_pct: float | None = None
    sessions: list[NarrativeSessionFact]
    top_regions: list[NarrativeRegionFact] = Field(default_factory=list, max_length=MAX_TOP_REGIONS)
    sport_mix: list[SportShare] = Field(default_factory=list)
    stale_estimates: int = Field(default=0, ge=0)
    unmapped_count: int = Field(default=0, ge=0)
    wellness: NarrativeWellness | None = None
    kb_version: str
    engine_version: str

    @property
    def session_ids(self) -> list[UUID]:
        """The week's session ids in facts order, without duplicates."""
        return list(dict.fromkeys(s.session_id for s in self.sessions))


# --- tool schema and report ----------------------------------------------------------------


class NarrativeParagraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Stripped before the length checks: whitespace-only text is a validation error (retry, then
    # fallback), never an empty paragraph with citation chips.
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PARAGRAPH_CHARS),
    ]
    session_ids: list[UUID] = Field(
        min_length=1,
        max_length=MAX_IDS_PER_PARAGRAPH,
        description="Ids of the sessions this paragraph describes (from the facts).",
    )


class NarrativeDraft(BaseModel):
    """What the model returns through `write_weekly_narrative`."""

    model_config = ConfigDict(extra="forbid")

    paragraphs: list[NarrativeParagraph] = Field(min_length=1, max_length=MAX_DRAFT_PARAGRAPHS)


class ReportParagraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    session_ids: list[UUID] = Field(min_length=1)


class NarrativeReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    week_start: dt.date
    status: NarrativeStatus
    paragraphs: list[ReportParagraph] = Field(min_length=1)
    model: str
    prompt_version: str
    generated_at: dt.datetime | None = None
    """Set by the backend when it stores the report."""
    errors: list[str] = Field(default_factory=list)
    """Why attempts were rejected (validation, citation or safety). Empty when the first
    attempt was accepted."""


# --- writing --------------------------------------------------------------------------------


def render_facts(facts: NarrativeFacts) -> str:
    """The facts as indented JSON (what goes between the `<week_facts>` tags)."""
    return json.dumps(facts.model_dump(mode="json"), indent=2, ensure_ascii=False)


def _citation_errors(draft: NarrativeDraft, known: set[UUID]) -> list[str]:
    errors: list[str] = []
    for i, paragraph in enumerate(draft.paragraphs):
        for j, session_id in enumerate(paragraph.session_ids):
            if session_id not in known:
                errors.append(
                    f"paragraphs.{i}.session_ids.{j}: {session_id} is not a session of this week"
                )
    return errors


def _validate(raw: object, known: set[UUID]) -> tuple[NarrativeDraft | None, list[str]]:
    if not isinstance(raw, dict):
        return None, [f"<root>: model output was not a JSON object (got {type(raw).__name__})"]
    try:
        draft = NarrativeDraft.model_validate(raw)
    except ValidationError as exc:
        return None, format_validation_errors(exc)
    errors = _citation_errors(draft, known)
    return (None, errors) if errors else (draft, [])


def _safety_errors(draft: NarrativeDraft) -> list[str]:
    return [
        f"paragraphs.{i}.text: {violation.rule}: '{violation.match}'"
        for i, paragraph in enumerate(draft.paragraphs)
        for violation in find_violations(paragraph.text)
    ]


def _fallback(facts: NarrativeFacts, model: str, errors: list[str]) -> NarrativeReport:
    return NarrativeReport(
        week_start=facts.week_start,
        status="fallback",
        paragraphs=[ReportParagraph(text=SAFE_FALLBACK, session_ids=facts.session_ids)],
        model=model,
        prompt_version=NARRATIVE_PROMPT_VERSION,
        errors=errors,
    )


def write_narrative(facts: NarrativeFacts, client: LLMClient) -> NarrativeReport:
    """Facts -> cited paragraphs, or the safe fallback. `LLMClientError` propagates.

    Raises `ValueError` for a week without sessions: the backend handles those without the
    model (there is nothing to cite).
    """
    if not facts.sessions:
        raise ValueError("write_narrative needs at least one session; empty weeks skip the model")
    known = set(facts.session_ids)
    facts_text = render_facts(facts)
    system = build_narrative_system_prompt()
    json_schema = NarrativeDraft.model_json_schema()

    model = client.model_for(False)
    raw: Any = client.complete_structured(
        system=system,
        user=build_narrative_user_message(facts_text),
        tool_name=NARRATIVE_TOOL_NAME,
        json_schema=json_schema,
        use_fallback=False,
    )
    draft, errors = _validate(raw, known)
    if draft is None:
        model = client.model_for(True)
        raw = client.complete_structured(
            system=system,
            user=build_narrative_retry_message(facts_text, raw, errors),
            tool_name=NARRATIVE_TOOL_NAME,
            json_schema=json_schema,
            use_fallback=True,
        )
        draft, retry_errors = _validate(raw, known)
        if draft is None:
            logger.info(
                "narrative fallback after two rejected attempts: sessions=%d prompt=%s",
                len(facts.sessions),
                NARRATIVE_PROMPT_VERSION,
            )
            return _fallback(facts, model, [*errors, *retry_errors])

    safety = _safety_errors(draft)
    if safety:
        logger.info(
            "narrative fallback after safety violations=%d sessions=%d prompt=%s",
            len(safety),
            len(facts.sessions),
            NARRATIVE_PROMPT_VERSION,
        )
        return _fallback(facts, model, [*errors, *safety])

    logger.info(
        "narrative ok: paragraphs=%d retried=%d sessions=%d prompt=%s",
        len(draft.paragraphs),
        int(bool(errors)),
        len(facts.sessions),
        NARRATIVE_PROMPT_VERSION,
    )
    return NarrativeReport(
        week_start=facts.week_start,
        status="ok",
        paragraphs=[
            ReportParagraph(text=p.text, session_ids=list(p.session_ids)) for p in draft.paragraphs
        ],
        model=model,
        prompt_version=NARRATIVE_PROMPT_VERSION,
        errors=errors,
    )
