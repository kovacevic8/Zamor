"""Soreness and pain entry DTOs (docs/API.md "Soreness and pain").

One entry is one body area (or, from older clients and the body map, one load region) on one
day with a 0-10 severity and a `kind`: `soreness` (the ordinary post-training kind) or `pain`.
Since migration 0028 an entry may also carry a side, the athlete's answer to "Did it change
your training?" and optional ticks; every one of them is optional and an entry with only
`region_id` is still valid. The server attaches `guidance`, computed by deterministic rules
over the athlete's own entries (`app.services.soreness.evaluate_guidance`): one fixed sentence
plus the reasons, each in the athlete's own terms, and nothing more. Data category `soreness`:
private by default, never shared without an explicit per-category grant (`app.core.sharing`).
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

Severity = Annotated[int, Field(ge=0, le=10)]
"""0 (nothing) to 10 (as bad as it gets), as the athlete rates it."""

SorenessKind = Literal["soreness", "pain"]
"""`soreness`: the ordinary post-training kind. `pain`: anything the athlete calls pain. The
count and rating rules read only `pain` entries; ticks and the training answer count for both."""

Side = Literal["left", "right", "both", "centre"]

Participation = Literal["none", "full_with_symptoms", "reduced", "could_not_train"]
"""The answer to "Did it change your training?": "No" / "Trained fully but felt it" / "Did
less or changed it" / "Could not train"."""

SorenessFlag = Literal[
    "night_pain",
    "hurts_to_walk",
    "swelling",
    "locking_giving_way",
    "numbness_weakness",
    "sudden_onset",
]
SORENESS_FLAGS: tuple[SorenessFlag, ...] = get_args(SorenessFlag)
"""The optional ticks, in the order they are stored and reported."""

PARTICIPATION_LABELS: dict[Participation, str] = {
    "none": "No",
    "full_with_symptoms": "Trained fully but felt it",
    "reduced": "Did less or changed it",
    "could_not_train": "Could not train",
}
FLAG_LABELS: dict[SorenessFlag, str] = {
    "night_pain": "Woke me at night",
    "hurts_to_walk": "Hurts to walk on",
    "swelling": "Swollen",
    "locking_giving_way": "Locks, catches or gives way",
    "numbness_weakness": "Numbness, tingling or weakness",
    "sudden_onset": "Started with a specific moment",
}
SIDE_LABELS: dict[Side, str] = {
    "left": "Left",
    "right": "Right",
    "both": "Both sides",
    "centre": "Centre",
}

GuidanceReasonCode = str
"""`changed_training`, `flag:<SorenessFlag>`, `several_days`, `over_three_weeks`, `rated_high`
(soreness and pain), or `symptom:<IllnessSymptom>` (illness notes). The codes `severe` and
`persistent` of the rule this replaced are no longer produced."""

Note = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
"""Private free text, at most 500 characters; never logged."""


class SorenessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date = Field(description="Not after today in the athlete's timezone.")
    region_id: CanonicalId | None = Field(
        default=None,
        description="A knowledge-base body region id (the body map's regions); unknown ids "
        "are a 422. Send `region_id`, `area` or both; at least one is needed.",
    )
    area: CanonicalId | None = Field(
        default=None,
        description="A body area id from `GET /soreness/areas`; unknown ids are a 422. When "
        "left out, the entry shows under the area its `region_id` maps to.",
    )
    side: Side | None = None
    severity: Severity
    kind: SorenessKind
    participation: Participation | None = Field(
        default=None, description='The answer to "Did it change your training?".'
    )
    flags: list[SorenessFlag] = Field(
        default_factory=list,
        description="Zero or more optional ticks; duplicates are dropped and the stored order "
        "is fixed.",
    )
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("flags")
    @classmethod
    def _unique_flags_in_order(cls, value: list[SorenessFlag]) -> list[SorenessFlag]:
        return [flag for flag in SORENESS_FLAGS if flag in value]

    @model_validator(mode="after")
    def _area_or_region(self) -> "SorenessIn":
        if self.region_id is None and self.area is None:
            raise ValueError("send `area`, `region_id` or both")
        return self


class GuidanceReasonOut(BaseModel):
    """One reason the fixed sentence is shown: a stable code and one fixed sentence that
    repeats what the athlete logged."""

    model_config = ConfigDict(extra="forbid")

    code: GuidanceReasonCode
    text: str


class Guidance(BaseModel):
    """Whether the "may be worth having checked" sentence applies, and why. `message` is one
    fixed backend sentence the UI renders verbatim; it never names a cause. Each reason
    repeats something the athlete logged."""

    model_config = ConfigDict(extra="forbid")

    show: bool
    reasons: list[GuidanceReasonCode] = Field(
        description="The reason codes, in rule order; empty when `show` is false. Same order "
        "as `reason_details`."
    )
    reason_details: list[GuidanceReasonOut] = Field(
        default_factory=list,
        description="Each reason as a code plus its fixed text; empty when `show` is false.",
    )
    message: str | None = Field(description="The fixed message when `show` is true, else null.")


class AreaGuidance(Guidance):
    """The guidance for one body area and side."""

    area: str = Field(
        description="A body area id, or `whole_body` for entries logged against the "
        "whole-body region."
    )
    area_name: str
    side: Side | None


class SorenessOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    date: dt.date
    region_id: str | None = Field(
        description="The load region the entry was logged against; null when it names only an area."
    )
    region_name: str = Field(
        description="The knowledge-base display name of `region_id`; the area's display name "
        "when `region_id` is null."
    )
    area: str | None = Field(
        description="The body area the entry shows under: the one sent, else the one "
        "`region_id` maps to; null only for the whole-body region."
    )
    area_name: str | None
    side: Side | None
    severity: Severity
    kind: SorenessKind
    participation: Participation | None
    flags: list[SorenessFlag]
    note: str | None
    guidance: Guidance = Field(
        description="For this entry's area and side as of this entry's date."
    )


class SorenessCreateResponse(SorenessOut):
    """`POST /soreness`: the stored entry plus its area's guidance as of today."""

    guidance_today: Guidance = Field(
        description="For this entry's area and side as of today in the athlete's timezone. "
        "Equals `guidance` for an entry dated today; for a back-filled entry it shows at once "
        "whether the guidance applies now."
    )


class SorenessRangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SorenessOut] = Field(description="Entries in `start..end`, oldest first.")
    start: dt.date
    end: dt.date
    guidance_by_area: list[AreaGuidance] = Field(
        default_factory=list,
        description="As of `end`: one row per body area and side with an entry in the range "
        "or in the 42 days ending on `end`, sorted by area in list order, then side.",
    )
    guidance_by_region: dict[str, Guidance] = Field(
        description="Superseded by `guidance_by_area`; kept for older clients. Per region id "
        "with an entry in the range or in the 42 days ending on `end`: the reasons of every "
        "area and side that region's entries belong to, as of `end`."
    )


class BodyAreaOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str


class OptionOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str


class BodyAreasResponse(BaseModel):
    """`GET /soreness/areas`: the fixed lists the pain log is entered from."""

    model_config = ConfigDict(extra="forbid")

    kb_version: str
    areas: list[BodyAreaOut] = Field(description="The 18 body areas, in display order.")
    region_to_area: dict[str, str] = Field(
        description="Load region id -> the body area it shows under. `whole_body` is absent."
    )
    sides: list[OptionOut]
    participation: list[OptionOut] = Field(
        description='The answers to "Did it change your training?".'
    )
    flags: list[OptionOut] = Field(description="The optional ticks.")
