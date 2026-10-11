"""Ask Zamor: answers about the athlete's logged training from engine facts (docs/COACH_QA.md).

Public API: `answer_question`, `run_coach_qa`, `classify_question`, `validate_draft`,
`extract_numbers`, the fixed texts, the prompt version and the fact-id helpers. Contract models
live in `app.schemas.coach_qa`.
"""

from app.parser.coach_qa.classifier import classify_question
from app.parser.coach_qa.facts import (
    analysis_fact_id,
    build_fact_pack,
    match_fact_id,
    profile_fact_id,
    recovery_fact_id,
    sample_fact_pack,
    session_fact_id,
    week_fact_id,
)
from app.parser.coach_qa.numbers import NumberToken, extract_numbers, ungrounded_numbers
from app.parser.coach_qa.prompt import COACH_QA_PROMPT_VERSION
from app.parser.coach_qa.service import (
    CRISIS_TEXT,
    FALLBACK_TEXT,
    FIXED_TEXTS,
    HEALTH_REDIRECT_TEXT,
    INJURY_PREDICTION_REDIRECT_TEXT,
    NOT_IN_DATA_TEXT,
    WELLBEING_TEXT,
    CoachQAOutcome,
    answer_question,
    run_coach_qa,
)
from app.parser.coach_qa.validator import CoachDraft, validate_draft

__all__ = [
    "COACH_QA_PROMPT_VERSION",
    "CRISIS_TEXT",
    "FALLBACK_TEXT",
    "FIXED_TEXTS",
    "HEALTH_REDIRECT_TEXT",
    "INJURY_PREDICTION_REDIRECT_TEXT",
    "NOT_IN_DATA_TEXT",
    "WELLBEING_TEXT",
    "CoachDraft",
    "CoachQAOutcome",
    "NumberToken",
    "analysis_fact_id",
    "answer_question",
    "build_fact_pack",
    "classify_question",
    "extract_numbers",
    "match_fact_id",
    "profile_fact_id",
    "recovery_fact_id",
    "run_coach_qa",
    "sample_fact_pack",
    "session_fact_id",
    "ungrounded_numbers",
    "validate_draft",
    "week_fact_id",
]
