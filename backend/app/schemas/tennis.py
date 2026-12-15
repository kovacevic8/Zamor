"""Phase 4 (tennis depth) DTOs: matches, tournaments with the deterministic pre-tournament brief,
equipment with its events, and the session weather context (docs/API.md "Matches",
"Tournaments and brief", "Equipment", "Session weather context"; docs/DATA_MODEL.md "Phase 4").

Everything here is the athlete's own report except the brief's load totals, which are sums of
stored engine estimates (`app.load_engine`) and carry `source`, `confidence` and the
"Estimated ... (AU)" label. Nothing here is advice, a wear claim or an injury claim. Weather is
context only and never a load modifier (Phase 4 decision 3).

`SessionExtras` rides beside `ParsedSession` (unchanged) on `ParseResponse.extras` and
`SessionCreateRequest.extras`: the parser fills it from text in Phase 4 T4.
"""

import datetime as dt
import re
from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.common import Source, Sport, Surface

# --- enums -----------------------------------------------------------------------------------


class TemperatureBand(StrEnum):
    """Athlete-entered temperature context for a session (no thresholds implied)."""

    COOL = "cool"
    MILD = "mild"
    WARM = "warm"
    HOT = "hot"


class HumidityBand(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class MatchResult(StrEnum):
    WON = "won"
    LOST = "lost"
    RETIRED = "retired"
    WALKOVER = "walkover"
    UNFINISHED = "unfinished"


class RetiredBy(StrEnum):
    """Who stopped a match by retiring (Phase 5 T0 decision 2): only from the athlete's own
    explicit words, never inferred."""

    SELF = "self"
    OPPONENT = "opponent"


class MatchFormat(StrEnum):
    """The format a match was played in (migration 0030), as the athlete entered it."""

    BEST_OF_3 = "best_of_3"
    BEST_OF_5 = "best_of_5"
    PRO_SET = "pro_set"
    TIEBREAK_SETS = "tiebreak_sets"
    OTHER = "other"


class EquipmentKind(StrEnum):
    RACKET = "racket"
    STRINGS = "strings"
    SHOES = "shoes"


class EquipmentEventKind(StrEnum):
    RESTRUNG = "restrung"
    REPLACED = "replaced"
    STARTED_USING = "started_using"
    RETIRED = "retired"


USAGE_RESET_EVENTS: frozenset[EquipmentEventKind] = frozenset(
    {
        EquipmentEventKind.RESTRUNG,
        EquipmentEventKind.REPLACED,
        EquipmentEventKind.STARTED_USING,
    }
)
"""Events after which `usage_minutes_since_last_event` counts again from zero."""


# --- match score -----------------------------------------------------------------------------

MAX_SETS = 5
MAX_MATCHES_PER_SESSION = 10
SCORE_MAX_LENGTH = 60

_SET = r"[0-9]{1,2}-[0-9]{1,2}(?:\([0-9]{1,2}\))?"
SCORE_PATTERN = re.compile(rf"^(?:{_SET}(?: {_SET}){{0,{MAX_SETS - 1}}}(?: ret)?|ret|w/o)$")
"""A normalised score: 1-5 sets `6-4`, each with an optional tiebreak `7-6(5)`, separated by
single spaces, optionally followed by ` ret` (stopped by a retirement); or exactly `ret` or
`w/o`. ASCII digits only (`[0-9]`, not `\\d`, which would accept e.g. Arabic-Indic digits)."""

WALKOVER_SCORE = "w/o"
RETIRED_SCORE_SUFFIX = "ret"
_DASHES = {0x2013: "-", 0x2014: "-", 0x2212: "-"}
"""En dash, em dash and minus sign, as typed by phones, become `-`."""


def normalize_score(value: str) -> str:
    """Lowercase, en/em dashes -> `-`, commas -> spaces, no space before a tiebreak `(`, single
    spaces. `"6-4, 7-6 (5)"` -> `"6-4 7-6(5)"`; `"W/O"` -> `"w/o"`."""
    text = value.strip().lower().translate(_DASHES).replace(",", " ")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*-\s*", "-", text)
    text = re.sub(r"\s*\(\s*", "(", text)
    text = re.sub(r"\s*\)", ")", text)
    return text.strip()


def _validated_score(value: str) -> str:
    normalised = normalize_score(value)
    if not normalised or len(normalised) > SCORE_MAX_LENGTH or not SCORE_PATTERN.match(normalised):
        raise ValueError(
            "score must be 1-5 sets like '6-4 7-6(5)', optionally followed by 'ret', "
            "or 'ret' or 'w/o'"
        )
    return normalised


OpponentLevel = Annotated[
    str, StringConstraints(min_length=1, max_length=40, strip_whitespace=True)
]
"""The athlete's own words for the opponent's level ("4.5", "UTR 8", "club"); never logged."""
SelfRating = Annotated[int, Field(ge=1, le=10)]
"""How the athlete rates their own play, 1-10. A self-report, not an assessment."""


def _check_walkover(score: str | None, result: MatchResult) -> None:
    """A `w/o` score needs result `walkover`; a walkover has score `w/o` or no score (null)."""
    if score is None:
        return
    if (score == WALKOVER_SCORE) != (result is MatchResult.WALKOVER):
        raise ValueError("score 'w/o' and result 'walkover' go together")


def score_ends_in_retirement(score: str | None) -> bool:
    """True for a normalised score that is exactly `ret` or ends in ` ret`."""
    return score is not None and score.split(" ")[-1] == RETIRED_SCORE_SUFFIX


def _check_retired_by(score: str | None, result: MatchResult, retired_by: RetiredBy | None) -> None:
    if retired_by is None:
        return
    if result is not MatchResult.RETIRED and not score_ends_in_retirement(score):
        raise ValueError("retired_by needs result 'retired' or a score ending in 'ret'")


class MatchIn(BaseModel):
    """One match played in a session (`POST /sessions/{id}/matches`, `SessionExtras.matches`)."""

    model_config = ConfigDict(extra="forbid")

    score: str | None = Field(
        default=None,
        max_length=200,
        description="1-5 sets like '6-4 3-6 7-6(5)', optionally ending in 'ret', or 'ret' / "
        "'w/o'. Stored normalised (lowercase, single spaces, tiebreak without a space). Null "
        "when the athlete reported a result without a score.",
    )
    result: MatchResult
    retired_by: RetiredBy | None = Field(
        default=None,
        description="Who retired ('self' or 'opponent'), only when the athlete said so. Allowed "
        "only with result 'retired' or a score ending in 'ret'.",
    )
    opponent_level: OpponentLevel | None = None
    surface: Surface | None = Field(
        default=None, description="Null: the session's surface applies."
    )
    self_rating: SelfRating | None = None
    tournament_id: UUID | None = Field(
        default=None, description="One of the calling athlete's tournaments, else 404."
    )

    @field_validator("score")
    @classmethod
    def _score(cls, value: str | None) -> str | None:
        return None if value is None else _validated_score(value)

    @model_validator(mode="after")
    def _pairings(self) -> Self:
        _check_walkover(self.score, self.result)
        _check_retired_by(self.score, self.result, self.retired_by)
        return self


GamesPlayed = Annotated[int, Field(ge=0, le=200)]
"""Games played in one match, entered by hand (0 for a walkover)."""


class MatchCreate(MatchIn):
    """`POST /sessions/{id}/matches` body: `MatchIn` plus the hand-entered match detail of
    migration 0030. A separate model on purpose: `MatchIn` is part of the parser tool schema
    (`app.parser.extras`) and must not gain fields."""

    format: MatchFormat | None = Field(
        default=None, description="How the match was played; null when not said."
    )
    games_played: GamesPlayed | None = Field(
        default=None, description="Games played, 0-200, entered by hand; null when not entered."
    )
    doubles: bool | None = Field(
        default=None, description="True for doubles, false for singles, null when not said."
    )


class MatchDetail(BaseModel):
    """The hand-entered detail of one match of a session being saved
    (`SessionCreateRequest.match_details`), by position in `extras.matches`."""

    model_config = ConfigDict(extra="forbid")

    position: Annotated[int, Field(ge=0)] = Field(
        description="Index of the match in `extras.matches`."
    )
    format: MatchFormat | None = None
    games_played: GamesPlayed | None = None
    doubles: bool | None = None


class MatchPatch(BaseModel):
    """Partial update of a match: only keys present are applied; an explicit null clears a
    nullable field (`result` cannot be null). At least one key. The merged match is re-checked
    against the `MatchIn` rules by the service. `format`, `games_played` and `doubles`
    (migration 0030) are applied as sent."""

    model_config = ConfigDict(extra="forbid")

    score: str | None = Field(default=None, max_length=200)
    result: MatchResult | None = None
    retired_by: RetiredBy | None = None
    opponent_level: OpponentLevel | None = None
    surface: Surface | None = None
    self_rating: SelfRating | None = None
    tournament_id: UUID | None = None
    format: MatchFormat | None = None
    games_played: GamesPlayed | None = None
    doubles: bool | None = None

    @field_validator("score")
    @classmethod
    def _score(cls, value: str | None) -> str | None:
        return None if value is None else _validated_score(value)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        if "result" in self.model_fields_set and self.result is None:
            raise ValueError("result cannot be null")
        return self


class MatchOut(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    session_id: UUID
    session_date: dt.date
    position: Annotated[int, Field(ge=0)] = Field(description="Order within the session.")
    score: str | None = Field(description="Null when no score was reported.")
    result: MatchResult
    retired_by: RetiredBy | None
    opponent_level: str | None
    surface: Surface | None
    self_rating: int | None
    tournament_id: UUID | None
    format: MatchFormat | None = Field(
        default=None, description="Migration 0030: how the match was played; null when not said."
    )
    games_played: int | None = Field(
        default=None, description="Migration 0030: games played, entered by hand; null if not."
    )
    doubles: bool | None = Field(
        default=None, description="Migration 0030: true doubles, false singles, null not said."
    )
    created_at: dt.datetime
    updated_at: dt.datetime


# --- session weather / extras ----------------------------------------------------------------


class SessionExtras(BaseModel):
    """Phase 4 session context next to `ParsedSession` (which stays unchanged): matches and the
    athlete-entered weather context. On `ParseResponse` it is the parser's proposal (null until
    the parser fills it); on `SessionCreateRequest` it is what the athlete confirmed."""

    model_config = ConfigDict(extra="forbid")

    matches: list[MatchIn] = Field(
        default_factory=list,
        max_length=MAX_MATCHES_PER_SESSION,
        description="Matches played in the session, in order (at most 10).",
    )
    temperature_band: TemperatureBand | None = None
    humidity_band: HumidityBand | None = None
    indoor: bool | None = None


# --- tournaments -----------------------------------------------------------------------------

MAX_TOURNAMENT_DAYS = 31
"""`end_date - start_date` is at most this many days."""

TournamentName = Annotated[
    str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)
]
Location = Annotated[str, StringConstraints(min_length=1, max_length=120, strip_whitespace=True)]


def check_tournament_dates(start: dt.date, end: dt.date) -> None:
    if end < start or (end - start).days > MAX_TOURNAMENT_DAYS:
        raise ValueError(
            f"end_date must be on or after start_date and at most {MAX_TOURNAMENT_DAYS} days later"
        )


class TournamentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: TournamentName
    start_date: dt.date
    end_date: dt.date = Field(description="On or after `start_date`, at most 31 days later.")
    surface: Surface | None = None
    location: Location | None = None

    @model_validator(mode="after")
    def _dates(self) -> Self:
        check_tournament_dates(self.start_date, self.end_date)
        return self


class TournamentPatch(BaseModel):
    """Partial update; the merged dates are re-checked (`422 invalid_range`). `name`,
    `start_date` and `end_date` cannot be null."""

    model_config = ConfigDict(extra="forbid")

    name: TournamentName | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    surface: Surface | None = None
    location: Location | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for required in ("name", "start_date", "end_date"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} cannot be null")
        return self


class TournamentOut(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    name: str
    start_date: dt.date
    end_date: dt.date
    surface: Surface | None
    location: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


class TournamentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[TournamentOut] = Field(description="Newest `start_date` first.")
    total: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1, le=100)]
    offset: Annotated[int, Field(ge=0)]


class ResultCounts(BaseModel):
    """Match counts per result (no wording, no judgement)."""

    model_config = ConfigDict(extra="forbid")

    won: int = Field(ge=0)
    lost: int = Field(ge=0)
    retired: int = Field(ge=0)
    walkover: int = Field(ge=0)
    unfinished: int = Field(ge=0)


class BriefWindow(BaseModel):
    """The athlete's own logged sessions and matches in `start..end` (inclusive)."""

    model_config = ConfigDict(extra="forbid")

    start: dt.date
    end: dt.date
    sessions: int = Field(ge=0)
    sessions_with_load: int = Field(
        ge=0, description="Sessions with a session-RPE load (duration and RPE both logged)."
    )
    total_session_rpe_load: float = Field(
        ge=0.0,
        description="Estimated session-RPE load (AU): sum over the window's sessions; a session "
        "without duration or RPE counts 0.",
    )
    load_label: str = "Estimated session-RPE load (AU)"
    confidence: float | None = Field(
        ge=0.0,
        le=1.0,
        description="Value-weighted mean of the window's regional exposure confidences; null "
        "when nothing was mapped.",
    )
    source: Source | None = Field(
        description="Least certain source among the window's estimates; null without sessions."
    )
    matches: int = Field(ge=0)


class PreviousTournament(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str
    start_date: dt.date
    end_date: dt.date
    matches: int = Field(ge=0)
    result_summary: ResultCounts


class TournamentBrief(BaseModel):
    """Deterministic facts from the athlete's own stored sessions, matches and load estimates.
    No AI text and no advice (Phase 4 decision 4)."""

    model_config = ConfigDict(extra="forbid")

    today: dt.date = Field(description="Today in the athlete's timezone.")
    as_of: dt.date = Field(
        description="The windows end here: the day before `start_date`, or today if earlier."
    )
    days_until_start: int = Field(
        description="`start_date - today` in days; 0 on the first day, negative once started."
    )
    last_7_days: BriefWindow
    last_28_days: BriefWindow
    surface_exposure_28d: dict[str, float] = Field(
        description="Tennis minutes per surface in `last_28_days` (`duration_min`, else the sum "
        "of activity durations); sessions without a surface are not listed."
    )
    matches_on_this_surface_28d: int | None = Field(
        description="Matches in `last_28_days` on the tournament's surface (the match's surface, "
        "else its session's); null when the tournament has no surface."
    )
    previous_tournament: PreviousTournament | None = Field(
        description="The athlete's latest tournament that ended before this one started."
    )
    stale_estimates: int = Field(
        ge=0, description="Window sessions whose stored estimate predates the current versions."
    )


class TournamentSessionRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    session_date: dt.date
    sport: Sport
    duration_min: float | None
    session_rpe: float | None
    surface: Surface | None
    match_count: int = Field(ge=0)


class TournamentDetail(TournamentOut):
    matches: list[MatchOut] = Field(
        description="Matches linked to this tournament, plus unlinked matches of sessions dated "
        "within `start_date..end_date`; by session date, then session, then position."
    )
    sessions: list[TournamentSessionRef] = Field(
        description="Sessions dated within `start_date..end_date`, oldest first."
    )
    brief: TournamentBrief


# --- equipment -------------------------------------------------------------------------------

EquipmentName = Annotated[
    str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)
]
ShortLabel = Annotated[str, StringConstraints(min_length=1, max_length=80, strip_whitespace=True)]


class TensionUnit(StrEnum):
    KG = "kg"
    LB = "lb"


class EquipmentDetails(BaseModel):
    """Optional structured details (no free-text notes)."""

    model_config = ConfigDict(extra="forbid")

    model: ShortLabel | None = None
    string_type: ShortLabel | None = None
    tension: float | None = Field(default=None, gt=0, le=90, description="String tension.")
    tension_unit: TensionUnit | None = None
    size: (
        Annotated[str, StringConstraints(min_length=1, max_length=20, strip_whitespace=True)] | None
    ) = None

    @model_validator(mode="after")
    def _tension_with_unit(self) -> Self:
        if (self.tension is None) != (self.tension_unit is None):
            raise ValueError("tension and tension_unit must be provided together")
        return self


class EquipmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: EquipmentKind
    name: EquipmentName
    details: EquipmentDetails | None = None
    active: bool = True


class EquipmentPatch(BaseModel):
    """Partial update; `kind` is fixed at creation. `name` and `active` cannot be null."""

    model_config = ConfigDict(extra="forbid")

    name: EquipmentName | None = None
    details: EquipmentDetails | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        for required in ("name", "active"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} cannot be null")
        return self


EventNote = Annotated[str, StringConstraints(max_length=300, strip_whitespace=True)]


class EquipmentEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: EquipmentEventKind
    date: dt.date = Field(description="Not after today in the athlete's timezone.")
    note: EventNote | None = Field(
        default=None, description="Optional private note (<= 300 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None


class EquipmentEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    equipment_id: UUID
    kind: EquipmentEventKind
    date: dt.date
    note: str | None
    created_at: dt.datetime


class EquipmentOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    kind: EquipmentKind
    name: str
    details: EquipmentDetails | None
    active: bool
    created_at: dt.datetime
    updated_at: dt.datetime
    last_event: EquipmentEventOut | None = Field(
        description="The latest event of any kind (by date, then creation)."
    )
    usage_minutes_since_last_event: float | None = Field(
        ge=0.0,
        description="Logged tennis minutes (`duration_min`, else the sum of activity durations) "
        "of sessions dated after the latest `restrung`, `replaced` or `started_using` event. "
        "Null for an inactive item or one without such an event. Derived from the athlete's "
        "logs only; it says nothing about wear.",
    )


class EquipmentDetail(EquipmentOut):
    events: list[EquipmentEventOut] = Field(description="Newest first (by date, then creation).")


class EquipmentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EquipmentOut] = Field(
        description="Active items first, then by kind (racket, strings, shoes), then oldest first."
    )
