"""Per-structure estimates: a region's exposure shared out between its muscles, tendons, fascia
and ligaments. See docs/LOAD_MODEL.md section 13.

No validated method exists for splitting training load between the muscles of a region. The
shares come from the knowledge base (`structures.yaml`, `movement_patterns.yaml`) and are expert
estimates pending a sport scientist's review. The values are relative AU on the regional scale,
not forces, and none of them is an injury-risk indicator.

Pure functions: no I/O, clock, randomness, LLM or database. Nothing here changes a region's
value: the structures of one region always sum to that region's total. Everything is derived at
read time from the stored per-session exposures and their contributions, so no stored row holds
a structure value.

    emphasis(activity, structure) = mean over the activity's movement patterns of the pattern's
                                    factor for the structure (1.0 when the pattern does not
                                    list it; 1.0 for an activity the knowledge base lacks)
    share(activity, structure)    = base_share x emphasis, renormalised over the region
    value(structure)              = sum over the region's contributions of
                                    contribution x share(contributing activity, structure)
    confidence(structure)         = region confidence x STRUCTURE_SPLIT_CONFIDENCE
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from statistics import fmean

from app.knowledge.models import KnowledgeBase
from app.load_engine.aggregate import COMPARISON_WEEKS, SOURCE_CERTAINTY_ORDER, WEEK_DAYS
from app.schemas.common import Source
from app.schemas.load import (
    RegionalLoadResult,
    SessionLoadInput,
    StructureLoad,
    StructureReference,
)

# splitting a body part into single muscles and tendons is a guess on top of a guess, so the
# confidence gets cut in half
STRUCTURE_SPLIT_CONFIDENCE = 0.5
"""Multiplies the region's confidence to give each of its structures' confidence: the split is
an extra, unvalidated step on top of the region estimate (docs/LOAD_MODEL.md section 13.5).
An engine constant, not KB data; an expert choice, not a measured value."""

# 1.0 = this movement doesn't use this muscle or tendon more or less than normal
NEUTRAL_EMPHASIS = 1.0
"""The factor of a structure a movement pattern does not list."""

AiEmphasis = Mapping[str, Mapping[str, float]]
"""AI profile reference (a contribution's `canonical_id`) -> structure_id -> emphasis factor
picked by the estimator from {0.5, 1.5, 2.0} (docs/LOAD_MODEL.md section 14.7). A structure
not listed is 1.0, as for a movement pattern."""

RegionAmounts = Mapping[str, Mapping[str | None, float]]
"""region_id -> contributing activity (`canonical_id`, None when unknown) -> exposure summed
over the region's load types."""


def ai_emphasis_of(results: Iterable[RegionalLoadResult]) -> dict[str, dict[str, float]]:
    """The emphasis maps of every AI-estimated activity in the given results, by profile
    reference. A profile is immutable, so the same reference always carries the same map."""
    emphasis: dict[str, dict[str, float]] = {}
    for regional in results:
        for estimate in regional.ai_estimates:
            # the same profile always has the same map, so keeping the first one I see is fine
            emphasis.setdefault(estimate.profile_ref, dict(estimate.structure_emphasis))
    return emphasis


def activity_emphasis(
    kb: KnowledgeBase,
    canonical_id: str | None,
    structure_id: str,
    ai_emphasis: AiEmphasis | None = None,
) -> float:
    """How much more or less than its base share one activity involves one structure.

    For an AI-estimated activity (`canonical_id` is a profile reference found in
    `ai_emphasis`) it is the profile's own factor for the structure, 1.0 when not listed.

    The mean, over the activity's movement patterns, of each pattern's `structure_emphasis`
    factor for the structure, counting 1.0 for a pattern that does not list it. 1.0 when the
    activity is unknown (None, or an id the current knowledge base no longer has).
    """
    # AI-estimated activity: use the factors from its profile
    if ai_emphasis is not None and canonical_id is not None and canonical_id in ai_emphasis:
        return ai_emphasis[canonical_id].get(structure_id, NEUTRAL_EMPHASIS)
    definition = kb.activities.get(canonical_id) if canonical_id is not None else None
    # I don't know this activity, so no emphasis, just the base shares
    if definition is None:
        return NEUTRAL_EMPHASIS
    # an activity can have a few movement patterns, so I average their factors
    factors = [
        pattern.structure_emphasis.get(structure_id, NEUTRAL_EMPHASIS)
        for pattern_id in definition.movement_patterns
        if (pattern := kb.movement_patterns.get(pattern_id)) is not None
    ]
    return fmean(factors) if factors else NEUTRAL_EMPHASIS


def structure_shares(
    kb: KnowledgeBase,
    region_id: str,
    canonical_id: str | None,
    ai_emphasis: AiEmphasis | None = None,
) -> dict[str, float]:
    """structure_id -> share of `region_id`'s exposure from one activity, in knowledge-base
    order. `base_share x emphasis`, renormalised so the shares sum to 1.0. Empty for a region
    without structures (`whole_body`, or an id the knowledge base lacks)."""
    # base share (roughly how big the muscle is) times how much this activity uses it
    weights = {
        structure.id: structure.base_share
        * activity_emphasis(kb, canonical_id, structure.id, ai_emphasis)
        for structure in kb.structures_of(region_id)
    }
    total = sum(weights.values())
    # a region with no structures, like whole_body
    if total <= 0:
        return {}
    # divide by the total so the shares add up to exactly 1
    return {structure_id: weight / total for structure_id, weight in weights.items()}


def region_amounts(results: Iterable[RegionalLoadResult]) -> dict[str, dict[str | None, float]]:
    """Each region's exposure by contributing activity, all load types summed, over the given
    per-session results.

    An exposure's contributions are scaled to its stored `value`, and an exposure without usable
    contributions counts under None (base shares), so each region's amounts always sum to the
    sum of its exposure values, whatever a stored row holds.
    """
    amounts: dict[str, dict[str | None, float]] = defaultdict(lambda: defaultdict(float))
    for regional in results:
        for exposure in regional.exposures:
            # nothing there
            if exposure.value <= 0:
                continue
            # what the listed contributions add up to
            listed = sum(contribution.value for contribution in exposure.contributions)
            # no usable contributions on this row. put it under None so it still gets split, by base
            # shares
            if listed <= 0:
                amounts[exposure.region_id][None] += exposure.value
                continue
            # scale the contributions so they add up to the saved value exactly. the body part total
            # must never change here
            scale = exposure.value / listed
            for contribution in exposure.contributions:
                amounts[exposure.region_id][contribution.canonical_id] += contribution.value * scale
    return {region: dict(by_activity) for region, by_activity in amounts.items()}


def split_region(
    kb: KnowledgeBase,
    region_id: str,
    amounts: Mapping[str | None, float],
    ai_emphasis: AiEmphasis | None = None,
) -> dict[str, float]:
    """structure_id -> value for one region: every activity's amount shared out by
    `structure_shares` and summed. The values sum to `sum(amounts.values())`. Empty for a
    region without structures. Activities are taken in sorted order (None first), so the same
    inputs always give the same floats."""
    values: dict[str, float] = defaultdict(float)
    # sorted (None first) so the floats get added in the same order every time
    for canonical_id in sorted(amounts, key=lambda key: (key is not None, key or "")):
        amount = amounts[canonical_id]
        if amount <= 0:
            continue
        for structure_id, share in structure_shares(
            kb, region_id, canonical_id, ai_emphasis
        ).items():
            # this activity's amount, shared out between the muscles and tendons of the body part
            values[structure_id] += amount * share
    return dict(values)


def structure_totals(kb: KnowledgeBase, results: Iterable[RegionalLoadResult]) -> dict[str, float]:
    """structure_id -> value over the given per-session results (regions in sorted order)."""
    totals: dict[str, float] = {}
    results = list(results)
    amounts = region_amounts(results)
    emphasis = ai_emphasis_of(results)
    # regions in sorted order, same reason
    for region_id in sorted(amounts):
        totals.update(split_region(kb, region_id, amounts[region_id], emphasis))
    return totals


def _region_confidences(results: Iterable[RegionalLoadResult]) -> dict[str, float]:
    """region_id -> value-weighted mean of the region's exposure confidences (the same rule as
    `RegionSummary.confidence`, docs/LOAD_MODEL.md section 6.9)."""
    mass: dict[str, float] = defaultdict(float)
    weighted: dict[str, float] = defaultdict(float)
    for regional in results:
        for exposure in regional.exposures:
            mass[exposure.region_id] += exposure.value
            weighted[exposure.region_id] += exposure.value * exposure.confidence
    # weighted average again, skipping regions with nothing in them
    return {region: weighted[region] / total for region, total in mass.items() if total > 0}


def _structures(
    kb: KnowledgeBase, results: Sequence[RegionalLoadResult], source: Source
) -> list[StructureLoad]:
    amounts = region_amounts(results)
    emphasis = ai_emphasis_of(results)
    confidences = _region_confidences(results)
    rows: list[StructureLoad] = []
    for region_id in sorted(amounts):
        region_total = sum(amounts[region_id].values())
        if region_total <= 0:
            continue
        # the body part's confidence times 0.5 for the extra split step
        confidence = min(confidences[region_id] * STRUCTURE_SPLIT_CONFIDENCE, 1.0)
        for structure_id, value in split_region(
            kb, region_id, amounts[region_id], emphasis
        ).items():
            # don't list anything that's at zero
            if value <= 0:
                continue
            rows.append(
                StructureLoad(
                    structure_id=structure_id,
                    region_id=region_id,
                    value=value,
                    share_of_region=min(value / region_total, 1.0),
                    confidence=confidence,
                    source=source,
                )
            )
    # biggest first
    rows.sort(key=lambda row: (-row.value, row.structure_id))
    return rows


def session_structures(
    regional: RegionalLoadResult, kb: KnowledgeBase, *, source: Source
) -> list[StructureLoad]:
    """One session's region exposures shared out between each region's structures.

    One row per structure with a value above 0, largest first then by id. The rows of a region
    sum to that region's total in `regional`. `source` is the session estimate's source; each
    row's confidence is its region's confidence in this session x `STRUCTURE_SPLIT_CONFIDENCE`.
    """
    return _structures(kb, [regional], source)


def weekly_structures(week: Sequence[SessionLoadInput], kb: KnowledgeBase) -> list[StructureLoad]:
    """A week's region totals shared out between each region's structures.

    `week` holds the week's sessions (the caller selects them, as for `weekly_summary`). One
    row per structure with a value above 0, largest first then by id; the rows of a region sum
    to that region's weekly total. Confidence is the region's weekly confidence x
    `STRUCTURE_SPLIT_CONFIDENCE`; source is the week's (the least certain of its sessions).
    Empty for a week without exposure.
    """
    # no sessions, nothing to split
    if not week:
        return []
    ordered = sorted(week, key=lambda session: (session.session_date, session.session_id))
    # least certain source of the week
    source = max((session.source for session in ordered), key=SOURCE_CERTAINTY_ORDER.index)
    return _structures(kb, [session.regional for session in ordered], source)


def structure_reference(
    week: Sequence[SessionLoadInput],
    history: Sequence[SessionLoadInput],
    start: dt.date,
    kb: KnowledgeBase,
) -> StructureReference:
    """What structure levels and colours are scaled against (docs/LOAD_MODEL.md section 13.6).

    Built like `regional_reference`: the largest weekly value of any single structure in the
    week starting `start` (`week`) and in those of the `COMPARISON_WEEKS` weeks before it that
    have a logged session, from `history`. `weeks` counts the earlier logged weeks used.
    Because the shown week is included, none of its structures exceeds the reference.
    """
    # same window logic as the muscle view: this week plus the logged ones out of the last 4
    windows: list[Sequence[SessionLoadInput]] = [week]
    logged_weeks = 0
    for k in range(1, COMPARISON_WEEKS + 1):
        first = start - dt.timedelta(days=WEEK_DAYS * k)
        last = first + dt.timedelta(days=WEEK_DAYS - 1)
        in_week = [s for s in history if first <= s.session_date <= last]
        if in_week:
            logged_weeks += 1
            windows.append(in_week)
    # the biggest value any single muscle or tendon reached in those weeks. the shown week is in
    # there too, so nothing can go over 100%
    largest = 0.0
    for sessions in windows:
        ordered = sorted(sessions, key=lambda session: (session.session_date, session.session_id))
        totals = structure_totals(kb, [session.regional for session in ordered])
        largest = max(largest, max(totals.values(), default=0.0))
    return StructureReference(weeks=logged_weeks, structure=largest)
