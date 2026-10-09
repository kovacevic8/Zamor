"""The parser's output contract: what the LLM is allowed to produce.

The LLM produces structure only. It never produces load numbers. See docs/PARSER_CONTRACT.md.
"""

from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.common import ActivityKind, Intensity, Side, Source, Sport, Surface

# Field constraints, defined once and shared by `ParsedActivity` and the API's `ActivityPatch`
# (`app.schemas.session`) so the two can never drift (test-guarded).
CanonicalId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=80)]
ShortText = Annotated[str, StringConstraints(min_length=1, max_length=300, strip_whitespace=True)]
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]
Rpe = Annotated[float, Field(ge=0.0, le=10.0)]
DurationMin = Annotated[float, Field(gt=0.0, le=600.0)]
Sets = Annotated[int, Field(ge=1, le=50)]
Reps = Annotated[int, Field(ge=1, le=200)]
LoadKg = Annotated[float, Field(ge=0.0, le=600.0)]
Count = Annotated[int, Field(ge=1, le=5000)]
CountUnit = Annotated[str, StringConstraints(min_length=1, max_length=40)]
Assumptions = Annotated[list[ShortText], Field(max_length=10)]


class ParsedActivity(BaseModel):
    """One exercise, drill, or sport action inside a logged session."""

    model_config = ConfigDict(extra="forbid")

    name_raw: ShortText = Field(description="The athlete's own words for this item.")
    canonical_id: CanonicalId | None = Field(
        default=None,
        description="Knowledge-base activity id. Null when no confident match exists.",
    )
    kind: ActivityKind
    duration_min: DurationMin | None = None
    sets: Sets | None = None
    reps: Reps | None = Field(default=None, description="Reps per set.")
    load_kg: LoadKg | None = None
    count: Count | None = Field(
        default=None, description="Discrete sport actions, e.g. number of serves."
    )
    count_unit: CountUnit | None = None
    intensity: Intensity | None = None
    rpe: Rpe | None = None
    side: Side | None = None
    confidence: Confidence = Field(description="Parser confidence in this interpretation.")
    source: Source = Source.REPORTED
    assumptions: Assumptions = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if (self.count is None) != (self.count_unit is None):
            raise ValueError("count and count_unit must be provided together")
        if (self.sets is None) != (self.reps is None):
            raise ValueError("sets and reps must be provided together")
        if self.load_kg is not None and self.sets is None:
            raise ValueError("load_kg requires sets and reps")
        if self.kind is ActivityKind.STRENGTH and self.sets is None and self.duration_min is None:
            raise ValueError("strength activities need sets+reps or a duration")
        return self


class ClarificationQuestion(BaseModel):
    """At most one question per session, only when the answer materially changes load."""

    model_config = ConfigDict(extra="forbid")

    question: ShortText
    options: list[Annotated[str, StringConstraints(min_length=1, max_length=60)]] = Field(
        min_length=2, max_length=4
    )
    activity_index: Annotated[int, Field(ge=0)] | None = None
    reason: ShortText


class ParsedSession(BaseModel):
    """One logged entry. May contain several activities (e.g. tennis then gym)."""

    model_config = ConfigDict(extra="forbid")

    sport: Sport = Field(description="Primary sport of the entry.")
    session_date: date | None = None
    duration_min: DurationMin | None = Field(
        default=None, description="Total duration if the athlete stated one."
    )
    session_rpe: Rpe | None = None
    surface: Surface | None = None
    activities: list[ParsedActivity] = Field(min_length=1, max_length=40)
    clarification: ClarificationQuestion | None = None
    overall_confidence: Confidence
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None

    @model_validator(mode="after")
    def _check_clarification_index(self) -> Self:
        c = self.clarification
        if (
            c is not None
            and c.activity_index is not None
            and c.activity_index >= len(self.activities)
        ):
            raise ValueError("clarification.activity_index is out of range")
        return self


class ParseFailure(BaseModel):
    """Returned when the model output cannot be validated after the allowed retry."""

    model_config = ConfigDict(extra="forbid")

    raw_text: str
    errors: list[str] = Field(min_length=1)
