"""Ask Zamor (AI coach Q&A) contract. See docs/COACH_QA.md.

The model only ever sees a `FactPack`: engine-computed facts, each with a short stable id. It
answers through a draft (`app.parser.coach_qa.validator.CoachDraft`); what reaches the athlete
is a `CoachAnswer`, either validated model paragraphs with citations or one fixed paragraph.

Fact id conventions (enforced here, per kind):

Week kinds are week_summary, wellness_week and soreness_week.

| kind | id | dated by |
|---|---|---|
| week kinds | `w{iso_year}-{iso_week:02}.{facet}` (`w2026-41.load`) | `week_start` (a Monday) |
| session | `s{n}` (`s3`) | `date` |
| match | `m{n}` (`m1`) | `date` |
| recovery | `r.{metric}` (`r.resting_hr`) | `date` optional (latest value) |
| analysis | `a.{analysis}` (`a.sleep_vs_load`) | none |
| profile | `p.{key}` (`p.sport`) | none |
"""

import datetime as dt
import math
import re
import unicodedata
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.common import Source

__all__ = [
    "COACH_ANSWER_STATUSES",
    "FACT_KINDS",
    "MAX_ANSWER_PARAGRAPHS",
    "MAX_CITATIONS_PER_PARAGRAPH",
    "MAX_FACTS",
    "MAX_PARAGRAPH_CHARS",
    "MAX_QUESTION_CHARS",
    "REDIRECT_KINDS",
    "AnswerParagraph",
    "CoachAnswer",
    "CoachAnswerStatus",
    "CoachQuestionIn",
    "Fact",
    "FactKind",
    "FactPack",
    "FactValue",
    "InvalidQuestionError",
    "RedirectKind",
    "normalize_question",
]

MAX_FACTS = 200
MAX_VALUES_PER_FACT = 16
MAX_LABEL_CHARS = 120
MAX_STRING_VALUE_CHARS = 80
MAX_ANSWER_PARAGRAPHS = 4
MAX_PARAGRAPH_CHARS = 400
MAX_CITATIONS_PER_PARAGRAPH = 8
MAX_QUESTION_CHARS = 300
MAX_VALUE_DECIMALS = 3

FactKind = Literal[
    "week_summary",
    "session",
    "wellness_week",
    "soreness_week",
    "match",
    "recovery",
    "analysis",
    "profile",
]
FACT_KINDS: tuple[str, ...] = (
    "week_summary",
    "session",
    "wellness_week",
    "soreness_week",
    "match",
    "recovery",
    "analysis",
    "profile",
)
WEEK_KINDS = frozenset({"week_summary", "wellness_week", "soreness_week"})

CoachAnswerStatus = Literal["answered", "not_in_data", "redirected", "fallback"]
COACH_ANSWER_STATUSES: tuple[str, ...] = ("answered", "not_in_data", "redirected", "fallback")
RedirectKind = Literal["crisis", "wellbeing", "health", "injury_prediction"]
REDIRECT_KINDS: tuple[str, ...] = ("crisis", "wellbeing", "health", "injury_prediction")

# bool is excluded on purpose (StrictInt / StrictFloat would accept neither True nor 1.0 mix-ups,
# but a plain `int | float | str` union lets pydantic coerce True -> 1).
FactValue = Annotated[int, Field(strict=True)] | Annotated[float, Field(strict=True)] | str

_ID_PATTERNS: dict[str, re.Pattern[str]] = {
    "week_summary": re.compile(r"^w(\d{4})-(\d{2})\.[a-z][a-z0-9_]{0,31}$"),
    "wellness_week": re.compile(r"^w(\d{4})-(\d{2})\.[a-z][a-z0-9_]{0,31}$"),
    "soreness_week": re.compile(r"^w(\d{4})-(\d{2})\.[a-z][a-z0-9_]{0,31}$"),
    "session": re.compile(r"^s[1-9]\d{0,5}$"),
    "match": re.compile(r"^m[1-9]\d{0,5}$"),
    "recovery": re.compile(r"^r\.[a-z][a-z0-9_]{0,31}$"),
    "analysis": re.compile(r"^a\.[a-z][a-z0-9_]{0,47}$"),
    "profile": re.compile(r"^p\.[a-z][a-z0-9_]{0,31}$"),
}
_VALUE_KEY = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
"""Control characters and line/paragraph separators: replaced by a space in questions."""
_INVISIBLE = re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
"""Invisible format characters: removed from questions, so "in<ZWSP>jured" reads "injured"."""


def _clean_fixed_text(value: str, field: str) -> str:
    if _CONTROL.search(value) or _INVISIBLE.search(value):
        raise ValueError(f"{field} must not contain control or invisible characters")
    if "<" in value or ">" in value:
        raise ValueError(f"{field} must not contain angle brackets")
    return value


class Fact(BaseModel):
    """One engine-computed fact the model may cite.

    `values` hold engine numbers already rounded as the app displays them (at most 3 decimals)
    and short fixed strings (enum words, knowledge-base names, descriptors such as "above your
    usual", normalised match scores such as "6-4 7-5"). Never athlete free text: no notes, no
    original log text, no `name_raw`. Percentages use keys ending in `_pct` and hold the percent
    number (20.0 means 20%; negative means below).
    """

    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, StringConstraints(min_length=2, max_length=64)]
    kind: FactKind
    date: dt.date | None = None
    """The day this fact is about (session, match, latest recovery value)."""
    week_start: dt.date | None = None
    """Monday of the ISO week this fact is about (week kinds only)."""
    label: Annotated[str, StringConstraints(min_length=1, max_length=MAX_LABEL_CHARS)]
    """Fixed app text describing the fact ("Weekly load", "Tennis session")."""
    values: dict[str, FactValue] = Field(default_factory=dict, max_length=MAX_VALUES_PER_FACT)
    source: Source
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ref: Annotated[str, StringConstraints(max_length=64)] | None = None
    """Internal link target for the UI (session UUID, week start). Never sent to the model."""

    @field_validator("label")
    @classmethod
    def _label_is_fixed_text(cls, value: str) -> str:
        return _clean_fixed_text(value, "label")

    @field_validator("values")
    @classmethod
    def _values_are_display_values(cls, values: dict[str, FactValue]) -> dict[str, FactValue]:
        for key, value in values.items():
            if not _VALUE_KEY.match(key):
                raise ValueError(f"value key {key!r} must be snake_case (a-z, 0-9, _)")
            if isinstance(value, str):
                if not value.strip() or len(value) > MAX_STRING_VALUE_CHARS:
                    raise ValueError(f"value {key!r} must be 1-{MAX_STRING_VALUE_CHARS} characters")
                _clean_fixed_text(value, f"value {key!r}")
                continue
            if isinstance(value, float):
                if not math.isfinite(value):
                    raise ValueError(f"value {key!r} must be finite")
                if abs(value - round(value, MAX_VALUE_DECIMALS)) > 1e-9:
                    raise ValueError(
                        f"value {key!r} must be rounded as displayed "
                        f"(at most {MAX_VALUE_DECIMALS} decimals)"
                    )
        return values

    @model_validator(mode="after")
    def _id_matches_kind_and_dates(self) -> Self:
        match = _ID_PATTERNS[self.kind].match(self.id)
        if match is None:
            raise ValueError(f"fact id {self.id!r} does not follow the {self.kind} convention")
        if self.kind in WEEK_KINDS:
            if self.week_start is None:
                raise ValueError(f"{self.kind} facts need week_start")
            if self.date is not None:
                raise ValueError(f"{self.kind} facts carry week_start, not date")
            iso = self.week_start.isocalendar()
            if self.week_start.weekday() != 0:
                raise ValueError("week_start must be a Monday")
            if (int(match.group(1)), int(match.group(2))) != (iso.year, iso.week):
                raise ValueError(
                    f"fact id {self.id!r} does not name the ISO week of week_start "
                    f"(w{iso.year}-{iso.week:02})"
                )
        else:
            if self.week_start is not None:
                raise ValueError(f"{self.kind} facts carry date, not week_start")
            if self.kind in ("session", "match") and self.date is None:
                raise ValueError(f"{self.kind} facts need a date")
            if self.kind in ("analysis", "profile") and self.date is not None:
                raise ValueError(f"{self.kind} facts are not dated")
        return self

    @property
    def week_end(self) -> dt.date | None:
        return None if self.week_start is None else self.week_start + dt.timedelta(days=6)


class FactPack(BaseModel):
    """Everything Ask Zamor may talk about, built by the backend from engine outputs."""

    model_config = ConfigDict(extra="forbid")

    athlete_first_name: Annotated[str, StringConstraints(max_length=40)] | None = None
    """For the UI only. Never sent to the model (answers are in the second person)."""
    generated_at: dt.datetime
    today: dt.date
    """The athlete's local date, so "this week" and "last week" resolve."""
    facts: list[Fact] = Field(default_factory=list, max_length=MAX_FACTS)
    engine_version: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    kb_version: Annotated[str, StringConstraints(min_length=1, max_length=32)]

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen: set[str] = set()
        for fact in self.facts:
            if fact.id in seen:
                raise ValueError(f"duplicate fact id {fact.id!r}")
            seen.add(fact.id)
        return self

    def by_id(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in self.facts}


class AnswerParagraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(min_length=1, max_length=MAX_PARAGRAPH_CHARS)]
    citations: list[str] = Field(default_factory=list, max_length=MAX_CITATIONS_PER_PARAGRAPH)
    """Fact ids the paragraph relies on. Empty only on the fixed (non-model) paragraphs."""


class CoachAnswer(BaseModel):
    """What the athlete sees. Model text appears only with `status == "answered"`."""

    model_config = ConfigDict(extra="forbid")

    status: CoachAnswerStatus
    paragraphs: list[AnswerParagraph] = Field(min_length=1, max_length=MAX_ANSWER_PARAGRAPHS)
    redirect_kind: RedirectKind | None = None
    prompt_version: str

    @model_validator(mode="after")
    def _shape_matches_status(self) -> Self:
        if self.status == "answered":
            if any(not p.citations for p in self.paragraphs):
                raise ValueError("every answered paragraph cites at least one fact")
        elif any(p.citations for p in self.paragraphs):
            raise ValueError(f"{self.status} answers are fixed text without citations")
        if (self.status == "redirected") != (self.redirect_kind is not None):
            raise ValueError("redirect_kind is set exactly when status is redirected")
        return self


class InvalidQuestionError(ValueError):
    """The question is empty after cleaning or longer than `MAX_QUESTION_CHARS` (422 later)."""


def normalize_question(question: str) -> str:
    """NFKC, control and invisible characters removed, whitespace collapsed, trimmed.

    Raises `InvalidQuestionError` when nothing is left or the result is longer than
    `MAX_QUESTION_CHARS`. The redirect classifier and the prompt both see this form.
    """
    text = unicodedata.normalize("NFKC", question)
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub(" ", text)
    text = " ".join(text.split())
    if not text:
        raise InvalidQuestionError("question is empty")
    if len(text) > MAX_QUESTION_CHARS:
        raise InvalidQuestionError(f"question is longer than {MAX_QUESTION_CHARS} characters")
    return text


class CoachQuestionIn(BaseModel):
    """Request body for the Q&A endpoint (backend T4); `question` arrives normalised."""

    model_config = ConfigDict(extra="forbid")

    question: str

    @field_validator("question")
    @classmethod
    def _normalised(cls, value: str) -> str:
        return normalize_question(value)
