"""AI activity profiles: the checks, the merge and the arithmetic. Pure and deterministic.

See docs/LOAD_MODEL.md section 14 and ADR 0003. An AI model answers, for one activity the
knowledge base does not know, with anchored involvement levels and its own numbers. Nothing in
this module talks to a model: it receives the answers as data (`EstimatorSample`) and

1. checks each one (`check_sample`): ids against the loaded knowledge base, ranges, the bound
   around the nearest table activity, the dose the model says it used against the dose that was
   sent, the model's own numbers against the numbers recomputed from its own stated inputs
   (2% tolerance), its ranking against the recomputed ranking;
2. combines them (`combine_samples`): the median level per cell, with the agreement between
   samples as the disagreement measure;
3. computes confidence in code (`profile_confidence`, `cell_confidence`); the model is never
   asked how confident it is;
4. computes every stored number (`profile_values`) with the formula of section 4, treating the
   profile exactly like a knowledge-base entry.

The same samples always give the same profile, and the same profile and dose the same floats.
Every constant below is set by us and not validated, unless its docstring says otherwise.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from statistics import median_low

from app.knowledge.models import STRUCTURE_EMPHASIS_FACTORS, KnowledgeBase
from app.schemas.ai_estimate import (
    NO_ANCHOR,
    AiActivityProfile,
    AiRankedRegion,
    AnchorFit,
    BaseUnit,
    CheckEvent,
    EstimatorSample,
    LevelRule,
    ProfileCell,
    SampleAgreement,
    UnitScaleClass,
)
from app.schemas.common import Intensity

RULEBOOK_VERSION = "0.3.0"
"""Version of the rules in this module and in docs/LOAD_MODEL.md section 14. Bump it whenever
a level anchor, a constant, a check or the combination rule changes: stored profiles are keyed
on it and stored estimates with AI parts become stale."""

MAX_LEVEL = 5
# levels 0 to 5 become weights 0, 0.2, ... 1.0
LEVEL_WEIGHT: dict[int, float] = {level: level / MAX_LEVEL for level in range(MAX_LEVEL + 1)}
"""Level -> weight: 0, 0.2, 0.4, 0.6, 0.8, 1.0, the knowledge base's own weight steps (D4)."""

EMPHASIS_VALUES: tuple[float, ...] = (0.5, 1.0, 1.5, 2.0)
"""Allowed structure emphasis factors (D3): the knowledge base's {0.5, 1.5, 2.0} plus the
neutral 1.0, which is not stored."""
NEUTRAL_EMPHASIS = 1.0

UNIT_SCALE_ORDER: tuple[UnitScaleClass, ...] = ("very_low", "low", "standard", "high")
UNIT_SCALE: dict[BaseUnit, dict[UnitScaleClass, float]] = {
    "minutes": {"very_low": 0.3, "low": 0.6, "standard": 1.0, "high": 1.2},
    "reps": {"very_low": 0.1, "low": 0.2, "standard": 0.3, "high": 0.5},
    "sets": {"very_low": 1.0, "low": 2.0, "standard": 3.0, "high": 5.0},
    "count": {"very_low": 0.1, "low": 0.15, "standard": 0.3, "high": 0.6},
}
"""Base unit -> class -> unit scale. The values are picked from the range the knowledge base's
80 entries already use for that base unit (minutes 0.2 to 1.3, count 0.1 to 0.6; reps 0.1 to
0.5 until KB 0.7.0 moved the strength entries to sets), so an AI profile stays on the table's
scale. `sets` (rulebook 0.3.0) is the `reps` row x 10, exactly as the knowledge base's strength
entries were converted (a set of ten is unchanged), covering their 1.0 to 5.0."""

EVIDENCE_CONFIDENCE: dict[LevelRule, float] = {
    "published_exact": 0.6,
    "analogy": 0.4,
    "resistance_rule": 0.3,
    "expert": 0.3,
}
"""Evidence level of the rule behind a level (section 14.8; proposal section 3.9). The 0.8
level (a published per-action load with a stated count) does not occur for an activity the
table lacks."""
UNVERIFIED_EVIDENCE_CAP = EVIDENCE_CONFIDENCE["analogy"]
"""A program cannot verify that published data exist for an exercise the table does not hold,
so under policy `unmatched` no cell counts for more than the analogy level."""

FIT_FACTOR: dict[AnchorFit, float] = {"exact": 0.9, "close": 0.75, "none": 0.5}
"""How well the nearest table activity fits (in line with `MAPPING_CONFIDENCE_FACTOR`)."""
ANCHOR_BOUND: dict[AnchorFit, int | None] = {"exact": 1, "close": 2, "none": None}
"""Largest distance, in levels, a cell may sit from the reference activity's own level."""

ARITHMETIC_TOLERANCE = 0.02
"""Relative tolerance between the model's own number and the recomputed one (D1)."""
EXTRA_SAMPLE_RANGE = 2
"""A cell whose levels differ by this much between samples triggers extra samples (D5)."""
AGREEMENT_FLOOR = 0.6
"""Agreement factor when no cell has the same level in every sample; 1.0 when all do."""
EXTRA_SAMPLES_PENALTY = 0.8
CLAMP_PENALTY = 0.8
CLAMP_PENALTY_FLOOR = 0.2
MAX_DROPPED_ROWS = 2
"""More unknown or misplaced rows than this fails a sample."""
MAX_REGIONS_AT_LEVEL_2 = 14
"""More regions than this at level 2 or above is not a description of one activity."""
RANK_TIE_PCT = 10
"""Regions within this share of a group's top value share its rank (proposal section 3.8)."""
RANKED_TOP = 5

Cell = tuple[str, str]
"""(region_id, load_type)."""


# --- arithmetic --------------------------------------------------------------------------------


def unit_scale_of(base_unit: BaseUnit, unit_scale_class: UnitScaleClass) -> float:
    return UNIT_SCALE[base_unit][unit_scale_class]


def scaled_units(base_units: float, intensity_multiplier: float, unit_scale: float) -> float:
    """base_units x intensity_multiplier x unit_scale, as for a knowledge-base entry."""
    return base_units * intensity_multiplier * unit_scale


def level_value(scaled: float, level: int) -> float:
    """One cell's exposure: scaled units x the level's weight (section 4 with weight = level/5)."""
    return scaled * LEVEL_WEIGHT[level]


def profile_values(
    profile: AiActivityProfile, base_units: float, intensity_multiplier: float
) -> dict[Cell, float]:
    """Every cell's exposure for one dose, in the profile's cell order."""
    scaled = scaled_units(base_units, intensity_multiplier, profile.unit_scale)
    return {
        (cell.region_id, cell.load_type): level_value(scaled, cell.level) for cell in profile.cells
    }


def rank_regions(region_totals: Mapping[str, float]) -> list[AiRankedRegion]:
    """Regions by value, largest first then by id; a region joins the current rank group when
    `100 x value >= (100 - RANK_TIE_PCT) x the group's top value`. Regions at 0 are not ranked."""
    ordered = sorted(
        ((region, value) for region, value in region_totals.items() if value > 0),
        key=lambda item: (-item[1], item[0]),
    )
    ranked: list[AiRankedRegion] = []
    rank = 0
    group_top = 0.0
    for position, (region, value) in enumerate(ordered, start=1):
        # start a new rank group when this one is more than 10% under the group's top value
        if rank == 0 or 100 * value < (100 - RANK_TIE_PCT) * group_top:
            rank = position
            group_top = value
        ranked.append(AiRankedRegion(region_id=region, value=value, rank=rank))
    return ranked


def region_totals_of(values: Mapping[Cell, float]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for (region, _), value in values.items():
        totals[region] = totals.get(region, 0.0) + value
    return totals


# --- checks on one sample ----------------------------------------------------------------------


@dataclass(frozen=True)
class ExpectedDose:
    """The dose the program sent for the activity: what the model's stated inputs must equal."""

    base_unit: BaseUnit
    base_units: float
    intensity: Intensity
    intensity_multiplier: float


@dataclass(frozen=True)
class CheckedSample:
    """One sample after the checks. `valid` false means it takes no part in the merge."""

    index: int
    valid: bool
    failure: str | None = None
    cannot_estimate: bool = False
    cells: dict[Cell, tuple[int, LevelRule]] = field(default_factory=dict)
    emphasis: dict[str, float] = field(default_factory=dict)
    unit_scale_class: UnitScaleClass = "standard"
    anchor_id: str | None = None
    anchor_fit: AnchorFit = "none"
    events: tuple[CheckEvent, ...] = ()
    clamps: int = 0
    arithmetic_mismatches: int = 0


def anchor_levels(kb: KnowledgeBase, anchor_id: str | None) -> dict[Cell, int]:
    """The reference activity's own weights as levels (weight x 5, rounded)."""
    definition = kb.activities.get(anchor_id) if anchor_id is not None else None
    if definition is None:
        return {}
    return {
        (region, load_type): round(weight * MAX_LEVEL)
        for region, weights in definition.regions.items()
        for load_type, weight in weights.items()
    }


def _nearest_emphasis(value: float) -> float:
    # snap to the closest allowed value, ties go to the smaller one
    return min(EMPHASIS_VALUES, key=lambda allowed: (abs(allowed - value), allowed))


def check_sample(
    sample: EstimatorSample,
    kb: KnowledgeBase,
    dose: ExpectedDose,
    *,
    index: int = 0,
    required_anchor: str | None = None,
) -> CheckedSample:
    """Run every check of section 14.6 on one raw sample.

    Unknown ids are dropped (more than `MAX_DROPPED_ROWS` fails the sample), out-of-range values
    are clamped, cells are pulled inside the bound around the reference activity, and every
    mismatch is recorded as an event. The model's own numbers are compared with the numbers
    recomputed from the model's own stated inputs and levels; they are never kept.

    `required_anchor` (policy `always`, section 14.16): the activity is this knowledge-base
    entry. The reference activity is then that entry with fit `exact` whatever the model
    answered (a different answer is recorded), so no cell is more than one level from the
    table, and a refusal is not accepted: the sample is invalid.
    """
    events: list[CheckEvent] = []
    clamps = 0
    dropped = 0

    def event(check: str, code: str, **extra: object) -> None:
        events.append(CheckEvent.model_validate({"sample": index, "check": check, "code": code}
                                                | extra))  # fmt: skip

    # forced = this is an activity I already have in the table
    forced = required_anchor is not None and required_anchor in kb.activities
    # the AI said it can't estimate this. fine for an unknown activity, not ok for one I already
    # know
    if sample.cannot_estimate:
        if forced:
            event("anchor", "refused_table_activity")
            return CheckedSample(
                index=index, valid=False, failure="refused_table_activity", events=tuple(events)
            )
        return CheckedSample(index=index, valid=True, cannot_estimate=True)

    # Reference activity.
    anchor_id: str | None = sample.anchor_id.strip().lower()
    fit: AnchorFit = sample.anchor_fit
    # clean up whatever the AI answered for the reference activity
    if anchor_id == NO_ANCHOR or anchor_id == "":
        anchor_id = None
    if anchor_id is not None and anchor_id not in kb.activities:
        event("anchor", "unknown_anchor")
        anchor_id = None
    if anchor_id is None and fit != "none":
        event("anchor", "fit_without_anchor")
        fit = "none"
    if anchor_id is not None and fit == "none":
        anchor_id = None
    if forced:
        if anchor_id != required_anchor or fit != "exact":
            event("anchor", "anchor_forced")
        anchor_id, fit = required_anchor, "exact"

    # Levels: ids, ranges, duplicates (the highest level wins, recorded).
    cells: dict[Cell, tuple[int, LevelRule]] = {}
    for row in sample.regions:
        # tidy the ids and drop anything the knowledge base doesn't have
        region, load_type = row.region_id.strip().lower(), row.load_type.strip().lower()
        if region not in kb.body_regions or load_type not in kb.load_types:
            dropped += 1
            event("ids", "unknown_cell")
            continue
        level = row.level
        # a level outside 0 to 5 gets pulled back in and counted as a clamp
        if level < 0 or level > MAX_LEVEL:
            clamped = min(max(level, 0), MAX_LEVEL)
            event("range", "level_clamped", region_id=region, load_type=load_type,
                  expected=float(clamped), got=float(level))  # fmt: skip
            level = clamped
            clamps += 1
        rule = row.rule
        if (region, load_type) in cells:
            event("ids", "duplicate_cell", region_id=region, load_type=load_type)
            # The highest level wins, with the rule of the row that gave it.
            earlier_level, earlier_rule = cells[(region, load_type)]
            if earlier_level >= level:
                level, rule = earlier_level, earlier_rule
        cells[(region, load_type)] = (level, rule)

    # Bound around the reference activity (every cell either side names).
    bound = ANCHOR_BOUND[fit]
    # keep every level within the allowed distance of the reference activity
    if bound is not None:
        reference = anchor_levels(kb, anchor_id)
        for cell in sorted(set(reference) | set(cells)):
            level, rule = cells.get(cell, (0, "analogy"))
            target = reference.get(cell, 0)
            bounded = min(max(level, target - bound), target + bound)
            if bounded != level:
                event("anchor_bound", "level_bounded", region_id=cell[0], load_type=cell[1],
                      expected=float(bounded), got=float(level))  # fmt: skip
                clamps += 1
                cells[cell] = (bounded, rule)

    # Structures: known id, in a region that has a level above 0, emphasis from the fixed set.
    involved = {region for (region, _), (level, _) in cells.items() if level > 0}
    emphasis: dict[str, float] = {}
    for item in sample.structures:
        structure_id = item.structure_id.strip().lower()
        structure = kb.structures.get(structure_id)
        if structure is None:
            dropped += 1
            event("ids", "unknown_structure")
            continue
        if structure.region not in involved:
            dropped += 1
            event("ids", "structure_region_not_involved", structure_id=structure_id)
            continue
        value = item.emphasis
        if value not in EMPHASIS_VALUES:
            snapped = _nearest_emphasis(value)
            event("range", "emphasis_clamped", structure_id=structure_id, expected=snapped,
                  got=value)  # fmt: skip
            value = snapped
            clamps += 1
        emphasis[structure_id] = value

    # too much junk in this answer, throw the whole sample out
    if dropped > MAX_DROPPED_ROWS:
        return CheckedSample(index=index, valid=False, failure="too_many_unknown_ids",
                             events=tuple(events))  # fmt: skip

    # Plausibility.
    if not involved:
        event("plausibility", "no_region")
        return CheckedSample(index=index, valid=False, failure="no_region", events=tuple(events))
    busy = {region for (region, _), (level, _) in cells.items() if level >= 2}
    # A table activity is bounded by its own entry, which may be broader than the limit.
    if not forced and len(busy) > MAX_REGIONS_AT_LEVEL_2:
        event("plausibility", "too_many_regions")
        return CheckedSample(index=index, valid=False, failure="too_many_regions",
                             events=tuple(events))  # fmt: skip

    # Dose: the stated inputs must be the dose that was sent. The program's dose wins.
    stated = sample.stated_inputs
    # the dose I sent is the one that counts. if the AI repeats it wrong I just write that down
    if stated.base_unit != dose.base_unit:
        event("dose", "base_unit_mismatch")
    if abs(stated.base_units - dose.base_units) > 1e-9:
        event("dose", "base_units_mismatch", expected=dose.base_units, got=stated.base_units)
    if stated.intensity != dose.intensity:
        event("dose", "intensity_mismatch")

    # Arithmetic: the model's numbers against the same formula applied to its own inputs.
    mismatches = 0
    # redo the AI's math with its own inputs and see if its numbers match mine
    stated_scale = UNIT_SCALE[stated.base_unit][stated.unit_scale_class]
    stated_scaled = scaled_units(stated.base_units, _INTENSITY_MULTIPLIER[stated.intensity],
                                 stated_scale)  # fmt: skip
    raw_levels: dict[Cell, int] = {}

    def known(key: Cell) -> bool:
        # Rows with an unknown id were dropped above; they never reach an event, so no
        # model-written string is stored as an id.
        return key[0] in kb.body_regions and key[1] in kb.load_types

    for row in sample.regions:
        key = (row.region_id.strip().lower(), row.load_type.strip().lower())
        if known(key):
            raw_levels[key] = max(raw_levels.get(key, 0), min(max(row.level, 0), MAX_LEVEL))
    claimed: dict[Cell, float] = {}
    for model_value in sample.model_values:
        key = (model_value.region_id.strip().lower(), model_value.load_type.strip().lower())
        if known(key):
            claimed[key] = model_value.value
    for key in sorted(set(raw_levels) | set(claimed)):
        expected = level_value(stated_scaled, raw_levels.get(key, 0))
        got = claimed.get(key)
        if got is None:
            if expected > 0:
                mismatches += 1
                event("arithmetic", "value_missing", region_id=key[0], load_type=key[1],
                      expected=expected)  # fmt: skip
            continue
        # more than 2% off counts as a mismatch
        if abs(got - expected) > ARITHMETIC_TOLERANCE * max(abs(expected), 1e-9):
            mismatches += 1
            event("arithmetic", "value_mismatch", region_id=key[0], load_type=key[1],
                  expected=expected, got=got)  # fmt: skip

    # Ranking: the model's top regions against the recomputed top regions, as sets.
    totals = region_totals_of(
        {key: level_value(stated_scaled, level) for key, level in raw_levels.items()}
    )
    # does its top 5 match the top 5 I get?
    computed_top = {item.region_id for item in rank_regions(totals)[:RANKED_TOP]}
    stated_top = {region.strip().lower() for region in sample.ranked_regions[:RANKED_TOP]}
    stated_top &= set(kb.body_regions)
    if stated_top != computed_top:
        event("ranking", "top_regions_differ")

    # Evidence: a "published" claim cannot be verified for an activity the table lacks.
    if any(rule == "published_exact" for level, rule in cells.values() if level > 0):
        event("evidence", "published_claim_capped")

    return CheckedSample(
        index=index,
        valid=True,
        cells={cell: value for cell, value in cells.items() if value[0] > 0},
        emphasis={sid: value for sid, value in emphasis.items() if value != NEUTRAL_EMPHASIS},
        unit_scale_class=stated.unit_scale_class,
        anchor_id=anchor_id,
        anchor_fit=fit,
        events=tuple(events),
        clamps=clamps,
        arithmetic_mismatches=mismatches,
    )


_INTENSITY_MULTIPLIER: dict[Intensity, float] = {
    Intensity.VERY_LOW: 0.5,
    Intensity.LOW: 0.75,
    Intensity.MODERATE: 1.0,
    Intensity.HIGH: 1.3,
    Intensity.VERY_HIGH: 1.6,
}
"""Mirror of `regional.INTENSITY_MULTIPLIER` (kept here so this module does not import
`regional`, which imports it); `tests/test_ai_profile.py` asserts the two are equal."""


# --- merge -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class CombinedProfile:
    """The outcome of merging the valid samples of one activity."""

    cannot_estimate: bool
    profile: AiActivityProfile | None
    agreement: SampleAgreement
    clamps: int
    arithmetic_mismatches: int
    events: tuple[CheckEvent, ...]


def sample_agreement(samples: Sequence[CheckedSample]) -> SampleAgreement:
    """Share of cells with one level in every sample, and the largest spread, over the cells any
    sample gave a level above 0 (a sample that omits a cell gives it level 0)."""
    usable = [sample for sample in samples if sample.valid and not sample.cannot_estimate]
    cells = sorted({cell for sample in usable for cell in sample.cells})
    identical = 0
    max_range = 0
    for cell in cells:
        levels = [sample.cells.get(cell, (0, "analogy"))[0] for sample in usable]
        # spread = highest minus lowest level the samples gave this cell
        spread = max(levels) - min(levels)
        max_range = max(max_range, spread)
        identical += spread == 0
    return SampleAgreement(
        samples=max(len(usable), 1),
        cells=len(cells),
        identical_share=identical / len(cells) if cells else 1.0,
        max_range=max_range,
    )


def needs_extra_samples(samples: Sequence[CheckedSample]) -> bool:
    """True when any cell differs by `EXTRA_SAMPLE_RANGE` levels or more between samples, or the
    samples disagree on whether the activity can be estimated at all (D5)."""
    valid = [sample for sample in samples if sample.valid]
    verdicts = {sample.cannot_estimate for sample in valid}
    # the samples don't even agree on whether it can be estimated
    if len(verdicts) > 1:
        return True
    return sample_agreement(valid).max_range >= EXTRA_SAMPLE_RANGE


def _mode[T: str](values: Sequence[T], order: Sequence[T]) -> T:
    """Most common value; ties go to the one that comes first in `order`."""
    counts = Counter(values)
    return min(counts, key=lambda value: (-counts[value], order.index(value)))


# ties go to the weaker claim, so these go from weakest to strongest
_RULE_ORDER: tuple[LevelRule, ...] = ("expert", "resistance_rule", "analogy", "published_exact")
_FIT_ORDER: tuple[AnchorFit, ...] = ("none", "close", "exact")


def combine_samples(
    samples: Sequence[CheckedSample], base_unit: BaseUnit, kb: KnowledgeBase
) -> CombinedProfile:
    """Merge the valid samples into one profile (section 14.5).

    Per cell the level is the median over the samples (the lower middle one for an even count),
    counting 0 for a sample that omits the cell; cells whose median is 0 are dropped. Structure
    emphasis and the unit-scale class are medians too. The reference activity and each cell's
    rule are the most common answer, ties going to the weaker claim. The activity cannot be
    estimated when at least half of the samples say so, or when no cell survives.
    Raises ValueError without a valid sample.
    """
    valid = [sample for sample in samples if sample.valid]
    if not valid:
        raise ValueError("combine_samples needs at least one valid sample")
    events = tuple(event for sample in samples for event in sample.events)
    clamps = sum(sample.clamps for sample in valid)
    mismatches = sum(sample.arithmetic_mismatches for sample in valid)
    agreement = sample_agreement(valid)
    refusals = sum(sample.cannot_estimate for sample in valid)

    def nothing() -> CombinedProfile:
        return CombinedProfile(True, None, agreement, clamps, mismatches, events)

    # half or more refused -> can't estimate
    if 2 * refusals >= len(valid):
        return nothing()
    usable = [sample for sample in valid if not sample.cannot_estimate]

    cells: list[ProfileCell] = []
    region_order = list(kb.body_regions)
    type_order = list(kb.load_types)
    for cell in sorted(
        {cell for sample in usable for cell in sample.cells},
        key=lambda key: (region_order.index(key[0]), type_order.index(key[1])),
    ):
        # the middle level (the lower middle one if there's an even number). a sample that skips the
        # cell counts as 0
        level = median_low([sample.cells.get(cell, (0, "analogy"))[0] for sample in usable])
        if level <= 0:
            continue
        # the rule most samples gave
        rules = [sample.cells[cell][1] for sample in usable if cell in sample.cells]
        cells.append(
            ProfileCell(
                region_id=cell[0],
                load_type=cell[1],
                level=level,
                rule=_mode(rules, _RULE_ORDER),
            )
        )
    # nothing survived
    if not cells:
        return nothing()

    involved = {cell.region_id for cell in cells}
    emphasis: dict[str, float] = {}
    for structure_id in kb.structures:
        if kb.structures[structure_id].region not in involved:
            continue
        if not any(structure_id in sample.emphasis for sample in usable):
            continue
        value = median_low(
            [sample.emphasis.get(structure_id, NEUTRAL_EMPHASIS) for sample in usable]
        )
        if value != NEUTRAL_EMPHASIS:
            emphasis[structure_id] = value

    # unit scale class: also the middle one
    scale_class = UNIT_SCALE_ORDER[
        median_low([UNIT_SCALE_ORDER.index(sample.unit_scale_class) for sample in usable])
    ]
    fit: AnchorFit = _mode([s.anchor_fit for s in usable], _FIT_ORDER)
    anchors = sorted(s.anchor_id for s in usable if s.anchor_id is not None and s.anchor_fit == fit)
    anchor_id = _mode(anchors, anchors) if anchors and fit != "none" else None
    if anchor_id is None:
        fit = "none"

    profile = AiActivityProfile(
        base_unit=base_unit,
        unit_scale_class=scale_class,
        unit_scale=unit_scale_of(base_unit, scale_class),
        anchor_id=anchor_id,
        anchor_fit=fit,
        cells=cells,
        structure_emphasis=emphasis,
    )
    return CombinedProfile(False, profile, agreement, clamps, mismatches, events)


def validate_profile(profile: AiActivityProfile, kb: KnowledgeBase) -> list[str]:
    """Problems that make a stored profile unusable with the loaded knowledge base (empty when
    it is usable): unknown ids, a structure outside the involved regions, an emphasis outside
    the fixed set, a unit scale that is not the rulebook's value for its class, repeated cells."""
    problems: list[str] = []
    seen: set[Cell] = set()
    for cell in profile.cells:
        key = (cell.region_id, cell.load_type)
        if cell.region_id not in kb.body_regions:
            problems.append(f"unknown region '{cell.region_id}'")
        if cell.load_type not in kb.load_types:
            problems.append(f"unknown load type '{cell.load_type}'")
        if key in seen:
            problems.append(f"repeated cell '{cell.region_id}/{cell.load_type}'")
        seen.add(key)
    involved = {cell.region_id for cell in profile.cells}
    for structure_id, value in profile.structure_emphasis.items():
        structure = kb.structures.get(structure_id)
        if structure is None:
            problems.append(f"unknown structure '{structure_id}'")
        elif structure.region not in involved:
            problems.append(f"structure '{structure_id}' is outside the involved regions")
        if value not in STRUCTURE_EMPHASIS_FACTORS:
            problems.append(f"emphasis {value} for '{structure_id}' is not allowed")
    if profile.anchor_id is not None and profile.anchor_id not in kb.activities:
        problems.append(f"unknown reference activity '{profile.anchor_id}'")
    if (profile.anchor_id is None) != (profile.anchor_fit == "none"):
        problems.append("reference activity and fit disagree")
    if profile.unit_scale != unit_scale_of(profile.base_unit, profile.unit_scale_class):
        problems.append("unit scale is not the rulebook's value for its class")
    return problems


# --- confidence --------------------------------------------------------------------------------


def agreement_factor(agreement: SampleAgreement, *, extra_samples_taken: bool) -> float:
    """1.0 when every cell has the same level in all samples, down to `AGREEMENT_FLOOR` when
    none has; x `EXTRA_SAMPLES_PENALTY` when the disagreement was large enough to need more
    samples."""
    # from 0.6 (nothing agrees) up to 1.0 (everything agrees)
    factor = AGREEMENT_FLOOR + (1.0 - AGREEMENT_FLOOR) * agreement.identical_share
    return factor * EXTRA_SAMPLES_PENALTY if extra_samples_taken else factor


def clamp_factor(clamps: int) -> float:
    # 20% off per clamp, but never below 0.2
    return max(CLAMP_PENALTY**clamps, CLAMP_PENALTY_FLOOR)


def profile_confidence(
    fit: AnchorFit, agreement: SampleAgreement, *, extra_samples_taken: bool, clamps: int
) -> float:
    """The part of confidence that belongs to the stored profile, whatever the dose: fit to the
    nearest table activity x agreement between samples x a penalty per clamped value."""
    value = (
        FIT_FACTOR[fit]
        * agreement_factor(agreement, extra_samples_taken=extra_samples_taken)
        * clamp_factor(clamps)
    )
    return min(max(value, 0.0), 1.0)


def evidence_confidence(rule: LevelRule) -> float:
    # I can't check that a published source really exists, so it never counts for more than an
    # analogy
    return min(EVIDENCE_CONFIDENCE[rule], UNVERIFIED_EVIDENCE_CAP)


def cell_confidence(
    rule: LevelRule,
    profile_factor: float,
    activity_confidence: float,
    *,
    intensity_defaulted: bool,
    defaulted_penalty: float,
) -> float:
    """Confidence of one cell of one session (section 14.8): evidence level of the rule x the
    profile's factor x the parser's confidence in the activity x the penalty for an assumed
    intensity. Computed here; the model's own confidence is never asked for."""
    # evidence x profile x how sure the parser was about the activity
    value = evidence_confidence(rule) * profile_factor * activity_confidence
    if intensity_defaulted:
        value *= defaulted_penalty
    return min(max(value, 0.0), 1.0)
