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
        ("it tripled, then halved: a quarter, thrice", [None, None, None, None]),
        ("a quarter final and a quarter-final", []),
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


# --- typed date grounding (Phase 6 review) -------------------------------------------------

SEPT = _fact(id="s2", date=dt.date(2026, 9, 20), values={"session_rpe": 7, "load_au": 630})
WEEK_COUNT = _fact(
    id="w2026-41.load",
    kind="week_summary",
    date=None,
    week_start=dt.date(2026, 10, 5),
    label="Weekly estimated load",
    values={"total_load_au": 1860, "sessions": 4, "change_vs_previous_week_pct": 20.0},
)


def test_date_roles_are_typed() -> None:
    by_text = {t.text: t for t in extract_numbers("On 2026-10-06, week 41, 5 October 2026")}
    assert by_text["10"].date_roles == {"month"}
    assert by_text["06"].date_roles == {"day"}
    assert by_text["41"].date_roles == {"week"}
    assert by_text["5"].date_roles == {"day"}
    assert by_text["2026"].date_roles == {"year"}
    assert extract_numbers("2026 load")[0].date_roles == frozenset()
    assert extract_numbers("in 2026")[0].date_roles == {"year"}


@pytest.mark.parametrize(
    ("text", "facts", "bad"),
    [
        # After "week" only the ISO week number: 11 is week_end's day, not week 41.
        ("That week 11 sessions were logged.", [WEEK_COUNT], ["11"]),
        ("In week 41 you logged 4 sessions.", [WEEK_COUNT], []),
        # "may" as a verb is not a month: 9 is the fact's month, not a day next to a month.
        ("An RPE of 9 may be what you logged.", [SEPT], ["9"]),
        ("On 20 September 2026 your RPE was 7.", [SEPT], []),
        ("On 9 September.", [SEPT], ["9"]),  # 9 is the month, not a day
        ("In May you logged 7.", [SEPT], []),
        # A year followed by a unit is not a year.
        ("Your load was 2026 AU.", [WEEK_COUNT], ["2026"]),
        ("2026 minutes on court", [WEEK_COUNT], ["2026"]),
        ("In 2026 you logged 4 sessions.", [WEEK_COUNT], []),
        ("Since 2026, 4 sessions.", [WEEK_COUNT], []),
        ("The week of 5 October of 2026.", [WEEK_COUNT], []),
        # A year-like number is a year only after in / since / of or next to a month.
        ("You logged 2026 tennis sessions.", [WEEK_COUNT], ["2026"]),
        ("Your 2026 load was 1860 AU.", [WEEK_COUNT], ["2026"]),
        ("2026 is your total.", [WEEK_COUNT], ["2026"]),
        # A sentence end between the number and a capitalised month: not a date.
        ("Your RPE was 9. May was not logged.", [SEPT], ["9"]),
        ("Your RPE was 9. March was not logged.", [SEPT], ["9"]),
        ("The week of 5 October through 11 October.", [WEEK_COUNT], []),
        ("On 2026-10-11.", [WEEK_COUNT], []),
        ("On 2026-11-10.", [WEEK_COUNT], ["11", "10"]),  # month and day swapped
    ],
)
def test_typed_date_grounding(text: str, facts: list[Fact], bad: list[str]) -> None:
    assert [t.text for t in ungrounded_numbers(text, facts)] == bad


# --- sign-aware percents --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("Your load rose 20%.", []),
        ("Your load was 20% higher than the previous week.", []),
        ("An increase of 20 percent.", []),
        ("Up 20% on the previous week.", []),
        ("Your load dropped 20%.", ["20"]),
        ("Your load was 20% lower.", ["20"]),
        ("A decrease of 20%.", ["20"]),
        ("A change of 20%.", []),  # no direction word: absolute value
    ],
)
def test_percent_direction_must_match_sign(text: str, bad: list[str]) -> None:
    assert [t.text for t in ungrounded_numbers(text, [WEEK_COUNT])] == bad


def test_negative_percent_needs_a_drop_word() -> None:
    assert ungrounded_numbers("15% below the previous week", [WEEK]) == []
    assert ungrounded_numbers("down 15%", [WEEK]) == []
    assert [t.text for t in ungrounded_numbers("15% more than before", [WEEK])] == ["15"]
    assert [t.text for t in ungrounded_numbers("it went up 15%", [WEEK])] == ["15"]
    assert ungrounded_numbers("a 15% change", [WEEK]) == []


def test_percent_written_in_a_string_matches_either_direction() -> None:
    fact = _fact(values={"note": "within 10% of your usual"})
    assert ungrounded_numbers("10% higher", [fact]) == []
    assert ungrounded_numbers("10% lower", [fact]) == []


@pytest.mark.parametrize("word", ["halved", "quarter", "thrice", "triple", "tripled"])
def test_ratio_words_always_fail(word: str) -> None:
    fact = _fact(values={"a": 2, "b": 3, "c": 0.5, "d": 0.25})
    assert [t.text for t in ungrounded_numbers(f"Your load {word}.", [fact])] == [word]
