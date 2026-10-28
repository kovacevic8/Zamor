"""Prompt 1.2.1: fixes for the 1.2.0 live-eval regressions (fake client only, no network).

- a `{"session": {...}, "extras": ...}` envelope is unwrapped deterministically, recorded on the
  attempt and in the log, and never adds data;
- the 1.1.1 role and rules come first and unchanged, then the session checklist, the tool shape,
  and only then the (shorter) extras section;
- the tool schema tells the model the input IS the session;
- `indoor` stays null unless the log says indoors / outdoors.
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser import prompt as prompt_module
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext
from app.parser.eval_runner import (
    GoldCase,
    render_markdown,
    score_case,
    summarize,
)
from app.parser.extras import (
    SESSION_REQUIRED_KEYS,
    tool_json_schema,
    unwrap_envelope,
)
from app.parser.prompt import (
    CHECKLIST_HEADING,
    CHECKLIST_RULES,
    EXTRAS_HEADING,
    EXTRAS_RULES,
    TOOL_SHAPE_HEADING,
    TOOL_SHAPE_RULES,
    build_retry_message,
    build_system_prompt,
)
from app.parser.service import PROMPT_VERSION, parse_session
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import SessionExtras

GOLD_PATH = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"

# The clarification policy exactly as in prompt 1.1.1 (and 1.2.0). It must not drift.
CLARIFICATION_POLICY_1_1_1 = (
    "## Clarification policy\n"
    "Ask at most ONE question per session, only when the answer would change an estimated value "
    "by roughly 25% or more (e.g. a missing duration for the main item, full vs half court for "
    "movement drills) or decides whether an item can be mapped at all (unknown drill). Do not ask "
    "about small differences (40 vs 50 min), missing weights, or details that do not change the "
    "movement profile. Offer 2-4 short options the athlete can tap. Set `activity_index` to the "
    "item the question is about. The draft must be usable without an answer."
)

# The 1.1.1 role, unchanged in 1.2.1 (1.2.0 had added an `extras` clause to it).
ROLE_1_1_1 = (
    "You are the session parser for AthleteOS, a training-log app for athletes. You convert one "
    "free-text training log into a structured session by calling the tool "
    "`record_parsed_session`. You produce structure only. Every value you output must come from "
    "the athlete's words or be a clearly labelled assumption."
)

COPENHAGEN_TEXT = "Copenhagen planks 3 x 30s"


def _context() -> AthleteContext:
    return AthleteContext(
        primary_sport=Sport.TENNIS, handedness=Handedness.RIGHT, today=date(2026, 10, 10)
    )


def _inner_session(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "strength",
        "activities": [
            {
                "name_raw": "Copenhagen planks",
                "canonical_id": "copenhagen_plank",
                "kind": "strength",
                "duration_min": 1.5,
                "confidence": 0.9,
                "assumptions": ["3 x 30 s holds = 1.5 min total"],
            }
        ],
        "overall_confidence": 0.85,
    }
    base.update(overrides)
    return base


# --- unwrap_envelope (pure) ---------------------------------------------------------------------


def test_required_keys_are_the_parsed_session_required_fields() -> None:
    assert frozenset({"sport", "activities", "overall_confidence"}) == SESSION_REQUIRED_KEYS


def test_envelope_is_unwrapped_with_the_outer_extras_moved_inside() -> None:
    raw = {"session": _inner_session(), "extras": {"indoor": True}}
    assert unwrap_envelope(raw) == {**_inner_session(), "extras": {"indoor": True}}


def test_envelope_with_null_or_absent_extras_keeps_the_inner_object_as_is() -> None:
    assert unwrap_envelope({"session": _inner_session(), "extras": None}) == _inner_session()
    assert unwrap_envelope({"session": _inner_session()}) == _inner_session()
    inner = {**_inner_session(), "extras": {"indoor": False}}
    assert unwrap_envelope({"session": inner, "extras": None}) == inner


@pytest.mark.parametrize(
    "raw",
    [
        _inner_session(),  # a normal answer
        {**_inner_session(), "session": _inner_session()},  # required keys at the top level
        {"session": "not an object", "extras": None},
        {"session": [_inner_session()]},
        {"session": _inner_session(), "notes": "x"},  # an unknown sibling: not a clean envelope
        {"session": _inner_session(), "sport": "tennis"},  # one required key at the top
        {  # extras on both levels: ambiguous, never merged
            "session": {**_inner_session(), "extras": {"indoor": True}},
            "extras": {"indoor": False},
        },
        {},
    ],
)
def test_non_envelopes_are_not_unwrapped(raw: dict[str, Any]) -> None:
    assert unwrap_envelope(raw) is None


def test_unwrap_does_not_mutate_its_input() -> None:
    raw = {"session": _inner_session(), "extras": {"indoor": True}}
    before = json.loads(json.dumps(raw))
    unwrap_envelope(raw)
    assert raw == before


# --- parse_session with an envelope ------------------------------------------------------------


def test_copenhagen_envelope_parses_on_the_first_attempt(
    kb: KnowledgeBase, caplog: pytest.LogCaptureFixture
) -> None:
    """The live 1.2.0 failure: `{"session": {...}, "extras": null}` is now unwrapped."""
    envelope = {"session": _inner_session(), "extras": None}
    fake = FakeLLMClient([envelope])
    with caplog.at_level(logging.INFO, logger="app.parser.service"):
        outcome = parse_session(COPENHAGEN_TEXT, _context(), fake, kb)

    assert outcome.status == "success"
    assert len(fake.calls) == 1 and len(outcome.attempts) == 1
    attempt = outcome.attempts[0]
    assert attempt.envelope_unwrapped is True and attempt.errors == []
    assert attempt.raw_output == envelope  # what the model sent is preserved
    assert outcome.envelope_unwraps == 1
    # Nothing invented: the draft is exactly the inner object, validated.
    assert outcome.result == ParsedSession.model_validate(_inner_session())
    assert outcome.extras is None
    ok_lines = [r.getMessage() for r in caplog.records if "parse_session ok" in r.getMessage()]
    assert ok_lines and "unwrapped=1" in ok_lines[0]
    assert "Copenhagen" not in ok_lines[0]  # never the athlete's text


def test_envelope_extras_are_validated_like_top_level_extras(kb: KnowledgeBase) -> None:
    text = "League match, won 6-2 6-3, 1h20, indoors"
    inner = {
        "sport": "tennis",
        "duration_min": 80,
        "activities": [
            {
                "name_raw": "League match",
                "canonical_id": "tennis_match",
                "kind": "match",
                "duration_min": 80,
                "confidence": 0.9,
            }
        ],
        "overall_confidence": 0.9,
    }
    extras = {"matches": [{"score": "6-2 6-3", "result": "won"}], "indoor": True}
    outcome = parse_session(
        text, _context(), FakeLLMClient([{"session": inner, "extras": extras}]), kb
    )
    assert outcome.status == "success" and outcome.envelope_unwraps == 1
    assert outcome.extras is not None
    assert [m.score for m in outcome.extras.matches] == ["6-2 6-3"]
    assert outcome.extras.indoor is True


def test_normal_answer_is_not_marked_unwrapped(kb: KnowledgeBase) -> None:
    outcome = parse_session(COPENHAGEN_TEXT, _context(), FakeLLMClient([_inner_session()]), kb)
    assert outcome.status == "success"
    assert outcome.attempts[0].envelope_unwrapped is False and outcome.envelope_unwraps == 0


def test_unwrapped_but_invalid_inner_session_retries_with_the_inner_errors(
    kb: KnowledgeBase,
) -> None:
    invalid = {"session": _inner_session(activities=[]), "extras": None}
    fake = FakeLLMClient([invalid, _inner_session()])
    outcome = parse_session(COPENHAGEN_TEXT, _context(), fake, kb)

    assert outcome.status == "success" and len(outcome.attempts) == 2
    first = outcome.attempts[0]
    assert first.envelope_unwrapped is True
    assert any(e.startswith("activities:") for e in first.errors)
    assert not any("session" in e for e in first.errors)  # no "extra inputs" noise
    assert outcome.attempts[1].envelope_unwrapped is False
    assert outcome.envelope_unwraps == 1


def test_ambiguous_envelope_is_not_unwrapped_and_goes_to_the_retry(kb: KnowledgeBase) -> None:
    ambiguous = {
        "session": {**_inner_session(), "extras": {"indoor": True}},
        "extras": {"indoor": False},
    }
    fake = FakeLLMClient([ambiguous, ambiguous])
    outcome = parse_session(COPENHAGEN_TEXT, _context(), fake, kb)

    assert outcome.status == "failure"
    assert outcome.envelope_unwraps == 0
    assert any(e.startswith("session:") for e in outcome.attempts[0].errors)
    assert any(e.startswith("sport:") for e in outcome.attempts[0].errors)
    # The retry tells the model not to wrap the session.
    assert "never wrapped in another object" in fake.calls[1]["user"]


def test_failure_log_counts_unwraps(kb: KnowledgeBase, caplog: pytest.LogCaptureFixture) -> None:
    invalid = {"session": _inner_session(activities=[])}
    with caplog.at_level(logging.INFO, logger="app.parser.service"):
        outcome = parse_session(COPENHAGEN_TEXT, _context(), FakeLLMClient([invalid] * 2), kb)
    assert outcome.status == "failure" and outcome.envelope_unwraps == 2
    lines = [r.getMessage() for r in caplog.records if "failed validation twice" in r.getMessage()]
    assert lines and "unwrapped=2" in lines[0]


# --- tool schema -------------------------------------------------------------------------------


def test_tool_schema_says_the_input_is_the_session_not_an_envelope() -> None:
    schema = tool_json_schema()
    description = schema["description"]
    assert "This object IS the session" in description
    assert "Never wrap it in another object such as `session`" in description
    assert "session" not in schema["properties"]
    rendered = json.dumps(schema)
    # 1.2.0 leaked internal docstrings into the model-facing schema.
    for internal in (
        "Never used to validate",
        "Schema-only model",
        "ParseResponse",
        "SessionCreateRequest",
        "POST /sessions",
        "404",
    ):
        assert internal not in rendered, internal


def test_tool_schema_indoor_and_match_descriptions() -> None:
    defs = tool_json_schema()["$defs"]
    indoor = defs["SessionExtras"]["properties"]["indoor"]["description"]
    assert "Null otherwise" in indoor and "never inferred from the surface" in indoor
    assert "tennis_match" in defs["MatchIn"]["description"]
    assert defs["MatchIn"]["properties"]["tournament_id"]["description"].startswith("Always null")
    extras_prop = tool_json_schema()["properties"]["extras"]["description"]
    assert extras_prop.startswith("Optional.") and "tennis_match" in extras_prop


# --- system prompt -----------------------------------------------------------------------------


def test_prompt_version_is_1_2_1_or_its_extras_only_successor() -> None:
    # 1.2.2 changes only the extras section (scoreless results, `retired_by`) and 1.3.0 adds
    # the Phase 7 sports section and the split knowledge-base list; 1.3.1 adds a checklist
    # ordering bullet and spells out the N/10 intensity scale. Every 1.2.1 session rule pinned
    # in this file is unchanged.
    assert PROMPT_VERSION == "1.3.1"


def test_role_and_clarification_policy_are_the_1_1_1_text(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(), kb)
    assert system.startswith(ROLE_1_1_1 + "\n\n")
    assert CLARIFICATION_POLICY_1_1_1 + "\n\n## Security" in system


def test_1_1_1_rules_do_not_mention_extras() -> None:
    """The 1.1.1 role and rules come back unchanged; `extras` lives in its own late section."""
    assert "extras" not in prompt_module._ROLE
    assert "extras" not in prompt_module._RULES


def test_section_order_session_rules_first_extras_last(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(), kb)
    order = [
        "You are the session parser",
        "## What you MAY do",
        "## What you MUST NOT do",
        "## Session fields",
        "## Activity fields",
        "## Mapping rules",
        "## Confidence",
        "## Clarification policy",
        "## Security",
        CHECKLIST_HEADING,
        TOOL_SHAPE_HEADING,
        EXTRAS_HEADING,
        "## Athlete context",
        "## Knowledge base",
    ]
    positions = [system.index(heading) for heading in order]
    assert positions == sorted(positions)
    # `extras` is not mentioned before the checklist.
    assert "`extras`" not in system[: system.index(CHECKLIST_HEADING)]


def test_checklist_states_the_rules_1_2_0_lost() -> None:
    for needle in (
        # session total duration, incl. the single-item case and small ranges
        "When the log has one item with a stated duration, that duration is also the session "
        "`duration_min`",
        "the midpoint",
        "no question",
        # session RPE wins over words and drives the item's intensity
        "always goes on `session_rpe`, even when the words say otherwise",
        "`intensity` is derived from it",
        # a match is still an activity, in addition to its extras entry
        'A match the athlete played is ALWAYS an activity: `canonical_id` "tennis_match"',
        "with its stated duration and its intensity",
        "Two matches -> two `tennis_match` activities",
        "IN ADDITION to that activity, never instead of it",
        "A walkover was not played: no match activity for it",
        # remainder rules
        "it gets the total minus the other durations",
        "add the remainder item from the mapping rules",
        "never split a total evenly",
    ):
        assert needle in CHECKLIST_RULES, needle


def test_tool_shape_section_has_a_valid_minimal_example() -> None:
    assert "The tool input IS the session object" in TOOL_SHAPE_RULES
    assert 'no `"session": {...}` key' in TOOL_SHAPE_RULES
    example = json.loads(TOOL_SHAPE_RULES[TOOL_SHAPE_RULES.index("\n{") + 1 :])
    session = ParsedSession.model_validate({k: v for k, v in example.items() if k != "extras"})
    assert session.activities[0].canonical_id == "tennis_match"
    assert session.session_rpe == 8 and session.duration_min == 120
    SessionExtras.model_validate(example["extras"])
    assert set(example) - set(ParsedSession.model_fields) == {"extras"}


def test_extras_section_is_short_and_keeps_indoor_null_unless_said() -> None:
    assert len(EXTRAS_RULES.split()) < 350
    assert "`indoor`: null unless the log says it" in EXTRAS_RULES
    assert "A surface (clay, hard), a place or a season" in EXTRAS_RULES
    assert "keep it null" in EXTRAS_RULES
    assert "never replaces an activity or a session field" in EXTRAS_RULES
    assert "Never invent a match score, a match result or weather context." in EXTRAS_RULES


def test_retry_message_says_not_to_wrap() -> None:
    message = build_retry_message("x", {"session": {}}, ["session: Extra inputs"])
    assert "never wrapped in another object" in message


def test_prompt_examples_are_not_gold_inputs(kb: KnowledgeBase) -> None:
    """The new examples must not leak eval cases into the prompt (or the eval measures recall)."""
    system = build_system_prompt(_context(), kb).casefold()
    inputs = [json.loads(line)["input"] for line in GOLD_PATH.read_text().splitlines() if line]
    assert inputs
    for text in inputs:
        assert text.casefold().strip() not in system, text
    examples = (
        "Volleys 40 min",
        "30 or 40 min",
        "felt easy but RPE 6",
        "Points then 20 min volleys, 1h total",
        "90 min of tennis with 20 minutes of serves",
        "Singles match, lost 3-6 6-4 4-6",
    )
    for example in examples:
        assert example in CHECKLIST_RULES + TOOL_SHAPE_RULES, example
        assert not any(example.casefold() in t.casefold() for t in inputs), example


# --- eval runner -------------------------------------------------------------------------------


def test_eval_report_counts_envelope_unwraps(kb: KnowledgeBase) -> None:
    case = GoldCase(
        id="copenhagen",
        input=COPENHAGEN_TEXT,
        expected=ParsedSession.model_validate(_inner_session()),
        context=_context(),
    )
    outcome = parse_session(
        COPENHAGEN_TEXT, _context(), FakeLLMClient([{"session": _inner_session()}]), kb
    )
    result = score_case(case, outcome, None)
    assert result.status == "success" and result.envelope_unwraps == 1
    report = render_markdown([result], summarize([result]), model="fake", kb_version="x")
    assert "- envelope unwraps (session wrapper repaired): 1" in report
