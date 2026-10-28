"""Phase 4 T4: matches and weather context (`SessionExtras`) from the parser's tool call.

Everything runs on the fake client: the tool input is a `ParsedSession` plus an optional
`extras` key; an invalid `extras` never fails the parse (docs/PARSER_CONTRACT.md "Session
extras"). No test touches the network.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient, StubLLMClient
from app.parser.context import AthleteContext, VocabularyEntry
from app.parser.eval_runner import (
    EXTRAS_METRICS,
    METRICS,
    GoldCase,
    load_gold,
    render_markdown,
    score_case,
    summarize,
    thresholds_met,
)
from app.parser.extras import (
    DETAILS_ASSUMPTION,
    EXTRAS_KEY,
    SCORE_ASSUMPTION,
    WEATHER_ASSUMPTION,
    level_is_grounded,
    score_is_grounded,
    split_tool_output,
    tool_json_schema,
    validate_extras,
)
from app.parser.prompt import EXTRAS_HEADING, build_retry_message, build_system_prompt
from app.parser.service import (
    MAX_ASSUMPTIONS,
    PROMPT_VERSION,
    ParseOutcome,
    parse_or_resolve,
    parse_session,
)
from app.safety.language import find_violations
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import MatchIn, MatchResult, SessionExtras, TemperatureBand

MATCH_TEXT = "Singles match vs a 4.5, won 6-4, 7-6 (5). About 1h45, RPE 8."


def _context(**overrides: Any) -> AthleteContext:
    base: dict[str, Any] = {
        "primary_sport": Sport.TENNIS,
        "handedness": Handedness.RIGHT,
        "today": date(2026, 9, 28),
    }
    base.update(overrides)
    return AthleteContext(**base)


def _activity(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name_raw": "Singles match",
        "canonical_id": "tennis_match",
        "kind": "match",
        "duration_min": 105,
        "confidence": 0.95,
        "assumptions": [],
    }
    base.update(overrides)
    return base


def _session(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "sport": "tennis",
        "duration_min": 105,
        "activities": [_activity()],
        "overall_confidence": 0.9,
    }
    base.update(overrides)
    return base


def _match(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"score": "6-4, 7-6 (5)", "result": "won", "opponent_level": "4.5"}
    base.update(overrides)
    return base


def _with_extras(extras: Any, **session: Any) -> dict[str, Any]:
    return {**_session(**session), "extras": extras}


def _parse(text: str, responses: list[dict[str, Any]], kb: KnowledgeBase) -> ParseOutcome:
    return parse_session(text, _context(), FakeLLMClient(responses), kb)


# --- tool schema ------------------------------------------------------------------------------


def test_tool_schema_is_parsed_session_plus_optional_extras() -> None:
    schema = tool_json_schema()
    base = ParsedSession.model_json_schema()
    assert set(schema["properties"]) == set(base["properties"]) | {EXTRAS_KEY}
    assert schema["required"] == base["required"]  # extras is optional
    for name, prop in base["properties"].items():
        assert schema["properties"][name] == prop
    extras = schema["properties"][EXTRAS_KEY]
    assert {"$ref": "#/$defs/SessionExtras"} in extras["anyOf"]
    assert {"type": "null"} in extras["anyOf"]
    assert {"SessionExtras", "MatchIn", "MatchResult", "TemperatureBand", "HumidityBand"} <= set(
        schema["$defs"]
    )
    json.dumps(schema)  # serialisable for the tool definition


def test_split_tool_output() -> None:
    raw = _with_extras({"indoor": True})
    session_part, extras = split_tool_output(raw)
    assert EXTRAS_KEY not in session_part and extras == {"indoor": True}
    assert split_tool_output(_session()) == (_session(), None)


# --- grounding --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "text", "grounded"),
    [
        ("6-4 7-6(5)", "won 6-4, 7-6 (5)", True),
        ("4-6 6-3 3-6", "lost in three, 6-4 3-6 6-3", True),  # either way round
        ("6-4 6-3", "won 6/4 6:3", True),
        ("6-0 6-2", "6-love 6 - 2", True),
        ("6-4 6-3", "won 6\u20134 6\u20143", True),  # en / em dash
        ("6-4 6-3", "won in straight sets", False),  # invented
        ("6-4 6-3", "won 6-4", False),  # second set invented
        ("6-3 2-1 ret", "up 6-3 2-1 when he retired", True),
        ("ret", "opponent retired before we started", True),
        ("w/o", "got a walkover in round 2", True),
        ("w/o", "won by W/O", True),
        ("w/o", "won the match", False),
        ("6-4", "16-4 drill", False),  # part of a larger number
    ],
)
def test_score_is_grounded(score: str, text: str, grounded: bool) -> None:
    assert score_is_grounded(score, text) is grounded


@pytest.mark.parametrize(
    ("score", "text", "grounded"),
    [
        ("6-4 6-4", "won 6-4", False),  # one occurrence cannot ground two sets
        ("6-4 6-4", "won 6:4 and 6/4", True),
        ("6-4 4-6", "won 6-4 then 6-4", True),  # each occurrence usable either way round
        ("6-4 ret", "6-4 up then it ended", False),  # ret needs a retirement word
        ("ret", "we called it off", False),
        ("ret", "he pulled out after ten minutes", True),
        # bare "stopped" is not a retirement word (rain, light, time); an injury phrase is
        ("6-2 ret", "6-2 when I stopped, wrist", False),
        ("6-4 ret", "stopped for rain at 6-4", False),
        ("6-2 ret", "6-2 when I stopped injured", True),
        ("6-2 ret", "stopped hurt at 6-2", True),
        ("6-2 ret", "stopped with an injury at 6-2", True),
        ("6-2 ret", "6-2 when the ret came", True),
        ("3-1 ret", "3-1 up, retirement", True),
        ("6-4", "won ٦-٤", False),  # Arabic-Indic digits are not ASCII pairs
        ("٦-٤", "won ٦-٤", False),
        ("٦-٤", "won 6-4", False),
    ],
)
def test_score_grounding_counts_occurrences_and_needs_words(
    score: str, text: str, grounded: bool
) -> None:
    assert score_is_grounded(score, text) is grounded


@pytest.mark.parametrize(
    ("level", "text", "grounded"),
    [
        ("4.5", "vs a 4.5, won 6-4", True),
        ("UTR 9", "lost to a utr   9 guy", True),  # case and whitespace normalised
        ("club", "won 6-4 6-4", False),  # invented
        ("Novak", "won 6-4 6-4 vs a 4.5", False),  # a name not in the text
        ("4.5", "vs a 14.5 rated", False),  # not inside a longer number
        ("4", "vs a 4.5", False),
    ],
)
def test_level_is_grounded(level: str, text: str, grounded: bool) -> None:
    assert level_is_grounded(level, text) is grounded


# --- validate_extras (pure) -------------------------------------------------------------------


def test_validate_extras_none_and_empty_are_none() -> None:
    assert validate_extras(None, MATCH_TEXT).extras is None
    empty = validate_extras({"matches": [], "indoor": None}, MATCH_TEXT)
    assert empty.extras is None and empty.errors == [] and not empty.match_dropped


def test_validate_extras_normalises_the_score() -> None:
    result = validate_extras({"matches": [_match()]}, MATCH_TEXT)
    assert result.errors == []
    assert result.extras == SessionExtras(
        matches=[MatchIn(score="6-4 7-6(5)", result=MatchResult.WON, opponent_level="4.5")]
    )


def test_validate_extras_drops_only_the_invalid_match() -> None:
    text = "won 6-2 6-1 then lost 4-6 3-6"
    raw = {
        "matches": [
            _match(score="6-2 6-1", opponent_level=None),
            _match(score="banana 9-9-9", result="lost"),
            _match(score="4-6 3-6", result="lost", opponent_level=None),
        ]
    }
    result = validate_extras(raw, text)
    assert result.extras is not None
    assert [m.score for m in result.extras.matches] == ["6-2 6-1", "4-6 3-6"]
    assert result.match_dropped and not result.weather_dropped
    assert result.errors and all(e.startswith("extras.matches.1") for e in result.errors)
    assert not any("banana" in e for e in result.errors)  # no input values in errors


def test_validate_extras_drops_walkover_mismatch_and_bad_result() -> None:
    raw = {"matches": [_match(score="w/o", result="won"), _match(result="drew")]}
    result = validate_extras(raw, "walkover; won 6-4 7-6(5)")
    assert result.extras is None and result.match_dropped
    assert any(e.startswith("extras.matches.0") for e in result.errors)
    assert any(e.startswith("extras.matches.1.result") for e in result.errors)


def test_validate_extras_drops_an_invented_score() -> None:
    result = validate_extras(
        {"matches": [_match(score="4-6 6-3 3-6", result="lost")]}, "lost in three"
    )
    assert result.extras is None and result.match_dropped
    assert result.errors == ["extras.matches.0.score: not found in the athlete's text; dropped"]


def test_validate_extras_never_takes_a_tournament_id() -> None:
    raw = {"matches": [_match(tournament_id="3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19")]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None and result.extras.matches[0].tournament_id is None
    assert result.errors == [
        "extras.matches.0.tournament_id: removed (the parser never links tournaments)"
    ]
    assert not result.match_dropped  # the match itself is kept


def test_validate_extras_caps_at_ten_matches() -> None:
    raw = {"matches": [_match(score="6-4", opponent_level=None) for _ in range(12)]}
    # each match needs its own 6-4 in the text (one occurrence grounds one set)
    result = validate_extras(raw, "box league, 6-4 every time: " + ", ".join(["6-4"] * 12))
    assert result.extras is not None and len(result.extras.matches) == 10
    assert result.errors == ["extras.matches: more than 10 matches; kept the first 10"]


def test_validate_extras_weather_parts_are_independent() -> None:
    raw = {"temperature_band": "boiling", "humidity_band": "high", "indoor": "maybe"}
    result = validate_extras(raw, "boiling and humid")
    assert result.extras == SessionExtras(humidity_band="high")
    assert result.weather_dropped and not result.match_dropped
    assert {e.split(":")[0] for e in result.errors} == {
        "extras.temperature_band",
        "extras.indoor",
    }


def test_validate_extras_unknown_keys_and_non_objects() -> None:
    result = validate_extras({"wind": "strong", "indoor": True}, "indoors, windy")
    assert result.extras == SessionExtras(indoor=True)
    assert result.errors == ["extras.wind: unknown field; ignored"]
    assert validate_extras({"matches": "6-4"}, "6-4").errors == [
        "extras.matches: Input should be a valid list"
    ]
    not_object = validate_extras(["6-4"], "6-4")
    assert not_object.extras is None and not_object.match_dropped


@pytest.mark.parametrize(
    ("score", "text", "grounded"),
    [
        ("7-6(5)", "won 7-6 (5)", True),
        ("7-6(5)", "won 7-6(5)", True),
        ("7-6(5)", "won 7-6 (7-5)", True),  # tiebreak score form, lower number
        ("6-7(5)", "lost 6-7 (5-7)", True),
        ("7-6(10)", "won 7-6 (12-10)", True),
        ("7-6(5)", "won 7-6", False),  # tiebreak not in the text
        ("7-6(3)", "won 7-6 (5)", False),  # a different tiebreak
        ("7-6(5)", "won 7-6, (5) games later", False),  # not right after the set
        ("7-6", "won 7-6 (5)", True),  # leaving a written tiebreak out invents nothing
        ("7-6(5) 7-5", "won 7-6 (7-5)", False),  # the tiebreak is not a free 7-5 set
        ("7-6(5) 7-5", "won 7-6 (7-5) 7-5", True),
        ("6-7(5) 7-6(5)", "6-7 7-6(5)", False),  # set 1's tiebreak is not set 2's
    ],
)
def test_tiebreak_grounding(score: str, text: str, grounded: bool) -> None:
    assert score_is_grounded(score, text) is grounded


def test_an_ungrounded_tiebreak_is_removed_and_the_set_kept(kb: KnowledgeBase) -> None:
    raw = {"matches": [_match(score="7-6(4) 6-3", opponent_level=None)]}
    result = validate_extras(raw, "won 7-6 6-3")
    assert result.extras is not None
    assert [m.score for m in result.extras.matches] == ["7-6 6-3"]
    assert not result.match_dropped and not result.details_dropped
    assert result.errors == [
        "extras.matches.0.score: tiebreak of set 1 not found in the athlete's text; removed"
    ]
    outcome = _parse("won 7-6 6-3", [_with_extras(raw)], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == []  # nothing the athlete wrote was lost
    assert outcome.extras is not None and outcome.extras.matches[0].score == "7-6 6-3"


def test_a_tiebreak_set_keeps_the_ret_suffix_and_the_grounded_tiebreak() -> None:
    raw = {"matches": [_match(score="6-7(3) 7-6(2) 1-0 ret", result="won", opponent_level=None)]}
    result = validate_extras(raw, "6-7 (3), 7-6, 1-0 then he retired")
    assert result.extras is not None
    assert [m.score for m in result.extras.matches] == ["6-7(3) 7-6 1-0 ret"]
    assert result.errors == [
        "extras.matches.0.score: tiebreak of set 2 not found in the athlete's text; removed"
    ]


def test_two_walkovers_are_grounded_by_one_walkover_word() -> None:
    # accepted (docs/PARSER_CONTRACT.md): word grounding is presence-only, not counted
    raw = {"matches": [_match(score="w/o", result="walkover", opponent_level=None)] * 2}
    result = validate_extras(raw, "got a walkover in round 2")
    assert result.extras is not None and len(result.extras.matches) == 2


def test_one_text_pair_grounds_one_set_across_matches() -> None:
    result = validate_extras({"matches": [_match(score="6-4 6-4", opponent_level=None)]}, "won 6-4")
    assert result.extras is None and result.match_dropped
    kept = validate_extras(
        {"matches": [_match(score="6-4 6-4", opponent_level=None)]}, "won 6:4 and 6/4"
    )
    assert kept.extras is not None and [m.score for m in kept.extras.matches] == ["6-4 6-4"]


def test_two_matches_reported_three_proposed_drops_the_third() -> None:
    text = "won 6-2 6-1, then lost 4-6 3-6"
    raw = {
        "matches": [
            _match(score="6-2 6-1", opponent_level=None),
            _match(score="4-6 3-6", result="lost", opponent_level=None),
            _match(score="6-1 6-2", opponent_level=None),  # reuses the first match's sets
        ]
    }
    result = validate_extras(raw, text)
    assert result.extras is not None
    assert [m.score for m in result.extras.matches] == ["6-2 6-1", "4-6 3-6"]
    assert result.match_dropped and not result.details_dropped
    assert result.errors == ["extras.matches.2.score: not found in the athlete's text; dropped"]


def test_a_dropped_match_consumes_nothing() -> None:
    raw = {
        "matches": [
            _match(score="6-2 7-5", opponent_level=None),  # 7-5 not in the text
            _match(score="6-2", opponent_level=None),
        ]
    }
    result = validate_extras(raw, "6-2 in the first one")
    assert result.extras is not None and [m.score for m in result.extras.matches] == ["6-2"]


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_blank_optional_strings_become_null(blank: str) -> None:
    raw = {"matches": [_match(opponent_level=blank, surface=blank, self_rating=blank)]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.errors == [] and not result.match_dropped and not result.details_dropped
    assert result.extras is not None
    (match,) = result.extras.matches
    assert (match.opponent_level, match.surface, match.self_rating) == (None, None, None)


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("opponent_level", "x" * 41),
        ("opponent_level", 4.5),
        ("self_rating", 11),
        ("self_rating", "great"),
        ("surface", "lava"),
    ],
)
def test_a_bad_optional_detail_is_nulled_and_the_match_kept(field_name: str, value: Any) -> None:
    raw = {"matches": [_match(**{field_name: value})]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None
    (match,) = result.extras.matches
    assert match.score == "6-4 7-6(5)" and getattr(match, field_name) is None
    assert result.details_dropped and not result.match_dropped
    assert result.errors and all(
        e.startswith(f"extras.matches.0.{field_name}") for e in result.errors
    )
    assert not any(str(value) in e for e in result.errors)  # no input values in errors


def test_all_bad_optional_details_and_an_unknown_key_keep_the_match() -> None:
    raw = {
        "matches": [
            _match(opponent_level="", self_rating=0, surface="lava", opponent_name="Sentinel")
        ]
    }
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None and len(result.extras.matches) == 1
    assert result.details_dropped and not result.match_dropped
    assert {e.split(":")[0] for e in result.errors} == {
        "extras.matches.0.self_rating",
        "extras.matches.0.surface",
        "extras.matches.0.opponent_name",
    }
    assert not any("Sentinel" in e for e in result.errors)


def test_a_bad_detail_on_an_ungrounded_score_gives_only_the_score_note(kb: KnowledgeBase) -> None:
    raw = {"matches": [_match(score="6-4 6-4", surface="lava")]}
    result = validate_extras(raw, "won 6-4")
    assert result.extras is None and result.match_dropped and not result.details_dropped
    outcome = _parse("won 6-4", [_with_extras(raw)], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [SCORE_ASSUMPTION]


def test_an_unknown_key_alone_adds_no_details_note(kb: KnowledgeBase) -> None:
    raw = {"matches": [_match(opponent_name="Sentinel")]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None and len(result.extras.matches) == 1
    assert not result.details_dropped and not result.match_dropped
    assert [e.split(":")[0] for e in result.errors] == ["extras.matches.0.opponent_name"]
    outcome = _parse(MATCH_TEXT, [_with_extras(raw)], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == []


def test_a_bad_detail_on_a_grounded_score_gives_the_details_note(kb: KnowledgeBase) -> None:
    raw = {"matches": [_match(surface="lava")]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None and result.details_dropped and not result.match_dropped
    outcome = _parse(MATCH_TEXT, [_with_extras(raw)], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [DETAILS_ASSUMPTION]


def test_a_bad_score_next_to_a_bad_detail_drops_the_match_with_the_score_note() -> None:
    raw = {"matches": [_match(score="six-four", self_rating=11)]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is None and result.match_dropped and not result.details_dropped


def test_a_walkover_mismatch_after_nulling_a_detail_drops_the_match() -> None:
    raw = {"matches": [_match(score="w/o", result="won", surface="lava")]}
    result = validate_extras(raw, "walkover")
    assert result.extras is None and result.match_dropped


def test_bad_detail_adds_the_details_note_not_the_score_note(kb: KnowledgeBase) -> None:
    raw = _with_extras({"matches": [_match(self_rating=42)]})
    outcome = _parse(MATCH_TEXT, [raw], kb)
    assert outcome.extras is not None and outcome.extras.matches[0].self_rating is None
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [DETAILS_ASSUMPTION]
    assert outcome.extras_errors[0].startswith("extras.matches.0.self_rating")


def test_score_and_details_notes_together(kb: KnowledgeBase) -> None:
    text = "won 6-2 6-1, then lost 4-6 3-6"
    raw = _with_extras(
        {
            "matches": [
                _match(score="6-2 6-1", opponent_level=None, surface="lava"),
                _match(score="9-9-9", result="lost"),
            ]
        }
    )
    outcome = _parse(text, [raw], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [SCORE_ASSUMPTION, DETAILS_ASSUMPTION]


@pytest.mark.parametrize(
    ("level", "text"),
    [
        ("club", "won 6-4 7-6(5)"),  # invented level
        ("Novak", "won 6-4 7-6(5) vs a 4.5"),  # a name not in the text
    ],
)
def test_an_ungrounded_opponent_level_is_nulled_and_the_match_kept(level: str, text: str) -> None:
    result = validate_extras({"matches": [_match(opponent_level=level)]}, text)
    assert result.extras is not None
    (match,) = result.extras.matches
    assert (match.score, match.opponent_level) == ("6-4 7-6(5)", None)
    assert result.errors == [
        "extras.matches.0.opponent_level: not found in the athlete's text; removed"
    ]
    assert not result.match_dropped and not result.details_dropped and result.scrubbed == []


def test_a_grounded_opponent_level_is_kept_as_validated() -> None:
    ok = validate_extras(
        {"matches": [_match(score="4-6", result="lost", opponent_level="  utr 9 ")]},
        "lost 4-6 to a UTR 9",
    )
    assert ok.errors == [] and ok.extras is not None
    assert ok.extras.matches[0].opponent_level == "utr 9"


def test_unsafe_opponent_level_is_scrubbed() -> None:
    raw = {"matches": [_match(opponent_level="injury risk guy")]}
    result = validate_extras(raw, MATCH_TEXT)
    assert result.extras is not None and result.extras.matches[0].opponent_level is None
    assert result.scrubbed == ["extras.matches[0].opponent_level"]


def test_extras_assumptions_pass_the_safety_checker() -> None:
    assert not find_violations(SCORE_ASSUMPTION)
    assert not find_violations(DETAILS_ASSUMPTION)
    assert not find_violations(WEATHER_ASSUMPTION)


# --- parse_session ----------------------------------------------------------------------------


def test_match_and_weather_are_extracted(kb: KnowledgeBase) -> None:
    extras = {"matches": [_match()], "temperature_band": "hot", "humidity_band": "high"}
    outcome = _parse(MATCH_TEXT + " Hot and humid.", [_with_extras(extras)], kb)

    assert outcome.status == "success"
    assert outcome.extras is not None
    assert [(m.score, m.result, m.opponent_level) for m in outcome.extras.matches] == [
        ("6-4 7-6(5)", MatchResult.WON, "4.5")
    ]
    assert outcome.extras.temperature_band is TemperatureBand.HOT
    assert outcome.extras_errors == []
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result == ParsedSession.model_validate(_session())  # session untouched
    assert outcome.attempts[0].raw_output == _with_extras(extras)  # raw kept for parse_runs


def test_two_matches_keep_their_order(kb: KnowledgeBase) -> None:
    text = "won 6-2 6-1 vs a club player, then lost 4-6 3-6 to a UTR 9"
    extras = {
        "matches": [
            _match(score="6-2 6-1", opponent_level="club"),
            _match(score="4-6 3-6", result="lost", opponent_level="UTR 9"),
        ]
    }
    outcome = _parse(text, [_with_extras(extras)], kb)
    assert outcome.extras is not None
    assert [m.opponent_level for m in outcome.extras.matches] == ["club", "UTR 9"]


def test_no_extras_key_or_null_gives_none(kb: KnowledgeBase) -> None:
    assert _parse("45 min", [_session()], kb).extras is None
    outcome = _parse("45 min", [_with_extras(None)], kb)
    assert outcome.extras is None and outcome.extras_errors == []


def test_invalid_score_is_dropped_with_an_assumption_and_no_retry(kb: KnowledgeBase) -> None:
    fake = FakeLLMClient([_with_extras({"matches": [_match(score="six-four")]})])
    outcome = parse_session("won six-four", _context(), fake, kb)

    assert outcome.status == "success"
    assert len(fake.calls) == 1 and len(outcome.attempts) == 1
    assert outcome.attempts[0].errors == []  # extras never fail an attempt
    assert outcome.extras is None
    assert outcome.extras_errors and outcome.extras_errors[0].startswith("extras.matches.0.score")
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [SCORE_ASSUMPTION]
    assert outcome.safety_scrubbed == []


def test_valid_weather_survives_a_dropped_match(kb: KnowledgeBase) -> None:
    raw = {"matches": [_match(score="7-5 6-4")], "indoor": True}
    outcome = _parse("won it, indoors", [_with_extras(raw)], kb)  # score not in the text
    assert outcome.extras == SessionExtras(indoor=True)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [SCORE_ASSUMPTION]


def test_invalid_weather_adds_the_weather_assumption_once(kb: KnowledgeBase) -> None:
    raw = {"temperature_band": "boiling", "humidity_band": "soaking"}
    outcome = _parse("boiling", [_with_extras(raw)], kb)
    assert outcome.extras is None
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [WEATHER_ASSUMPTION]
    assert len(outcome.extras_errors) == 2


def test_extras_assumption_at_the_cap_is_skipped_not_overwriting(kb: KnowledgeBase) -> None:
    """At the 10-assumption cap the model's own assumptions are kept; the drop is still in
    `extras_errors`."""
    full = [f"assumption {i}" for i in range(MAX_ASSUMPTIONS)]
    raw = _with_extras(
        {"matches": [_match(score="nope")]}, activities=[_activity(assumptions=full)]
    )
    outcome = _parse("won", [raw], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == full
    assert outcome.extras_errors and outcome.extras_errors[0].startswith("extras.matches.0.score")


def test_extras_assumption_fills_the_last_free_slot(kb: KnowledgeBase) -> None:
    nine = [f"assumption {i}" for i in range(MAX_ASSUMPTIONS - 1)]
    raw = _with_extras(
        {"matches": [_match(score="nope")], "temperature_band": "boiling"},
        activities=[_activity(assumptions=nine)],
    )
    outcome = _parse("won, boiling", [raw], kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].assumptions == [*nine, SCORE_ASSUMPTION]


def test_retry_takes_extras_from_the_accepted_attempt(kb: KnowledgeBase) -> None:
    invalid = {
        "sport": "tennis",
        "activities": [],
        "overall_confidence": 0.5,
        "extras": {"matches": [_match(score="6-2 6-1")]},
    }
    valid = _with_extras({"matches": [_match()]})
    fake = FakeLLMClient([invalid, valid])
    outcome = parse_session(MATCH_TEXT + " (6-2 6-1 earlier)", _context(), fake, kb)

    assert outcome.status == "success" and len(outcome.attempts) == 2
    assert outcome.extras is not None and outcome.extras.matches[0].score == "6-4 7-6(5)"
    # The retry quotes the whole previous tool input (extras included) as data to correct and
    # lists the session errors only.
    retry_user = fake.calls[1]["user"]
    assert '"extras"' in retry_user
    assert not any("extras" in e for e in outcome.attempts[0].errors)
    assert fake.calls[1]["json_schema"] == tool_json_schema()


def test_envelope_with_invalid_session_twice_is_a_failure_without_extras(
    kb: KnowledgeBase,
) -> None:
    invalid = {
        "sport": "tennis",
        "activities": [],
        "overall_confidence": 0.5,
        "extras": {"matches": [_match()]},
    }
    outcome = _parse(MATCH_TEXT, [invalid, invalid], kb)
    assert outcome.status == "failure"
    assert outcome.extras is None and outcome.extras_errors == []
    assert all(not e.startswith("extras") for e in outcome.attempts[1].errors)


def test_vocabulary_path_has_no_extras(kb: KnowledgeBase) -> None:
    ctx = _context(
        vocabulary=[VocabularyEntry(phrase="the grind", canonical_id="tennis_side_to_side_drill")]
    )
    fake = FakeLLMClient([])
    outcome = parse_or_resolve("the grind", ctx, fake, kb)
    assert outcome.path == "vocabulary" and fake.calls == []
    assert outcome.extras is None and outcome.extras_errors == []


def test_stub_client_proposes_no_extras(kb: KnowledgeBase) -> None:
    outcome = parse_session(MATCH_TEXT, _context(), StubLLMClient(), kb)
    assert outcome.status == "success"
    assert outcome.extras is None and outcome.extras_errors == []


# --- prompt -----------------------------------------------------------------------------------


def test_prompt_version_is_bumped_for_extras() -> None:
    # 1.2.2: scoreless results and `retired_by`; 1.3.0: sports; 1.3.1: order and N/10 scale
    assert PROMPT_VERSION == "1.3.1"


def test_system_prompt_carries_the_extras_rules(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(), kb)
    assert EXTRAS_HEADING in system
    section = system[system.index(EXTRAS_HEADING) :]
    for needle in (
        "Never invent, complete or guess a score",
        "A practice set",
        "is NOT a match",
        '"w/o"',
        '"walkover"',
        '"retired"',
        '"UTR 9"',
        '"humid"',
        '"indoors"',
        "28 degrees read as warm",
        "`tournament_id`: always null",
        "the session surface stays on `surface`",
        "at most 10",
    ):
        assert needle in section, needle
    assert "Never invent a match score" in system  # MUST NOT list
    # The extras rules come before the security section and the knowledge base.
    assert system.index(EXTRAS_HEADING) < system.index("## Athlete context")


def test_retry_message_still_names_the_tool() -> None:
    message = build_retry_message("won 6-4", _with_extras({"indoor": True}), ["x: y"])
    assert "record_parsed_session" in message


# --- eval runner scoring ----------------------------------------------------------------------


def _gold(expected_extras: SessionExtras | None) -> GoldCase:
    return GoldCase(
        id="c",
        input=MATCH_TEXT,
        expected=ParsedSession.model_validate(_session()),
        context=_context(),
        expected_extras=expected_extras,
    )


def _extras_checks(case: GoldCase, outcome: ParseOutcome | None) -> dict[str, list[bool]]:
    result = score_case(case, outcome, None if outcome else "boom")
    out: dict[str, list[bool]] = {}
    for check in result.checks:
        if check.metric in EXTRAS_METRICS:
            out.setdefault(check.metric, []).append(check.ok)
    return out


def test_eval_scores_extras_only_when_the_case_has_them(kb: KnowledgeBase) -> None:
    outcome = _parse(MATCH_TEXT, [_with_extras({"matches": [_match()]})], kb)
    assert _extras_checks(_gold(None), outcome) == {}


def test_eval_extras_correct_and_wrong(kb: KnowledgeBase) -> None:
    expected = SessionExtras(matches=[MatchIn(score="6-4 7-6(5)", result=MatchResult.WON)])
    good = _parse(MATCH_TEXT, [_with_extras({"matches": [_match()], "indoor": True})], kb)
    assert _extras_checks(_gold(expected), good) == {
        "extras_match_count": [True],
        "extras_score": [True],
        "extras_result": [True],
        "extras_weather": [False],  # indoor was not in the gold: an invented field is a miss
    }
    wrong = _parse(MATCH_TEXT, [_with_extras({"matches": [_match(result="lost")]})], kb)
    assert _extras_checks(_gold(expected), wrong)["extras_result"] == [False]
    none = _parse(MATCH_TEXT, [_session()], kb)
    assert _extras_checks(_gold(expected), none) == {
        "extras_match_count": [False],
        "extras_score": [False],
        "extras_result": [False],
    }


def test_eval_no_match_expected_and_failures(kb: KnowledgeBase) -> None:
    ok = _parse(MATCH_TEXT, [_session()], kb)
    assert _extras_checks(_gold(SessionExtras()), ok) == {"extras_match_count": [True]}
    assert _extras_checks(_gold(SessionExtras()), None) == {"extras_match_count": [False]}


def test_eval_extras_metrics_are_not_thresholds(kb: KnowledgeBase) -> None:
    expected = SessionExtras(matches=[MatchIn(score="6-4 7-6(5)", result=MatchResult.WON)])
    outcome = _parse(MATCH_TEXT, [_session()], kb)  # every extras check misses
    results = [score_case(_gold(expected), outcome, None)]
    summary = summarize(results)
    assert set(summary) == set(METRICS) | set(EXTRAS_METRICS)
    assert summary["extras_match_count"].accuracy == 0.0
    assert thresholds_met(summary) is True  # AC1.8 thresholds ignore extras
    markdown = render_markdown(results, summary, model="fake", kb_version=kb.version)
    assert "not part of the AC1.8 thresholds" in markdown
    assert "| extras_score | 0 | 1 | 0.0% |" in markdown


def test_load_gold_reads_expected_extras(tmp_path: Path) -> None:
    base = {"input": "x", "expected": _session()}
    lines = [
        {"id": "absent", **base},
        {"id": "null", **base, "expected_extras": None},
        {
            "id": "set",
            **base,
            "expected_extras": {"matches": [{"score": "W/O", "result": "walkover"}]},
        },
    ]
    path = tmp_path / "gold.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
    absent, null, given = load_gold(path)
    assert absent.expected_extras is None
    assert null.expected_extras == SessionExtras()
    assert given.expected_extras is not None and given.expected_extras.matches[0].score == "w/o"


GOLD_PATH = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"


def test_gold_expected_extras_survive_validation_against_their_input() -> None:
    """A model that answers exactly the gold `expected_extras` keeps all of it: every score is
    grounded once per set across the case's matches, every opponent level is in the input."""
    checked = 0
    for case in load_gold(GOLD_PATH):
        if case.expected_extras is None or not case.expected_extras.matches:
            continue
        raw = case.expected_extras.model_dump(mode="json", exclude_defaults=True)
        result = validate_extras(raw, case.input)
        assert result.errors == [], case.id
        assert result.extras == case.expected_extras, case.id
        checked += 1
    assert checked >= 3
