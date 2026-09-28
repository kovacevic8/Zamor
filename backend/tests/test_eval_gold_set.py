"""Every expected output in the parser gold set must be a valid ParsedSession that only
references knowledge-base ids that exist."""

import json
from pathlib import Path

import pytest

from app.knowledge.models import KnowledgeBase
from app.schemas.parsed_session import ParsedSession

GOLD = Path(__file__).resolve().parents[2] / "evals" / "parser" / "gold.jsonl"


def _cases() -> list[dict[str, object]]:
    lines = GOLD.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_gold_set_not_empty() -> None:
    assert len(_cases()) >= 10


@pytest.mark.parametrize("case", _cases(), ids=lambda c: str(c["id"]))
def test_gold_case_is_valid(case: dict[str, object], kb: KnowledgeBase) -> None:
    assert isinstance(case["input"], str) and case["input"].strip()
    session = ParsedSession.model_validate(case["expected"])
    for activity in session.activities:
        if activity.canonical_id is not None:
            assert activity.canonical_id in kb.activities, activity.canonical_id
