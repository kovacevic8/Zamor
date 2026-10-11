"""Ask Zamor number extraction and grounding (docs/COACH_QA.md "Number grounding")."""

import datetime as dt
from typing import Any

import pytest

from app.parser.coach_qa.numbers import extract_numbers, ungrounded_numbers
from app.schemas.coach_qa import Fact


def _values(text: str) -> list[float | str | None]:
    return [t.time if t.time is not None else t.value for t in extract_numbers(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("an estimated 1,200 AU", [1200.0]),
        ("1,860.5 AU", [1860.5]),
        ("1,5", [1.0, 5.0]),
        ("12,3456", [12.0, 3456.0]),
        ("about 45% above", [45.0]),
        ("45 percent", [45.0]),
        ("45 per cent", [45.0]),
        ("won 6-4", [6.0, 4.0]),
        ("6\u20134 7-6(5)", [6.0, 4.0, 7.0, 6.0, 5.0]),
        ("1:30 on court", ["1:30"]),
        ("01:30:00", ["1:30:00"]),
        ("ninety minutes", [90.0]),
        ("Twenty-five sessions", [25.0]),
        ("twenty one", [21.0]),
        ("seventeen", [17.0]),
        ("zero", [0.0]),
        ("twice", [2.0]),
        ("it doubled", [2.0]),
        ("7.5 and .5", [7.5, 0.5]),
        ("90min, 4x5", [90.0, 4.0, 5.0]),
        ("the 3rd", [3.0]),
        ("-5% below", [5.0]),
        ("on 2026-10-05", [2026.0, 10.0, 5.0]),
        ("your 4-week average and 28-day median", []),
        ("your four-week average", []),
        ("the first and second weeks", []),
        ("no numbers here.", []),
        ("Version 1.2.3", [1.2, 0.3]),
    ],
)
def test_extract_numbers(text: str, expected: list[float | str]) -> None:
    assert _values(text) == expected


def test_one_as_pronoun_is_not_a_number() -> None:
    assert _values("the one on Tuesday") == []
    assert _values("this one and each one") == []
    assert _values("one session") == [1.0]
    assert _values("one of your sessions") == [1.0]


def test_magnitude_words_are_never_grounded() -> None:
    tokens = extract_numbers("two hundred AU, a dozen sessions, half your usual")
    assert [t.text for t in tokens] == ["two", "hundred", "dozen", "half your"]
    assert [t.value for t in tokens[1:]] == [None, None, None]


def test_percent_flag_and_date_context() -> None:
    by_text = {t.text: t for t in extract_numbers("20% on 5 October 2026, October 6th, week 41")}
    assert by_text["20"].percent and not by_text["20"].date_context
    assert by_text["5"].date_context
    assert by_text["2026"].date_context
    assert by_text["6"].date_context
    assert by_text["41"].date_context
    assert not extract_numbers("5 sessions")[0].date_context
    assert not extract_numbers("5 decent sessions")[0].date_context


def _fact(**overrides: Any) -> Fact:
    base: dict[str, Any] = {
        "id": "s1",
        "kind": "session",
        "date": dt.date(2026, 10, 6),
        "label": "Tennis session",
        "values": {"load_au": 1860, "duration_min": 90, "rpe": 7.5, "score": "6-4 7-6(5)"},
        "source": "reported",
        "confidence": 0.8,
    }
    base.update(overrides)
    return Fact.model_validate(base)


WEEK = _fact(
    id="w2026-41.load",
    kind="week_summary",
    date=None,
    week_start=dt.date(2026, 10, 5),
    label="Weekly load vs 4-week average (1-7 scale)",
    values={"total_load_au": 1200, "change_vs_previous_week_pct": -15.0, "time": "1:30"},
)


@pytest.mark.parametrize(
    "text",
    [
        "An estimated 1,860 AU over 90 minutes at RPE 7.5.",
        "You won 6-4 7-6(5).",
        "On 6 October you logged 1860 AU.",
        "On October 6th, 2026.",
        "On 2026-10-06.",
        "Confidence 0.8.",
        "1860.0 AU",
    ],
)
def test_grounded_texts(text: str) -> None:
    assert ungrounded_numbers(text, [_fact()]) == []


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("About 1,900 AU.", ["1,900"]),  # rounding is not allowed
        ("1.5 hours", ["1.5"]),  # unit conversion
        ("1:30 on court", ["1:30"]),  # a time not written in the facts
        ("90% of the time", ["90"]),  # a percent needs a *_pct value
        ("You played 6 sessions", []),  # 6 is in the score string: allowed (documented)
        ("ninety-one minutes", ["ninety-one"]),
        ("Eight sessions", ["Eight"]),
        ("6 sessions on 12 October", ["12"]),
        ("You trained 10 times", ["10"]),  # 10 is a date part, but not in a date context
        ("two hundred AU", ["two", "hundred"]),
    ],
)
def test_ungrounded_texts(text: str, bad: list[str]) -> None:
    assert [t.text for t in ungrounded_numbers(text, [_fact()])] == bad


def test_week_fact_grounding() -> None:
    text = (
        "In the week of 5 October (week 41, through 11 October) your estimated load was 1,200 AU, "
        "15% below the previous week; your 4-week average and the 1-7 scale; 1:30."
    )
    assert ungrounded_numbers(text, [WEEK]) == []
    assert [t.text for t in ungrounded_numbers("15 sessions", [WEEK])] == []  # abs(-15)
    assert [t.text for t in ungrounded_numbers("12 October", [WEEK])] == ["12"]


def test_grounding_only_uses_cited_facts() -> None:
    assert [t.text for t in ungrounded_numbers("1,200 AU", [_fact()])] == ["1,200"]
    assert ungrounded_numbers("1,200 AU", [_fact(), WEEK]) == []
    assert [t.text for t in ungrounded_numbers("1,200 AU", [])] == ["1,200"]
