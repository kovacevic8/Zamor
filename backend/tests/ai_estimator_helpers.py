"""Shared builders for the AI load estimator tests (ADR 0003, docs/LOAD_MODEL.md section 14).

Every id is picked from the loaded knowledge base, so the tests keep working when it is edited.
The only fixed ids are `whole_body` / `metabolic`, which the stub estimator client itself uses.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from app.knowledge.models import ActivityDefinition, KnowledgeBase
from app.load_engine.ai_profile import (
    _INTENSITY_MULTIPLIER,
    UNIT_SCALE,
    Cell,
    CheckedSample,
    ExpectedDose,
    level_value,
    rank_regions,
    region_totals_of,
    scaled_units,
    unit_scale_of,
)
from app.parser.estimator.prompt import ActivityDescriptor
from app.schemas.ai_estimate import (
    AiActivityProfile,
    AttachedAiProfile,
    EstimatorSample,
    LevelRule,
    ProfileCell,
)
from app.schemas.common import Intensity

WHOLE_BODY = "whole_body"
METABOLIC = "metabolic"
PROFILE_REF = "ai:11111111-2222-3333-4444-555555555555"


def regions_with_structures(kb: KnowledgeBase) -> list[str]:
    """Body regions that have structures, in knowledge-base order."""
    return [region for region in kb.body_regions if kb.structures_of(region)]


def first_load_type(kb: KnowledgeBase) -> str:
    return next(iter(kb.load_types))


def default_cells(kb: KnowledgeBase) -> dict[Cell, int]:
    """A small plausible set of levels: two regions and the systemic cell."""
    regions = regions_with_structures(kb)
    load_type = first_load_type(kb)
    return {(regions[0], load_type): 4, (regions[1], load_type): 2, (WHOLE_BODY, METABOLIC): 2}


def make_dose(
    base_unit: str = "minutes", base_units: float = 30.0, intensity: Intensity = Intensity.MODERATE
) -> ExpectedDose:
    return ExpectedDose(
        base_unit=base_unit,  # type: ignore[arg-type]
        base_units=base_units,
        intensity=intensity,
        intensity_multiplier=_INTENSITY_MULTIPLIER[intensity],
    )


def make_payload(
    cells: Mapping[Cell, int],
    *,
    dose: ExpectedDose | None = None,
    scale_class: str = "standard",
    rule: LevelRule = "expert",
    rules: Mapping[Cell, LevelRule] | None = None,
    anchor_id: str = "none",
    anchor_fit: str = "none",
    structures: Sequence[tuple[str, float]] = (),
    understood_as: str = "A general training activity.",
    basis: str = "placed on the anchors",
) -> dict[str, Any]:
    """A raw model answer whose own numbers and ranking are exactly what the program computes
    from its stated inputs (levels clamped to 0..5 as the check does), so it passes
    `check_sample` without arithmetic or ranking events."""
    dose = dose or make_dose()
    scaled = scaled_units(
        dose.base_units,
        _INTENSITY_MULTIPLIER[dose.intensity],
        UNIT_SCALE[dose.base_unit][scale_class],  # type: ignore[index]
    )
    values = {cell: level_value(scaled, min(max(level, 0), 5)) for cell, level in cells.items()}
    ranked = [item.region_id for item in rank_regions(region_totals_of(values))[:5]]
    return {
        "understood_as": understood_as,
        "cannot_estimate": False,
        "cannot_estimate_reason": "",
        "anchor_id": anchor_id,
        "anchor_fit": anchor_fit,
        "stated_inputs": {
            "base_unit": dose.base_unit,
            "base_units": dose.base_units,
            "intensity": dose.intensity.value,
            "intensity_source": "stated",
            "unit_scale_class": scale_class,
        },
        "regions": [
            {
                "region_id": region,
                "load_type": load_type,
                "level": level,
                "rule": (rules or {}).get((region, load_type), rule),
                "basis": basis,
            }
            for (region, load_type), level in cells.items()
        ],
        "structures": [
            {"structure_id": structure_id, "emphasis": emphasis}
            for structure_id, emphasis in structures
        ],
        "model_values": [
            {"region_id": region, "load_type": load_type, "value": value}
            for (region, load_type), value in values.items()
        ],
        "ranked_regions": ranked,
    }


def refusal_payload(dose: ExpectedDose | None = None) -> dict[str, Any]:
    dose = dose or make_dose()
    return {
        "understood_as": "",
        "cannot_estimate": True,
        "cannot_estimate_reason": "Not a physical activity.",
        "anchor_id": "none",
        "anchor_fit": "none",
        "stated_inputs": {
            "base_unit": dose.base_unit,
            "base_units": dose.base_units,
            "intensity": dose.intensity.value,
            "intensity_source": "stated",
            "unit_scale_class": "standard",
        },
        "regions": [],
        "structures": [],
        "model_values": [],
        "ranked_regions": [],
    }


def make_sample(cells: Mapping[Cell, int], **kwargs: Any) -> EstimatorSample:
    return EstimatorSample.model_validate(make_payload(cells, **kwargs))


def checked(
    cells: Mapping[Cell, int | tuple[int, LevelRule]],
    *,
    index: int = 0,
    emphasis: Mapping[str, float] | None = None,
    scale_class: str = "standard",
    anchor_id: str | None = None,
    anchor_fit: str = "none",
    clamps: int = 0,
    arithmetic_mismatches: int = 0,
) -> CheckedSample:
    """A sample as it looks after the checks, for the merge tests."""
    return CheckedSample(
        index=index,
        valid=True,
        cells={
            cell: (value if isinstance(value, tuple) else (value, "expert"))
            for cell, value in cells.items()
        },
        emphasis=dict(emphasis or {}),
        unit_scale_class=scale_class,  # type: ignore[arg-type]
        anchor_id=anchor_id,
        anchor_fit=anchor_fit,  # type: ignore[arg-type]
        clamps=clamps,
        arithmetic_mismatches=arithmetic_mismatches,
    )


def refusal(index: int = 0) -> CheckedSample:
    return CheckedSample(index=index, valid=True, cannot_estimate=True)


def invalid(index: int = 0) -> CheckedSample:
    return CheckedSample(index=index, valid=False, failure="no_region")


def make_profile(
    cells: Mapping[Cell, int],
    *,
    base_unit: str = "minutes",
    scale_class: str = "standard",
    rule: LevelRule = "expert",
    rules: Mapping[Cell, LevelRule] | None = None,
    anchor_id: str | None = None,
    anchor_fit: str = "none",
    structure_emphasis: Mapping[str, float] | None = None,
) -> AiActivityProfile:
    return AiActivityProfile(
        base_unit=base_unit,  # type: ignore[arg-type]
        unit_scale_class=scale_class,  # type: ignore[arg-type]
        unit_scale=unit_scale_of(base_unit, scale_class),  # type: ignore[arg-type]
        anchor_id=anchor_id,
        anchor_fit=anchor_fit,  # type: ignore[arg-type]
        cells=[
            ProfileCell(
                region_id=region,
                load_type=load_type,
                level=level,
                rule=(rules or {}).get((region, load_type), rule),
            )
            for (region, load_type), level in cells.items()
        ],
        structure_emphasis=dict(structure_emphasis or {}),
    )


def attach(
    profile: AiActivityProfile, *, profile_ref: str = PROFILE_REF, profile_confidence: float = 0.5
) -> AttachedAiProfile:
    return AttachedAiProfile(
        profile_ref=profile_ref,
        profile=profile,
        profile_confidence=profile_confidence,
        model="fake-estimator",
        rulebook_version="0.1.0",
        prompt_version="1.0.0",
        schema_version="1.0.0",
        sample_count=3,
        agreement=1.0,
        arithmetic_mismatches=0,
        clamps=0,
    )


def make_descriptor(**overrides: Any) -> ActivityDescriptor:
    base: dict[str, Any] = {
        "name": "sled push intervals",
        "sport": "other",
        "kind": "conditioning",
        "base_unit": "minutes",
        "base_units": 30.0,
        "minutes": 30.0,
        "intensity": "moderate",
        "intensity_source": "stated",
    }
    base.update(overrides)
    return ActivityDescriptor.model_validate(base)


def smallest_activity(kb: KnowledgeBase) -> ActivityDefinition:
    """The table activity with the fewest regions (ties by id): a compact reference activity."""
    return min(kb.activities.values(), key=lambda entry: (len(entry.regions), entry.id))


def unknown_activity(**overrides: Any) -> dict[str, Any]:
    """A parsed activity the knowledge base does not know (`canonical_id` null)."""
    base: dict[str, Any] = {
        "name_raw": "sled push intervals",
        "canonical_id": None,
        "kind": "conditioning",
        "duration_min": 30,
        "intensity": "moderate",
        "confidence": 0.8,
    }
    base.update(overrides)
    return base
