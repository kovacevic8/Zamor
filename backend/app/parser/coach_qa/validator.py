"""Validation of the model's Ask Zamor draft (docs/COACH_QA.md "Validation").

`validate_draft(raw, pack)` returns the accepted draft or the list of problems. A draft is
accepted only when all of these hold:

1. Strict shape (`CoachDraft`): a JSON object, `status` one of `answered` / `not_in_data` /
   `health_question` / `distress` / `wellbeing`, no extra keys; `answered` has 1-4
   paragraphs, each with non-blank text of at most 400 characters and 1-8 citations; the other
   statuses have no paragraphs.
2. Every citation is the id of a fact in the pack.
3. Every number in a paragraph is grounded in the facts that paragraph cites
   (`app.parser.coach_qa.numbers`).
4. Every paragraph passes `app.safety.language.find_violations` and the Q&A rules below
   (injury mention, causal, verdict, judgement, advice, safety verdict, medical, link).

Error strings name paragraph indexes and the offending number or rule; they may quote model
text (a number or a flagged phrase), so they are for the retry prompt and evals only, never for
storage or logs.
"""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.parser.coach_qa.numbers import ungrounded_numbers
from app.parser.service import format_validation_errors
from app.safety.language import find_violations
from app.schemas.coach_qa import (
    MAX_ANSWER_PARAGRAPHS,
    MAX_CITATIONS_PER_PARAGRAPH,
    MAX_PARAGRAPH_CHARS,
    FactPack,
)

__all__ = ["CoachDraft", "DraftParagraph", "DraftStatus", "qa_rule_violations", "validate_draft"]

DraftStatus = Literal["answered", "not_in_data", "health_question", "distress", "wellbeing"]

# Q&A-specific rules on top of the shared checker (docs/COACH_QA.md "Q&A language rules"):
# Ask Zamor answers from logged data only, so any mention of injuries, causal links, readiness
# or recovery verdicts, judgement, advice phrasing, safety verdicts, links or markup is rejected.
# The engine's own fixed wording ("tended to be followed by", "above the range most of your
# last 28 days fell in", "not enough values yet for the range", "not enough values this week
# for a 7-day average") stays allowed so the model can quote cited facts.
_QA_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("qa_injury_mention", re.compile(r"\binjur\w*", re.IGNORECASE)),
    (
        "qa_causal",
        re.compile(
            r"\b(?:caus(?:e|es|ed|ing)|because|due to|led to|leads? to|leading to|"
            r"result(?:s|ed|ing)? in|as a result of|means your body|your body is)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "qa_verdict",
        re.compile(
            r"\b(?:recovered|ready (?:to|for)|fresh(?:er|ness)?|well[- ]rested|"
            r"under (?:\w+ )?stress|overtrain\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "qa_judgement",
        re.compile(
            r"\b(?:great|good|bad|too much|too little|well done|impressive|worrying|"
            r"not enough(?! (?:values|data|entries|check-ins|days|weeks|nights)\b))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "qa_advice",
        re.compile(
            r"\b(?:i (?:would )?(?:recommend|suggest|advise)|recommend\w*|you (?:need|have|ought)"
            r" to|you must|you should|make sure|be careful|consider\w*|you could|you might want|"
            r"try to|take (?:a|some) (?:break|rest|day off|days off)|(?<!the )rest is|"
            r"(?:a )?good idea)\b",
            re.IGNORECASE,
        ),
    ),
    ("qa_safety_verdict", re.compile(r"\b(?:un)?safe(?:ly|ty)?\b", re.IGNORECASE)),
    ("qa_medical", re.compile(r"\b(?:doctor|physician|medic\w*|treatment)\b", re.IGNORECASE)),
    ("qa_link", re.compile(r"https?://|\bwww\.|<[a-z/!]", re.IGNORECASE)),
]


class DraftParagraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PARAGRAPH_CHARS),
    ]
    citations: list[Annotated[str, StringConstraints(max_length=64)]] = Field(
        min_length=1,
        max_length=MAX_CITATIONS_PER_PARAGRAPH,
        description="Ids of the facts this paragraph uses (from the facts).",
    )


class CoachDraft(BaseModel):
    """What the model returns through `answer_coach_question`."""

    model_config = ConfigDict(extra="forbid")

    status: DraftStatus
    paragraphs: list[DraftParagraph] = Field(default_factory=list, max_length=MAX_ANSWER_PARAGRAPHS)


def qa_rule_violations(text: str) -> list[tuple[str, str]]:
    """(rule, match) pairs for the Q&A-specific rules."""
    return [(rule, m.group(0)) for rule, pattern in _QA_RULES for m in pattern.finditer(text)]


def _paragraph_errors(index: int, text: str, citations: list[str], pack: FactPack) -> list[str]:
    by_id = pack.by_id()
    prefix = f"paragraphs.{index}"
    errors: list[str] = []
    unknown = [c for c in citations if c not in by_id]
    errors.extend(f"{prefix}.citations: '{c}' is not a fact id" for c in unknown)
    cited = [by_id[c] for c in dict.fromkeys(citations) if c in by_id]
    if not unknown:
        for token in ungrounded_numbers(text, cited):
            errors.append(
                f"{prefix}.text: the number '{token.text}' is not in the facts this paragraph "
                "cites (copy numbers exactly from a cited fact, as digits, or leave them out)"
            )
    errors.extend(
        f"{prefix}.text: wording not allowed ({v.rule}): '{v.match}'" for v in find_violations(text)
    )
    errors.extend(
        f"{prefix}.text: wording not allowed ({rule}): '{match}'"
        for rule, match in qa_rule_violations(text)
    )
    return errors


def validate_draft(raw: object, pack: FactPack) -> tuple[CoachDraft | None, list[str]]:
    """The accepted draft and no errors, or None and every problem found."""
    if not isinstance(raw, dict):
        return None, [f"<root>: model output was not a JSON object (got {type(raw).__name__})"]
    try:
        draft = CoachDraft.model_validate(raw, strict=False)
    except ValidationError as exc:
        return None, format_validation_errors(exc)
    if draft.status != "answered":
        if draft.paragraphs:
            return None, [f"paragraphs: must be empty when status is {draft.status}"]
        return draft, []
    if not draft.paragraphs:
        return None, ["paragraphs: an answered status needs at least one paragraph"]
    errors: list[str] = []
    for i, paragraph in enumerate(draft.paragraphs):
        errors.extend(_paragraph_errors(i, paragraph.text, paragraph.citations, pack))
    return (None, errors) if errors else (draft, [])
