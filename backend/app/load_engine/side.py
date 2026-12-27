"""Dominant/non-dominant split of upper-limb exposure. See docs/LOAD_MODEL.md section 8.

Pure functions: no I/O, clock, randomness, LLM or database. The split only re-describes
estimated exposure that already exists (`dominant + non_dominant + unsplit` = the region total);
it is a relative descriptor, never a risk, imbalance or asymmetry indicator.
"""

from collections import defaultdict
from collections.abc import Iterable
from typing import NamedTuple

from app.knowledge.models import UPPER_LIMB_REGIONS
from app.schemas.common import Handedness
from app.schemas.load import ActivityFactors, RegionalLoadResult, SideSplit


class SidePart(NamedTuple):
    """One contribution to an upper-limb region: its value, the activity's dominant_side_share
    (None when the activity has none) and the activity's confidence."""

    value: float
    share: float | None
    confidence: float


def side_split(parts: Iterable[SidePart], handedness: Handedness | None) -> SideSplit | None:
    """Section 8.3 over a set of contributions to one upper-limb region.

    dominant += s x v, non_dominant += (1 - s) x v for contributions with a share s, unsplit += v
    otherwise; `dominant_pct = dominant / (dominant + non_dominant) x 100`; confidence is the
    value-weighted mean over the contributions with a share. None without handedness or when no
    contribution has a share (dominant + non_dominant = 0).
    """
    # if I don't know whether they're a righty or a lefty I can't split anything
    if handedness is None:
        return None
    dominant = non_dominant = unsplit = weighted_conf = 0.0
    for part in parts:
        # this activity has no side share (running for example), so it goes in the "not split" pile
        if part.share is None:
            unsplit += part.value
            continue
        # a serve is 0.9, so 90% goes to the playing arm and the other 10% to the other one
        dominant += part.share * part.value
        non_dominant += (1.0 - part.share) * part.value
        # weight the confidence by how big the contribution is
        weighted_conf += part.value * part.confidence
    # only the part that actually got split
    split = dominant + non_dominant
    # nothing got split, so there's no percentage to show
    if split <= 0:
        return None
    # the min() is only there so float rounding can't give something like 100.0000001
    return SideSplit(
        dominant_side=handedness,
        dominant=dominant,
        non_dominant=non_dominant,
        unsplit=unsplit,
        dominant_pct=min(dominant / split * 100.0, 100.0),
        confidence=min(weighted_conf / split, 1.0),
    )


def session_side_parts(regional: RegionalLoadResult) -> dict[str, list[SidePart]]:
    """Per upper-limb region, every contribution of one session as a `SidePart`.

    The share and confidence come from the stored `activity_factors` (section 8.2), so a KB change
    reaches them only through the `kb_version` staleness rule. A contribution whose activity has
    no factors (e.g. a row stored before 0.3.0) is unsplit.
    """
    # look up each activity's saved numbers by its position in the session
    factors: dict[int, ActivityFactors] = {f.activity_index: f for f in regional.activity_factors}
    parts: dict[str, list[SidePart]] = defaultdict(list)
    for exposure in regional.exposures:
        # only shoulders, arms and so on. legs don't get a side split
        if exposure.region_id not in UPPER_LIMB_REGIONS:
            continue
        for contribution in exposure.contributions:
            # old rows don't have factors, those just count as not split
            factor = factors.get(contribution.activity_index)
            parts[exposure.region_id].append(
                SidePart(
                    value=contribution.value,
                    share=None if factor is None else factor.dominant_side_share,
                    confidence=0.0 if factor is None else factor.confidence,
                )
            )
    return parts


def side_split_for_session(
    regional: RegionalLoadResult, handedness: Handedness | None
) -> dict[str, SideSplit]:
    """The section 8.3 split per upper-limb region of one stored session estimate (section 8.4).

    Only regions with a split are returned (keys sorted); empty without handedness. Handedness is
    not part of the stored estimate, so changing it never makes an estimate stale.
    """
    # handedness isn't saved with the estimate, so changing it never makes old results stale
    if handedness is None:
        return {}
    result: dict[str, SideSplit] = {}
    # sorted so the output always comes out in the same order
    for region, parts in sorted(session_side_parts(regional).items()):
        split = side_split(parts, handedness)
        if split is not None:
            result[region] = split
    return result
