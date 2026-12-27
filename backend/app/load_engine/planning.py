"""Planned vs actual and the coach exception digest. See docs/LOAD_MODEL.md section 10.

Pure functions: no I/O, clock, randomness, LLM or database. Every number is a relative descriptor
in arbitrary units (AU) produced by the same engine as any logged session; nothing here is an
injury-risk indicator, a compliance score or advice. The digest sentences come from fixed
templates (never AI-written) and are descriptive only.
"""

import math
from collections.abc import Mapping

from app.knowledge.models import KnowledgeBase
from app.load_engine import ENGINE_VERSION
from app.load_engine.aggregate import (
    change_pct,
    estimate_source,
    is_stale,
    session_estimate_confidence,
)
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_confidence, session_rpe_load
from app.schemas.common import Source
from app.schemas.load import (
    DigestEntry,
    DigestObservation,
    LoadEstimate,
    PlannedVsActual,
    RegionalLoadResult,
    RegionPlannedVsActual,
    SessionLoadInput,
    WeeklySummary,
)
from app.schemas.parsed_session import ParsedSession

# --- planned vs actual (section 10.2) --------------------------------------------------------


def planned_session_rpe_load(planned: ParsedSession) -> float | None:
    """Section 1 applied to the planned duration and RPE; None when either is missing."""
    # a plan without a duration or an effort has no load
    if planned.duration_min is None or planned.session_rpe is None:
        return None
    return session_rpe_load(planned.duration_min, planned.session_rpe)


def _region_confidences(regional: RegionalLoadResult) -> dict[str, float]:
    """Per region, the value-weighted mean of its exposure confidences (regions with value > 0)."""
    values: dict[str, float] = {}
    weighted: dict[str, float] = {}
    for exposure in regional.exposures:
        values[exposure.region_id] = values.get(exposure.region_id, 0.0) + exposure.value
        weighted[exposure.region_id] = (
            weighted.get(exposure.region_id, 0.0) + exposure.value * exposure.confidence
        )
    return {region: weighted[region] / total for region, total in values.items() if total > 0}


def _region_name(kb: KnowledgeBase, region_id: str) -> str:
    """KB display name; falls back to the id for a region the current KB no longer has."""
    entry = kb.body_regions.get(region_id)
    return entry.name if entry is not None else region_id


def _difference(actual: float | None, planned: float | None) -> float | None:
    if actual is None or planned is None:
        return None
    return actual - planned


def planned_vs_actual(
    planned: ParsedSession,
    actual: LoadEstimate | SessionLoadInput,
    kb: KnowledgeBase,
) -> PlannedVsActual:
    """Compare a planned session's estimate with the logged session's stored estimate.

    The planned side is computed here with the same engine as a logged session
    (`compute_regional_exposure` and section 1's session-RPE load); the actual side is the
    caller's stored estimate, used as is. Differences are `actual - planned` and percentages are
    `change_pct(actual, planned)` (section 6.7 rule: null when planned is null or 0).
    """
    # run the plan through the exact same engine as a real session, so the two can be compared
    planned_regional = compute_regional_exposure(planned, kb)
    planned_load = planned_session_rpe_load(planned)
    actual_load = actual.session_rpe_load

    planned_conf = _region_confidences(planned_regional)
    actual_conf = _region_confidences(actual.regional)
    # every body part that shows up in the plan or in what actually happened
    region_ids = sorted(
        {r for r, v in planned_regional.region_totals.items() if v > 0}
        | {r for r, v in actual.regional.region_totals.items() if v > 0}
    )
    regions = []
    for region_id in region_ids:
        planned_value = planned_regional.region_totals.get(region_id, 0.0)
        actual_value = actual.regional.region_totals.get(region_id, 0.0)
        regions.append(
            RegionPlannedVsActual(
                region_id=region_id,
                name=_region_name(kb, region_id),
                planned=planned_value,
                actual=actual_value,
                difference=actual_value - planned_value,
                change_pct=change_pct(actual_value, planned_value),
                planned_confidence=planned_conf.get(region_id),
                actual_confidence=actual_conf.get(region_id),
            )
        )
    # biggest first, whichever side is bigger
    regions.sort(key=lambda r: (-max(r.planned, r.actual), r.region_id))

    if isinstance(actual, LoadEstimate):
        actual_srpe_conf = actual.session_rpe_confidence
        actual_stale = actual.stale or is_stale(
            actual.kb_version, actual.engine_version, kb.version, ENGINE_VERSION
        )
    else:
        actual_srpe_conf = None
        actual_stale = actual.stale or actual.regional.kb_version != kb.version

    return PlannedVsActual(
        planned_session_rpe_load=planned_load,
        actual_session_rpe_load=actual_load,
        session_rpe_load_difference=_difference(actual_load, planned_load),
        session_rpe_load_change_pct=(
            change_pct(actual_load, planned_load) if actual_load is not None else None
        ),
        planned_session_rpe_confidence=session_rpe_confidence(planned),
        actual_session_rpe_confidence=actual_srpe_conf,
        planned_confidence=session_estimate_confidence(planned_regional),
        actual_confidence=actual.confidence,
        planned_source=estimate_source(
            [activity.source for activity in planned.activities], Source.REPORTED
        ),
        actual_source=actual.source,
        regions=regions,
        planned_regional=planned_regional,
        actual_stale=actual_stale,
        kb_version=kb.version,
        engine_version=ENGINE_VERSION,
    )


# --- coach exception digest (section 10.3) ---------------------------------------------------

DEFAULT_DIGEST_THRESHOLD_PCT = 30.0
"""Default "worth reviewing" threshold (%) of the digest: a presentation descriptor that decides
which changes are listed, never a risk threshold (LOAD_MODEL.md section 10.3)."""

DIGEST_MAX_REGIONS = 3
FEW_DAYS_LOGGED_BELOW = 3

DIGEST_TEMPLATES: dict[str, str] = {
    "total_above_4_week_average": (
        "Estimated weekly total about {n}% above their average of the last 4 weeks"
    ),
    "total_below_4_week_average": (
        "Estimated weekly total about {n}% below their average of the last 4 weeks"
    ),
    "total_none_this_week": (
        "No estimated weekly load logged this week, below their average of the last 4 weeks"
    ),
    # No percentage for regions (owner decision 2026-12-04, medical-biomechanics review steps
    # 1-2): the region split is an estimate, so only the direction is shown; `pct` still
    # selects and orders the regions.
    "region_above_previous_week": "{region}: estimated exposure above the previous week",
    "region_below_previous_week": "{region}: estimated exposure below the previous week",
    "region_none_this_week": (
        "{region}: no estimated exposure logged this week, after some the previous week"
    ),
    "few_days_logged": "{count} of 7 days logged this week",
    "stale_estimates": "{count} of this week's estimates use an older model version",
}
"""Fixed sentence templates (section 10.3). Every rendering passes `find_violations`."""


def _about(pct: float) -> int:
    """|pct| rounded half up to a whole percent, for "about N%" (the field keeps the raw value)."""
    return math.floor(abs(pct) + 0.5)


def _beyond(pct: float | None, threshold_pct: float) -> bool:
    return pct is not None and abs(pct) > threshold_pct


def _total_observation(week: WeeklySummary, threshold_pct: float) -> DigestObservation | None:
    pct = week.change_vs_4_week_average_pct
    # inside the threshold, nothing to mention
    if pct is None or not _beyond(pct, threshold_pct):
        return None
    if pct > 0:
        text = DIGEST_TEMPLATES["total_above_4_week_average"].format(n=_about(pct))
        return DigestObservation(code="total_above_4_week_average", pct=pct, text=text)
    text = (
        DIGEST_TEMPLATES["total_none_this_week"]
        if week.total_session_rpe_load == 0
        else DIGEST_TEMPLATES["total_below_4_week_average"].format(n=_about(pct))
    )
    return DigestObservation(code="total_below_4_week_average", pct=pct, text=text)


def _region_observations(week: WeeklySummary, threshold_pct: float) -> list[DigestObservation]:
    candidates = [
        (region, pct)
        for region in week.regions
        if (pct := region.change_vs_previous_week_pct) is not None and _beyond(pct, threshold_pct)
    ]
    # largest change first, then region id (deterministic, independent of input order)
    candidates.sort(key=lambda item: (-abs(item[1]), item[0].region_id))
    observations = []
    for region, pct in candidates[:DIGEST_MAX_REGIONS]:
        if pct > 0:
            text = DIGEST_TEMPLATES["region_above_previous_week"].format(region=region.name)
            observations.append(
                DigestObservation(
                    code="region_above_previous_week",
                    region_id=region.region_id,
                    pct=pct,
                    text=text,
                )
            )
            continue
        template = "region_none_this_week" if region.total == 0 else "region_below_previous_week"
        text = DIGEST_TEMPLATES[template].format(region=region.name)
        observations.append(
            DigestObservation(
                code="region_below_previous_week", region_id=region.region_id, pct=pct, text=text
            )
        )
    return observations


def week_observations(
    week: WeeklySummary, *, threshold_pct: float = DEFAULT_DIGEST_THRESHOLD_PCT
) -> list[DigestObservation]:
    """The digest observations of one weekly summary, in the fixed order of section 10.3:
    weekly total, regions (at most 3), few days logged, stale estimates. Empty when the week is
    within the threshold of the athlete's own baselines and fully up to date."""
    if not threshold_pct > 0:  # also rejects NaN
        raise ValueError("threshold_pct must be > 0")
    observations: list[DigestObservation] = []
    total = _total_observation(week, threshold_pct)
    if total is not None:
        observations.append(total)
    observations.extend(_region_observations(week, threshold_pct))
    # fewer than 3 days logged is worth mentioning, the numbers are thin
    if week.days_logged < FEW_DAYS_LOGGED_BELOW:
        observations.append(
            DigestObservation(
                code="few_days_logged",
                count=week.days_logged,
                text=DIGEST_TEMPLATES["few_days_logged"].format(count=week.days_logged),
            )
        )
    if week.stale_estimates > 0:
        observations.append(
            DigestObservation(
                code="stale_estimates",
                count=week.stale_estimates,
                text=DIGEST_TEMPLATES["stale_estimates"].format(count=week.stale_estimates),
            )
        )
    return observations


def digest_entries(
    weekly_by_athlete: Mapping[str, WeeklySummary],
    *,
    threshold_pct: float = DEFAULT_DIGEST_THRESHOLD_PCT,
) -> list[DigestEntry]:
    """The coach exception digest: one entry per athlete whose week has an observation.

    `weekly_by_athlete` maps an opaque athlete reference (the caller's id string) to that
    athlete's `weekly_summary`. The caller decides who is included (grants, minors' `digest`
    option); this function only describes. Entries are sorted by `athlete_ref`, never by size of
    change, so the list is not a ranking.
    """
    if not threshold_pct > 0:
        raise ValueError("threshold_pct must be > 0")
    entries: list[DigestEntry] = []
    # sorted by athlete and not by size of change, so the list isn't a ranking
    for athlete_ref in sorted(weekly_by_athlete):
        week = weekly_by_athlete[athlete_ref]
        observations = week_observations(week, threshold_pct=threshold_pct)
        if not observations:
            continue
        entries.append(
            DigestEntry(
                athlete_ref=athlete_ref,
                start=week.start,
                end=week.end,
                observations=observations,
                threshold_pct=threshold_pct,
                confidence=week.confidence,
                source=week.source,
                kb_version=week.kb_version,
                engine_version=week.engine_version,
            )
        )
    return entries


__all__ = [
    "DEFAULT_DIGEST_THRESHOLD_PCT",
    "DIGEST_TEMPLATES",
    "digest_entries",
    "planned_session_rpe_load",
    "planned_vs_actual",
    "week_observations",
]
