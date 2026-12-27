"""Per-activity explanation rows for "How was this calculated?". Pure.

Turns a session plus its stored `RegionalLoadResult` into one `ActivityExplanation` per activity:
the factors the engine used (or why the activity is unmapped), the parser's assumptions and the
exposures this activity alone produced. The API wraps the rows in `SessionLoadExplanation`.
"""

from app.knowledge.models import KnowledgeBase
from app.schemas.load import (
    ActivityEstimateState,
    ActivityExplanation,
    NotEstimatedReason,
    RegionalLoadResult,
    RegionExposure,
)
from app.schemas.parsed_session import ParsedSession

FORMULA_TEXT = (
    "exposure = base_units x intensity_multiplier x unit_scale x surface_multiplier x weight "
    "(surface_multiplier: tennis activities only, 1.0 otherwise); "
    "session load = duration_min x session_rpe"
)
AI_FORMULA_TEXT = (
    "; for an activity estimated by AI: exposure = base_units x intensity_multiplier x "
    "unit_scale x level / 5, with the levels from a stored AI profile and every number "
    "computed by the engine; for a table activity checked by AI, a level may differ from the "
    "table's by at most one"
)
"""Appended to `FORMULA_TEXT` when a session has AI-estimated activities (section 14.7) or a
table activity a stored AI profile was applied to (section 14.16)."""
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
    # index everything by the activity's position so I can look it up
    factors_by_index = {f.activity_index: f for f in regional.activity_factors}
    unmapped_by_index = {u.activity_index: u for u in regional.unmapped}
    ai_by_index = {a.activity_index: a for a in regional.ai_estimates}
    rows: list[ActivityExplanation] = []
    for index, activity in enumerate(session.activities):
        factors = factors_by_index.get(index)
        unmapped = unmapped_by_index.get(index)
        definition = (
            kb.activities.get(activity.canonical_id) if activity.canonical_id is not None else None
        )
        ai = ai_by_index.get(index)
        ai_confidence = (
            {(level.region_id, level.load_type): level.confidence for level in ai.levels}
            if ai is not None
            else {}
        )
        exposures: list[RegionExposure] = []
        # only activities that got counted have exposures to show
        if factors is not None or ai is not None:
            for exposure in regional.exposures:
                # just this activity's part of the exposure
                mine = [c for c in exposure.contributions if c.activity_index == index]
                if mine:
                    exposures.append(
                        RegionExposure(
                            region_id=exposure.region_id,
                            load_type=exposure.load_type,
                            value=sum(c.value for c in mine),
                            confidence=(
                                factors.confidence
                                if factors is not None
                                else ai_confidence.get(
                                    (exposure.region_id, exposure.load_type), 0.0
                                )
                            ),
                            contributions=mine,
                        )
                    )
        state: ActivityEstimateState
        reason: NotEstimatedReason | None = None
        # which label the row gets: estimated by AI, from the table, still waiting on the AI, or not
        # estimated
        if ai is not None:
            state = "ai_estimated"
        elif factors is not None:
            state = "table"
        elif unmapped is not None and unmapped.ai_state == "pending":
            state = "ai_pending"
        else:
            state = "not_estimated"
            if unmapped is not None:
                # the AI's reason if there is one, else the engine's
                reason = unmapped.ai_reason_code or unmapped.reason_code
        rows.append(
            ActivityExplanation(
                position=index,
                name_raw=activity.name_raw,
                canonical_id=activity.canonical_id,
                name=definition.name if definition is not None else None,
                factors=factors,
                unmapped_reason=unmapped.reason if unmapped is not None else None,
                estimate_state=state,
                not_estimated_reason=reason,
                ai=ai,
                assumptions=list(activity.assumptions),
                exposures=exposures,
            )
        )
    return rows
