"""Regional exposure: ParsedSession + knowledge base -> body region x load type estimates.

exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight
See docs/LOAD_MODEL.md sections 4 (regional exposure), 7 (surface modifier), 8.2 (dominant side
share factor) and 9.1 (serve count). Values are relative AU, not forces.
"""

from collections import defaultdict
from collections.abc import Mapping

from app.knowledge.models import (
    ActivityDefinition,
    KnowledgeBase,
    MappingConfidence,
    normalize_alias,
)
from app.load_engine.aggregate import SOURCE_CERTAINTY_ORDER
from app.load_engine.ai_profile import (
    ANCHOR_BOUND,
    LEVEL_WEIGHT,
    MAX_LEVEL,
    cell_confidence,
    level_value,
    rank_regions,
    scaled_units,
)
from app.schemas.ai_estimate import (
    AiActivityEstimate,
    AiAdjustedCell,
    AiAdjustment,
    AiLevel,
    AttachedAiProfile,
    BaseUnit,
    UnmatchedAiState,
)
from app.schemas.common import Intensity, Source, Sport, Surface
from app.schemas.load import (
    ActivityFactors,
    Contribution,
    RegionalLoadResult,
    RegionExposure,
    UnmappedActivity,
)
from app.schemas.parsed_session import ParsedActivity, ParsedSession

# how much harder or easier effort counts. moderate is the baseline at 1.0
INTENSITY_MULTIPLIER: dict[Intensity, float] = {
    Intensity.VERY_LOW: 0.5,
    Intensity.LOW: 0.75,
    Intensity.MODERATE: 1.0,
    Intensity.HIGH: 1.3,
    Intensity.VERY_HIGH: 1.6,
}

# how much I trust the knowledge base entry for the activity
MAPPING_CONFIDENCE_FACTOR: dict[MappingConfidence, float] = {
    MappingConfidence.LOW: 0.5,
    MappingConfidence.MODERATE: 0.75,
    MappingConfidence.HIGH: 0.9,
}

# if nobody told me the effort and I had to assume moderate, confidence drops by 20%
DEFAULTED_INTENSITY_PENALTY = 0.8

# only clay and grass change anything (10% less impact). the evidence for everything else was too
# weak, so it stays at 1.0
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
    # not in the table means no change
    return SURFACE_MULTIPLIER[surface].get(load_type, 1.0)


def serves_of(activity: ParsedActivity) -> int:
    """Reported serves of one activity (section 9.1); 0 for anything that does not count serves.

    Serve practice: its `count` whatever the `count_unit` (count is the entry's base unit).
    Match: its `count` only when the normalised `count_unit` is `serve` or `serves`. The count is
    reported, not derived, so it does not depend on the activity being mapped.
    """
    # not a serving activity, or no count given
    if activity.count is None or activity.canonical_id not in SERVE_ACTIVITY_IDS:
        return 0
    # serve practice: the count is the serves
    if activity.canonical_id == SERVE_PRACTICE_ID:
        return activity.count
    # a match: only if they actually said serves. a count on a match could be games or anything
    unit = normalize_alias(activity.count_unit) if activity.count_unit is not None else ""
    return activity.count if unit in SERVE_COUNT_UNITS else 0


def intensity_from_rpe(rpe: float) -> Intensity:
    """Map CR-10 RPE to an intensity band: <=2 very_low, <=4 low, <=6 moderate, <=8 high."""
    # effort 0 to 10 into five bands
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
    # most specific wins: what they said about this activity, then its own effort, then the
    # session's effort
    if activity.intensity is not None:
        return activity.intensity, False
    if activity.rpe is not None:
        return intensity_from_rpe(activity.rpe), False
    if session_rpe is not None:
        return intensity_from_rpe(session_rpe), False
    # nothing at all, so assume moderate and flag it (True) so the confidence gets cut later
    return Intensity.MODERATE, True


def base_units_for(activity: ParsedActivity, base_unit: BaseUnit) -> float | None:
    """The activity's quantity in one base unit: minutes, sets x reps, sets, or count; None
    when the athlete did not state it. Nothing is ever invented (D7).

    `sets` (engine 0.8.0, docs/LOAD_MODEL.md section 4) needs only the number of sets: reps
    and kilograms are not part of the estimate."""
    # the amount in whatever unit this activity is measured in. if they didn't say it, it's None. I
    # never make a number up
    if base_unit == "minutes":
        return activity.duration_min
    if base_unit == "sets":
        return float(activity.sets) if activity.sets is not None else None
    if base_unit == "reps":
        # sets x reps needs both
        if activity.sets is not None and activity.reps is not None:
            return float(activity.sets * activity.reps)
        return None
    # anything else is a count (serves, jumps, ...)
    return float(activity.count) if activity.count is not None else None


def _base_units(activity: ParsedActivity, definition: ActivityDefinition) -> float | None:
    return base_units_for(activity, definition.base_unit)


def stated_base_unit(activity: ParsedActivity) -> BaseUnit | None:
    """The base unit an activity without a knowledge-base entry is measured in: minutes when
    stated, else sets x reps, else a count; None when the athlete stated no quantity. `sets`
    (engine 0.8.0) is never chosen here: a stored activity always states sets and reps
    together, so an activity outside the table keeps `reps` as before; `sets` is the unit of
    the knowledge base's strength entries."""
    # for an activity that isn't in my table: try minutes first, then sets x reps, then a count
    units: tuple[BaseUnit, ...] = ("minutes", "reps", "count")
    for unit in units:
        if base_units_for(activity, unit) is not None:
            return unit
    return None


def resolve_intensity(
    activity: ParsedActivity, session_rpe: float | None
) -> tuple[Intensity, bool]:
    """Public name of the intensity rule (activity intensity > activity RPE > session RPE >
    moderate, marked defaulted), for the estimator's request builder."""
    return _resolve_intensity(activity, session_rpe)


def _ai_estimate(
    index: int,
    activity: ParsedActivity,
    session_rpe: float | None,
    attached: AttachedAiProfile,
    base: float,
) -> tuple[AiActivityEstimate, list[tuple[str, str, Contribution, float]]]:
    """One activity's exposure from a stored AI profile, computed exactly as for a
    knowledge-base entry with weight = level / 5 (docs/LOAD_MODEL.md section 14.7). No surface
    modifier and no dominant-side share: a profile carries neither."""
    profile = attached.profile
    # same intensity rule as for the table activities
    intensity, defaulted = _resolve_intensity(activity, session_rpe)
    multiplier = INTENSITY_MULTIPLIER[intensity]
    # amount x intensity x unit scale
    scaled = scaled_units(base, multiplier, profile.unit_scale)
    levels: list[AiLevel] = []
    rows: list[tuple[str, str, Contribution, float]] = []
    region_totals: dict[str, float] = defaultdict(float)
    for cell in profile.cells:
        # a level from 0 to 5 works like a weight of level / 5
        value = level_value(scaled, cell.level)
        confidence = cell_confidence(
            cell.rule,
            attached.profile_confidence,
            activity.confidence,
            intensity_defaulted=defaulted,
            defaulted_penalty=DEFAULTED_INTENSITY_PENALTY,
        )
        levels.append(
            AiLevel(
                region_id=cell.region_id,
                load_type=cell.load_type,
                level=cell.level,
                weight=LEVEL_WEIGHT[cell.level],
                rule=cell.rule,
                value=value,
                confidence=confidence,
            )
        )
        region_totals[cell.region_id] += value
        # only keep cells that actually add something
        if value > 0:
            rows.append(
                (
                    cell.region_id,
                    cell.load_type,
                    Contribution(
                        activity_index=index,
                        canonical_id=attached.profile_ref,
                        value=value,
                        provenance="ai",
                    ),
                    confidence,
                )
            )
    total = sum(level.value for level in levels)
    # overall confidence is weighted by value. if everything is 0 I go with the lowest one to be
    # safe
    overall = (
        sum(level.value * level.confidence for level in levels) / total
        if total > 0
        else min((level.confidence for level in levels), default=0.0)
    )
    estimate = AiActivityEstimate(
        activity_index=index,
        profile_ref=attached.profile_ref,
        confidence=overall,
        base_unit=profile.base_unit,
        base_units=base,
        intensity=intensity,
        intensity_defaulted=defaulted,
        intensity_multiplier=multiplier,
        unit_scale_class=profile.unit_scale_class,
        unit_scale=profile.unit_scale,
        scaled_units=scaled,
        anchor_id=profile.anchor_id,
        anchor_fit=profile.anchor_fit,
        levels=levels,
        ranked_regions=rank_regions(region_totals),
        structure_emphasis=dict(profile.structure_emphasis),
        model=attached.model,
        rulebook_version=attached.rulebook_version,
        prompt_version=attached.prompt_version,
        schema_version=attached.schema_version,
        sample_count=attached.sample_count,
        agreement=attached.agreement,
        arithmetic_mismatches=attached.arithmetic_mismatches,
        clamps=attached.clamps,
    )
    return estimate, rows


def _table_adjustment(
    definition: ActivityDefinition, attached: AttachedAiProfile
) -> tuple[dict[str, dict[str, float]], AiAdjustment] | None:
    """The weights of a table activity after a stored AI profile is applied (policy `always`,
    docs/LOAD_MODEL.md section 14.16), with the record of what moved; None when the profile is
    not about this entry.

    Per cell of the entry or the profile: the table's level is weight x 5; the profile's level
    is used when it is within the `exact` bound of it (the checks already enforce that; a cell
    outside it keeps the table's weight); a cell the profile leaves out counts as level 0. A
    cell that does not move keeps the table's own weight, so a profile that confirms the table
    changes no number.
    """
    profile = attached.profile
    # the profile has to be about exactly this entry, otherwise I leave the table alone
    if (
        profile.anchor_id != definition.id
        or profile.anchor_fit != "exact"
        or profile.base_unit != definition.base_unit
    ):
        return None
    bound = ANCHOR_BOUND["exact"] or 0
    levels = {(cell.region_id, cell.load_type): cell.level for cell in profile.cells}
    table = {
        (region_id, load_type): weight
        for region_id, weights in definition.regions.items()
        for load_type, weight in weights.items()
    }
    weights: dict[str, dict[str, float]] = {}
    changed: list[AiAdjustedCell] = []
    # go through every cell that either the table or the profile mentions
    for cell in sorted(set(table) | set(levels)):
        table_weight = table.get(cell, 0.0)
        # the table's weight turned back into a 0 to 5 level
        table_level = round(table_weight * MAX_LEVEL)
        level = levels.get(cell, 0)
        # the AI can move a level by one at most. further than that and the table wins
        if abs(level - table_level) > bound:
            level = table_level
        # if nothing moved I keep the table's exact weight, so a profile that agrees changes no
        # number
        weight = table_weight if level == table_level else LEVEL_WEIGHT[level]
        if level != table_level:
            changed.append(
                AiAdjustedCell(
                    region_id=cell[0], load_type=cell[1], table_level=table_level, level=level
                )
            )
        if weight > 0:
            weights.setdefault(cell[0], {})[cell[1]] = weight
    adjustment = AiAdjustment(
        profile_ref=attached.profile_ref,
        changed=changed,
        model=attached.model,
        rulebook_version=attached.rulebook_version,
        prompt_version=attached.prompt_version,
        schema_version=attached.schema_version,
        sample_count=attached.sample_count,
        agreement=attached.agreement,
        clamps=attached.clamps,
    )
    return weights, adjustment


def compute_regional_exposure(
    session: ParsedSession,
    kb: KnowledgeBase,
    *,
    ai_profiles: Mapping[int, AttachedAiProfile] | None = None,
    ai_states: Mapping[int, UnmatchedAiState] | None = None,
) -> RegionalLoadResult:
    """Estimate body-region x load-type exposure for every mapped activity of a session.

    `ai_profiles` (activity index -> stored AI profile; ADR 0003) lets an activity the knowledge
    base does not know (`no_match`, `unknown_id`) contribute through its profile, alongside the
    table-derived exposures; its contributions carry `provenance` `ai` and the activity is
    listed in `ai_estimates` instead of `unmapped`. `ai_states` marks the remaining unmatched
    activities as pending or not estimated. Without either the result is what it always was.
    A profile attached to an activity the knowledge base knows (policy `always`) moves that
    entry's levels by at most one (`_table_adjustment`); the activity stays a table activity.

    Pure and deterministic: the same session and knowledge base always give the same result.
    Unmapped activities are reported, never silently dropped, each with a human `reason` and a
    stable `reason_code` (`no_match`, `unknown_id`, `missing_quantity`; LOAD_MODEL.md 6.11).
    `activity_factors` records the numbers used for each mapped activity so the UI can show
    "How was this calculated?".
    """
    # (body part, load type) -> all the pieces that add into it, each with its confidence
    contributions: dict[tuple[str, str], list[tuple[Contribution, float]]] = defaultdict(list)
    unmapped: list[UnmappedActivity] = []
    factors: list[ActivityFactors] = []
    ai_estimates: list[AiActivityEstimate] = []
    profiles = ai_profiles or {}
    states = ai_states or {}

    def unmatched(index: int, activity: ParsedActivity, reason: str, code: str) -> None:
        """An activity the table does not know: through its AI profile when one is attached
        and the athlete stated its base quantity, else unmapped with its AI state."""
        attached = profiles.get(index)
        state = states.get(index)
        if attached is not None:
            # there's a profile, but I still need the athlete's amount to use it
            base = base_units_for(activity, attached.profile.base_unit)
            if base is not None:
                estimate, rows = _ai_estimate(index, activity, session.session_rpe, attached, base)
                ai_estimates.append(estimate)
                for region_id, load_type, contribution, confidence in rows:
                    contributions[(region_id, load_type)].append((contribution, confidence))
                return
            # a profile but no amount, so it can't be estimated
            state = UnmatchedAiState(ai_state="not_estimated", ai_reason_code="missing_quantity")
        # nothing I can do with it, so it goes on the "not included" list. it's never dropped
        # silently
        unmapped.append(
            UnmappedActivity.model_validate(
                {
                    "activity_index": index,
                    "name_raw": activity.name_raw,
                    "reason": reason,
                    "reason_code": code,
                    "ai_state": state.ai_state if state is not None else None,
                    "ai_reason_code": state.ai_reason_code if state is not None else None,
                }
            )
        )

    serve_count = 0
    serve_weighted_conf = 0.0
    serve_sources: list[Source] = []

    for index, activity in enumerate(session.activities):
        # count serves first. this works even if the activity didn't match anything
        serves = serves_of(activity)
        if serves > 0:
            serve_count += serves
            serve_weighted_conf += serves * activity.confidence
            serve_sources.append(activity.source)
        # the parser couldn't match it to the knowledge base
        if activity.canonical_id is None:
            unmatched(index, activity, "no confident knowledge-base match", "no_match")
            continue
        definition = kb.activities.get(activity.canonical_id)
        # it has an id but my knowledge base doesn't have it (could be an old id)
        if definition is None:
            unmatched(
                index, activity, f"unknown canonical_id '{activity.canonical_id}'", "unknown_id"
            )
            continue
        base = _base_units(activity, definition)
        # I know the activity but they didn't say how much, so I can't count it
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

        # from here it's the actual math for this activity
        intensity, defaulted = _resolve_intensity(activity, session.session_rpe)
        multiplier = INTENSITY_MULTIPLIER[intensity]
        mapping_factor = MAPPING_CONFIDENCE_FACTOR[definition.mapping_confidence]
        # e.g. 60 serves x 1.3 x 0.15 = 11.7
        scaled = base * multiplier * definition.unit_scale
        # confidence = how sure the parser was x how good the knowledge base match is
        confidence = activity.confidence * mapping_factor
        if defaulted:
            confidence *= DEFAULTED_INTENSITY_PENALTY
        # Policy `always`: a stored AI profile about this entry may move levels by one. The
        # dose, unit scale, surface modifier and dominant-side share stay the table's. When it
        # moved anything, the profile's own confidence factor applies to the activity.
        region_weights = definition.regions
        adjustment: AiAdjustment | None = None
        attached = profiles.get(index)
        adjusted = _table_adjustment(definition, attached) if attached is not None else None
        if adjusted is not None and attached is not None:
            region_weights, adjustment = adjusted
            if adjustment.changed:
                confidence *= attached.profile_confidence
        # the surface only matters for tennis activities
        is_tennis = definition.sport is Sport.TENNIS
        surface = session.surface if is_tennis else None
        load_types = sorted({lt for weights in region_weights.values() for lt in weights})
        multipliers = (
            {lt: surface_multiplier(surface, lt) for lt in load_types}
            if surface is not None
            else None
        )
        # save every number I used. this is what the "How was this calculated?" panel shows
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
                ai_adjustment=adjustment,
            )
        )

        # one value per body part and load type: scaled amount x surface x weight
        for region_id, weights in region_weights.items():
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

    # add the pieces up per (body part, load type)
    exposures: list[RegionExposure] = []
    region_totals: dict[str, float] = defaultdict(float)
    for (region_id, load_type), items in sorted(contributions.items()):
        total = sum(c.value for c, _ in items)
        # confidence is the average weighted by value, so a big contribution counts more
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
        ai_estimates=ai_estimates,
        serve_count=serve_count,
        serve_confidence=serve_weighted_conf / serve_count if serve_count > 0 else None,
        serve_source=(
            max(serve_sources, key=SOURCE_CERTAINTY_ORDER.index) if serve_sources else None
        ),
    )
