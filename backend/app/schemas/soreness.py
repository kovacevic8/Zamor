"""Soreness and pain entry DTOs (docs/API.md "Soreness and pain").

One entry is one body region on one day with a 0-10 severity and a `kind`: `soreness` (the
ordinary post-training kind) or `pain`. The server attaches `guidance`, computed by one
deterministic rule over `pain` entries only (`app.services.soreness.evaluate_guidance`): it
says when it may be worth talking to a qualified professional and nothing more. Data
category `soreness`: private by default, never shared without an explicit per-category grant
(`app.core.sharing`).
"""

import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.parsed_session import CanonicalId

Severity = Annotated[int, Field(ge=0, le=10)]
"""0 (nothing) to 10 (as bad as it gets), as the athlete rates it."""

SorenessKind = Literal["soreness", "pain"]
"""`soreness`: the ordinary post-training kind. `pain`: anything the athlete calls pain; only
these entries feed the guidance rule."""

GuidanceReason = Literal["severe", "persistent"]
"""`severe`: a pain entry rated 7 or more in the last 7 days. `persistent`: pain entries on 3 or
more consecutive days for the same region within the last 7 days."""

Note = Annotated[str, StringConstraints(max_length=500, strip_whitespace=True)]
"""Private free text, at most 500 characters; never logged."""


class SorenessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date = Field(description="Not after today in the athlete's timezone.")
    region_id: CanonicalId = Field(
        description="A knowledge-base body region id (the body map's regions); unknown ids "
        "are a 422."
    )
    severity: Severity
    kind: SorenessKind
    note: Note | None = Field(
        default=None, description="Optional private note (<= 500 characters). Blank stores null."
    )

    @field_validator("note")
    @classmethod
    def _blank_note_is_null(cls, value: str | None) -> str | None:
        return value or None


class Guidance(BaseModel):
    """Whether the "consider a qualified professional" message applies to a region, and why.
    `message` is one fixed backend sentence the UI renders verbatim; it never names a cause."""

    model_config = ConfigDict(extra="forbid")

    show: bool
    reasons: list[GuidanceReason] = Field(
        description="Why it applies, in `severe`, `persistent` order; empty when `show` is false."
    )
    message: str | None = Field(description="The fixed message when `show` is true, else null.")


class SorenessOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    date: dt.date
    region_id: str
    region_name: str = Field(description="The knowledge-base display name of `region_id`.")
    severity: Severity
    kind: SorenessKind
    note: str | None
    guidance: Guidance = Field(
        description="For this entry's region as of this entry's date (the 7 days ending on it)."
    )


class SorenessCreateResponse(SorenessOut):
    """`POST /soreness`: the stored entry plus the region's guidance as of today."""

    guidance_today: Guidance = Field(
        description="For this entry's region as of today in the athlete's timezone (the 7 days "
        "ending today). Equals `guidance` for an entry dated today; for a back-filled entry it "
        "shows at once whether the region's guidance applies now."
    )


class SorenessRangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SorenessOut] = Field(description="Entries in `start..end`, oldest first.")
    start: dt.date
    end: dt.date
    guidance_by_region: dict[str, Guidance] = Field(
        description="Per region with an entry in the range or in the 7 days ending on `end`, "
        "the guidance as of `end`."
    )
