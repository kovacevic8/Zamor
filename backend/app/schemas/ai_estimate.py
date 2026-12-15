"""Contracts of the AI load estimator (ADR 0003, docs/LOAD_MODEL.md section 14,
docs/PARSER_CONTRACT.md "Estimator contract").

Three layers, in the order the data flows:

- `EstimatorSample`: one raw answer of the model for one activity. Lenient on numbers (the
  provider's JSON schema cannot express ranges), strict on shape. Never stored as an estimate.
- `AiActivityProfile`: the combined, checked profile (median level per cell over the samples).
  It has the shape of a knowledge-base entry (base unit, unit scale, region x load type levels,
  structure emphasis), so the engine's existing formula applies to it unchanged.
- `AiActivityEstimate`: what the engine computed for one activity of one session from a stored
  profile and the session's own dose. Every number in it was computed by `app.load_engine`;
  source is always `ai_estimated` (CLAUDE.md rules 1 and 3).

Nothing here is a force, a tissue stress or an injury-risk score.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Intensity, Source

BaseUnit = Literal["minutes", "reps", "sets", "count"]
UnitScaleClass = Literal["very_low", "low", "standard", "high"]
AnchorFit = Literal["exact", "close", "none"]
LevelRule = Literal["published_exact", "analogy", "resistance_rule", "expert"]
"""Which rulebook rule a level came from (docs/LOAD_MODEL.md section 14.4): published data for
the exact exercise, analogy with the named reference activity, the resistance-exercise rule
(prime mover / assisting / stabilising), or an expert-style judgement with no reference."""
IntensitySource = Literal["stated", "from_rpe", "assumed"]

NO_ANCHOR = "none"
"""`anchor_id` value meaning "no reference activity fits"."""

AiState = Literal["pending", "not_estimated"]
"""State of an unmatched activity under policy `unmatched`: an estimate is on its way
(`pending`), or there is none and `ai_reason_code` says why (`not_estimated`)."""

AiReasonCode = Literal[
    "missing_quantity",
    "cannot_estimate",
    "check_failed",
    "provider_failed",
    "daily_cap",
    "not_requested",
]
"""Why an unmatched activity has no AI estimate: no stated minutes, sets or count
(`missing_quantity`, D7); the model answered that the text is not a physical activity it can
place (`cannot_estimate`); the answers failed the program's checks (`check_failed`); the
provider call failed, timed out or was refused (`provider_failed`); the athlete's daily cap on
estimator calls was reached (`daily_cap`); or no estimate has been requested yet, which is what
a read sees before the next session write or Recompute (`not_requested`)."""


# --- raw model answer --------------------------------------------------------------------------


class EstimatorStatedInputs(BaseModel):
    """The inputs the model says it used. The program compares them with the dose it sent."""

    model_config = ConfigDict(extra="forbid")

    base_unit: BaseUnit
    base_units: float
    intensity: Intensity
    intensity_source: IntensitySource
    unit_scale_class: UnitScaleClass


class EstimatorCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    level: int
    rule: LevelRule
    basis: str = Field(description="The fact used, in a few words. Audit only; never shown.")


class EstimatorStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    structure_id: str
    emphasis: float


class EstimatorModelValue(BaseModel):
    """The model's own number for one cell. Checked against the program's; never stored as an
    estimate (D1)."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    value: float


class EstimatorSample(BaseModel):
    """One answer of the model for one activity. Field order is the generation order: what it
    understood and the inputs first, levels next, its own numbers last."""

    model_config = ConfigDict(extra="forbid")

    understood_as: str
    cannot_estimate: bool
    cannot_estimate_reason: str
    anchor_id: str = Field(description="A knowledge-base activity id, or `none`.")
    anchor_fit: AnchorFit
    stated_inputs: EstimatorStatedInputs
    regions: list[EstimatorCell]
    structures: list[EstimatorStructure]
    model_values: list[EstimatorModelValue]
    ranked_regions: list[str]


# --- combined, checked profile ---------------------------------------------------------------


class ProfileCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    level: int = Field(ge=1, le=5, description="Involvement level; weight = level / 5.")
    rule: LevelRule


class AiActivityProfile(BaseModel):
    """The combined profile of one activity: an entry-shaped description the engine can compute
    from. Ids are checked against the loaded knowledge base by
    `app.load_engine.ai_profile.validate_profile` (the lists are data, never hard-coded)."""

    model_config = ConfigDict(extra="forbid")

    base_unit: BaseUnit
    unit_scale_class: UnitScaleClass
    unit_scale: float = Field(gt=0.0, description="From the rulebook's table for the class.")
    anchor_id: str | None = Field(description="Nearest knowledge-base activity; null for none.")
    anchor_fit: AnchorFit
    cells: list[ProfileCell] = Field(min_length=1)
    structure_emphasis: dict[str, float] = Field(
        default_factory=dict,
        description="structure_id -> factor in {0.5, 1.5, 2.0}; a structure not listed is 1.0.",
    )


class CheckEvent(BaseModel):
    """One recorded outcome of a check. Codes and ids only: never model or athlete text."""

    model_config = ConfigDict(extra="forbid")

    sample: int | None = Field(default=None, ge=0, description="Sample index; null if combined.")
    check: Literal[
        "ids",
        "range",
        "anchor",
        "anchor_bound",
        "dose",
        "arithmetic",
        "ranking",
        "plausibility",
        "evidence",
        "wording",
        "agreement",
    ]
    code: str
    region_id: str | None = None
    load_type: str | None = None
    structure_id: str | None = None
    expected: float | None = None
    got: float | None = None


class SampleAgreement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: int = Field(ge=1)
    cells: int = Field(ge=0, description="Cells any sample gave a level above 0.")
    identical_share: float = Field(ge=0.0, le=1.0, description="Cells with one level in all.")
    max_range: int = Field(ge=0, le=5, description="Largest level spread in any cell.")


class AttachedAiProfile(BaseModel):
    """A stored profile as the engine receives it for one activity of a session."""

    model_config = ConfigDict(extra="forbid")

    profile_ref: str = Field(
        description="Opaque id of the stored profile; the `canonical_id` of its contributions."
    )
    profile: AiActivityProfile
    profile_confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="fit factor x sample-agreement factor x clamp penalties (section 14.8).",
    )
    model: str
    rulebook_version: str
    prompt_version: str
    schema_version: str
    sample_count: int = Field(ge=1)
    agreement: float = Field(ge=0.0, le=1.0)
    arithmetic_mismatches: int = Field(ge=0)
    clamps: int = Field(ge=0)


class AiAdjustedCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    table_level: int = Field(ge=0, le=5, description="The knowledge-base weight x 5.")
    level: int = Field(ge=0, le=5, description="The level used; at most 1 from the table's.")


class AiAdjustment(BaseModel):
    """What a stored AI profile did to one activity the table knows (policy `always`,
    docs/LOAD_MODEL.md section 14.16). The table's dose, unit scale, surface modifier and
    dominant-side share are kept; only levels move, each by at most one. `changed` empty means
    the samples confirmed the table and the estimate is the table's own."""

    model_config = ConfigDict(extra="forbid")

    profile_ref: str
    changed: list[AiAdjustedCell]
    model: str
    rulebook_version: str
    prompt_version: str
    schema_version: str
    sample_count: int = Field(ge=1)
    agreement: float = Field(ge=0.0, le=1.0)
    clamps: int = Field(ge=0)


class UnmatchedAiState(BaseModel):
    """What the service knows about an unmatched activity that has no usable profile."""

    model_config = ConfigDict(extra="forbid")

    ai_state: AiState
    ai_reason_code: AiReasonCode | None = None


# --- engine output for one activity of one session -------------------------------------------


class AiLevel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    level: int = Field(ge=1, le=5)
    weight: float = Field(ge=0.0, le=1.0, description="level / 5, the table's own scale.")
    rule: LevelRule
    value: float = Field(ge=0.0, description="Computed by the engine (AU); relative.")
    confidence: float = Field(ge=0.0, le=1.0)


class AiRankedRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    value: float = Field(ge=0.0, description="Sum over the region's load types (AU).")
    rank: int = Field(ge=1, description="Regions within 10% of a group's top share its rank.")


class AiActivityEstimate(BaseModel):
    """The engine's estimate for one formerly unmatched activity, from a stored AI profile.

    scaled_units = base_units x intensity_multiplier x unit_scale; each level's value is
    scaled_units x level / 5: the formula of docs/LOAD_MODEL.md section 4 with the profile in
    place of a knowledge-base entry. The model's own numbers are not in here.
    """

    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    profile_ref: str
    source: Source = Source.AI_ESTIMATED
    confidence: float = Field(ge=0.0, le=1.0, description="Value-weighted mean of the levels'.")
    base_unit: BaseUnit
    base_units: float = Field(ge=0.0)
    intensity: Intensity
    intensity_defaulted: bool
    intensity_multiplier: float = Field(gt=0.0)
    unit_scale_class: UnitScaleClass
    unit_scale: float = Field(gt=0.0)
    scaled_units: float = Field(ge=0.0)
    anchor_id: str | None
    anchor_fit: AnchorFit
    levels: list[AiLevel]
    ranked_regions: list[AiRankedRegion]
    structure_emphasis: dict[str, float] = Field(default_factory=dict)
    model: str
    rulebook_version: str
    prompt_version: str
    schema_version: str
    sample_count: int = Field(ge=1)
    agreement: float = Field(ge=0.0, le=1.0)
    arithmetic_mismatches: int = Field(ge=0)
    clamps: int = Field(ge=0)
