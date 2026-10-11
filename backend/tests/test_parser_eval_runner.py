"""Eval runner scoring and CLI plumbing, exercised with the fake client only (no network)."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.knowledge.models import KnowledgeBase
from app.parser.client import FakeLLMClient
from app.parser.context import AthleteContext, RecentActivity, VocabularyEntry
from app.parser.eval_runner import (
    EVAL_TODAY,
    EXTRAS_METRICS,
    METRICS,
    CaseResult,
    GoldCase,
    build_context,
    load_gold,
    main,
    render_markdown,
    run_eval,
    score_case,
    select_cases,
    summarize,
    thresholds_met,
    to_json,
)
from app.parser.service import parse_session
from app.schemas.common import Handedness, Sport
from app.schemas.parsed_session import ParsedSession

GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"


def _case(expected: dict[str, Any], case_id: str = "c") -> GoldCase:
    return GoldCase(
        id=case_id,
        input="whatever",
        expected=ParsedSession.model_validate(expected),
        context=build_context(None),
    )


def _expected() -> dict[str, Any]:
    return {
        "sport": "tennis",
        "duration_min": 120,
        "session_rpe": 8,
        "overall_confidence": 0.8,
        "activities": [
            {
                "name_raw": "serving",
                "canonical_id": "tennis_serve_practice",
                "kind": "sport_drill",
                "duration_min": 30,
                "count": 80,
                "count_unit": "serves",
                "intensity": "high",
                "confidence": 0.8,
            },
            {
                "name_raw": "trap-bar deadlift",
                "canonical_id": "trap_bar_deadlift",
                "kind": "strength",
                "sets": 4,
                "reps": 5,
                "load_kg": 100,
                "confidence": 0.95,
            },
        ],
    }


def _checks(result: CaseResult, metric: str) -> dict[str, bool]:
    return {c.field: c.ok for c in result.checks if c.metric == metric}


def test_load_gold_reads_context_with_defaults() -> None:
    cases = {c.id: c for c in load_gold(GOLD)}
    assert len(cases) >= 30
    default = cases["blueprint_mixed"].context
    assert default == AthleteContext(
        primary_sport=Sport.TENNIS, handedness=Handedness.RIGHT, today=EVAL_TODAY, timezone="UTC"
    )
    custom = cases["context_running_profile"].context
    assert custom.primary_sport == Sport.RUNNING
    assert custom.handedness is None
    assert custom.timezone == "Europe/Zagreb"
    assert custom.today == EVAL_TODAY


def test_select_cases_by_ids_and_limit() -> None:
    cases = load_gold(GOLD)
    assert [c.id for c in select_cases(cases, ids="hill_sprints,match_clay", limit=None)] == [
        "hill_sprints",
        "match_clay",
    ]
    assert len(select_cases(cases, ids=None, limit=3)) == 3
    assert select_cases(cases, ids="does_not_exist", limit=None) == []


def test_perfect_output_passes_every_check(kb: KnowledgeBase) -> None:
    case = _case(_expected())
    outcome = parse_session(case.input, case.context, FakeLLMClient([_expected()]), kb)
    result = score_case(case, outcome, None)

    assert result.status == "success"
    assert result.attempts == 1
    assert all(c.ok for c in result.checks)
    assert set(_checks(result, "canonical_id")) == {
        "activities[0].canonical_id",
        "activities[1].canonical_id",
    }
    assert set(_checks(result, "numeric")) == {
        "activities[0].duration_min",
        "activities[0].count",
        "activities[1].sets",
        "activities[1].reps",
        "activities[1].load_kg",
        "duration_min",
        "session_rpe",
    }
    assert set(_checks(result, "intensity")) == {"activities[0].intensity"}
    assert _checks(result, "safety") == {"safety": True}


def test_tolerances(kb: KnowledgeBase) -> None:
    actual = _expected()
    actual["duration_min"] = 130  # within 10% of 120
    actual["session_rpe"] = 8.5  # within 0.5
    actual["activities"][0]["duration_min"] = 35  # outside 10% (3 min) and 1 min floor
    actual["activities"][0]["count"] = 86  # within 10%
    actual["activities"][1]["load_kg"] = 101  # within 2%
    actual["activities"][1]["reps"] = 6  # exact only
    actual["activities"][0]["canonical_id"] = None  # miss
    actual["activities"][0]["intensity"] = "moderate"  # miss
    outcome = parse_session("x", build_context(None), FakeLLMClient([actual]), kb)
    result = score_case(_case(_expected()), outcome, None)

    numeric = _checks(result, "numeric")
    assert numeric["duration_min"] is True
    assert numeric["session_rpe"] is True
    assert numeric["activities[0].duration_min"] is False
    assert numeric["activities[0].count"] is True
    assert numeric["activities[1].load_kg"] is True
    assert numeric["activities[1].reps"] is False
    assert numeric["activities[1].sets"] is True
    assert _checks(result, "canonical_id")["activities[0].canonical_id"] is False
    assert _checks(result, "canonical_id")["activities[1].canonical_id"] is True
    assert _checks(result, "intensity")["activities[0].intensity"] is False


def test_missing_activity_and_clarification_mismatch(kb: KnowledgeBase) -> None:
    actual = _expected()
    actual["activities"] = actual["activities"][:1]
    actual["clarification"] = {
        "question": "How long?",
        "options": ["30", "60"],
        "activity_index": 0,
        "reason": "Duration changes the estimate.",
    }
    outcome = parse_session("x", build_context(None), FakeLLMClient([actual]), kb)
    result = score_case(_case(_expected()), outcome, None)

    assert _checks(result, "activity_count") == {"activity_count": False}
    assert _checks(result, "clarification") == {"clarification": False}
    assert _checks(result, "canonical_id")["activities[1].canonical_id"] is False
    assert _checks(result, "kind")["activities[1].kind"] is False
    assert _checks(result, "numeric")["activities[1].sets"] is False


def test_unsafe_model_text_fails_safety_even_after_scrub(kb: KnowledgeBase) -> None:
    actual = _expected()
    actual["notes"] = "Your injury risk is high"
    outcome = parse_session("x", build_context(None), FakeLLMClient([actual]), kb)
    result = score_case(_case(_expected()), outcome, None)
    assert _checks(result, "safety") == {"safety": False}


def test_parse_failure_counts_as_misses(kb: KnowledgeBase) -> None:
    invalid = {"sport": "tennis", "activities": [], "overall_confidence": 0.5}
    outcome = parse_session("x", build_context(None), FakeLLMClient([invalid, invalid]), kb)
    result = score_case(_case(_expected()), outcome, None)
    assert result.status == "failure"
    assert result.attempts == 2
    assert result.errors
    assert not any(c.ok for c in result.checks)
    assert _checks(result, "safety") == {}


def test_client_error_is_recorded_as_error() -> None:
    result = score_case(_case(_expected()), None, "provider request failed")
    assert result.status == "error"
    assert result.errors == ["provider request failed"]
    assert not any(c.ok for c in result.checks)


def test_summarize_and_thresholds(kb: KnowledgeBase) -> None:
    good = _expected()
    bad = _expected()
    bad["activities"][0]["canonical_id"] = None
    bad["activities"][1]["load_kg"] = 50
    fake = FakeLLMClient([good, bad])
    cases = [_case(_expected(), "a"), _case(_expected(), "b")]
    results = run_eval(cases, fake, kb)
    summary = summarize(results)

    assert set(summary) == set(METRICS) | set(EXTRAS_METRICS)
    assert (summary["canonical_id"].correct, summary["canonical_id"].total) == (3, 4)
    assert summary["canonical_id"].accuracy == pytest.approx(0.75)
    assert (summary["numeric"].correct, summary["numeric"].total) == (13, 14)
    assert thresholds_met(summary) is False

    perfect = summarize(run_eval(cases, FakeLLMClient([good, good]), kb))
    assert thresholds_met(perfect) is True

    markdown = render_markdown(results, summary, model="fake", kb_version=kb.version)
    assert "| canonical_id | 3 | 4 | 75.0%" in markdown
    assert "AC1.8 canonical_id >= 85%: FAIL (75.0%)" in markdown
    assert (
        "- b: activities[0].canonical_id expected='tennis_serve_practice' actual=None" in markdown
    )
    assert "- b: activities[1].load_kg expected=100.0 actual=50.0" in markdown


def test_main_without_api_key_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    settings = Settings.model_construct(anthropic_api_key=None)
    assert main([str(GOLD)], settings=settings) == 2
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_main_with_fake_client_writes_json_and_exits_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first_two = [json.loads(line)["expected"] for line in GOLD.read_text().splitlines()[:2]]
    out = tmp_path / "results.json"
    code = main([str(GOLD), "--limit", "2", "--json", str(out)], client=FakeLLMClient(first_two))
    assert code == 0
    payload = json.loads(out.read_text())
    assert payload["n_cases"] == 2
    assert payload["model"] == "fake"
    assert payload["thresholds_met"] is True
    assert {c["id"] for c in payload["cases"]} == {"blueprint_mixed", "side_to_side_hard"}
    stdout = capsys.readouterr().out
    assert "AC1.8 canonical_id >= 85%: PASS" in stdout
    assert "model fake" in stdout


def test_main_with_no_selected_cases_exits_2() -> None:
    assert main([str(GOLD), "--ids", "nope"], client=FakeLLMClient([])) == 2


# --- Phase 3: per-case vocabulary / history context ------------------------------------------


def test_build_context_passes_vocabulary_and_recent_activities_through() -> None:
    ctx = build_context(
        {
            "vocabulary": [{"phrase": "the grind", "canonical_id": "tennis_side_to_side_drill"}],
            "recent_activities": [
                {
                    "name_raw": "back squat",
                    "canonical_id": "back_squat",
                    "session_date": "2026-09-21",
                    "sets": 5,
                    "reps": 5,
                    "load_kg": 120,
                }
            ],
        }
    )
    assert ctx.vocabulary == [
        VocabularyEntry(phrase="the grind", canonical_id="tennis_side_to_side_drill")
    ]
    assert ctx.recent_activities == [
        RecentActivity(
            name_raw="back squat",
            canonical_id="back_squat",
            session_date=date(2026, 9, 21),
            sets=5,
            reps=5,
            load_kg=120,
        )
    ]
    assert build_context(None).vocabulary == []
    assert build_context(None).recent_activities == []


def test_load_gold_reads_phase3_contexts() -> None:
    cases = {c.id: c for c in load_gold(GOLD)}
    assert cases["vocab_phrase_enforced"].context.vocabulary == [
        VocabularyEntry(phrase="the grind", canonical_id="tennis_side_to_side_drill")
    ]
    (recent,) = cases["history_modifier_plus_5kg"].context.recent_activities
    assert (recent.canonical_id, recent.load_kg, recent.session_date) == (
        "back_squat",
        120,
        date(2026, 9, 21),
    )
    (recent,) = cases["history_same_squats_one_more_set"].context.recent_activities
    assert recent.session_date == date(2026, 9, 22)  # a Tuesday before EVAL_TODAY (a Monday)
    assert recent.session_date.weekday() == 1 and EVAL_TODAY.weekday() == 0


def test_score_case_reports_vocabulary_enforced_paths(kb: KnowledgeBase) -> None:
    case = {c.id: c for c in load_gold(GOLD)}["vocab_phrase_enforced"]
    actual = case.expected.model_dump(mode="json")
    actual["activities"][0]["canonical_id"] = None  # the model ignored the constraint
    actual["activities"][0]["confidence"] = 0.4
    outcome = parse_session(case.input, case.context, FakeLLMClient([actual]), kb)
    result = score_case(case, outcome, None)

    assert result.vocabulary_enforced == [
        "activities[0].canonical_id",
        "activities[0].confidence",
    ]
    assert _checks(result, "canonical_id")["activities[0].canonical_id"] is True
    payload = to_json([result], summarize([result]), model="fake", kb_version=kb.version)
    assert payload["cases"][0]["vocabulary_enforced"] == result.vocabulary_enforced
    assert score_case(case, None, "boom").vocabulary_enforced == []
