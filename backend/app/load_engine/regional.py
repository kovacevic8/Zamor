"""Regional exposure: ParsedSession + knowledge base -> body region x load type estimates.

exposure = base_units x intensity_multiplier x unit_scale x weight
See docs/LOAD_MODEL.md, "Regional exposure (v0)". Values are relative AU, not forces.
"""

from collections import defaultdict

from app.knowledge.models import ActivityDefinition, KnowledgeBase, MappingConfidence
from app.schemas.common import Intensity
from app.schemas.load import (
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    UnmappedActivity,
)
from app.schemas.parsed_session import ParsedActivity, ParsedSession

INTENSITY_MULTIPLIER: dict[Intensity, float] = {
    Intensity.VERY_LOW: 0.5,
    Intensity.LOW: 0.75,
    Intensity.MODERATE: 1.0,
    Intensity.HIGH: 1.3,
    Intensity.VERY_HIGH: 1.6,
}

MAPPING_CONFIDENCE_FACTOR: dict[MappingConfidence, float] = {
    MappingConfidence.LOW: 0.5,
    MappingConfidence.MODERATE: 0.75,
    MappingConfidence.HIGH: 0.9,
}

DEFAULTED_INTENSITY_PENALTY = 0.8


def intensity_from_rpe(rpe: float) -> Intensity:
    """Map CR-10 RPE to an intensity band: <=2 very_low, <=4 low, <=6 moderate, <=8 high."""
    if rpe <= 2:
        return Intensity.VERY_LOW
    if rpe <= 4:
        return Intensity.LOW
    if rpe <= 6:
        return Intensity.MODERATE
    if rpe <= 8:
        return Intensity.HIGH
    return Intensity.VERY_HIGH


def _resolve_intensity(
    activity: ParsedActivity, session_rpe: float | None
) -> tuple[Intensity, bool]:
    """Return (intensity, defaulted). Priority: activity intensity > activity RPE > session RPE."""
    if activity.intensity is not None:
        return activity.intensity, False
    if activity.rpe is not None:
        return intensity_from_rpe(activity.rpe), False
    if session_rpe is not None:
        return intensity_from_rpe(session_rpe), False
    return Intensity.MODERATE, True


def _base_units(activity: ParsedActivity, definition: ActivityDefinition) -> float | None:
    if definition.base_unit == "minutes":
        return activity.duration_min
    if definition.base_unit == "reps":
        if activity.sets is not None and activity.reps is not None:
            return float(activity.sets * activity.reps)
        return None
    return float(activity.count) if activity.count is not None else None


def compute_regional_exposure(session: ParsedSession, kb: KnowledgeBase) -> RegionalLoadResult:
    contributions: dict[tuple[str, str], list[tuple[Contribution, float]]] = defaultdict(list)
    unmapped: list[UnmappedActivity] = []

    for index, activity in enumerate(session.activities):
        if activity.canonical_id is None:
            unmapped.append(
                UnmappedActivity(
                    activity_index=index,
                    name_raw=activity.name_raw,
                    reason="no confident knowledge-base match",
                )
            )
            continue
        definition = kb.activities.get(activity.canonical_id)
        if definition is None:
            unmapped.append(
                UnmappedActivity(
                    activity_index=index,
                    name_raw=activity.name_raw,
                    reason=f"unknown canonical_id '{activity.canonical_id}'",
                )
            )
            continue
        base = _base_units(activity, definition)
        if base is None:
            unmapped.append(
                UnmappedActivity(
                    activity_index=index,
                    name_raw=activity.name_raw,
                    reason=f"missing quantity for base unit '{definition.base_unit}'",
                )
            )
            continue

        intensity, defaulted = _resolve_intensity(activity, session.session_rpe)
        scaled = base * INTENSITY_MULTIPLIER[intensity] * definition.unit_scale
        confidence = activity.confidence * MAPPING_CONFIDENCE_FACTOR[definition.mapping_confidence]
        if defaulted:
            confidence *= DEFAULTED_INTENSITY_PENALTY

        for region_id, weights in definition.regions.items():
            for load_type, weight in weights.items():
                value = scaled * weight
                if value <= 0:
                    continue
                contributions[(region_id, load_type)].append(
                    (
                        Contribution(
                            activity_index=index,
                            canonical_id=definition.id,
                            value=value,
                        ),
                        confidence,
                    )
                )

    exposures: list[RegionExposure] = []
    region_totals: dict[str, float] = defaultdict(float)
    for (region_id, load_type), items in sorted(contributions.items()):
        total = sum(c.value for c, _ in items)
        weighted_conf = sum(c.value * conf for c, conf in items) / total
        exposures.append(
            RegionExposure(
                region_id=region_id,
                load_type=load_type,
                value=total,
                confidence=weighted_conf,
                contributions=[c for c, _ in items],
            )
        )
        region_totals[region_id] += total

    return RegionalLoadResult(
        kb_version=kb.version,
        exposures=exposures,
        region_totals=dict(sorted(region_totals.items())),
        unmapped=unmapped,
    )
