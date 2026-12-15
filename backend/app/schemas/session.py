"""Session API DTOs (documented in docs/API.md): Phase 1 plus the Phase 2 `SessionPatch` and
session-level `CorrectionOut` rows, and the Phase 4 `extras` (matches, weather context; shapes in
`app.schemas.tennis`).

These models carry structure only. No load-estimate fields live here (AC1.11): load numbers
arrive in Phase 2 through separate endpoints. `load_kg` on activities is the weight the
athlete reported lifting, mirrored from `ParsedActivity`, not an estimate.
"""

from datetime import date, datetime, time
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.schemas.common import ActivityKind, Intensity, Side, Source, Sport, Surface
from app.schemas.parsed_session import (
    Assumptions,
    CanonicalId,
    Confidence,
    Count,
    CountUnit,
    DurationMin,
    LoadKg,
    ParsedActivity,
    ParsedSession,
    ParseFailure,
    Reps,
    Rpe,
    Sets,
    ShortText,
)
from app.schemas.tennis import (
    HumidityBand,
    MatchDetail,
    MatchOut,
    SessionExtras,
    TemperatureBand,
)

DistanceM = Annotated[float, Field(gt=0.0, le=1_000_000.0, allow_inf_nan=False)]
"""A distance in metres entered by hand for one activity (up to 1,000 km)."""


def _local_minute(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("start_time is a local time of day without a UTC offset")
    return value.replace(second=0, microsecond=0)


StartTime = Annotated[time, AfterValidator(_local_minute)]
"""Local time of day a session started (`HH:MM`), the athlete's wall clock on `session_date`.
Entered by hand; stored to the minute; an offset is rejected."""

Effort = Annotated[float, Field(ge=0.0, le=10.0, allow_inf_nan=False)]
"""An optional 0-10 rating of how hard the session was for one part (legs, upper body,
breathing). For the athlete's own record: never used in any load number, never shared."""

LogText = Annotated[str, StringConstraints(min_length=1, max_length=4000, strip_whitespace=True)]
"""The athlete's free-text log. Stored on the session and in parse_runs; never logged."""


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: LogText
    session_date: date | None = Field(
        default=None,
        description="Overrides the parser's date. Null: parser value, else today in the "
        "athlete's timezone.",
    )


ParsePath = Literal["llm", "vocabulary", "repeat"]
"""How the draft was produced (docs/API.md "POST /sessions/parse"): `llm` (one or two model
calls), `vocabulary` (an exact confirmed phrase, no model call) or `repeat` (a replayed saved
session, no model call)."""


def _require_path(schema: dict[str, Any]) -> None:
    """`path` always appears in responses: mark it required in the OpenAPI schema even though
    the Python model defaults it to "llm" (Phase 1/2 constructors stay valid)."""
    required: list[str] = schema.setdefault("required", [])
    if "path" not in required:
        required.append("path")


class ParseResponse(BaseModel):
    """Outcome of one parse call. Nothing is saved except the `parse_runs` row."""

    model_config = ConfigDict(extra="forbid", json_schema_extra=_require_path)

    parse_run_id: UUID
    status: Literal["success", "failure"]
    draft: ParsedSession | None = None
    failure: ParseFailure | None = None
    attempts: Annotated[int, Field(ge=0)] = Field(
        description="Model calls made: 1 or 2 on the `llm` path, 0 on `vocabulary` / `repeat`."
    )
    prompt_version: str
    kb_version: str
    path: ParsePath = Field(
        default="llm",
        description="`llm`, `vocabulary` (exact confirmed phrase, no model call) or `repeat` "
        "(replayed saved session, no model call).",
    )
    extras: SessionExtras | None = Field(
        default=None,
        description="Phase 4: matches and weather context proposed from the text, beside the "
        "unchanged `draft`; null when nothing was proposed.",
    )

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        if self.status == "success" and (self.draft is None or self.failure is not None):
            raise ValueError("status 'success' requires draft and no failure")
        if self.status == "failure" and (self.failure is None or self.draft is not None):
            raise ValueError("status 'failure' requires failure and no draft")
        if self.path == "llm" and self.attempts < 1:
            raise ValueError("path 'llm' requires at least one attempt")
        if self.path != "llm" and (self.attempts != 0 or self.status != "success"):
            raise ValueError("paths 'vocabulary' and 'repeat' are successes with no attempts")
        return self


class ActivityDistance(BaseModel):
    """The distance entered by hand for one activity of a session being saved."""

    model_config = ConfigDict(extra="forbid")

    position: Annotated[int, Field(ge=0)] = Field(
        description="Index of the activity in `session.activities`."
    )
    reported_distance_m: DistanceM


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: ParsedSession
    original_text: LogText
    parse_run_id: UUID | None = Field(
        default=None, description="Must belong to the calling athlete, else 404."
    )
    extras: SessionExtras | None = Field(
        default=None,
        description="Phase 4: matches (stored in list order) and weather context. A "
        "`tournament_id` must be one of the calling athlete's tournaments, else 404.",
    )
    activity_distances: list[ActivityDistance] | None = Field(
        default=None,
        description="Distances in metres entered by hand, by activity position (2026-12-04). "
        "Not a parser field: `session` stays a `ParsedSession`. Each position must exist in "
        "`session.activities` and appear once, else 422.",
    )
    start_time: StartTime | None = Field(
        default=None,
        description="Local time of day the session started, `HH:MM` (2026-12-04). Entered by "
        "hand; not a parser field.",
    )
    effort_legs: Effort | None = Field(
        default=None, description="Optional 0-10, for the athlete's own record; in no number."
    )
    effort_upper_body: Effort | None = Field(
        default=None, description="Optional 0-10, for the athlete's own record; in no number."
    )
    effort_breathing: Effort | None = Field(
        default=None, description="Optional 0-10, for the athlete's own record; in no number."
    )
    match_details: list[MatchDetail] | None = Field(
        default=None,
        description="Format, games played and singles or doubles entered by hand, by match "
        "position in `extras.matches` (2026-12-04). Each position must exist and appear once, "
        "else 422.",
    )

    @model_validator(mode="after")
    def _details_match_matches(self) -> Self:
        positions = [item.position for item in self.match_details or []]
        if len(set(positions)) != len(positions):
            raise ValueError("match_details: a position appears more than once")
        count = len(self.extras.matches) if self.extras is not None else 0
        if any(position >= count for position in positions):
            raise ValueError("match_details: position is not a match of the session")
        return self

    @model_validator(mode="after")
    def _distances_match_activities(self) -> Self:
        positions = [item.position for item in self.activity_distances or []]
        if len(set(positions)) != len(positions):
            raise ValueError("activity_distances: a position appears more than once")
        if any(position >= len(self.session.activities) for position in positions):
            raise ValueError("activity_distances: position is not an activity of the session")
        return self


class ActivityOut(ParsedActivity):
    """A stored activity: exactly the `ParsedActivity` columns plus identity and order.

    Subclassing is intentional so the API shape can never drift from `ParsedActivity`.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    position: Annotated[int, Field(ge=0)]
    reported_distance_m: DistanceM | None = Field(
        default=None,
        description="Distance in metres entered by hand (2026-12-04); null when not entered. "
        "Not a `ParsedActivity` field and not part of any load estimate.",
    )


class ActivityPatch(BaseModel):
    """Partial update of one activity. Every `ParsedActivity` field, optional, with the same
    constraints (the `Annotated` aliases are shared with `ParsedActivity`; test-guarded).

    Semantics (implemented by the session service, not here):
    - Only fields present in `model_fields_set` are applied. A field that is absent from the
      request body is left untouched; a field sent as an explicit `null` clears it.
    - The merged activity is re-validated through `ParsedActivity` (cross-field rules such as
      sets/reps together, count/count_unit together). Failure -> 422 `invalid_activity`.
    - For each applied field whose value differs from the stored one, a `corrections` row is
      written with the before/after values as JSON.
    """

    model_config = ConfigDict(extra="forbid")

    name_raw: ShortText | None = None
    canonical_id: CanonicalId | None = None
    kind: ActivityKind | None = None
    duration_min: DurationMin | None = None
    sets: Sets | None = None
    reps: Reps | None = None
    load_kg: LoadKg | None = None
    count: Count | None = None
    count_unit: CountUnit | None = None
    intensity: Intensity | None = None
    rpe: Rpe | None = None
    side: Side | None = None
    confidence: Confidence | None = None
    source: Source | None = None
    assumptions: Assumptions | None = None
    reported_distance_m: DistanceM | None = Field(
        default=None,
        description="Distance in metres entered by hand (2026-12-04): the one field here that "
        "is not a `ParsedActivity` field. Explicit null clears it.",
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class SessionPatch(BaseModel):
    """Partial update of the session-level fields (`PATCH /sessions/{id}`).

    Semantics (implemented by the session service, not here):
    - Only fields present in `model_fields_set` are applied. A field absent from the request
      body is left untouched; a field sent as an explicit `null` clears it (`session_rpe`,
      `duration_min`, `surface` and `notes` are all nullable on a session).
    - Each field has the same constraints as on `ParsedSession` (the `Annotated` aliases are
      shared; `notes` mirrors its `max_length=2000`). Violations -> FastAPI `422`.
    - For each applied field whose value differs from the stored one, a `corrections` row is
      written with `activity_id = null` and the before/after values as JSON (enums as their
      string value). Sending the stored value writes no row.
    - Phase 4: the weather context (`temperature_band`, `humidity_band`, `indoor`) is patchable
      the same way, with corrections rows; it is context only, never a load modifier.
    - 2026-12-04: `start_time` and the three `effort_*` ratings are patchable the same way
      (corrections rows, written after the fields above). Changing `session_rpe` also makes the
      server set `rpe_rated_at` (now, or null when the rating is cleared); the client can never
      send `rpe_rated_at`.
    - `sport`, `session_date`, `activities` and `original_text` are not patchable here.
    """

    model_config = ConfigDict(extra="forbid")

    session_rpe: Rpe | None = None
    duration_min: DurationMin | None = None
    surface: Surface | None = None
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None
    temperature_band: TemperatureBand | None = None
    humidity_band: HumidityBand | None = None
    indoor: bool | None = None
    start_time: StartTime | None = None
    effort_legs: Effort | None = None
    effort_upper_body: Effort | None = None
    effort_breathing: Effort | None = None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class CorrectionOut(BaseModel):
    """One athlete correction to a stored field (before/after as JSON values).

    `activity_id` / `activity_position` identify the corrected activity; both are `null` for a
    session-level correction (`PATCH /sessions/{id}`). `session_id` is always set.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    session_id: UUID
    activity_id: UUID | None
    activity_position: Annotated[int, Field(ge=0)] | None
    field: str
    before: Any
    after: Any
    created_at: datetime


class SessionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    session_date: date
    sport: Sport
    duration_min: float | None
    session_rpe: float | None
    surface: Surface | None
    activity_count: Annotated[int, Field(ge=0)]
    match_count: Annotated[int, Field(ge=0)] = Field(description="Phase 4: matches logged.")
    overall_confidence: Confidence
    source: Source
    created_at: datetime
    wearable_linked: bool = Field(
        description="Hardening H2: true when an imported wearable workout is linked to this "
        "session or the session was added from one."
    )


class SessionDetail(SessionSummary):
    notes: str | None
    original_text: str
    parse_run_id: UUID | None
    activities: list[ActivityOut] = Field(description="Ordered by `position` ascending.")
    corrections: list[CorrectionOut] = Field(
        description="Activity-level and session-level corrections together, oldest first, "
        "newest last; rows sharing a `created_at` follow `ParsedActivity` field order, then "
        "the session field order (`session_rpe`, `duration_min`, `surface`, `notes`, "
        "`temperature_band`, `humidity_band`, `indoor`)."
    )
    updated_at: datetime
    matches: list[MatchOut] = Field(description="Phase 4: ordered by `position` ascending.")
    temperature_band: TemperatureBand | None
    humidity_band: HumidityBand | None
    indoor: bool | None
    start_time: time | None = Field(
        default=None,
        description="2026-12-04: local time of day the session started; null when not entered.",
    )
    rpe_rated_at: datetime | None = Field(
        default=None,
        description="When `session_rpe` was last given or changed (set by the server). Null "
        "without a rating and for ratings stored before 2026-12-04.",
    )
    effort_legs: float | None = Field(
        default=None, description="The athlete's own 0-10 rating; used in no number."
    )
    effort_upper_body: float | None = Field(
        default=None, description="The athlete's own 0-10 rating; used in no number."
    )
    effort_breathing: float | None = Field(
        default=None, description="The athlete's own 0-10 rating; used in no number."
    )
    hours_since_previous_session: float | None = Field(
        default=None,
        ge=0.0,
        description="Derived: hours from the end of the athlete's previous session to this "
        "session's start, one decimal. Null unless this session has a start time and the "
        "previous one has a start time and a duration.",
    )
    rating_delay_hours: float | None = Field(
        default=None,
        ge=0.0,
        description="Derived: hours from the session's end (start time plus duration) to "
        "`rpe_rated_at`, one decimal; 0 when rated before the logged end. Null when unknown.",
    )
    rating_recalled: bool | None = Field(
        default=None,
        description="Derived: true when the effort rating was given more than 24 hours after "
        "the session ended. Null when there is no rating time or it cannot be told.",
    )
    avg_hr_pct_of_max: int | None = Field(
        default=None,
        ge=0,
        description="Derived: the linked wearable workout's average heart rate as a whole "
        "percent of the athlete's own entered maximum heart rate. Null without either. A "
        "description only; owner-only, never part of a shared payload.",
    )


class SessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SessionSummary]
    total: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1, le=100)]
    offset: Annotated[int, Field(ge=0)]
