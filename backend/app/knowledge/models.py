"""Typed models for the YAML knowledge base in backend/knowledge_base/."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import ActivityKind, Sport

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=80)]
Weight = Annotated[float, Field(ge=0.0, le=1.0)]

UPPER_LIMB_REGIONS: frozenset[str] = frozenset({"shoulder", "elbow", "forearm_wrist"})
"""Regions whose exposure the dominant/non-dominant split covers (docs/LOAD_MODEL.md section 8)."""


class MappingConfidence(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


class NamedEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Id
    name: str
    description: str = ""


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["expert_estimate", "literature", "measurement"]
    note: str = Field(min_length=1)
    citation: str | None = None


class ActivityDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Id
    name: str
    sport: Sport
    kind: ActivityKind
    aliases: list[str] = Field(default_factory=list)
    base_unit: Literal["minutes", "reps", "count"]
    unit_scale: float = Field(
        default=1.0,
        gt=0.0,
        description="Multiplier that puts one base unit on a comparable scale to 1 minute of "
        "moderate work. Coarse and expert-estimated.",
    )
    movement_patterns: list[Id] = Field(min_length=1)
    regions: dict[Id, dict[Id, Weight]] = Field(
        min_length=1, description="region_id -> load_type -> weight in [0, 1]"
    )
    mapping_confidence: MappingConfidence
    evidence: list[Evidence] = Field(min_length=1)
    dominant_side_share: float | None = Field(
        default=None,
        ge=0.5,
        le=1.0,
        description="Share of this activity's upper-limb exposure attributed to the dominant "
        "side (0.5 = symmetric, 1.0 = dominant side only). Expert estimate; see "
        "docs/LOAD_MODEL.md section 8.",
    )
    """Optional dominant-side share s in [0.5, 1.0] for unilateral sport actions (Phase 4).

    The engine reports the activity's shoulder, elbow and forearm_wrist exposure as
    dominant = s x value and non-dominant = (1 - s) x value when the athlete's handedness is
    known (docs/LOAD_MODEL.md section 8); totals are unchanged. Null means "no split" (the
    exposure stays unattributed). The loader rejects a share on an entry that loads none of
    `UPPER_LIMB_REGIONS`. A relative descriptor of exposure, never a risk indicator.
    """


class ActivityFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activities: list[ActivityDefinition]


class KnowledgeBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    body_regions: dict[str, NamedEntry]
    load_types: dict[str, NamedEntry]
    movement_patterns: dict[str, NamedEntry]
    activities: dict[str, ActivityDefinition]
    alias_index: dict[str, str]

    def resolve(self, text: str) -> ActivityDefinition | None:
        """Exact lookup by id, name or alias after normalization. No fuzzy matching here."""
        activity_id = self.alias_index.get(normalize_alias(text))
        return self.activities.get(activity_id) if activity_id else None


def normalize_alias(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.lower())
    return " ".join(cleaned.split())
