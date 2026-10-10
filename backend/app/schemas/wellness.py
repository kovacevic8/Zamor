"""Daily wellness check-in DTOs (docs/API.md "Wellness").

Four self-ratings on a 1-7 scale plus an optional private note, one check-in per day. The
"vs your usual" descriptors compare a day with the athlete's own 28-day history and nothing
else; they are not scores, targets or health assessments. Data category `wellness`: private by
default, never shared without an explicit per-category grant (`app.core.sharing`).
"""

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Scale7 = Annotated[int, Field(ge=1, le=7)]
"""A 1-7 self-rating (1 = worst, 7 = best for sleep; 1 = none, 7 = extreme for the others)."""

Note = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
"""Private free text, at most 500 characters; never logged."""

WellnessMetric = Literal["sleep_quality", "fatigue", "stress", "soreness"]
WELLNESS_METRICS: tuple[WellnessMetric, ...] = ("sleep_quality", "fatigue", "stress", "soreness")
"""The four check-in metrics, in response order."""

VsUsual = Literal["about your usual", "above your usual", "below your usual"]
"""Today's value against the athlete's 28-day mean: within +-0.5 of it, above it, or below it."""


class WellnessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sleep_quality: Scale7
    fatigue: Scale7
    stress: Scale7
    soreness: Scale7 = Field(
        description="Overall soreness, 1-7. Per-region entries go to `POST /soreness`."
    )
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None


class WellnessBaseline(BaseModel):
    """The athlete's own 28-day mean for one metric: the days before the reference date,
    excluding it, at most 28 days back."""

    model_config = ConfigDict(extra="forbid")

    metric: WellnessMetric
    mean_28d: float | None = Field(
        description="Mean over the logged days in the window, rounded to 2 decimals; null when "
        "fewer than 3 days were logged."
    )
    days_logged: Annotated[int, Field(ge=0, le=28)] = Field(
        description="Logged days in the 28-day window."
    )


class WellnessOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    sleep_quality: Scale7
    fatigue: Scale7
    stress: Scale7
    soreness: Scale7
    note: str | None
    vs_usual: dict[WellnessMetric, VsUsual | None] = Field(
        description="Per metric, this day against the athlete's 28-day mean before it; null "
        "when fewer than 3 earlier days were logged in that window."
    )
    baselines: list[WellnessBaseline] = Field(
        description="The 28-day means this day was compared with, one per metric."
    )


class WellnessRangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[WellnessOut] = Field(description="Check-ins in `start..end`, oldest first.")
    baselines: list[WellnessBaseline] = Field(
        description="The 28-day means as of `end` (the 28 days before `end`, excluding it)."
    )
    start: dt.date
    end: dt.date
