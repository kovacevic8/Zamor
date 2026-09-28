import pytest
from pydantic import ValidationError

from app.schemas.parsed_session import ParsedActivity, ParsedSession
from tests.conftest import make_activity, make_session


def test_valid_session() -> None:
    session = ParsedSession.model_validate(make_session())
    assert session.activities[0].source == "reported"


@pytest.mark.parametrize(
    "overrides",
    [
        {"count": 80},  # count without unit
        {"sets": 3},  # sets without reps
        {"load_kg": 100},  # load without sets/reps
        {"confidence": 1.5},
        {"rpe": 11},
        {"duration_min": 0},
        {"canonical_id": "Bad-Id"},
        {"unexpected_field": 1},
        {"kind": "strength", "duration_min": None},  # strength with no quantity
    ],
)
def test_invalid_activity(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ParsedActivity.model_validate(make_activity(**overrides))


def test_session_requires_activity() -> None:
    with pytest.raises(ValidationError):
        ParsedSession.model_validate(make_session([]))


def test_clarification_index_must_exist() -> None:
    clarification = {
        "question": "Full court or half court?",
        "options": ["Full court", "Half court"],
        "activity_index": 3,
        "reason": "Court coverage changes lower-body load substantially.",
    }
    with pytest.raises(ValidationError, match="out of range"):
        ParsedSession.model_validate(make_session(clarification=clarification))
    clarification["activity_index"] = 0
    assert ParsedSession.model_validate(make_session(clarification=clarification)).clarification


def test_json_schema_is_generatable() -> None:
    schema = ParsedSession.model_json_schema()
    assert schema["type"] == "object"
    assert "activities" in schema["properties"]
