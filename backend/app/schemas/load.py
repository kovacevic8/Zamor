"""Outputs of the deterministic load engine. All values are relative (arbitrary units, AU)."""

from pydantic import BaseModel, ConfigDict, Field


class Contribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    canonical_id: str
    value: float = Field(ge=0.0)


class RegionExposure(BaseModel):
    """Estimated exposure of one body region to one load type."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    value: float = Field(ge=0.0, description="Arbitrary units (AU); relative, not a force.")
    confidence: float = Field(ge=0.0, le=1.0)
    contributions: list[Contribution]


class UnmappedActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    name_raw: str
    reason: str


class RegionalLoadResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kb_version: str
    exposures: list[RegionExposure]
    region_totals: dict[str, float]
    unmapped: list[UnmappedActivity]
    unit: str = "AU"
    label: str = "Estimated relative exposure"


class SessionLoadPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_rpe_load: float | None = Field(
        default=None, description="duration x session RPE, in AU. Null if either is missing."
    )
    regional: RegionalLoadResult
