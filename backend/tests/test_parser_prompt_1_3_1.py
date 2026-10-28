"""Prompt 1.3.1 (Phase 7 live-eval fix, AC7.3). Fake client only; no network.

- softball athletes are offered the shared baseball/softball knowledge-base entries
  (`sport: baseball`) in the preferred group (live miss: `softball_practice_generic`);
- the session checklist states that a remainder named after the other items keeps its place
  (live miss: `volleyball_practice_hitting_blocking_remainder` came back remainder-first);
- the checklist spells out the N/10 intensity scale (live misses: 3/10 -> very_low,
  7/10 -> moderate).
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext
from app.parser.prompt import (
    CHECKLIST_HEADING,
    CHECKLIST_RULES,
    SHARED_KB_SPORTS,
    build_system_prompt,
    kb_sports_for,
    split_knowledge_base,
)
from app.parser.service import PROMPT_VERSION, parse_session
from app.schemas.common import Sport
from app.schemas.parsed_session import ParsedSession

GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"
OTHER_HEADING = "### Entries of other sports"


def _context(primary: Sport, secondary: list[Sport] | None = None) -> AthleteContext:
    return AthleteContext.model_validate(
        {
            "primary_sport": primary,
            "secondary_sports": secondary or [],
            "today": date(2026, 10, 28),
        }
    )


def _preferred_part(system: str) -> str:
    kb_part = system.split("## Knowledge base", 1)[1]
    return kb_part.split(OTHER_HEADING, 1)[0]


def _gold_cases() -> list[dict[str, Any]]:
    lines = GOLD.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _gold(case_id: str) -> dict[str, Any]:
    for case in _gold_cases():
        if case["id"] == case_id:
            return case
    raise AssertionError(f"gold case {case_id} missing")


def test_prompt_version_is_1_3_1() -> None:
    assert PROMPT_VERSION == "1.3.1"


# --- (a) softball sees the shared baseball/softball entries ----------------------------------


def test_softball_shares_the_baseball_entries() -> None:
    assert SHARED_KB_SPORTS[Sport.SOFTBALL] == frozenset({Sport.BASEBALL})
    assert kb_sports_for([Sport.SOFTBALL]) == {Sport.SOFTBALL, Sport.BASEBALL}
    # One direction only; other sports are unaffected.
    assert kb_sports_for([Sport.BASEBALL]) == {Sport.BASEBALL}
    assert kb_sports_for([Sport.TENNIS]) == {Sport.TENNIS}


def test_split_offers_baseball_entries_to_a_softball_athlete(kb: KnowledgeBase) -> None:
    preferred, other = split_knowledge_base(kb, [Sport.SOFTBALL])
    preferred_ids = {a.id for a in preferred}
    assert "baseball_training_session" in preferred_ids
    assert "baseball_game" in preferred_ids
    assert "softball_pitching" in preferred_ids
    assert not any(a.sport in {Sport.SOFTBALL, Sport.BASEBALL} for a in other)
    assert len(preferred) + len(other) == len(kb.activities)


def test_softball_athlete_prompt_lists_baseball_training_session_first(
    kb: KnowledgeBase,
) -> None:
    system = build_system_prompt(_context(Sport.SOFTBALL), kb)
    assert "(softball) and cross-training" in system
    assert "\nbaseball_training_session | " in _preferred_part(system)
    kb_part = system.split("## Knowledge base", 1)[1]
    assert kb_part.count("\nbaseball_training_session | ") == 1


def test_softball_as_secondary_sport_also_gets_the_shared_entries(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(Sport.TENNIS, [Sport.SOFTBALL]), kb)
    assert "\nbaseball_training_session | " in _preferred_part(system)


def test_baseball_athlete_does_not_get_softball_only_pitching(kb: KnowledgeBase) -> None:
    preferred, other = split_knowledge_base(kb, [Sport.BASEBALL])
    assert "softball_pitching" in {a.id for a in other}
    assert "baseball_training_session" in {a.id for a in preferred}


def test_softball_practice_gold_case_prompt_and_parse(kb: KnowledgeBase) -> None:
    case = _gold("softball_practice_generic")
    client = FakeLLMClient([case["expected"]])
    outcome = parse_session(case["input"], _context(Sport.SOFTBALL), client, kb)
    assert isinstance(outcome.result, ParsedSession)
    assert outcome.result.activities[0].canonical_id == "baseball_training_session"
    assert "\nbaseball_training_session | " in _preferred_part(client.calls[0]["system"])


# --- (b) ordering rule -----------------------------------------------------------------------


def test_checklist_has_the_ordering_rule() -> None:
    for needle in (
        "- Order: activities follow the order of the athlete's words.",
        "A remainder the athlete names after the other items",
        '"rest was team drills"',
        "goes where that phrase is, usually last",
        "serves 30, volleys 20, drills 70 (in that order)",
    ):
        assert needle in CHECKLIST_RULES, needle


def test_ordering_rule_is_in_the_system_prompt_after_the_mapping_rules(
    kb: KnowledgeBase,
) -> None:
    system = build_system_prompt(_context(Sport.VOLLEYBALL), kb)
    order_at = system.index("- Order: activities follow the order of the athlete's words.")
    assert system.index("## Mapping rules") < system.index(CHECKLIST_HEADING) < order_at
    assert order_at < system.index("## Tool input shape")


def test_ordering_example_is_not_a_gold_input() -> None:
    """The prompt example must not leak a gold case."""
    assert not any(
        "30 min serves, 20 min volleys, rest was drills" in c["input"] for c in _gold_cases()
    )


def test_service_keeps_the_models_activity_order(kb: KnowledgeBase) -> None:
    """No deterministic reordering: what the model returns is what the eval scores."""
    case = _gold("volleyball_practice_hitting_blocking_remainder")
    expected = case["expected"]
    remainder_first = dict(
        expected, activities=[expected["activities"][2], *expected["activities"][:2]]
    )
    client = FakeLLMClient([remainder_first])
    outcome = parse_session(case["input"], _context(Sport.VOLLEYBALL), client, kb)
    assert isinstance(outcome.result, ParsedSession)
    assert [a.canonical_id for a in outcome.result.activities] == [
        "volleyball_training_session",
        "volleyball_hitting_drill",
        "volleyball_blocking_drill",
    ]


# --- intensity scale -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "needle",
    [
        '"RPE N" and "N/10"',
        "1-2 very_low",
        "3-4 low",
        "7-8 high",
        '"3/10" -> "low", "7/10" -> "high"',
    ],
)
def test_checklist_spells_out_the_n_out_of_10_scale(needle: str) -> None:
    assert needle in CHECKLIST_RULES
