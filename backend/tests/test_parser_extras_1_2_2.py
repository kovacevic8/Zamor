"""Prompt 1.2.2 / Phase 5 T0: a match result without a score (`score` null) and `retired_by`.

Decision record: docs/PROGRESS.md "Decisions" 2026-10-11 items 1-2. Fake client only, no
network.
"""

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext
from app.parser.eval_runner import GoldCase, load_gold, score_case
from app.parser.extras import (
    DETAILS_ASSUMPTION,
    SCORE_ASSUMPTION,
    result_is_grounded,
    retired_by_is_grounded,
    score_is_grounded,
    tool_json_schema,
    validate_extras,
)
from app.parser.prompt import EXTRAS_RULES, build_system_prompt
from app.parser.service import PROMPT_VERSION, ParseOutcome, parse_session
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import MatchIn, MatchResult, RetiredBy, SessionExtras

GOLD_PATH = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"


def _context() -> AthleteContext:
    return AthleteContext(
        primary_sport=Sport.TENNIS, handedness=Handedness.RIGHT, today=date(2026, 9, 28)
    )


def _session(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "tennis",
        "duration_min": 120,
        "activities": [
            {
                "name_raw": "match",
                "canonical_id": "tennis_match",
                "kind": "match",
                "duration_min": 120,
                "confidence": 0.9,
                "assumptions": [],
            }
        ],
        "overall_confidence": 0.9,
    }
    base.update(overrides)
    return base


def _parse(text: str, extras: Any, kb: KnowledgeBase) -> ParseOutcome:
    return parse_session(text, _context(), FakeLLMClient([{**_session(), "extras": extras}]), kb)


def _one(raw_match: dict[str, Any], text: str) -> tuple[MatchIn | None, list[str], bool, bool]:
    result = validate_extras({"matches": [raw_match]}, text)
    match = result.extras.matches[0] if result.extras else None
    return match, result.errors, result.match_dropped, result.details_dropped


# --- word grounding ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("result", "text", "grounded"),
    [
        (MatchResult.LOST, "Lost in three sets, 2h on hard.", True),
        (MatchResult.LOST, "lost in the third", True),
        (MatchResult.LOST, "Won in straight sets", False),
        (MatchResult.WON, "won in straight sets", True),
        (MatchResult.WON, "beat my rival in a tight one", True),
        (MatchResult.WON, "got beaten in a tight one", False),
        (MatchResult.WON, "Lost in three", False),
        (MatchResult.RETIRED, "retired hurt after 30 min", True),
        (MatchResult.RETIRED, "stopped for rain", False),
        (MatchResult.WALKOVER, "got a walkover", True),
        (MatchResult.WALKOVER, "won", False),
        (MatchResult.UNFINISHED, "rained off after an hour", True),
        (MatchResult.UNFINISHED, "we didn't finish", True),
        (MatchResult.UNFINISHED, "stopped for rain", True),
        (MatchResult.UNFINISHED, "2h of hitting", False),
    ],
)
def test_result_is_grounded(result: MatchResult, text: str, grounded: bool) -> None:
    assert result_is_grounded(result, text) is grounded


@pytest.mark.parametrize(
    ("retired_by", "text", "grounded"),
    [
        (RetiredBy.SELF, "I retired at 1-2 in the second", True),
        (RetiredBy.SELF, "i had to retire with cramp", True),
        (RetiredBy.SELF, "I pulled out after the first set", True),
        (RetiredBy.SELF, "League match, retired hurt after 30 min.", True),
        (RetiredBy.SELF, "he retired hurt at 6-4 2-1", False),
        (RetiredBy.SELF, "my opponent retired", False),
        (RetiredBy.SELF, "retired at 6-4 2-1", False),  # nobody named: not explicit
        (RetiredBy.OPPONENT, "6-4 2-1 when my opponent retired hurt", True),
        (RetiredBy.OPPONENT, "Opponent retired", True),
        (RetiredBy.OPPONENT, "up a set when he retired", True),
        (RetiredBy.OPPONENT, "she had to retire", True),
        (RetiredBy.OPPONENT, "they pulled out in the second", True),
        (RetiredBy.OPPONENT, "won after my opponent's retirement", True),
        (RetiredBy.OPPONENT, "I retired at 1-2", False),
        (RetiredBy.OPPONENT, "retired at 6-4 2-1", False),
    ],
)
def test_retired_by_is_grounded(retired_by: RetiredBy, text: str, grounded: bool) -> None:
    assert retired_by_is_grounded(retired_by, text) is grounded


def test_a_missing_score_has_nothing_to_ground() -> None:
    assert score_is_grounded(None, "anything") is True


# --- validation: scoreless matches ------------------------------------------------------------


def test_a_result_without_a_score_is_kept_with_a_null_score() -> None:
    match, errors, dropped, details = _one({"score": None, "result": "lost"}, "Lost in three")
    assert match == MatchIn(score=None, result=MatchResult.LOST)
    assert (errors, dropped, details) == ([], False, False)
    omitted, errors, _, _ = _one({"result": "lost"}, "Lost in three")  # key omitted = null
    assert omitted == match and errors == []


def test_a_scoreless_result_not_in_the_text_is_dropped_as_invented(kb: KnowledgeBase) -> None:
    match, errors, dropped, _ = _one({"score": None, "result": "won"}, "Lost in three sets")
    assert match is None and dropped
    assert errors == [
        "extras.matches.0.result: no score and the result is not in the athlete's text; dropped"
    ]
    outcome = _parse("2h of practice", {"matches": [{"score": None, "result": "lost"}]}, kb)
    assert outcome.extras is None
    assert isinstance(outcome.result, ParsedSession)
    assert SCORE_ASSUMPTION in outcome.result.activities[0].assumptions


def test_a_scoreless_match_consumes_no_score_pair() -> None:
    text = "Two matches: won the first 6-3 6-2, lost the second."
    raw = {
        "matches": [
            {"score": None, "result": "lost"},
            {"score": "6-3 6-2", "result": "won"},
        ]
    }
    result = validate_extras(raw, text)
    assert result.errors == []
    assert result.extras is not None
    assert [(m.score, m.result) for m in result.extras.matches] == [
        (None, MatchResult.LOST),
        ("6-3 6-2", MatchResult.WON),
    ]


def test_a_scoreless_walkover_needs_a_walkover_word() -> None:
    kept, _, _, _ = _one({"score": None, "result": "walkover"}, "got a walkover in round 2")
    assert kept is not None and kept.score is None
    dropped, _, was_dropped, _ = _one({"score": None, "result": "walkover"}, "round 2 today")
    assert dropped is None and was_dropped


# --- validation: retired_by -------------------------------------------------------------------


def test_retired_by_from_explicit_words_is_kept() -> None:
    text = "it was 6-4 2-1 when my opponent retired hurt"
    match, errors, _, _ = _one(
        {"score": "6-4 2-1 ret", "result": "retired", "retired_by": "opponent"}, text
    )
    assert match is not None and match.retired_by is RetiredBy.OPPONENT and errors == []
    match, errors, _, _ = _one(
        {"score": None, "result": "retired", "retired_by": "self"}, "retired hurt after 30 min"
    )
    assert match is not None and match.retired_by is RetiredBy.SELF and errors == []


def test_a_score_ending_in_ret_allows_retired_by_with_another_result() -> None:
    match, errors, _, _ = _one(
        {"score": "6-4 2-1 ret", "result": "won", "retired_by": "opponent"},
        "won, 6-4 2-1 and then he retired",
    )
    assert match is not None and match.retired_by is RetiredBy.OPPONENT and errors == []


def test_retired_by_not_stated_is_nulled_and_the_match_kept_without_a_note() -> None:
    match, errors, dropped, details = _one(
        {"score": "6-4 2-1 ret", "result": "retired", "retired_by": "self"},
        "6-4 2-1 when my opponent retired",
    )
    assert match is not None and match.retired_by is None and match.score == "6-4 2-1 ret"
    assert errors == ["extras.matches.0.retired_by: not stated in the athlete's text; removed"]
    assert (dropped, details) == (False, False)


def test_retired_by_that_does_not_pair_is_nulled_as_a_detail() -> None:
    match, errors, dropped, details = _one(
        {"score": "6-4 6-4", "result": "won", "retired_by": "opponent"},
        "won 6-4 6-4, he retired from the club league after",
    )
    assert match is not None and match.retired_by is None and match.score == "6-4 6-4"
    assert len(errors) == 1 and errors[0].startswith("extras.matches.0.retired_by: Value error")
    assert "6-4" not in errors[0]  # paths and messages only, never the athlete's values
    assert (dropped, details) == (False, True)


@pytest.mark.parametrize("value", ["both", 3, ["self"]])
def test_an_invalid_retired_by_value_is_nulled_as_a_detail(value: Any) -> None:
    match, errors, dropped, details = _one(
        {"score": "ret", "result": "retired", "retired_by": value}, "I retired before it started"
    )
    assert match is not None and match.retired_by is None and match.score == "ret"
    assert errors and all(e.startswith("extras.matches.0.retired_by: ") for e in errors)
    assert (dropped, details) == (False, True)


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_retired_by_is_null(blank: str) -> None:
    match, errors, _, details = _one(
        {"score": "ret", "result": "retired", "retired_by": blank}, "I retired"
    )
    assert match is not None and match.retired_by is None
    assert errors == [] and details is False


def test_retired_by_on_a_dropped_match_adds_only_the_score_note(kb: KnowledgeBase) -> None:
    outcome = _parse(
        "I retired at 1-2",
        {"matches": [{"score": "6-0 6-0", "result": "lost", "retired_by": "self"}]},
        kb,
    )
    assert outcome.extras is None
    assert isinstance(outcome.result, ParsedSession)
    notes = outcome.result.activities[0].assumptions
    assert SCORE_ASSUMPTION in notes and DETAILS_ASSUMPTION not in notes


def test_full_parse_keeps_a_scoreless_retirement_by_the_athlete(kb: KnowledgeBase) -> None:
    outcome = _parse(
        "League match, retired hurt after 30 min.",
        {"matches": [{"score": None, "result": "retired", "retired_by": "self"}]},
        kb,
    )
    assert outcome.extras == SessionExtras(
        matches=[MatchIn(result=MatchResult.RETIRED, retired_by=RetiredBy.SELF)]
    )
    assert outcome.extras_errors == []


# --- tool schema and prompt -------------------------------------------------------------------


def test_tool_schema_describes_a_nullable_score_and_retired_by() -> None:
    props = tool_json_schema()["$defs"]["MatchIn"]["properties"]
    assert (
        "Null when the athlete reported a result without a score" in props["score"]["description"]
    )
    assert "Never invented" in props["score"]["description"]
    description = props["retired_by"]["description"]
    assert "'self' only when the athlete says they retired" in description
    assert "Null otherwise" in description


def test_prompt_1_2_2_extras_rules(kb: KnowledgeBase) -> None:
    assert PROMPT_VERSION == "1.3.1"  # 1.3.0 (Phase 7) and 1.3.1 leave the extras section unchanged
    assert '("lost in three" -> {"score": null, "result": "lost"})' in EXTRAS_RULES
    assert "gets no entry; keep it in `notes`" not in EXTRAS_RULES
    assert '- `retired_by`: "self" only when the athlete says they retired' in EXTRAS_RULES
    assert '"opponent" only when they say the opponent did' in EXTRAS_RULES
    assert "otherwise null." in EXTRAS_RULES
    assert "Never invent, complete or guess a score." in EXTRAS_RULES
    assert EXTRAS_RULES in build_system_prompt(_context(), kb)


# --- eval runner ------------------------------------------------------------------------------


def _gold(text: str, expected: SessionExtras) -> GoldCase:
    return GoldCase(
        id="c",
        input=text,
        expected=ParsedSession.model_validate(_session()),
        context=_context(),
        expected_extras=expected,
    )


def _checks(case: GoldCase, outcome: ParseOutcome) -> dict[str, list[bool]]:
    out: dict[str, list[bool]] = {}
    for check in score_case(case, outcome, None).checks:
        if check.metric.startswith("extras_"):
            out.setdefault(check.metric, []).append(check.ok)
    return out


def test_eval_null_score_counts_only_on_a_present_match(kb: KnowledgeBase) -> None:
    text = "Lost in three sets"
    expected = SessionExtras(matches=[MatchIn(result=MatchResult.LOST)])
    good = _parse(text, {"matches": [{"score": None, "result": "lost"}]}, kb)
    assert _checks(_gold(text, expected), good) == {
        "extras_match_count": [True],
        "extras_score": [True],
        "extras_result": [True],
    }
    missing = _parse(text, None, kb)
    assert _checks(_gold(text, expected), missing)["extras_score"] == [False]


def test_eval_scores_retired_by_where_the_gold_sets_it(kb: KnowledgeBase) -> None:
    text = "6-4 2-1 when my opponent retired"
    expected = SessionExtras(
        matches=[
            MatchIn(score="6-4 2-1 ret", result=MatchResult.RETIRED, retired_by=RetiredBy.OPPONENT)
        ]
    )
    with_it = _parse(
        text,
        {"matches": [{"score": "6-4 2-1 ret", "result": "retired", "retired_by": "opponent"}]},
        kb,
    )
    without = _parse(text, {"matches": [{"score": "6-4 2-1 ret", "result": "retired"}]}, kb)
    assert _checks(_gold(text, expected), with_it)["extras_retired_by"] == [True]
    assert _checks(_gold(text, expected), without)["extras_retired_by"] == [False]
    no_gold = SessionExtras(matches=[MatchIn(score="6-4 2-1 ret", result=MatchResult.RETIRED)])
    assert "extras_retired_by" not in _checks(_gold(text, no_gold), with_it)


# --- gold set ---------------------------------------------------------------------------------


def test_gold_has_the_1_2_2_cases_and_their_words_are_in_the_input() -> None:
    """Every scoreless gold match has its result word in the input and every gold `retired_by`
    is stated there, so the gold never expects what the parser would drop."""
    scoreless = selves = opponents = 0
    for case in load_gold(GOLD_PATH):
        for match in case.expected_extras.matches if case.expected_extras else []:
            if match.score is None:
                scoreless += 1
                assert result_is_grounded(match.result, case.input), case.id
            if match.retired_by is not None:
                assert retired_by_is_grounded(match.retired_by, case.input), case.id
                selves += match.retired_by is RetiredBy.SELF
                opponents += match.retired_by is RetiredBy.OPPONENT
    assert scoreless >= 3 and selves >= 1 and opponents >= 1
