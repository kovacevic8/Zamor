"""Phase 7 (P7-3): sport-aware parser. Secondary sports in the context and prompt, the split
knowledge-base list, sport words for every sport, the "football" ambiguity, the per-sport eval
report and the per-sport gold coverage. Fake client only; no network."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext
from app.parser.eval_runner import (
    METRICS,
    GoldCase,
    build_context,
    load_gold,
    render_markdown,
    run_eval,
    summarize,
    summarize_by_sport,
    to_json,
)
from app.parser.prompt import (
    CONDITIONING_SPORTS,
    CROSS_TRAINING_KINDS,
    CROSS_TRAINING_SPORTS,
    SPORTS_HEADING,
    build_system_prompt,
    is_cross_training,
    render_athlete_context,
    render_knowledge_base_for,
    split_knowledge_base,
)
from app.parser.service import PROMPT_VERSION
from app.parser.vocabulary import (
    RepeatIntent,
    detect_repeat,
    resolve_sport_word,
    sport_words,
)
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession
from app.services.parse import build_athlete_context

GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"
NEW_SPORTS = (
    Sport.RUNNING,
    Sport.SOCCER,
    Sport.BASKETBALL,
    Sport.BASEBALL,
    Sport.SWIMMING,
    Sport.GOLF,
    Sport.VOLLEYBALL,
)
"""Phase 7 sports that get knowledge-base files and gold cases (softball shares baseball's)."""


def _context(**overrides: object) -> AthleteContext:
    base: dict[str, object] = {
        "primary_sport": Sport.TENNIS,
        "handedness": Handedness.RIGHT,
        "today": date(2026, 9, 28),
    }
    base.update(overrides)
    return AthleteContext.model_validate(base)


def _gold_cases() -> list[dict[str, Any]]:
    lines = GOLD.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


# --- context ---------------------------------------------------------------------------------


def test_context_defaults_to_no_secondary_sports() -> None:
    ctx = _context()
    assert ctx.secondary_sports == []
    assert ctx.sports == [Sport.TENNIS]


def test_context_sports_is_primary_first_without_duplicates() -> None:
    ctx = _context(secondary_sports=[Sport.SWIMMING, Sport.TENNIS, Sport.STRENGTH, Sport.SWIMMING])
    assert ctx.sports == [Sport.TENNIS, Sport.SWIMMING, Sport.STRENGTH]


def test_context_rejects_unknown_sport() -> None:
    with pytest.raises(ValueError):
        _context(secondary_sports=["quidditch"])


class _AthleteRow:
    """Stand-in for the ORM row: the context builder must only read plain attributes."""

    def __init__(self, secondary: list[str]) -> None:
        self.primary_sport = "soccer"
        self.handedness = None
        self.timezone = "UTC"
        self.secondary_sports = secondary


def test_build_athlete_context_reads_secondary_sports_when_present() -> None:
    ctx = build_athlete_context(_AthleteRow(["running", "strength"]))  # type: ignore[arg-type]
    assert ctx.primary_sport is Sport.SOCCER
    assert ctx.secondary_sports == [Sport.RUNNING, Sport.STRENGTH]


def test_build_athlete_context_with_empty_secondary_sports() -> None:
    """Migration 0020 makes the column NOT NULL with default `[]`, so an empty list is the only
    "no secondary sports" shape the builder has to handle (the transitional getattr fallback
    was removed once the column landed)."""
    ctx = build_athlete_context(_AthleteRow([]))  # type: ignore[arg-type]
    assert ctx.secondary_sports == []


# --- prompt ----------------------------------------------------------------------------------


def test_prompt_version_is_1_3_1() -> None:
    assert PROMPT_VERSION == "1.3.1"


def test_athlete_context_lists_primary_and_secondary_sports() -> None:
    rendered = render_athlete_context(_context(secondary_sports=[Sport.SWIMMING, Sport.GOLF]))
    assert "- primary sport: tennis" in rendered
    assert "- secondary sports: swimming, golf" in rendered


def test_athlete_context_says_none_without_secondary_sports() -> None:
    assert "- secondary sports: none" in render_athlete_context(_context())


def test_system_prompt_has_the_sports_section_and_both_kb_groups(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(secondary_sports=[Sport.SWIMMING]), kb)
    assert SPORTS_HEADING in system
    assert "Never guess a sport from a word that several sports use." in system
    assert "- secondary sports: swimming" in system
    assert "### Entries for the athlete's sports (tennis, swimming) and cross-training" in system
    assert "### Entries of other sports: use only when the log clearly names that sport" in system
    # Sections keep their order: sports rules after extras, before the athlete context.
    assert system.index("## Matches and weather") < system.index(SPORTS_HEADING)
    assert system.index(SPORTS_HEADING) < system.index("## Athlete context")
    assert system.index("## Athlete context") < system.index("## Knowledge base")


def test_system_prompt_still_lists_every_kb_entry_once(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(), kb)
    kb_part = system.split("## Knowledge base", 1)[1]
    for activity in kb.activities.values():
        assert kb_part.count(f"\n{activity.id} | ") == 1, activity.id


def test_split_puts_the_athletes_sports_and_cross_training_first(kb: KnowledgeBase) -> None:
    preferred, other = split_knowledge_base(kb, [Sport.TENNIS])
    assert len(preferred) + len(other) == len(kb.activities)
    assert {a.sport for a in preferred} >= {Sport.TENNIS}
    assert all(a.sport is Sport.TENNIS or is_cross_training(a) for a in preferred)
    assert all(a.sport is not Sport.TENNIS and not is_cross_training(a) for a in other)
    # Cross-training entries are offered whatever the athlete's sports.
    assert any(a.sport is Sport.STRENGTH for a in preferred)
    assert any(a.kind in CROSS_TRAINING_KINDS for a in preferred)


def test_sport_specific_conditioning_stays_with_its_sport(kb: KnowledgeBase) -> None:
    specific = [
        a
        for a in kb.activities.values()
        if a.kind in CROSS_TRAINING_KINDS
        and a.sport not in CROSS_TRAINING_SPORTS
        and a.sport not in CONDITIONING_SPORTS
    ]
    assert specific, "the Phase 7 KB has sport-specific conditioning entries"
    preferred, other = split_knowledge_base(kb, [Sport.TENNIS])
    assert all(a in other for a in specific)
    assert not any(is_cross_training(a) for a in specific)
    # Generic conditioning (runs, bike) is cross-training for everyone.
    assert all(
        is_cross_training(a)
        for a in kb.activities.values()
        if a.kind in CROSS_TRAINING_KINDS and a.sport in CONDITIONING_SPORTS
    )
    assert any(a.sport is Sport.RUNNING and a in preferred for a in kb.activities.values())


def test_split_follows_the_sports_given(kb: KnowledgeBase) -> None:
    present = {a.sport for a in kb.activities.values()} - CROSS_TRAINING_SPORTS
    non_tennis = sorted(s for s in present if s is not Sport.TENNIS)
    assert non_tennis, "the Phase 7 knowledge base has non-tennis sports"
    sport = non_tennis[0]
    preferred, other = split_knowledge_base(kb, [sport])
    assert any(a.sport is sport for a in preferred)
    assert all(a.sport is not sport for a in other)
    # Tennis-only entries (sport_drill / match) move to the other group for that athlete.
    tennis_only = [a for a in kb.activities.values() if a.sport is Sport.TENNIS]
    assert tennis_only and all(a in other for a in tennis_only if not is_cross_training(a))


def test_render_for_omits_the_other_group_when_every_entry_is_relevant(kb: KnowledgeBase) -> None:
    sports = sorted({a.sport for a in kb.activities.values()}, key=lambda s: s.value)
    rendered = render_knowledge_base_for(kb, sports)
    assert "### Entries of other sports" not in rendered
    assert rendered.count("\n") + 1 == len(kb.activities) + 1  # heading + one line per entry


def test_render_for_uses_the_sport_order_given(kb: KnowledgeBase) -> None:
    rendered = render_knowledge_base_for(kb, [Sport.GOLF, Sport.TENNIS])
    assert "(golf, tennis)" in rendered


def test_system_prompt_keeps_security_and_clarification_text(kb: KnowledgeBase) -> None:
    system = build_system_prompt(_context(secondary_sports=[Sport.RUNNING]), kb)
    assert "## Security" in system
    assert "## Clarification policy" in system
    assert "at most ONE question" in system
    assert "## Session checklist" in system
    assert "## Tool input shape" in system


# --- sport words -----------------------------------------------------------------------------


def test_every_sport_but_other_has_an_unambiguous_word() -> None:
    covered = set(sport_words().values())
    assert covered == set(Sport) - {Sport.OTHER}


@pytest.mark.parametrize(
    ("word", "sport"),
    [
        ("tennis", Sport.TENNIS),
        ("run", Sport.RUNNING),
        ("running", Sport.RUNNING),
        ("jog", Sport.RUNNING),
        ("gym", Sport.STRENGTH),
        ("weights", Sport.STRENGTH),
        ("soccer", Sport.SOCCER),
        ("futsal", Sport.SOCCER),
        ("basketball", Sport.BASKETBALL),
        ("hoops", Sport.BASKETBALL),
        ("swim", Sport.SWIMMING),
        ("swimming", Sport.SWIMMING),
        ("pool", Sport.SWIMMING),
        ("baseball", Sport.BASEBALL),
        ("softball", Sport.SOFTBALL),
        ("golf", Sport.GOLF),
        ("volleyball", Sport.VOLLEYBALL),
        ("track", Sport.TRACK_FIELD),
        ("athletics", Sport.TRACK_FIELD),
        ("cycling", Sport.CYCLING),
        ("bike", Sport.CYCLING),
        ("ride", Sport.CYCLING),
    ],
)
def test_sport_word_resolves(word: str, sport: Sport) -> None:
    assert resolve_sport_word(word) is sport
    assert detect_repeat(f"the usual {word} session") == RepeatIntent(kind="usual", sport=sport)
    assert detect_repeat(f"same {word} as last time") == RepeatIntent(
        kind="last_session", sport=sport
    )


def test_volley_is_not_a_sport_word() -> None:
    # "volley" is a tennis stroke: "the usual volley session" must not become volleyball.
    assert resolve_sport_word("volley") is None
    assert detect_repeat("the usual volley session") is None


def test_football_is_ambiguous_without_the_athletes_sports() -> None:
    assert resolve_sport_word("football") is None
    assert resolve_sport_word("football", [Sport.TENNIS]) is None
    assert detect_repeat("the usual football session") is None
    assert detect_repeat("same as last time, football", sports=[Sport.BASKETBALL]) is None


def test_football_resolves_to_soccer_for_a_soccer_athlete() -> None:
    assert resolve_sport_word("football", [Sport.TENNIS, Sport.SOCCER]) is Sport.SOCCER
    assert detect_repeat("the usual football session", sports=[Sport.SOCCER]) == RepeatIntent(
        kind="usual", sport=Sport.SOCCER
    )


def test_two_sport_words_still_block_repeat_detection() -> None:
    assert detect_repeat("soccer and gym same as last time") is None
    assert detect_repeat("same as last time", sports=[Sport.SOCCER]) == RepeatIntent(
        kind="last_session", sport=None
    )


# --- eval runner: per-sport grouping -------------------------------------------------------


def _session(sport: str, canonical_id: str | None) -> dict[str, Any]:
    return {
        "sport": sport,
        "duration_min": 60,
        "overall_confidence": 0.8,
        "activities": [
            {
                "name_raw": "practice",
                "canonical_id": canonical_id,
                "kind": "sport_drill",
                "duration_min": 60,
                "confidence": 0.8,
            }
        ],
    }


def _gold(case_id: str, sport: str, canonical_id: str | None) -> GoldCase:
    return GoldCase(
        id=case_id,
        input=f"1h {sport} practice",
        expected=ParsedSession.model_validate(_session(sport, canonical_id)),
        context=build_context({"primary_sport": sport}),
    )


def _first_id(kb: KnowledgeBase, sport: Sport) -> str:
    return sorted(a.id for a in kb.activities.values() if a.sport is sport)[0]


def test_summarize_by_sport_groups_cases_by_primary_sport(kb: KnowledgeBase) -> None:
    tennis_id = _first_id(kb, Sport.TENNIS)
    cases = [
        _gold("t1", "tennis", tennis_id),
        _gold("t2", "tennis", tennis_id),
        _gold("r1", "running", None),
    ]
    # t1 perfect; t2 wrong id; r1 perfect.
    fake = FakeLLMClient(
        [_session("tennis", tennis_id), _session("tennis", None), _session("running", None)]
    )
    results = run_eval(cases, fake, kb)
    assert [r.primary_sport for r in results] == ["tennis", "tennis", "running"]

    by_sport = summarize_by_sport(results)
    assert list(by_sport) == ["running", "tennis"]  # sorted by name
    assert by_sport["tennis"]["canonical_id"].correct == 1
    assert by_sport["tennis"]["canonical_id"].total == 2
    assert by_sport["running"]["canonical_id"].correct == 1
    assert by_sport["running"]["canonical_id"].total == 1
    overall = summarize(results)
    for metric in METRICS:
        assert overall[metric].total == sum(s[metric].total for s in by_sport.values())


def test_markdown_and_json_report_per_sport(kb: KnowledgeBase) -> None:
    tennis_id = _first_id(kb, Sport.TENNIS)
    cases = [_gold("t1", "tennis", tennis_id), _gold("s1", "swimming", None)]
    fake = FakeLLMClient([_session("tennis", tennis_id), _session("swimming", None)])
    results = run_eval(cases, fake, kb)
    summary = summarize(results)

    report = render_markdown(results, summary, model="fake", kb_version=kb.version)
    assert "## Per sport" in report
    assert "| swimming | 1 | 100.0% | 100.0% |" in report
    assert "| tennis | 1 | 100.0% | 100.0% |" in report
    assert report.count("| PASS |") == 2
    # The overall table and the AC1.8 lines are unchanged.
    assert "| canonical_id | 2 | 2 | 100.0% |" in report
    assert "AC1.8 canonical_id >= 85%: PASS" in report
    assert report.index("| metric | correct |") < report.index("## Per sport")
    assert report.index("## Per sport") < report.index("Extras (Phase 4")

    payload = to_json(results, summary, model="fake", kb_version=kb.version)
    assert set(payload["by_sport"]) == {"tennis", "swimming"}
    assert payload["by_sport"]["swimming"]["n_cases"] == 1
    assert payload["by_sport"]["swimming"]["thresholds_met"] is True
    assert payload["by_sport"]["tennis"]["metrics"]["canonical_id"]["accuracy"] == 1.0
    assert payload["cases"][1]["primary_sport"] == "swimming"


def test_per_sport_fail_is_reported(kb: KnowledgeBase) -> None:
    tennis_id = _first_id(kb, Sport.TENNIS)
    cases = [_gold("t1", "tennis", tennis_id), _gold("g1", "golf", None)]
    fake = FakeLLMClient([_session("tennis", tennis_id), _session("golf", tennis_id)])
    results = run_eval(cases, fake, kb)
    report = render_markdown(results, summarize(results), model="fake", kb_version=kb.version)
    assert "| golf | 1 | 0.0% |" in report and "| FAIL |" in report
    assert "| tennis | 1 | 100.0% |" in report and "| PASS |" in report


def test_build_context_reads_secondary_sports() -> None:
    ctx = build_context({"primary_sport": "soccer", "secondary_sports": ["running"]})
    assert ctx.sports == [Sport.SOCCER, Sport.RUNNING]
    assert build_context({"primary_sport": "soccer"}).secondary_sports == []


# --- gold coverage per sport ----------------------------------------------------------------


@pytest.mark.parametrize("sport", NEW_SPORTS, ids=lambda s: s.value)
def test_gold_has_at_least_three_cases_per_new_sport(sport: Sport, kb: KnowledgeBase) -> None:
    cases = [
        c for c in _gold_cases() if (c.get("context") or {}).get("primary_sport") == sport.value
    ]
    assert len(cases) >= 3, sport.value
    mapped_ids = {
        a["canonical_id"]
        for c in cases
        for a in c["expected"]["activities"]
        if a.get("canonical_id") is not None
    }
    assert mapped_ids, f"{sport.value} cases map to nothing"
    for canonical_id in mapped_ids:
        assert canonical_id in kb.activities, canonical_id
    # At least one mapped id belongs to the sport itself (not only cross-training).
    assert any(kb.activities[i].sport is sport for i in mapped_ids), sport.value


def test_gold_contexts_load_with_sports(kb: KnowledgeBase) -> None:
    cases = load_gold(GOLD)
    sports = {c.context.primary_sport for c in cases}
    assert sports >= set(NEW_SPORTS) | {Sport.TENNIS}
