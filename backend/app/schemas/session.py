"""Session API DTOs (documented in docs/API.md): Phase 1 plus the Phase 2 `SessionPatch` and
session-level `CorrectionOut` rows, and the Phase 4 `extras` (matches, weather context; shapes in
`app.schemas.tennis`).

These models carry structure only. No load-estimate fields live here (AC1.11): load numbers
arrive in Phase 2 through separate endpoints. `load_kg` on activities is the weight the
athlete reported lifting, mirrored from `ParsedActivity`, not an estimate.
"""

from datetime import date, datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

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
from app.schemas.tennis import HumidityBand, MatchOut, SessionExtras, TemperatureBand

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


class ActivityOut(ParsedActivity):
    """A stored activity: exactly the `ParsedActivity` columns plus identity and order.

    Subclassing is intentional so the API shape can never drift from `ParsedActivity`.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    position: Annotated[int, Field(ge=0)]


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


class SessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SessionSummary]
    total: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1, le=100)]
    offset: Annotated[int, Field(ge=0)]
