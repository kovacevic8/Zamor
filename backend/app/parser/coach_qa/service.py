"""Ask Zamor orchestration: redirect -> model -> validate -> retry -> fallback.

`answer_question(question, pack, client)` (docs/COACH_QA.md "Flow"):
1. Normalise the question (`normalize_question`; `InvalidQuestionError` for empty or over 300
   characters, the endpoint's 422).
2. Deterministic redirect (`classify_question`): crisis, wellbeing, injury-prediction or
   health questions get a fixed text and the client is never called.
3. A pack without facts gets the fixed not-in-data text without a model call.
4. One model call with the facts and the delimited question; `validate_draft`.
5. On any problem, one retry (fallback model) with the problems quoted; a second failure gives
   the fixed fallback text. Model text that failed validation is never returned.
6. A draft with `not_in_data`, `health_question`, `distress` or `wellbeing` is replaced by the
   matching fixed text (`distress` gets the crisis text).

`LLMClientError` propagates (the backend decides what to show). Nothing here logs the question,
the facts or any answer text.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

from app.parser.client import COACH_QA_TOOL_NAME, LLMClient
from app.parser.coach_qa.classifier import classify_question
from app.parser.coach_qa.prompt import (
    COACH_QA_PROMPT_VERSION,
    build_coach_retry_message,
    build_coach_system_prompt,
    build_coach_user_message,
)
from app.parser.coach_qa.validator import CoachDraft, validate_draft
from app.schemas.coach_qa import (
    AnswerParagraph,
    CoachAnswer,
    FactPack,
    RedirectKind,
    normalize_question,
)

__all__ = [
    "CRISIS_TEXT",
    "FALLBACK_TEXT",
    "FIXED_TEXTS",
    "HEALTH_REDIRECT_TEXT",
    "INJURY_PREDICTION_REDIRECT_TEXT",
    "NOT_IN_DATA_TEXT",
    "WELLBEING_TEXT",
    "CoachQAOutcome",
    "answer_question",
    "run_coach_qa",
]

logger = logging.getLogger(__name__)

HEALTH_REDIRECT_TEXT = (
    "I can't help with pain, injury or health questions. A doctor, physio or other qualified "
    "professional is the right person to ask. I can answer questions about what you've logged."
)
INJURY_PREDICTION_REDIRECT_TEXT = (
    "Zamor describes the training you've logged. It can't tell whether you will get hurt, and it "
    "doesn't make forecasts about your body. For questions about your body, a doctor, physio or "
    "other qualified professional is the right person to ask. I can answer questions about your "
    "logged sessions, load and check-ins."
)
CRISIS_TEXT = (
    "It sounds like you might be going through something really hard. You don't have to deal "
    "with it alone. Please talk to someone you trust, like a parent, guardian, teacher or "
    "another adult you feel safe with. If you might not be safe right now, call your local "
    "emergency number. In the US you can call or text 988, and in the UK or Ireland you can "
    "call Samaritans on 116 123, any time."
)
"""Crisis redirect. The requested wording said "in danger"; the shared checker's `alarm` rule
flags "danger", so it reads "not be safe" instead (the checker is not weakened)."""
WELLBEING_TEXT = (
    "That sounds like a lot to carry. Talking to someone you trust, like a parent, guardian, "
    "teacher or doctor, can really help. If you ever feel unsafe, call your local emergency "
    "number. I can answer questions about what you've logged."
)
"""Wellbeing redirect (mood and mental health; docs/COACH_QA.md "Redirects")."""
NOT_IN_DATA_TEXT = (
    "I can't find that in your logged data. Try asking about a specific week, session, match "
    "or check-in."
)
FALLBACK_TEXT = (
    "I couldn't put together an answer from your logged data. Try asking about a specific week "
    "or session."
)
FIXED_TEXTS: tuple[str, ...] = (
    CRISIS_TEXT,
    WELLBEING_TEXT,
    HEALTH_REDIRECT_TEXT,
    INJURY_PREDICTION_REDIRECT_TEXT,
    NOT_IN_DATA_TEXT,
    FALLBACK_TEXT,
)
_REDIRECT_TEXTS: dict[RedirectKind, str] = {
    "crisis": CRISIS_TEXT,
    "wellbeing": WELLBEING_TEXT,
    "health": HEALTH_REDIRECT_TEXT,
    "injury_prediction": INJURY_PREDICTION_REDIRECT_TEXT,
}


_UNLOGGED_KINDS: frozenset[RedirectKind] = frozenset({"crisis", "wellbeing"})
"""Redirect kinds never written to logs (decided 2026-10-11)."""


@dataclass(frozen=True)
class CoachQAOutcome:
    """The answer plus metadata for the audit row and evals (no text worth storing).

    `attempt_errors` may quote fragments of model output: keep it out of storage and logs.
    """

    answer: CoachAnswer
    model: str | None
    """Model the accepted (or last) attempt went to; None when no model was called."""
    attempts: int
    attempt_errors: list[list[str]] = field(default_factory=list)
    raw_attempts: list[Any] = field(default_factory=list)
    """Unvalidated client outputs, for evals only."""


def _fixed(status: str, text: str, redirect_kind: RedirectKind | None = None) -> CoachAnswer:
    return CoachAnswer.model_validate(
        {
            "status": status,
            "paragraphs": [{"text": text, "citations": []}],
            "redirect_kind": redirect_kind,
            "prompt_version": COACH_QA_PROMPT_VERSION,
        }
    )


def redirect_answer(kind: RedirectKind) -> CoachAnswer:
    return _fixed("redirected", _REDIRECT_TEXTS[kind], kind)


def _from_draft(draft: CoachDraft) -> CoachAnswer:
    if draft.status == "distress":
        return redirect_answer("crisis")
    if draft.status == "wellbeing":
        return redirect_answer("wellbeing")
    if draft.status == "health_question":
        return redirect_answer("health")
    if draft.status == "not_in_data":
        return _fixed("not_in_data", NOT_IN_DATA_TEXT)
    return CoachAnswer(
        status="answered",
        paragraphs=[
            AnswerParagraph(text=p.text, citations=list(dict.fromkeys(p.citations)))
            for p in draft.paragraphs
        ],
        prompt_version=COACH_QA_PROMPT_VERSION,
    )


def run_coach_qa(question: str, pack: FactPack, client: LLMClient) -> CoachQAOutcome:
    """Full flow with metadata. See the module docstring."""
    text = normalize_question(question)
    kind = classify_question(text)
    if kind is not None:
        if kind in _UNLOGGED_KINDS:
            # Crisis and wellbeing redirects leave no trace of their kind in the logs.
            logger.info("coach qa redirected: prompt=%s", COACH_QA_PROMPT_VERSION)
        else:
            logger.info("coach qa redirected: kind=%s prompt=%s", kind, COACH_QA_PROMPT_VERSION)
        return CoachQAOutcome(answer=redirect_answer(kind), model=None, attempts=0)
    if not pack.facts:
        return CoachQAOutcome(
            answer=_fixed("not_in_data", NOT_IN_DATA_TEXT), model=None, attempts=0
        )

    system = build_coach_system_prompt()
    json_schema = CoachDraft.model_json_schema()
    model = client.model_for(False)
    raw: Any = client.complete_structured(
        system=system,
        user=build_coach_user_message(pack, text),
        tool_name=COACH_QA_TOOL_NAME,
        json_schema=json_schema,
        use_fallback=False,
    )
    raws: list[Any] = [raw]
    draft, errors = validate_draft(raw, pack)
    attempt_errors = [errors]
    if draft is None:
        model = client.model_for(True)
        raw = client.complete_structured(
            system=system,
            user=build_coach_retry_message(pack, text, raw, errors),
            tool_name=COACH_QA_TOOL_NAME,
            json_schema=json_schema,
            use_fallback=True,
        )
        raws.append(raw)
        draft, retry_errors = validate_draft(raw, pack)
        attempt_errors.append(retry_errors)
        if draft is None:
            logger.info(
                "coach qa fallback after two rejected attempts: facts=%d prompt=%s",
                len(pack.facts),
                COACH_QA_PROMPT_VERSION,
            )
            return CoachQAOutcome(
                answer=_fixed("fallback", FALLBACK_TEXT),
                model=model,
                attempts=2,
                attempt_errors=attempt_errors,
                raw_attempts=raws,
            )

    answer = _from_draft(draft)
    logger.info(
        "coach qa %s: paragraphs=%d attempts=%d facts=%d prompt=%s",
        answer.status,
        len(answer.paragraphs),
        len(raws),
        len(pack.facts),
        COACH_QA_PROMPT_VERSION,
    )
    return CoachQAOutcome(
        answer=answer,
        model=model,
        attempts=len(raws),
        attempt_errors=attempt_errors,
        raw_attempts=raws,
    )


def answer_question(question: str, pack: FactPack, client: LLMClient) -> CoachAnswer:
    """Question + fact pack -> `CoachAnswer` (redirect, answer, not-in-data or fallback)."""
    return run_coach_qa(question, pack, client).answer
