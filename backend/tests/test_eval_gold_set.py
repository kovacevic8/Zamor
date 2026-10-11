"""Every expected output in the parser gold set must be a valid ParsedSession that only
references knowledge-base ids that exist; the optional Phase 4 `expected_extras` must be a valid
`SessionExtras` whose scores are grounded in the input."""

import json
from pathlib import Path

import pytest

from app.knowledge.models import KnowledgeBase
from app.parser.extras import score_is_grounded
from app.schemas.parsed_session import ParsedSession
from app.schemas.tennis import SessionExtras

GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"
ALLOWED_KEYS = {"id", "input", "expected", "context", "expected_extras"}


def _cases() -> list[dict[str, object]]:
    lines = GOLD.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_gold_set_not_empty() -> None:
    assert len(_cases()) >= 10


def test_gold_ids_are_unique() -> None:
    ids = [c["id"] for c in _cases()]
    assert len(ids) == len(set(ids))


def test_gold_set_has_phase4_extras_cases() -> None:
    raw = [c["expected_extras"] for c in _cases() if "expected_extras" in c]
    assert len(raw) >= 6
    extras = [SessionExtras.model_validate(e or {}) for e in raw]
    assert any(len(e.matches) >= 2 for e in extras)  # two matches in a day
    assert any(e.temperature_band is not None for e in extras)  # weather words
    assert any(e is None for e in raw)  # a case that must produce no match


@pytest.mark.parametrize("case", _cases(), ids=lambda c: str(c["id"]))
def test_gold_case_is_valid(case: dict[str, object], kb: KnowledgeBase) -> None:
    assert set(case) <= ALLOWED_KEYS, set(case) - ALLOWED_KEYS
    assert isinstance(case["input"], str) and case["input"].strip()
    session = ParsedSession.model_validate(case["expected"])
    for activity in session.activities:
        if activity.canonical_id is not None:
            assert activity.canonical_id in kb.activities, activity.canonical_id
    if "expected_extras" in case and case["expected_extras"] is not None:
        extras = SessionExtras.model_validate(case["expected_extras"])
        assert extras.model_dump(exclude_defaults=True), "use null for 'nothing expected'"
        for match in extras.matches:
            assert match.tournament_id is None  # the parser never links tournaments
            assert score_is_grounded(match.score, case["input"]), match.score
