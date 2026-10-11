"""Per-activity explanation rows for "How was this calculated?". Pure.

Turns a session plus its stored `RegionalLoadResult` into one `ActivityExplanation` per activity:
the factors the engine used (or why the activity is unmapped), the parser's assumptions and the
exposures this activity alone produced. The API wraps the rows in `SessionLoadExplanation`.
"""

from app.knowledge.models import KnowledgeBase
from app.schemas.load import ActivityExplanation, RegionalLoadResult, RegionExposure
from app.schemas.parsed_session import ParsedSession

FORMULA_TEXT = (
    "exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight "
    "(surface_multiplier: tennis activities only, 1.0 otherwise); "
    "session load = duration_min x session_rpe"
)
"""Fixed formula text shown in the explanation panel (docs/LOAD_MODEL.md sections 1, 4, 7.4)."""


def explain_activities(
    session: ParsedSession, regional: RegionalLoadResult, kb: KnowledgeBase
) -> list[ActivityExplanation]:
    """One row per activity, in activity order.

    A mapped activity gets its `ActivityFactors` and the slice of every exposure it contributed
    to (value = its own contribution, confidence = its own per-activity confidence). An unmapped
    activity gets the engine's reason instead. The KB name is filled in whenever the activity's
    id is known to the given knowledge base, mapped or not.
    """
    factors_by_index = {f.activity_index: f for f in regional.activity_factors}
    unmapped_by_index = {u.activity_index: u for u in regional.unmapped}
    rows: list[ActivityExplanation] = []
    for index, activity in enumerate(session.activities):
        factors = factors_by_index.get(index)
        unmapped = unmapped_by_index.get(index)
        definition = (
            kb.activities.get(activity.canonical_id) if activity.canonical_id is not None else None
        )
        exposures: list[RegionExposure] = []
        if factors is not None:
            for exposure in regional.exposures:
                mine = [c for c in exposure.contributions if c.activity_index == index]
                if mine:
                    exposures.append(
                        RegionExposure(
                            region_id=exposure.region_id,
                            load_type=exposure.load_type,
                            value=sum(c.value for c in mine),
                            confidence=factors.confidence,
                            contributions=mine,
                        )
                    )
        rows.append(
            ActivityExplanation(
                position=index,
                name_raw=activity.name_raw,
                canonical_id=activity.canonical_id,
                name=definition.name if definition is not None else None,
                factors=factors,
                unmapped_reason=unmapped.reason if unmapped is not None else None,
                assumptions=list(activity.assumptions),
                exposures=exposures,
            )
        )
    return rows
