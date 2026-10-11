"""Number extraction and grounding for Ask Zamor answers (docs/COACH_QA.md "Number grounding").

Every number in an answer paragraph must be found in the facts that paragraph cites. Pure
functions, no model.

Extraction (`extract_numbers`) covers:
- digits, with thousands separators ("1,200" is 1200; "1,5" is 1 and 5), decimals ("7.5",
  ".5"), digit ordinals ("5th" is 5), digits glued to letters ("90min", "4x5" is 4 and 5);
- ranges, scores and ISO dates: each side separately ("6-4" is 6 and 4, "2026-10-05" is 2026,
  10 and 5); a leading minus sign is ignored (values are absolute; percents carry a direction,
  below);
- percents: a number followed by "%", "percent" or "per cent";
- clock times "1:30" / "01:30:00" as one token (never converted to minutes);
- spelled-out numbers zero..twenty, the tens (thirty..ninety) and compounds ("twenty-five"),
  plus "twice" and "double(d)" (2); "one" after a determiner ("the one", "this one", "each
  one") is a pronoun and not extracted; spelled ordinals ("first", "second") are not extracted;
- magnitude and ratio words ("hundred", "thousand", "million", "dozen", "half as/of/your",
  "halve(d)", "quarter", "thrice", "triple(d)"): always ungrounded (the model must write
  numbers as digits and must not form ratios). "quarter final" is not a ratio.

Grounding (`ground`) succeeds when the number equals (numerically, after the formatting above)
- a numeric value of a cited fact, or a number inside one of its string values or its label;
- for a percent token: a `*_pct` value or a percent written in a string value or label. A
  direction word next to the percent sets its sign: rise/rose/up/higher/more/increase/above
  must match a positive `*_pct` value, drop/fell/down/lower/less/decrease/below a negative one;
  without a direction word the absolute value matches. Percents in strings match either way;
- a clock time written in a cited fact's string value or label (times match times only);
- a typed date part of a cited fact (`date`, `week_start`, `week_end`):
  - inside an ISO date "YYYY-MM-DD": year, month, day by position;
  - after "week" ("week 41"): only the ISO week number of a cited week fact;
  - next to a month name ("5 October", "October 5th", "October 2026"): a 1-2 digit number is a
    day, a 4-digit number a year. "may" and "march" count as months only when capitalised
    ("an RPE of 9 may ..." is not a date);
  - any other 4-digit number 1900-2100 is a year only after "in", "since" or "of" and when no
    unit follows it (AU, min, minutes, sessions, km, bpm, ms, %, ...): "2026 tennis sessions"
    and "2026 load" are not years. The month must touch the number: "was 9. May ..." (a
    sentence end in between) is not a date;
- the whitelisted window names "4-week" and "28-day" (fixed engine metric names).
"""

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from app.schemas.coach_qa import Fact

__all__ = ["NumberToken", "extract_numbers", "fact_numbers", "ground", "ungrounded_numbers"]

_EPS = 1e-6

DateRole = Literal["day", "month", "year", "week"]

_MONTHS = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_M = r"(?P<month>" + _MONTHS + r")"
_AMBIGUOUS_MONTHS = frozenset({"may", "march"})
_TIME = re.compile(r"(?<![\d:.,])(\d{1,2}):([0-5]\d)(?::([0-5]\d))?(?![\d:])")
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+")
_PERCENT_AFTER = re.compile(r"^\s*(?:%|percent\b|per cent\b)", re.IGNORECASE)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_BEFORE = re.compile(r"\b" + _M + r"\.?\s*$", re.IGNORECASE)
_MONTH_AFTER = re.compile(r"^(?:st|nd|rd|th)?(?:\s+of)?\s*,?\s*" + _M + r"\b", re.IGNORECASE)
_DAY_MONTH_BEFORE = re.compile(r"\b" + _M + r"\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s*$", re.I)
_YEAR_BEFORE = re.compile(r"\b(?:in|since|of)\s+$", re.IGNORECASE)
_WEEK_BEFORE = re.compile(r"\bweek\s*(?:no\.?|number|#)?\s*$", re.IGNORECASE)
_UNIT_AFTER = re.compile(
    r"^\s*(?:%|au\b|a\.u\.|mins?\b|minutes?\b|sessions?\b|kms?\b|bpm\b|ms\b|hours?\b|hrs?\b|"
    r"h\b|kg\b|m\b|metres?\b|meters?\b|reps?\b|sets?\b|points?\b|steps?\b|kcal\b|matches?\b|"
    r"games?\b|serves?\b|units?\b)",
    re.IGNORECASE,
)
_WHITELIST = re.compile(r"\b(?:4|four)[- ]week\b|\b28[- ]day\b", re.IGNORECASE)
_UP = (
    r"ris(?:e|es|en|ing)|rose|up|higher|more|increas\w*|above|grew|grown|gain\w*|jump\w*|"
    r"climb\w*"
)
_DOWN = r"drop\w*|fell|fall\w*|down|lower|less|decreas\w*|below|declin\w*|reduc\w*|fewer|dip\w*"
_DIRECTION_AFTER = re.compile(
    r"^\s*(?:%|percent\b|per cent\b)\s*(?:(?P<up>" + _UP + r")|(?P<down>" + _DOWN + r"))\b",
    re.IGNORECASE,
)
_DIRECTION_BEFORE = re.compile(
    r"\b(?:(?P<up>" + _UP + r")|(?P<down>" + _DOWN + r"))\b(?:\s+[a-z]+){0,2}?\s*[-\u2212]?\s*$",
    re.IGNORECASE,
)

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
_MULTIPLES = {"twice": 2, "double": 2, "doubled": 2}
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
    r"\b(?:hundreds?|thousands?|millions?|dozens?|half (?:as|of|your|the|my)|halv(?:e|ed|es|ing)|"
    r"quarters?(?![- ]?finals?\b)|thrice|tripl(?:e|ed|es|ing))\b",
    re.IGNORECASE,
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
    date_roles: frozenset[DateRole] = frozenset()
    """The date parts the number may stand for in its context (empty: not a date)."""
    direction: int = 0
    """Percents only: +1 next to a rise word, -1 next to a drop word, 0 without one."""

    @property
    def date_context(self) -> bool:
        return bool(self.date_roles)


def _normalise_time(m: re.Match[str]) -> str:
    hours = str(int(m.group(1)))
    return f"{hours}:{m.group(2)}" + (f":{m.group(3)}" if m.group(3) else "")


def _month_ok(m: re.Match[str] | None) -> bool:
    """A real month name: "may" and "march" only when capitalised (otherwise verbs)."""
    if m is None:
        return False
    word = m.group("month")
    return word.lower() not in _AMBIGUOUS_MONTHS or word[0].isupper()


def _date_roles(
    text: str, start: int, end: int, raw: str, iso_roles: dict[int, DateRole]
) -> frozenset[DateRole]:
    if start in iso_roles:
        return frozenset({iso_roles[start]})
    if not raw.isdigit():
        return frozenset()
    before = text[max(0, start - 30) : start]
    after = text[end : end + 30]
    if _WEEK_BEFORE.search(before):
        return frozenset({"week"})
    year_like = len(raw) == 4 and 1900 <= int(raw) <= 2100
    roles: set[DateRole] = set()
    next_to_month = (
        _month_ok(_MONTH_BEFORE.search(before))
        or _month_ok(_MONTH_AFTER.match(after))
        or _month_ok(_DAY_MONTH_BEFORE.search(before))
    )
    if next_to_month:
        if year_like:
            roles.add("year")
        elif len(raw) <= 2 and 1 <= int(raw) <= 31:
            roles.add("day")
    if year_like and _YEAR_BEFORE.search(before) and not _UNIT_AFTER.match(after):
        roles.add("year")
    return frozenset(roles)


def _direction(text: str, start: int, end: int) -> int:
    after = _DIRECTION_AFTER.match(text[end : end + 40])
    if after:
        return 1 if after.group("up") else -1
    before = _DIRECTION_BEFORE.search(text[max(0, start - 40) : start])
    if before:
        return 1 if before.group("up") else -1
    return 0


def extract_numbers(text: str) -> list[NumberToken]:
    """Every number in `text`, in order of appearance (see the module docstring)."""
    tokens: list[tuple[int, NumberToken]] = []
    masked = _WHITELIST.sub(lambda m: " " * len(m.group(0)), text)

    for m in _TIME.finditer(masked):
        tokens.append((m.start(), NumberToken(m.group(0), None, time=_normalise_time(m))))
    masked = _TIME.sub(lambda m: " " * len(m.group(0)), masked)

    iso_roles: dict[int, DateRole] = {}
    for m in _ISO_DATE.finditer(masked):
        iso_roles.update({m.start(1): "year", m.start(2): "month", m.start(3): "day"})
    for m in _NUMBER.finditer(masked):
        raw = m.group(0)
        value = float(raw.replace(",", ""))
        percent = bool(_PERCENT_AFTER.match(masked[m.end() :]))
        if percent:
            roles: frozenset[DateRole] = frozenset()
            direction = _direction(masked, m.start(), m.end())
        else:
            roles = _date_roles(masked, m.start(), m.end(), raw, iso_roles)
            direction = 0
        tokens.append((m.start(), NumberToken(raw, value, percent, None, roles, direction)))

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
        direction = _direction(masked, m.start(), m.end()) if percent else 0
        tokens.append((m.start(), NumberToken(m.group(0), value, percent, direction=direction)))

    for m in _MAGNITUDE.finditer(masked):
        tokens.append((m.start(), NumberToken(m.group(0), None)))

    return [token for _, token in sorted(tokens, key=lambda item: item[0])]


@dataclass(frozen=True)
class FactNumbers:
    """What a set of cited facts allows an answer paragraph to say."""

    values: frozenset[float]
    percents: frozenset[float]
    """Absolute `*_pct` values and percents written in strings (for undirected percents)."""
    signed_percents: frozenset[float]
    """Signed `*_pct` values, plus both signs of each percent written in a string."""
    times: frozenset[str]
    days: frozenset[float]
    months: frozenset[float]
    years: frozenset[float]
    weeks: frozenset[float]

    def date_pool(self, role: DateRole) -> frozenset[float]:
        return {
            "day": self.days,
            "month": self.months,
            "year": self.years,
            "week": self.weeks,
        }[role]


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
    signed: set[float] = set()
    times: set[str] = set()
    days: set[float] = set()
    months: set[float] = set()
    years: set[float] = set()
    weeks: set[float] = set()

    def add_day(day: dt.date) -> None:
        days.add(float(day.day))
        months.add(float(day.month))
        years.add(float(day.year))

    for fact in facts:
        strings = [fact.label]
        for key, value in fact.values.items():
            if isinstance(value, str):
                strings.append(value)
                continue
            number = float(value)
            values.add(abs(number))
            if key.endswith("_pct"):
                percents.add(abs(number))
                signed.add(number)
        if fact.confidence is not None:
            values.add(fact.confidence)
        for text in strings:
            v, p, t = _string_numbers(text)
            values |= v
            percents |= p
            signed |= p | {-x for x in p}
            times |= t
        if fact.date is not None:
            add_day(fact.date)
        if fact.week_start is not None and fact.week_end is not None:
            add_day(fact.week_start)
            add_day(fact.week_end)
            weeks.add(float(fact.week_start.isocalendar().week))
    return FactNumbers(
        values=frozenset(values),
        percents=frozenset(percents),
        signed_percents=frozenset(signed),
        times=frozenset(times),
        days=frozenset(days),
        months=frozenset(months),
        years=frozenset(years),
        weeks=frozenset(weeks),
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
        if token.direction == 0:
            return _contains(allowed.percents, token.value)
        return _contains(allowed.signed_percents, token.direction * token.value)
    if _contains(allowed.values, token.value):
        return True
    return any(_contains(allowed.date_pool(role), token.value) for role in token.date_roles)


def ungrounded_numbers(text: str, cited: Iterable[Fact]) -> list[NumberToken]:
    """The tokens in `text` that the cited facts do not back (empty means grounded)."""
    allowed = fact_numbers(cited)
    return [token for token in extract_numbers(text) if not ground(token, allowed)]
