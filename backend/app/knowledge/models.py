"""Typed models for the YAML knowledge base in backend/knowledge_base/."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import ActivityKind, Sport

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=80)]
Weight = Annotated[float, Field(ge=0.0, le=1.0)]

UPPER_LIMB_REGIONS: frozenset[str] = frozenset(
    {"shoulder", "upper_arm", "elbow", "forearm_wrist", "hand"}
)
"""Regions whose exposure the dominant/non-dominant split covers (docs/LOAD_MODEL.md section 8).

`upper_arm` and `hand` joined with KB 0.5.0 / engine 0.5.1: they are parts of the same arm as the
shoulder, elbow and forearm, so a one-sided stroke loads them on the same side.
"""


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


STRUCTURE_EMPHASIS_FACTORS: frozenset[float] = frozenset({0.5, 1.5, 2.0})
"""The only values a movement pattern's `structure_emphasis` may hold (KB 0.6.0,
docs/LOAD_MODEL.md section 13.3). A structure that is not listed has factor 1.0."""

STRUCTURELESS_REGIONS: frozenset[str] = frozenset({"whole_body"})
"""Regions that have no structures: `whole_body` is systemic, not a place on the body."""


class StructureKind(StrEnum):
    MUSCLE = "muscle"
    TENDON = "tendon"
    FASCIA = "fascia"
    LIGAMENT = "ligament"


class MovementPattern(NamedEntry):
    """A movement pattern and, from KB 0.6.0, which structures it involves more or less than
    their base share (docs/LOAD_MODEL.md section 13.3). Expert estimates of relative
    involvement, not forces and not measurements."""

    structure_emphasis: dict[Id, float] = Field(
        default_factory=dict,
        description="structure_id -> factor in {0.5, 1.5, 2.0}; a structure not listed is 1.0.",
    )
    structure_emphasis_evidence: list[Evidence] = Field(
        default_factory=list,
        description="Required (by the loader) when `structure_emphasis` is not empty.",
    )


class StructureDefinition(BaseModel):
    """One muscle, tendon, fascia or ligament of a body region (KB 0.6.0), with its base share
    of the region's estimate. The shares of one region sum to 1.0 (the loader checks)."""

    model_config = ConfigDict(extra="forbid")

    id: Id
    name: str = Field(min_length=1)
    kind: StructureKind
    region: Id
    base_share: float = Field(gt=0.0, le=1.0)
    share_basis: Literal["volume", "expert_estimate"]
    volume_cm3: float | None = Field(
        default=None,
        gt=0.0,
        description="One side, measured from the anatomy model. Only with `share_basis: volume`.",
    )
    evidence: list[Evidence] = Field(default_factory=list)


class StructureFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: list[Evidence] = Field(min_length=1)
    structures: list[StructureDefinition]


class ActivityDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Id
    name: str
    sport: Sport
    kind: ActivityKind
    aliases: list[str] = Field(default_factory=list)
    base_unit: Literal["minutes", "reps", "sets", "count"]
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

    The engine reports the activity's upper-limb exposure (`UPPER_LIMB_REGIONS`) as
    dominant = s x value and non-dominant = (1 - s) x value when the athlete's handedness is
    known (docs/LOAD_MODEL.md section 8); totals are unchanged. Null means "no split" (the
    exposure stays unattributed). The loader rejects a share on an entry that loads none of
    `UPPER_LIMB_REGIONS`. A relative descriptor of exposure, never a risk indicator.
    """


SiteMeasure = Literal[
    "serves_counted",
    "serves_estimated",
    "sets_played",
    "minutes",
    "minutes_by_surface",
    "distance",
    "hard_sets",
    "profile_text",
]
"""What a site fact counts (KB 0.7.0, `sites.yaml`; docs/LOAD_MODEL.md section 15)."""

SiteBasis = Literal["stated", "estimated", "logged"]
"""`stated`: a count the athlete gave; `estimated`: one labelled estimate built from a stated
count; `logged`: summed from what the athlete logged."""

SITE_MEASURES_WITH_FEEDS: frozenset[str] = frozenset(
    {"minutes", "minutes_by_surface", "distance", "hard_sets"}
)
"""Measures that sum over activities and so need `feeds`; the others must not carry any."""

SITE_PROFILE_FIELDS: frozenset[str] = frozenset({"handedness", "backhand"})
"""Profile fields a `profile_text` fact may show."""


class SiteSelector(BaseModel):
    """One way an activity feeds a site fact: every key given must match (any one of its
    values). At least one key is required."""

    model_config = ConfigDict(extra="forbid")

    activity_ids: list[Id] = Field(default_factory=list)
    movement_patterns: list[Id] = Field(default_factory=list)
    kinds: list[ActivityKind] = Field(default_factory=list)
    sports: list[Sport] = Field(default_factory=list)


class SiteFactDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Id
    label: str = Field(min_length=1)
    measure: SiteMeasure
    unit: str | None = None
    basis: SiteBasis
    feeds: list[SiteSelector] = Field(default_factory=list)
    profile_field: str | None = None


class SiteDefinition(BaseModel):
    """A joint, tendon or bone site described by counts (KB 0.7.0). Expert-set; not a load
    region: no estimate is computed for it."""

    model_config = ConfigDict(extra="forbid")

    id: Id
    name: str = Field(min_length=1)
    facts: list[SiteFactDefinition] = Field(min_length=1)


class SiteFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: list[Evidence] = Field(min_length=1)
    sites: list[SiteDefinition]


class ActivityFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activities: list[ActivityDefinition]


class KnowledgeBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    body_regions: dict[str, NamedEntry]
    load_types: dict[str, NamedEntry]
    movement_patterns: dict[str, MovementPattern]
    activities: dict[str, ActivityDefinition]
    alias_index: dict[str, str]
    structures: dict[str, StructureDefinition] = Field(default_factory=dict)
    """Muscles, tendons, fascia and ligaments by id, in knowledge-base order (KB 0.6.0)."""
    body_areas: dict[str, NamedEntry] = Field(default_factory=dict)
    """The pain-log body areas by id, in knowledge-base order (KB 0.7.0, `body_areas.yaml`).
    Not load regions: nothing here feeds an estimate."""
    region_to_area: dict[str, str] = Field(default_factory=dict)
    """Load region id -> the one body area it shows under (every region but `whole_body`)."""

    sites: dict[str, SiteDefinition] = Field(default_factory=dict)
    """Joint, tendon and bone sites by id, in knowledge-base order (KB 0.7.0, `sites.yaml`).
    Expert-set definitions of which logged activities feed which count; not load regions."""

    def area_of_region(self, region_id: str | None) -> str | None:
        """The body area a load region shows under; None for `whole_body`, an unknown id or
        no region."""
        return self.region_to_area.get(region_id) if region_id is not None else None

    def structures_of(self, region_id: str) -> list[StructureDefinition]:
        """The structures of one region, in knowledge-base order; empty for `whole_body` and
        for a region id the knowledge base does not have."""
        return [s for s in self.structures.values() if s.region == region_id]

    def resolve(self, text: str) -> ActivityDefinition | None:
        """Exact lookup by id, name or alias after normalization. No fuzzy matching here."""
        activity_id = self.alias_index.get(normalize_alias(text))
        return self.activities.get(activity_id) if activity_id else None


def normalize_alias(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.lower())
    return " ".join(cleaned.split())
