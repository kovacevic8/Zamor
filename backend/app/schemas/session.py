"""Phase 1 session API DTOs (documented in docs/API.md).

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
    CanonicalId,
    Confidence,
    DurationMin,
    ParsedActivity,
    ParsedSession,
    ParseFailure,
    Rpe,
    ShortText,
)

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


class ParseResponse(BaseModel):
    """Outcome of one parse call. Nothing is saved except the `parse_runs` row."""

    model_config = ConfigDict(extra="forbid")

    parse_run_id: UUID
    status: Literal["success", "failure"]
    draft: ParsedSession | None = None
    failure: ParseFailure | None = None
    attempts: Annotated[int, Field(ge=1)]
    prompt_version: str
    kb_version: str

    @model_validator(mode="after")
    def _exactly_one_outcome(self) -> Self:
        if self.status == "success" and (self.draft is None or self.failure is not None):
            raise ValueError("status 'success' requires draft and no failure")
        if self.status == "failure" and (self.failure is None or self.draft is not None):
            raise ValueError("status 'failure' requires failure and no draft")
        return self


class SessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: ParsedSession
    original_text: LogText
    parse_run_id: UUID | None = Field(
        default=None, description="Must belong to the calling athlete, else 404."
    )


class ActivityOut(ParsedActivity):
    """A stored activity: exactly the `ParsedActivity` columns plus identity and order.

    Subclassing is intentional so the API shape can never drift from `ParsedActivity`.
    """

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    position: Annotated[int, Field(ge=0)]


class ActivityPatch(BaseModel):
    """Partial update of one activity. Every `ParsedActivity` field, optional.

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
    sets: Annotated[int, Field(ge=1, le=50)] | None = None
    reps: Annotated[int, Field(ge=1, le=200)] | None = None
    load_kg: Annotated[float, Field(ge=0.0, le=600.0)] | None = None
    count: Annotated[int, Field(ge=1, le=5000)] | None = None
    count_unit: Annotated[str, StringConstraints(min_length=1, max_length=40)] | None = None
    intensity: Intensity | None = None
    rpe: Rpe | None = None
    side: Side | None = None
    confidence: Confidence | None = None
    source: Source | None = None
    assumptions: Annotated[list[ShortText], Field(max_length=10)] | None = None

    @model_validator(mode="after")
    def _at_least_one_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class CorrectionOut(BaseModel):
    """One athlete correction to a stored activity field (before/after as JSON values)."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: UUID
    activity_id: UUID
    activity_position: Annotated[int, Field(ge=0)]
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
    overall_confidence: Confidence
    source: Source
    created_at: datetime


class SessionDetail(SessionSummary):
    notes: str | None
    original_text: str
    parse_run_id: UUID | None
    activities: list[ActivityOut] = Field(description="Ordered by `position` ascending.")
    corrections: list[CorrectionOut] = Field(description="Oldest first, newest last.")
    updated_at: datetime


class SessionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SessionSummary]
    total: Annotated[int, Field(ge=0)]
    limit: Annotated[int, Field(ge=1, le=100)]
    offset: Annotated[int, Field(ge=0)]
