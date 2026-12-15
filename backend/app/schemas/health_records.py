"""The two athlete-owned record types (docs/API.md "Health problems", "Measurements";
medical and biomechanics review 2026-12-04, package H).

- A health problem: when it started, the body area and side, whether it began with a specific
  moment, the days of training or competition missed, an optional end date and a private note.
  There is no field for a cause or a condition name; that belongs in a clinician's own note.
- A measurement a professional took: the date, who measured, the kind, a left and a right
  value, the unit and a private note. Returned as entered: no threshold, band or comparison.

Both are owner-only (`app.core.sharing.OWNER_ONLY_TABLES`): private, with no shared read path.
They are separate small tables, not `records` rows: the Phase 7b record model is versioned,
staff-authored and adult-only, and none of that fits a private log every athlete keeps.
"""

import datetime as dt
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.parsed_session import CanonicalId
from app.schemas.soreness import OptionOut, Side

Note = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
"""Private free text, at most 500 characters; never logged, never shared."""

MAX_DAYS_MISSED = 3650

DaysMissedBand = Literal["none", "1-7", "8-28", "over-28"]
"""`days_missed` in the standard bands: 0, 1 to 7, 8 to 28, more than 28."""


def days_missed_band(days: int) -> DaysMissedBand:
    if days <= 0:
        return "none"
    if days <= 7:
        return "1-7"
    return "8-28" if days <= 28 else "over-28"


class HealthProblemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    onset_date: dt.date = Field(
        description="When it started. Not after today in the athlete's timezone."
    )
    area: CanonicalId = Field(
        description="A body area id from `GET /soreness/areas`; unknown ids are a 422."
    )
    side: Side | None = None
    sudden_onset: bool | None = Field(
        default=None, description="Whether it began with a specific moment; null when not said."
    )
    days_missed: Annotated[int, Field(ge=0, le=MAX_DAYS_MISSED)] = Field(
        default=0, description="Days of training or competition missed so far."
    )
    end_date: dt.date | None = Field(
        default=None,
        description="When it ended, if it has: on or after `onset_date`, not after today.",
    )
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _ends_after_it_starts(self) -> "HealthProblemIn":
        if self.end_date is not None and self.end_date < self.onset_date:
            raise ValueError("end_date must be on or after onset_date")
        return self


class HealthProblemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    onset_date: dt.date
    area: str
    area_name: str
    side: Side | None
    sudden_onset: bool | None
    days_missed: int
    days_missed_band: DaysMissedBand = Field(
        description="`days_missed` as `none` (0), `1-7`, `8-28` or `over-28`."
    )
    end_date: dt.date | None
    note: str | None


class HealthProblemListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[HealthProblemOut] = Field(description="Newest `onset_date` first.")
    total: int


MeasurementKind = Literal[
    "shoulder_internal_rotation_deg",
    "shoulder_external_rotation_deg",
    "shoulder_er_strength",
    "shoulder_ir_strength",
    "hip_internal_rotation_deg",
    "grip_strength_kg",
    "other",
]
MEASUREMENT_KINDS: tuple[MeasurementKind, ...] = get_args(MeasurementKind)

MEASUREMENT_KIND_LABELS: dict[MeasurementKind, str] = {
    "shoulder_internal_rotation_deg": "Shoulder internal rotation range",
    "shoulder_external_rotation_deg": "Shoulder external rotation range",
    "shoulder_er_strength": "Shoulder external rotation strength",
    "shoulder_ir_strength": "Shoulder internal rotation strength",
    "hip_internal_rotation_deg": "Hip internal rotation range",
    "grip_strength_kg": "Grip strength",
    "other": "Other",
}
MEASUREMENT_DEFAULT_UNIT: dict[MeasurementKind, str | None] = {
    "shoulder_internal_rotation_deg": "deg",
    "shoulder_external_rotation_deg": "deg",
    "shoulder_er_strength": None,
    "shoulder_ir_strength": None,
    "hip_internal_rotation_deg": "deg",
    "grip_strength_kg": "kg",
    "other": None,
}
"""The unit a kind is usually written in; None where the professional's device decides."""

MeasuredBy = Annotated[str, StringConstraints(max_length=80, strip_whitespace=True)]
Unit = Annotated[str, StringConstraints(min_length=1, max_length=16, strip_whitespace=True)]
MeasuredValue = Annotated[float, Field(ge=-1000, le=100000, allow_inf_nan=False)]


class MeasurementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date = Field(description="When it was measured. Not after today.")
    measured_by: MeasuredBy | None = Field(
        default=None, description="Who measured (<= 80 characters). Blank stores null."
    )
    kind: MeasurementKind
    left_value: MeasuredValue | None = None
    right_value: MeasuredValue | None = None
    unit: Unit = Field(description='The unit as written, for example "deg", "kg" or "N".')
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note", "measured_by")
    @classmethod
    def _blank_is_null(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _has_a_value(self) -> "MeasurementIn":
        if self.left_value is None and self.right_value is None:
            raise ValueError("send left_value, right_value or both")
        return self


class MeasurementOut(BaseModel):
    """One measurement exactly as entered. No band, threshold or comparison is attached."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    date: dt.date
    measured_by: str | None
    kind: MeasurementKind
    kind_label: str
    left_value: float | None
    right_value: float | None
    unit: str
    note: str | None


class MeasurementListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[MeasurementOut] = Field(description="Oldest `date` first.")
    total: int


class MeasurementKindOut(OptionOut):
    default_unit: str | None = Field(
        description="The unit this kind is usually written in; null where it varies."
    )


class MeasurementKindsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kinds: list[MeasurementKindOut]
