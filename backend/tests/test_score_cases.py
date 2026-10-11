"""Shared match-score cases (`tests/fixtures/score_cases.json`), also read by the frontend's
vitest suite (`../backend/tests/fixtures/score_cases.json` from `frontend/`), so client-side
and server-side score handling agree. Each case is `{input, normalized}`: `normalized` is the
stored score for a valid input and null for one the API rejects (422). Non-ASCII digits are
rejected: the score patterns use `[0-9]`, not `\\d`.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.tennis import SCORE_PATTERN, MatchIn, normalize_score

CASES_PATH = Path(__file__).parent / "fixtures" / "score_cases.json"
CASES: list[dict[str, Any]] = json.loads(CASES_PATH.read_text(encoding="utf-8"))


def _result(normalized: str | None) -> str:
    return "walkover" if normalized == "w/o" else "won"


def test_fixture_is_well_formed_and_covers_both_outcomes() -> None:
    assert isinstance(CASES, list) and CASES
    for case in CASES:
        assert set(case) == {"input", "normalized"}, case
        assert isinstance(case["input"], str)
        assert case["normalized"] is None or isinstance(case["normalized"], str)
    inputs = [case["input"] for case in CASES]
    assert len(set(inputs)) == len(inputs), "duplicate inputs"
    assert any(case["normalized"] is None for case in CASES)
    assert any(case["normalized"] is not None for case in CASES)
    assert any(not case["input"].isascii() and case["normalized"] is None for case in CASES)


@pytest.mark.parametrize("case", CASES, ids=[repr(case["input"]) for case in CASES])
def test_score_case(case: dict[str, Any]) -> None:
    raw: str = case["input"]
    expected: str | None = case["normalized"]
    if expected is not None:
        assert normalize_score(raw) == expected
        assert SCORE_PATTERN.match(expected)
        match = MatchIn.model_validate({"score": raw, "result": _result(expected)})
        assert match.score == expected
    else:
        with pytest.raises(ValidationError):
            MatchIn.model_validate({"score": raw, "result": _result(normalize_score(raw))})
