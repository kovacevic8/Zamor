"""Number extraction and grounding for Ask Zamor answers (docs/COACH_QA.md "Number grounding").

Every number in an answer paragraph must be found in the facts that paragraph cites. Pure
functions, no model.

Extraction (`extract_numbers`) covers:
- digits, with thousands separators ("1,200" is 1200; "1,5" is 1 and 5), decimals ("7.5",
  ".5"), digit ordinals ("5th" is 5), digits glued to letters ("90min", "4x5" is 4 and 5);
- ranges, scores and ISO dates: each side separately ("6-4" is 6 and 4, "2026-10-05" is 2026,
  10 and 5); a leading minus sign is ignored (comparisons use absolute values);
- percents: a number followed by "%", "percent" or "per cent";
- clock times "1:30" / "01:30:00" as one token (never converted to minutes);
- spelled-out numbers zero..twenty, the tens (thirty..ninety) and compounds ("twenty-five"),
  plus "twice", "double(d)" (2) and "triple(d)" (3); "one" after a determiner ("the one",
  "this one", "each one") is a pronoun and not extracted; spelled ordinals ("first", "second")
  are not extracted;
- magnitude words ("hundred", "thousand", "million", "dozen") and "half as/of/your": always
  ungrounded (the model must write numbers as digits and must not form ratios).

Grounding (`ground`) succeeds when the number equals (numerically, after the formatting above)
- a numeric value of a cited fact, or a number inside one of its string values or its label;
  a percent token only matches `*_pct` values or a percent written in a string value or label;
- a clock time written in a cited fact's string value or label (times match times only);
- in a date context (ISO date, next to a month name, after "week", or a year 1900-2100): a
  date part of a cited fact (day, month, year of `date`, `week_start` and `week_end`, and the
  ISO week number of a week fact);
- the whitelisted window names "4-week" and "28-day" (fixed engine metric names).
"""

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.schemas.coach_qa import Fact

__all__ = ["NumberToken", "extract_numbers", "fact_numbers", "ground", "ungrounded_numbers"]

_EPS = 1e-6

_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_TIME = re.compile(r"(?<![\d:.,])(\d{1,2}):([0-5]\d)(?::([0-5]\d))?(?![\d:])")
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+")
_PERCENT_AFTER = re.compile(r"^\s*(?:%|percent\b|per cent\b)", re.IGNORECASE)
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_MONTH_BEFORE = re.compile(r"\b(?:" + _MONTHS + r")\.?\s*$", re.IGNORECASE)
_MONTH_AFTER = re.compile(
    r"^(?:st|nd|rd|th)?(?:\s+of)?\s*,?\s*(?:" + _MONTHS + r")\b", re.IGNORECASE
)
_DAY_MONTH_BEFORE = re.compile(r"\b(?:" + _MONTHS + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s*$", re.I)
_WEEK_BEFORE = re.compile(r"\bweek\s*(?:no\.?|number|#)?\s*$", re.IGNORECASE)
_WHITELIST = re.compile(r"\b(?:4|four)[- ]week\b|\b28[- ]day\b", re.IGNORECASE)

_UNITS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_MULTIPLES = {"twice": 2, "double": 2, "doubled": 2, "triple": 3, "tripled": 3}
_SMALL = "|".join(sorted((k for k in _UNITS if _UNITS[k] < 10 and k != "zero"), key=len)[::-1])
_SPELLED = re.compile(
    r"\b(?:(?P<tens>" + "|".join(_TENS) + r")(?:[- ](?P<unit>" + _SMALL + r"))?"
    r"|(?P<word>" + "|".join(sorted(_UNITS, key=len)[::-1]) + r")"
    r"|(?P<mult>" + "|".join(_MULTIPLES) + r"))\b",
    re.IGNORECASE,
)
_ONE_PRONOUN_BEFORE = re.compile(
    r"\b(?:the|this|that|which|each|any|every|no|another|a|one|other|same|last|next|first|"
    r"longest|shortest|hardest|easiest|biggest|smallest|highest|lowest|latest|earliest)\s+$",
    re.IGNORECASE,
)
_MAGNITUDE = re.compile(
    r"\b(?:hundreds?|thousands?|millions?|dozens?|half (?:as|of|your|the|my))\b", re.IGNORECASE
)


@dataclass(frozen=True)
class NumberToken:
    text: str
    """The number as written (for error messages)."""
    value: float | None
    """Absolute numeric value; None for a time or a magnitude word (never numeric-grounded)."""
    percent: bool = False
    time: str | None = None
    """Normalised clock time ("1:30", "1:30:00") for time tokens."""
    date_context: bool = False


def _normalise_time(m: re.Match[str]) -> str:
    hours = str(int(m.group(1)))
    return f"{hours}:{m.group(2)}" + (f":{m.group(3)}" if m.group(3) else "")


def _in_date_context(text: str, start: int, end: int, raw: str, iso_spans: list[range]) -> bool:
    if any(start in span for span in iso_spans):
        return True
    if "." not in raw and "," not in raw and len(raw) == 4 and 1900 <= int(raw) <= 2100:
        return True
    before = text[max(0, start - 30) : start]
    after = text[end : end + 30]
    return bool(
        _MONTH_BEFORE.search(before)
        or _MONTH_AFTER.match(after)
        or _DAY_MONTH_BEFORE.search(before)
        or _WEEK_BEFORE.search(before)
    )


def extract_numbers(text: str) -> list[NumberToken]:
    """Every number in `text`, in order of appearance (see the module docstring)."""
    tokens: list[tuple[int, NumberToken]] = []
    masked = _WHITELIST.sub(lambda m: " " * len(m.group(0)), text)

    for m in _TIME.finditer(masked):
        tokens.append((m.start(), NumberToken(m.group(0), None, time=_normalise_time(m))))
    masked = _TIME.sub(lambda m: " " * len(m.group(0)), masked)

    iso_spans = [range(m.start(), m.end()) for m in _ISO_DATE.finditer(masked)]
    for m in _NUMBER.finditer(masked):
        raw = m.group(0)
        value = float(raw.replace(",", ""))
        percent = bool(_PERCENT_AFTER.match(masked[m.end() :]))
        date_context = not percent and _in_date_context(masked, m.start(), m.end(), raw, iso_spans)
        tokens.append((m.start(), NumberToken(raw, value, percent, None, date_context)))

    for m in _SPELLED.finditer(masked):
        word = m.group(0).lower()
        if m.group("tens"):
            value = float(_TENS[m.group("tens").lower()])
            if m.group("unit"):
                value += _UNITS[m.group("unit").lower()]
        elif m.group("mult"):
            value = float(_MULTIPLES[word])
        else:
            if word == "one" and (
                _ONE_PRONOUN_BEFORE.search(masked[: m.start()])
                or re.match(r"^\s+another\b", masked[m.end() :], re.IGNORECASE)
            ):
                continue
            value = float(_UNITS[word])
        percent = bool(_PERCENT_AFTER.match(masked[m.end() :]))
        tokens.append((m.start(), NumberToken(m.group(0), value, percent)))

    for m in _MAGNITUDE.finditer(masked):
        tokens.append((m.start(), NumberToken(m.group(0), None)))

    return [token for _, token in sorted(tokens, key=lambda item: item[0])]


@dataclass(frozen=True)
class FactNumbers:
    """What a set of cited facts allows an answer paragraph to say."""

    values: frozenset[float]
    percents: frozenset[float]
    times: frozenset[str]
    date_parts: frozenset[float]


def _date_parts(day: dt.date) -> set[float]:
    return {float(day.day), float(day.month), float(day.year)}


def _string_numbers(text: str) -> tuple[set[float], set[float], set[str]]:
    values: set[float] = set()
    percents: set[float] = set()
    times: set[str] = set()
    for token in extract_numbers(text):
        if token.time is not None:
            times.add(token.time)
        elif token.value is not None:
            values.add(token.value)
            if token.percent:
                percents.add(token.value)
    return values, percents, times


def fact_numbers(facts: Iterable[Fact]) -> FactNumbers:
    values: set[float] = set()
    percents: set[float] = set()
    times: set[str] = set()
    date_parts: set[float] = set()
    for fact in facts:
        strings = [fact.label]
        for key, value in fact.values.items():
            if isinstance(value, str):
                strings.append(value)
                continue
            number = abs(float(value))
            values.add(number)
            if key.endswith("_pct"):
                percents.add(number)
        if fact.confidence is not None:
            values.add(fact.confidence)
        for text in strings:
            v, p, t = _string_numbers(text)
            values |= v
            percents |= p
            times |= t
        if fact.date is not None:
            date_parts |= _date_parts(fact.date)
        if fact.week_start is not None and fact.week_end is not None:
            date_parts |= _date_parts(fact.week_start) | _date_parts(fact.week_end)
            date_parts.add(float(fact.week_start.isocalendar().week))
    return FactNumbers(
        frozenset(values), frozenset(percents), frozenset(times), frozenset(date_parts)
    )


def _contains(pool: frozenset[float], value: float) -> bool:
    return any(abs(candidate - value) < _EPS for candidate in pool)


def ground(token: NumberToken, allowed: FactNumbers) -> bool:
    """True when the token is backed by the cited facts (see the module docstring)."""
    if token.time is not None:
        return token.time in allowed.times
    if token.value is None:
        return False
    if token.percent:
        return _contains(allowed.percents, token.value)
    if _contains(allowed.values, token.value):
        return True
    return token.date_context and _contains(allowed.date_parts, token.value)


def ungrounded_numbers(text: str, cited: Iterable[Fact]) -> list[NumberToken]:
    """The tokens in `text` that the cited facts do not back (empty means grounded)."""
    allowed = fact_numbers(cited)
    return [token for token in extract_numbers(text) if not ground(token, allowed)]
