"""Daily wellness check-in DTOs (docs/API.md "Wellness").

Four self-ratings on a 1-7 scale, optional self-reported hours slept and an optional private
note, one check-in per day. The "vs your usual" descriptors compare a day with the athlete's
own 28-day history and nothing else; they are not scores, targets or health assessments. Data
category `wellness`: private by default, never shared without an explicit per-category grant
(`app.core.sharing`).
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
"""A value against the athlete's own 28 days before it: "above" / "below your usual" only when
it is at least one standard deviation from the mean and at least 14 of those days are logged;
otherwise "about your usual"."""

ComparisonMetric = Literal["sleep_quality", "fatigue", "stress", "soreness", "sleep_hours"]
COMPARISON_METRICS: tuple[ComparisonMetric, ...] = (*WELLNESS_METRICS, "sleep_hours")
"""The four ratings plus hours slept, in response order."""

ComparisonStatus = Literal["above", "below", "about", "not_enough_days"]
ComparisonLabel = Literal[
    "above your usual", "below your usual", "about your usual", "not enough days yet"
]
COMPARISON_LABELS: dict[ComparisonStatus, ComparisonLabel] = {
    "above": "above your usual",
    "below": "below your usual",
    "about": "about your usual",
    "not_enough_days": "not enough days yet",
}

SleepHours = Annotated[float, Field(ge=0, le=16, multiple_of=0.5)]
"""Hours slept as the athlete reports them: 0 to 16 in steps of half an hour."""


class WellnessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sleep_quality: Scale7
    fatigue: Scale7
    stress: Scale7
    soreness: Scale7 = Field(
        description="Overall soreness, 1-7. Per-region entries go to `POST /soreness`."
    )
    sleep_hours: SleepHours | None = Field(
        default=None,
        description="Optional: hours slept, 0 to 16 in steps of 0.5. Left out stores null.",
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
    sd_28d: float | None = Field(
        default=None,
        description="Sample standard deviation over the same days, rounded to 2 decimals; "
        "null when fewer than 14 days were logged.",
    )


class WellnessComparison(BaseModel):
    """One value against the athlete's own 28 days before it. A description of their own
    entries: never an alert, a score or a comparison with anyone else."""

    model_config = ConfigDict(extra="forbid")

    status: ComparisonStatus = Field(
        description="`above` / `below`: at least one standard deviation from the 28-day mean "
        "(with a standard deviation of 0, any different value). `about`: closer than that. "
        "`not_enough_days`: fewer than 14 logged days in the window."
    )
    label: ComparisonLabel = Field(description="The fixed words for `status`.")
    days_used: Annotated[int, Field(ge=0, le=28)] = Field(
        description="Logged days in the 28 days before the date that the comparison used."
    )
    mean_28d: float | None = Field(
        description="Their mean, rounded to 2 decimals; null with `not_enough_days`."
    )
    sd_28d: float | None = Field(
        description="Their sample standard deviation, rounded to 2 decimals; null with "
        "`not_enough_days`."
    )


class SleepHoursSummary(BaseModel):
    """Self-reported hours slept around one date. The athlete's own numbers only: no target
    and no recommended amount."""

    model_config = ConfigDict(extra="forbid")

    mean_7d: float | None = Field(
        description="Mean over the days with hours logged in the 7 days ending on the date "
        "(inclusive), rounded to 2 decimals; null when none."
    )
    days_7d: Annotated[int, Field(ge=0, le=7)] = Field(
        description="Days with hours logged in those 7 days."
    )
    mean_28d: float | None = Field(
        description="Mean over the days with hours logged in the 28 days before the date, "
        "rounded to 2 decimals; null when fewer than 3."
    )
    sd_28d: float | None = Field(
        description="Their sample standard deviation; null when fewer than 14."
    )
    days_logged: Annotated[int, Field(ge=0, le=28)] = Field(
        description="Days with hours logged in the 28 days before the date."
    )


class WellnessOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    sleep_quality: Scale7
    fatigue: Scale7
    stress: Scale7
    soreness: Scale7
    sleep_hours: float | None = None
    note: str | None
    vs_usual: dict[WellnessMetric, VsUsual | None] = Field(
        description="Superseded by `comparison`; kept for older clients. Per rating, the "
        "label of `comparison`; null where `comparison` says `not_enough_days`."
    )
    comparison: dict[ComparisonMetric, WellnessComparison | None] = Field(
        default_factory=dict,
        description="Per rating and for `sleep_hours`, this day against the athlete's own 28 "
        "days before it. `sleep_hours` is null when this day has no hours.",
    )
    sleep: SleepHoursSummary | None = Field(
        default=None, description="Hours slept around this day (7-day mean ends on it)."
    )
    baselines: list[WellnessBaseline] = Field(
        description="The 28-day means this day was compared with, one per rating."
    )


class WellnessRangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[WellnessOut] = Field(description="Check-ins in `start..end`, oldest first.")
    baselines: list[WellnessBaseline] = Field(
        description="The 28-day means as of `end` (the 28 days before `end`, excluding it)."
    )
    sleep: SleepHoursSummary | None = Field(
        default=None,
        description="Hours slept as of `end`: the 7-day mean over the days ending on `end`, "
        "and the 28 days before `end`.",
    )
    start: dt.date
    end: dt.date
