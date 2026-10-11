"""Regional exposure: ParsedSession + knowledge base -> body region x load type estimates.

exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight
See docs/LOAD_MODEL.md sections 4 (regional exposure), 7 (surface modifier), 8.2 (dominant side
share factor) and 9.1 (serve count). Values are relative AU, not forces.
"""

from collections import defaultdict

from app.knowledge.models import (
    ActivityDefinition,
    KnowledgeBase,
    MappingConfidence,
    normalize_alias,
)
from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.schemas.common import Intensity, Source, Sport, Surface
from app.schemas.load import (
    ActivityFactors,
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

SURFACE_MULTIPLIER: dict[Surface, dict[str, float]] = {
    Surface.HARD: {},
    Surface.INDOOR_HARD: {},
    Surface.CLAY: {"impact": 0.9},
    Surface.GRASS: {"impact": 0.9},
    Surface.CARPET: {},
    Surface.OTHER: {},
}
"""Per-surface, per-load-type multipliers for tennis KB entries (docs/LOAD_MODEL.md section 7.3).

Any load type not listed is 1.0; `hard` is the baseline. Engine 0.3.2 (literature review,
docs/research/phase4-tennis-loading.md): only clay and grass impact (0.9, weak evidence) remain;
deceleration is neutral everywhere (studies conflict) and carpet is neutral (no player-level
evidence). Not yet reviewed by a sport scientist. Engine constants, not KB data."""

SERVE_PRACTICE_ID = "tennis_serve_practice"
MATCH_ID = "tennis_match"
SERVE_ACTIVITY_IDS: frozenset[str] = frozenset({SERVE_PRACTICE_ID, MATCH_ID})
"""Activities whose reported `count` can count serves (docs/LOAD_MODEL.md section 9.1)."""

SERVE_COUNT_UNITS: frozenset[str] = frozenset({"serve", "serves"})
"""Normalised `count_unit` values that make a match's `count` a serve count."""


def surface_multiplier(surface: Surface, load_type: str) -> float:
    """The section 7.3 multiplier for one load type on one surface (1.0 when not listed)."""
    return SURFACE_MULTIPLIER[surface].get(load_type, 1.0)


def serves_of(activity: ParsedActivity) -> int:
    """Reported serves of one activity (section 9.1); 0 for anything that does not count serves.

    Serve practice: its `count` whatever the `count_unit` (count is the entry's base unit).
    Match: its `count` only when the normalised `count_unit` is `serve` or `serves`. The count is
    reported, not derived, so it does not depend on the activity being mapped.
    """
    if activity.count is None or activity.canonical_id not in SERVE_ACTIVITY_IDS:
        return 0
    if activity.canonical_id == SERVE_PRACTICE_ID:
        return activity.count
    unit = normalize_alias(activity.count_unit) if activity.count_unit is not None else ""
    return activity.count if unit in SERVE_COUNT_UNITS else 0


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
    """Estimate body-region x load-type exposure for every mapped activity of a session.

    Pure and deterministic: the same session and knowledge base always give the same result.
    Unmapped activities are reported, never silently dropped, each with a human `reason` and a
    stable `reason_code` (`no_match`, `unknown_id`, `missing_quantity`; LOAD_MODEL.md 6.11).
    `activity_factors` records the numbers used for each mapped activity so the UI can show
    "How was this calculated?".
    """
    contributions: dict[tuple[str, str], list[tuple[Contribution, float]]] = defaultdict(list)
    unmapped: list[UnmappedActivity] = []
    factors: list[ActivityFactors] = []
    serve_count = 0
    serve_weighted_conf = 0.0
    serve_sources: list[Source] = []

    for index, activity in enumerate(session.activities):
        serves = serves_of(activity)
        if serves > 0:
            serve_count += serves
            serve_weighted_conf += serves * activity.confidence
            serve_sources.append(activity.source)
        if activity.canonical_id is None:
            unmapped.append(
                UnmappedActivity(
                    activity_index=index,
                    name_raw=activity.name_raw,
                    reason="no confident knowledge-base match",
                    reason_code="no_match",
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
                    reason_code="unknown_id",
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
                    reason_code="missing_quantity",
                )
            )
            continue

        intensity, defaulted = _resolve_intensity(activity, session.session_rpe)
        multiplier = INTENSITY_MULTIPLIER[intensity]
        mapping_factor = MAPPING_CONFIDENCE_FACTOR[definition.mapping_confidence]
        scaled = base * multiplier * definition.unit_scale
        confidence = activity.confidence * mapping_factor
        if defaulted:
            confidence *= DEFAULTED_INTENSITY_PENALTY
        is_tennis = definition.sport is Sport.TENNIS
        surface = session.surface if is_tennis else None
        load_types = sorted({lt for weights in definition.regions.values() for lt in weights})
        multipliers = (
            {lt: surface_multiplier(surface, lt) for lt in load_types}
            if surface is not None
            else None
        )
        factors.append(
            ActivityFactors(
                activity_index=index,
                canonical_id=definition.id,
                base_unit=definition.base_unit,
                base_units=base,
                intensity=intensity,
                intensity_defaulted=defaulted,
                intensity_multiplier=multiplier,
                unit_scale=definition.unit_scale,
                mapping_confidence=definition.mapping_confidence,
                mapping_factor=mapping_factor,
                scaled_units=scaled,
                confidence=confidence,
                surface=surface,
                surface_multipliers=multipliers,
                dominant_side_share=definition.dominant_side_share if is_tennis else None,
            )
        )

        for region_id, weights in definition.regions.items():
            for load_type, weight in weights.items():
                factor = 1.0 if multipliers is None else multipliers[load_type]
                value = scaled * factor * weight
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
        activity_factors=factors,
        serve_count=serve_count,
        serve_confidence=serve_weighted_conf / serve_count if serve_count > 0 else None,
        serve_source=(
            max(serve_sources, key=SOURCE_CERTAINTY_ORDER.index) if serve_sources else None
        ),
    )
