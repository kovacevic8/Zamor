"""Outputs of the deterministic load engine. All values are relative (arbitrary units, AU).

Nothing here is a force, a tissue stress or an injury-risk score. Every estimate carries its
confidence, its source, `kb_version` and (from Phase 2) `engine_version` so the UI can
explain it.
"""

import datetime as dt
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.knowledge.models import MappingConfidence
from app.schemas.common import ActivityKind, Handedness, Intensity, Source, Sport, Surface

UnmappedReason = Literal["no_match", "unknown_id", "missing_quantity"]
"""Stable key for why an activity produced no exposure (docs/LOAD_MODEL.md section 6.11):
`no_match` (no `canonical_id`), `unknown_id` (id not in the knowledge base),
`missing_quantity` (no value for the KB entry's base unit). `reason` is the human text."""


def reason_code_from_text(reason: str) -> UnmappedReason:
    """The `reason_code` for a reason text written by an engine older than 0.2.1.

    Stored `RegionalLoadResult` JSON computed before `reason_code` existed only has the text;
    the prefixes below are the ones `load_engine/regional.py` has emitted since v0.
    """
    if reason.startswith("unknown canonical_id"):
        return "unknown_id"
    if reason.startswith("missing quantity"):
        return "missing_quantity"
    return "no_match"


# --- per-session regional exposure (Phase 0/1, extended with activity_factors in Phase 2) -----


class Contribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    canonical_id: str
    value: float = Field(ge=0.0)


class RegionExposure(BaseModel):
    """Estimated exposure of one body region to one load type."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    load_type: str
    value: float = Field(ge=0.0, description="Arbitrary units (AU); relative, not a force.")
    confidence: float = Field(ge=0.0, le=1.0)
    contributions: list[Contribution]


class UnmappedActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    name_raw: str
    reason: str = Field(description="Human-readable reason; `reason_code` is the stable key.")
    reason_code: UnmappedReason

    @model_validator(mode="before")
    @classmethod
    def _fill_reason_code_for_legacy_rows(cls, data: Any) -> Any:
        """Rows stored before engine 0.2.1 carry no `reason_code`: derive it from `reason`.

        Only fills the field when it is absent and `reason` is a string; everything else is left
        to normal validation (an explicit code is kept as given, a missing `reason` still fails).
        """
        if (
            isinstance(data, dict)
            and "reason_code" not in data
            and isinstance(data.get("reason"), str)
        ):
            return {**data, "reason_code": reason_code_from_text(data["reason"])}
        return data


class ActivityFactors(BaseModel):
    """The factors the engine used for one mapped activity ("How was this calculated?").

    scaled_units = base_units x intensity_multiplier x unit_scale; every exposure of the activity
    is scaled_units x surface_multiplier[load_type] x the KB weight (the surface multiplier is
    1.0 unless the modifier applied). See docs/LOAD_MODEL.md sections 4, 7 and 8.
    The engine 0.3.0 fields default to null so rows stored by older engines still load.
    """

    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    canonical_id: str
    base_unit: Literal["minutes", "reps", "count"]
    base_units: float = Field(ge=0.0, description="duration_min | sets x reps | count")
    intensity: Intensity
    intensity_defaulted: bool = Field(
        description="True when no activity intensity, activity RPE or session RPE was given."
    )
    intensity_multiplier: float = Field(gt=0.0)
    unit_scale: float = Field(gt=0.0)
    mapping_confidence: MappingConfidence
    mapping_factor: float = Field(ge=0.0, le=1.0)
    scaled_units: float = Field(
        ge=0.0, description="base_units x intensity_multiplier x unit_scale (AU)."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="activity confidence x mapping_factor x (0.8 if intensity defaulted).",
    )
    surface: Surface | None = Field(
        default=None,
        description=(
            "The session's surface when the surface modifier applied (tennis KB entry and a "
            "session surface; engine 0.3.0, LOAD_MODEL.md section 7), else null."
        ),
    )
    surface_multipliers: dict[str, float] | None = Field(
        default=None,
        description=(
            "load_type -> surface multiplier for every load type in the entry's regions "
            "(including 1.0 entries, keys sorted); null when the modifier did not apply. "
            "Expert estimate, not yet reviewed."
        ),
    )
    dominant_side_share: float | None = Field(
        default=None,
        ge=0.5,
        le=1.0,
        description=(
            "The KB entry's dominant_side_share for tennis entries, else null (engine 0.3.0, "
            "LOAD_MODEL.md section 8.2). Expert estimate, not yet reviewed."
        ),
    )


class RegionalLoadResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kb_version: str
    exposures: list[RegionExposure]
    region_totals: dict[str, float]
    unmapped: list[UnmappedActivity]
    activity_factors: list[ActivityFactors] = Field(
        default_factory=list,
        description="One entry per mapped activity, in activity order (empty for old estimates).",
    )
    serve_count: int = Field(
        default=0,
        ge=0,
        description=(
            "Reported serves in the session (engine 0.3.0, LOAD_MODEL.md section 9.1): a count, "
            "unit `serves`, not AU. 0 when none, and for rows stored before 0.3.0."
        ),
    )
    serve_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Count-weighted mean parser confidence of the counted activities; null at 0.",
    )
    serve_source: Source | None = Field(
        default=None,
        description="Least certain source among the counted activities; null when 0 serves.",
    )
    unit: str = "AU"
    label: str = "Estimated relative exposure"


class SessionLoadPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_rpe_load: float | None = Field(
        default=None, description="duration x session RPE, in AU. Null if either is missing."
    )
    regional: RegionalLoadResult


# --- weekly aggregation (Phase 2) ----------------------------------------------------------


class SessionLoadInput(BaseModel):
    """The per-session facts the API passes to `load_engine.aggregate` (one per stored estimate)."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_date: dt.date
    sport: Sport
    session_rpe_load: float | None = Field(ge=0.0)
    regional: RegionalLoadResult
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source = Field(
        description=(
            "The stored estimate's source: the least certain source among the session's "
            "inputs, ordered reported < wearable < video < ai_estimated."
        )
    )
    stale: bool


class DailyLoad(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    session_rpe_load: float = Field(ge=0.0, description="Sum over the day's sessions (AU).")
    sessions: int = Field(ge=0)
    logged: bool


class SportShare(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sport: Sport
    session_rpe_load: float = Field(ge=0.0)
    pct: float = Field(ge=0.0, description="Share of the weekly total; the shares sum to 100.")


class Contributor(BaseModel):
    """One knowledge-base activity's share of a region's weekly exposure."""

    model_config = ConfigDict(extra="forbid")

    canonical_id: str
    name: str
    value: float = Field(ge=0.0)
    pct: float = Field(ge=0.0, description="Share of the region total; the shares sum to 100.")
    sessions: int = Field(ge=1, description="Distinct sessions in which this activity appeared.")


class RegionDay(BaseModel):
    """One day of a region's weekly exposure (docs/LOAD_MODEL.md section 6.12)."""

    model_config = ConfigDict(extra="forbid")

    date: dt.date
    total: float = Field(
        ge=0.0, description="Sum of the region's exposures from that day's sessions (AU)."
    )


class SideSplit(BaseModel):
    """Dominant/non-dominant split of an upper-limb region's estimated exposure (engine 0.3.0,
    docs/LOAD_MODEL.md section 8). A relative descriptor, never a risk or imbalance indicator.

    `dominant + non_dominant + unsplit` = the region total; `dominant_pct` covers the split part
    only (`dominant / (dominant + non_dominant) x 100`).
    """

    model_config = ConfigDict(extra="forbid")

    dominant_side: Handedness
    dominant: float = Field(ge=0.0)
    non_dominant: float = Field(ge=0.0)
    unsplit: float = Field(
        ge=0.0, description="Exposure from activities without a dominant_side_share."
    )
    dominant_pct: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(
        ge=0.0, le=1.0, description="Value-weighted mean confidence of the split contributions."
    )
    unit: str = "AU"
    label: str = "Estimated"


class RegionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    total: float = Field(ge=0.0)
    confidence: float | None = Field(
        ge=0.0, le=1.0, description="Null for a region that dropped to zero (engine 0.3.0)."
    )
    change_vs_previous_week_pct: float | None = Field(
        description=(
            "This region's `total` vs its total over the previous week, start-7..start-1 "
            "(engine 0.2.4): `(total - previous) / previous x 100`, the week-level formula and "
            "null rules applied to the region's weekly totals. Null when the previous week has "
            "no logged day (no session at all) or the region's total there is 0, including a "
            "region absent from that week. A descriptor, not a ratio labelled as risk."
        )
    )
    change_vs_4_week_average_pct: float | None = Field(
        description=(
            "This region's `total` vs the mean of its totals over the 4 weeks before `start` "
            "that have at least one logged day (engine 0.2.4), the week-level formula and null "
            "rules applied to the region's weekly totals. A logged week in which the region has "
            "no exposure counts as 0; weeks without any session are excluded. Null when no "
            "baseline week is logged or the mean is 0. A descriptor, not a ratio labelled as "
            "risk."
        )
    )
    by_load_type: dict[str, float]
    by_load_type_change_vs_previous_week_pct: dict[str, float | None] = Field(
        default_factory=dict,
        description=(
            "Per load type, this week's `by_load_type` value vs the region's total of that load "
            "type over the previous week, start-7..start-1 (engine 0.3.2, LOAD_MODEL.md section "
            "6.9): the week-level formula and null rules applied per load type. Keys: every "
            "load type present in the region this week or last week, sorted. Null when the "
            "previous week has no logged day (then every value is null) or the load type's "
            "previous total is 0 (new this week); -100 for a load type that dropped to zero. "
            "A descriptor, not a ratio labelled as risk."
        ),
    )
    top_contributors: list[Contributor] = Field(
        description="All contributors, sorted by value desc then canonical_id; the UI truncates."
    )
    sessions: int = Field(
        ge=0, description="Distinct sessions with exposure here; 0 for a region that dropped to 0."
    )
    by_day: list[RegionDay] = Field(
        description=(
            "The region's total per day of the week (engine 0.2.3): exactly 7 entries, in the "
            "same order and with the same dates as `WeeklySummary.days`; 0.0 on days without "
            "exposure. The entries sum to `total`."
        )
    )
    side_split: SideSplit | None = Field(
        default=None,
        description=(
            "Dominant/non-dominant split (engine 0.3.0, LOAD_MODEL.md section 8) for shoulder, "
            "elbow and forearm_wrist; null without handedness, for other regions, or when no "
            "contribution has a dominant_side_share."
        ),
    )
    surface_adjusted: bool = Field(
        default=False,
        description=(
            "True when at least one of this week's contributions to the region came from an "
            "activity whose surface multiplier for that contribution's load type is not 1.0 "
            "(engine 0.3.1, LOAD_MODEL.md sections 6.9 and 7.4); false for a region that "
            "dropped to zero. The multipliers are expert estimates, not yet reviewed."
        ),
    )

    @model_validator(mode="after")
    def _by_day_covers_the_week(self) -> "RegionSummary":
        if len(self.by_day) != 7:
            raise ValueError(f"by_day must have exactly 7 entries, got {len(self.by_day)}")
        first = self.by_day[0].date
        for offset, day in enumerate(self.by_day):
            if day.date != first + dt.timedelta(days=offset):
                raise ValueError("by_day dates must be seven consecutive days in order")
        return self


class UnmappedActivityRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_date: dt.date
    activity_position: int = Field(ge=0)
    name_raw: str
    reason: str
    reason_code: UnmappedReason


class WeeklySessionRef(BaseModel):
    """One session of the week, so the UI can link days and unmapped items back to sessions."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_date: dt.date
    sport: Sport
    session_rpe_load: float | None = Field(ge=0.0)
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source = Field(
        description=(
            "The session estimate's source: the least certain source among its inputs, "
            "ordered reported < wearable < video < ai_estimated."
        )
    )
    stale: bool
    unmapped: int = Field(ge=0, description="Number of unmapped activities in this session.")
    canonical_ids: list[str] = Field(
        default_factory=list,
        description=(
            "Launch final L4: the distinct knowledge-base activity ids (`canonical_id`) that "
            "contributed exposure in this session, sorted. The sessions behind a region's "
            "`top_contributors[]` entry are those whose list holds its `canonical_id`. Filled by "
            "`GET /load/weekly`; empty in shared views (which activities a session held is "
            "`training` data)."
        ),
    )


class ServeDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    total: int = Field(ge=0, description="Reported serves in that day's sessions.")


class WeeklyServes(BaseModel):
    """Weekly reported serve totals (engine 0.3.0, docs/LOAD_MODEL.md section 9.2).

    A reported count (unit `serves`), a training-volume descriptor: not AU, not a load estimate,
    never a risk indicator.
    """

    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    by_day: list[ServeDay] = Field(
        min_length=7, max_length=7, description="Same dates as `WeeklySummary.days`."
    )
    sessions: int = Field(ge=0, description="Sessions of the week with at least one serve.")
    change_vs_previous_week_pct: float | None
    change_vs_4_week_average_pct: float | None
    confidence: float | None = Field(
        ge=0.0, le=1.0, description="Count-weighted parser confidence; null when total is 0."
    )
    source: Source | None = Field(description="Least certain source; null when total is 0.")
    unit: str = "serves"
    label: str = "Reported"


class PreviousWeekRegion(BaseModel):
    """One region's estimated exposure in the previous week (launch final L4)."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    total: float = Field(ge=0.0)
    by_load_type: dict[str, float]


class PreviousWeek(BaseModel):
    """The week before a `WeeklySummary` (`start - 7 .. start - 1`), aggregated by the same
    engine call, so "vs last week" needs no second request (launch final L4). Totals only: its
    own comparisons, EWMA and sessions are on `GET /load/weekly?start=<this start>`."""

    model_config = ConfigDict(extra="forbid")

    start: dt.date
    end: dt.date
    logged: bool = Field(
        description=(
            "True when at least one session is dated in the week: the engine's rule for "
            "computing any `change_vs_previous_week_pct` (null deltas then mean 'no estimate "
            "last week' only for a region absent from `regions`)."
        )
    )
    total_session_rpe_load: float = Field(ge=0.0)
    days_logged: int = Field(ge=0, le=7)
    sessions: int = Field(ge=0)
    regions: list[PreviousWeekRegion] = Field(
        description="Regions with exposure that week, in the engine's order (largest first)."
    )
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source | None
    unit: str = "AU"
    label: str = "Estimated"


class WeeklySummary(BaseModel):
    """Engine output for one 7-day window: relative descriptors of training load in AU."""

    model_config = ConfigDict(extra="forbid")

    start: dt.date
    end: dt.date
    days: list[DailyLoad] = Field(min_length=7, max_length=7)
    total_session_rpe_load: float = Field(ge=0.0)
    days_logged: int = Field(ge=0, le=7)
    completeness: float = Field(ge=0.0, le=1.0, description="days_logged / 7")
    monotony: float | None = Field(description="Null when the daily SD is 0.")
    strain: float | None
    ewma_7: float | None
    ewma_28: float | None
    change_vs_previous_week_pct: float | None
    change_vs_4_week_average_pct: float | None
    sport_mix: list[SportShare]
    regions: list[RegionSummary]
    sessions: list[WeeklySessionRef] = Field(
        description="The week's sessions, ordered by session_date then session_id."
    )
    unmapped: list[UnmappedActivityRef]
    stale_estimates: int = Field(ge=0)
    kb_version: str
    engine_version: str
    unit: str = "AU"
    label: str = "Estimated"
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source | None = Field(
        description=(
            "The least certain source among the week's sessions, ordered "
            "reported < wearable < video < ai_estimated; null for a week without sessions."
        )
    )
    serves: WeeklyServes = Field(
        description="Reported serve totals (engine 0.3.0); a count, not AU, never risk."
    )
    surface_adjusted: bool = Field(
        default=False,
        description=(
            "True when any region's `surface_adjusted` is true (engine 0.3.1, LOAD_MODEL.md "
            "section 7.4): some estimated exposure this week includes a surface multiplier."
        ),
    )
    previous_week: PreviousWeek | None = Field(
        default=None,
        description=(
            "Launch final L4: the previous week's totals. `GET /load/weekly` sets it for every "
            "start from 0001-02-05 on (null only for the first week of year 1); the engine's "
            "own output leaves it null."
        ),
    )


class WindowLoad(BaseModel):
    """Session-RPE load summed over an arbitrary date window (engine 0.3.1, docs/LOAD_MODEL.md
    section 6.13). A relative descriptor in AU, never a risk indicator."""

    model_config = ConfigDict(extra="forbid")

    start: dt.date
    end: dt.date
    total_session_rpe_load: float = Field(
        ge=0.0, description="Sum of the window's session-RPE loads; a missing load counts 0 AU."
    )
    sessions: int = Field(ge=0, description="Sessions dated in start..end.")
    sessions_with_load: int = Field(
        ge=0, description="Sessions in the window with a session-RPE load (duration and RPE)."
    )
    confidence: float | None = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Value-weighted mean of the window's exposure confidences; null when nothing in the "
            "window was mapped."
        ),
    )
    source: Source | None = Field(
        description=(
            "The least certain source among the window's sessions, ordered "
            "reported < wearable < video < ai_estimated; null for an empty window."
        )
    )
    unit: str = "AU"
    label: str = "Estimated"


class LoadEstimate(BaseModel):
    """A stored per-session estimate (table `load_estimates`)."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    session_date: dt.date
    kb_version: str
    engine_version: str
    session_rpe_load: float | None = Field(ge=0.0)
    session_rpe_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "Confidence of `session_rpe_load` (engine 0.3.2, LOAD_MODEL.md section 6.3): the "
            "session's parse `overall_confidence` when duration and session RPE are both "
            "present (both athlete-reported), else null."
        ),
    )
    regional: RegionalLoadResult
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source = Field(
        description=(
            "The least certain source among the session's inputs, ordered "
            "reported < wearable < video < ai_estimated."
        )
    )
    computed_at: dt.datetime
    stale: bool
    unit: str = "AU"
    label: str = "Estimated"


class ActivityExplanation(BaseModel):
    """One row of "How was this calculated?" for one activity of a session."""

    model_config = ConfigDict(extra="forbid")

    position: int = Field(ge=0)
    name_raw: str
    canonical_id: str | None
    name: str | None = Field(description="Knowledge-base name when the id is known.")
    factors: ActivityFactors | None
    unmapped_reason: str | None
    assumptions: list[str]
    exposures: list[RegionExposure] = Field(
        description="Only this activity's contributions; value is its own contribution."
    )


class SessionLoadExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimate: LoadEstimate
    activities: list[ActivityExplanation]
    formula: str
    kb_version: str
    engine_version: str
    side_split: dict[str, SideSplit] = Field(
        default_factory=dict,
        description=(
            "Dominant/non-dominant split per upper-limb region of this session (engine 0.3.0, "
            "LOAD_MODEL.md section 8.4): only regions with a split, keys sorted; empty when the "
            "athlete has no handedness. A relative descriptor, never risk or imbalance."
        ),
    )


class RecomputeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recomputed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    kb_version: str
    engine_version: str


class KBMovementPattern(BaseModel):
    """A movement pattern of a knowledge-base activity, with its display name."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str


class KBRegionWeight(BaseModel):
    """A body region a knowledge-base activity loads, with its strongest relative weight."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    weight: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Maximum of the entry's per-load-type weights for this region, rounded to 2 "
            "decimals. Relative demand in [0, 1], not a force."
        ),
    )


class KBActivityOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    sport: Sport
    kind: ActivityKind
    base_unit: str
    movement_patterns: list[KBMovementPattern] = Field(
        description="The entry's movement patterns, in knowledge-base order."
    )
    regions: list[KBRegionWeight] = Field(
        description="Every region the entry loads (incl. whole_body), by weight desc then id."
    )


class KBActivitiesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kb_version: str
    items: list[KBActivityOut]


# --- planning and digest (Phase 5, docs/LOAD_MODEL.md section 10) ------------------------------


class RegionPlannedVsActual(BaseModel):
    """One body region of a planned-vs-actual comparison (LOAD_MODEL.md section 10.2)."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    planned: float = Field(ge=0.0, description="Estimated exposure of the planned session (AU).")
    actual: float = Field(ge=0.0, description="Estimated exposure of the logged session (AU).")
    difference: float = Field(description="actual - planned (AU); a region absent on a side is 0.")
    change_pct: float | None = Field(
        description=(
            "`change_pct(actual, planned)` of section 6.7: `(actual - planned) / planned x 100`, "
            "null when the planned exposure is 0 (region not in the plan)."
        )
    )
    planned_confidence: float | None = Field(
        ge=0.0, le=1.0, description="Value-weighted mean confidence; null when planned is 0."
    )
    actual_confidence: float | None = Field(
        ge=0.0, le=1.0, description="Value-weighted mean confidence; null when actual is 0."
    )


class PlannedVsActual(BaseModel):
    """A planned session's estimate next to the logged session's estimate (engine section 10.2).

    Both sides come from the same deterministic engine; the comparison is a relative descriptor
    in AU, never a judgement of compliance and never a risk indicator.
    """

    model_config = ConfigDict(extra="forbid")

    planned_session_rpe_load: float | None = Field(
        ge=0.0,
        description="Planned duration x planned session RPE (AU); null when either is missing.",
    )
    actual_session_rpe_load: float | None = Field(ge=0.0)
    session_rpe_load_difference: float | None = Field(
        description="actual - planned (AU); null when either load is null."
    )
    session_rpe_load_change_pct: float | None = Field(
        description="`change_pct(actual, planned)`; null when either is null or planned is 0."
    )
    planned_session_rpe_confidence: float | None = Field(ge=0.0, le=1.0)
    actual_session_rpe_confidence: float | None = Field(ge=0.0, le=1.0)
    planned_confidence: float | None = Field(
        ge=0.0,
        le=1.0,
        description=(
            "Confidence of the planned regional estimate (section 6.3 value-weighted mean); it "
            "qualifies the interpretation of the plan, not whether the plan will be followed."
        ),
    )
    actual_confidence: float | None = Field(ge=0.0, le=1.0)
    planned_source: Source
    actual_source: Source
    regions: list[RegionPlannedVsActual] = Field(
        description=(
            "Every region in either estimate, sorted by max(planned, actual) desc, then region_id."
        )
    )
    planned_regional: RegionalLoadResult = Field(
        description="The planned session's full regional estimate (factors, unmapped)."
    )
    actual_stale: bool = Field(
        description=(
            "True when the logged estimate was computed with another kb_version or "
            "engine_version than the planned one; the caller should recompute it first."
        )
    )
    kb_version: str
    engine_version: str
    unit: str = "AU"
    label: str = "Estimated"


DigestCode = Literal[
    "total_above_4_week_average",
    "total_below_4_week_average",
    "region_above_previous_week",
    "region_below_previous_week",
    "few_days_logged",
    "stale_estimates",
]
"""Stable keys of the coach digest observations (docs/LOAD_MODEL.md section 10.3)."""


class DigestObservation(BaseModel):
    """One descriptive observation about an athlete's week, relative to their own history.

    Never a risk indicator: the threshold that selects it is a "worth reviewing" presentation
    descriptor (LOAD_MODEL.md section 10.3).
    """

    model_config = ConfigDict(extra="forbid")

    code: DigestCode
    region_id: str | None = Field(default=None, description="Set for the region codes only.")
    pct: float | None = Field(
        default=None,
        description="The unrounded change (%) behind the observation; null for count codes.",
    )
    count: int | None = Field(
        default=None,
        ge=0,
        description="days_logged (few_days_logged) or stale estimates (stale_estimates).",
    )
    text: str = Field(description="Descriptive sentence from a fixed template.")


class DigestEntry(BaseModel):
    """One athlete's observations for one week of the coach exception digest."""

    model_config = ConfigDict(extra="forbid")

    athlete_ref: str = Field(min_length=1)
    start: dt.date
    end: dt.date
    observations: list[DigestObservation] = Field(min_length=1)
    threshold_pct: float = Field(gt=0.0)
    confidence: float | None = Field(ge=0.0, le=1.0)
    source: Source | None
    kb_version: str
    engine_version: str
    unit: str = "AU"
    label: str = "Estimated"
