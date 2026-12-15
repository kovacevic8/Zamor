"""Outputs of the deterministic load engine. All values are relative (arbitrary units, AU).

Nothing here is a force, a tissue stress or an injury-risk score. Every estimate carries its
confidence, its source, `kb_version` and (from Phase 2) `engine_version` so the UI can
explain it.
"""

import datetime as dt
from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.knowledge.models import MappingConfidence, StructureKind
from app.schemas.ai_estimate import AiActivityEstimate, AiAdjustment, AiReasonCode, AiState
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


AI_REF_PREFIX = "ai:"
"""Prefix of the `canonical_id` of an AI-derived contribution. Knowledge-base ids match
`^[a-z0-9_]+$`, so a prefixed reference can never collide with one."""

Provenance = Literal["table", "ai"]
"""Where a contribution's weights came from: a knowledge-base entry (`table`) or a stored AI
profile checked and computed by the engine (`ai`; ADR 0003)."""


class Contribution(BaseModel):
    """One activity's part of one exposure.

    `provenance` (2026-12-03) defaults to `table`, so rows stored before the AI estimator load
    unchanged. For `ai` the `canonical_id` is the opaque reference of the stored profile
    (`AI_REF_PREFIX` + id), never a knowledge-base id and never the athlete's words.
    """

    model_config = ConfigDict(extra="forbid")

    activity_index: int = Field(ge=0)
    canonical_id: str
    value: float = Field(ge=0.0)
    provenance: Provenance = "table"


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
    ai_state: AiState | None = Field(
        default=None,
        description=(
            "Under `AI_ESTIMATE_POLICY=unmatched` (ADR 0003): `pending` while an AI estimate "
            "is on its way, `not_estimated` when there is none (`ai_reason_code` says why). "
            "Null when the policy is off and for rows stored before it."
        ),
    )
    ai_reason_code: AiReasonCode | None = None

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
    base_unit: Literal["minutes", "reps", "sets", "count"]
    base_units: float = Field(
        ge=0.0, description="duration_min | sets x reps | sets (engine 0.8.0) | count"
    )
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
    ai_adjustment: AiAdjustment | None = Field(
        default=None,
        description=(
            "Policy `always` (LOAD_MODEL.md section 14.16): the stored AI profile applied to "
            "this table activity and the levels it moved (each by at most one). Null when no "
            "profile was applied: the estimate is then the table's alone."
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
    ai_estimates: list[AiActivityEstimate] = Field(
        default_factory=list,
        description=(
            "One entry per activity the knowledge base does not know whose exposure was "
            "computed from a stored AI profile (ADR 0003, LOAD_MODEL.md section 14), in "
            "activity order. Empty when the policy is off and for rows stored before it."
        ),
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


class DayState(StrEnum):
    """What is known about one day (2026-12-02, docs/LOAD_MODEL.md section 6.16). A rest day and
    a not-logged day both add 0 AU; the state says which zero is known rest."""

    LOGGED = "logged"
    """At least one session is dated on the day."""
    REST = "rest"
    """No session, and the athlete marked the day as a rest day."""
    NOT_LOGGED = "not_logged"
    """No session and no rest mark, on a day up to today: missing information, not rest."""
    UPCOMING = "upcoming"
    """After today in the athlete's timezone: still to come."""


class DailyLoad(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    session_rpe_load: float = Field(ge=0.0, description="Sum over the day's sessions (AU).")
    sessions: int = Field(ge=0)
    logged: bool
    state: DayState | None = Field(
        default=None,
        description=(
            "Logged, rest day, not logged or still to come (2026-12-02). Set by `GET "
            "/load/weekly` for the athlete's own view; null in the engine's own output and in "
            "shared views."
        ),
    )


class WeekCoverage(BaseModel):
    """Which days the week's numbers rest on (2026-12-02, docs/LOAD_MODEL.md section 6.16).
    Counts only: no total, comparison or average is changed by them."""

    model_config = ConfigDict(extra="forbid")

    today: dt.date = Field(description="Today in the athlete's timezone, as used for the states.")
    days_elapsed: int = Field(ge=0, le=7, description="Days of the week up to today.")
    days_logged: int = Field(ge=0, le=7)
    rest_days: int = Field(ge=0, le=7, description="Days marked as rest, with no session.")
    days_not_logged: int = Field(
        ge=0, le=7, description="Elapsed days with neither a session nor a rest mark."
    )
    days_upcoming: int = Field(ge=0, le=7)
    completeness: float | None = Field(
        ge=0.0,
        le=1.0,
        description="(days_logged + rest_days) / days_elapsed; null before the week starts.",
    )
    previous_week_days_not_logged: int | None = Field(
        ge=0,
        description=(
            "Not-logged days in the week before (behind `change_vs_previous_week_pct`), "
            "counted from the athlete's first session; null when that week is before it."
        ),
    )
    four_week_days_not_logged: int | None = Field(
        ge=0,
        description=(
            "Not-logged days in the 28 days before `start` (behind the 4-week averages), "
            "counted from the athlete's first session; null when all of them are before it."
        ),
    )
    ewma_7_days_not_logged: int | None = Field(
        ge=0,
        description=(
            "Not-logged days among the 7 days ending at `end`, counted up to today and from "
            "the athlete's first session (the days that weigh most in `ewma_7`); null without "
            "any session or when none of those days can be counted."
        ),
    )
    ewma_28_days_not_logged: int | None = Field(
        ge=0, description="The same over the 28 days ending at `end` (`ewma_28`)."
    )


class SportShare(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sport: Sport
    session_rpe_load: float = Field(ge=0.0)
    pct: float = Field(ge=0.0, description="Share of the weekly total; the shares sum to 100.")


class Contributor(BaseModel):
    """One activity's share of a region's weekly exposure: a knowledge-base activity, or (with
    `provenance` `ai`) an activity estimated from a stored AI profile, named generically."""

    model_config = ConfigDict(extra="forbid")

    canonical_id: str
    name: str
    provenance: Provenance = "table"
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
            "Dominant/non-dominant split (engine 0.3.0, LOAD_MODEL.md section 8) for the "
            "upper-limb regions (shoulder, upper_arm, elbow, forearm_wrist, hand; upper_arm and "
            "hand from engine 0.5.1); null without handedness, for other regions, or when no "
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
    ai_state: AiState | None = None
    ai_reason_code: AiReasonCode | None = None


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
    matched_activities: int | None = Field(
        default=None,
        ge=0,
        description=(
            "How many of the session's activities were matched to the knowledge base and so "
            "stand behind its region estimates (2026-12-02); with `unmapped` it gives 'N of M "
            "activities matched'. Null when the stored estimate predates per-activity factors. "
            "Set by `GET /load/weekly`; the engine's own output leaves it null."
        ),
    )
    ai_estimated_activities: int = Field(
        default=0,
        ge=0,
        description=(
            "How many of the session's activities are estimated from an AI profile (ADR 0003). "
            "They are not counted in `matched_activities` or `unmapped`."
        ),
    )
    canonical_ids: list[str] = Field(
        default_factory=list,
        description=(
            "Launch final L4: the distinct contribution ids (`canonical_id`: knowledge-base "
            "activity ids, and `ai:` profile references) that "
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


class WeeklyTennisCounts(BaseModel):
    """Weekly tennis counts beside the load (2026-12-02, docs/LOAD_MODEL.md section 9.4): sets
    from the match scores the athlete entered, minutes of match play, and one labelled estimate
    of match serves where none was stated. Counts, not AU; never a limit, a target or a risk
    indicator. Set by `GET /load/weekly` for the athlete's own view only (sets come from
    `matches`, a different sharing category than `load`)."""

    model_config = ConfigDict(extra="forbid")

    sets: int = Field(ge=0, description="Sets in the scores of the week's matches (stated).")
    matches: int = Field(ge=0, description="Matches recorded in the week's sessions.")
    matches_without_score: int = Field(
        ge=0, description="Matches with no set score (none entered, `ret` or `w/o`): 0 sets."
    )
    match_minutes: float = Field(
        ge=0.0, description="Sum of `duration_min` over the week's `tennis_match` activities."
    )
    match_activities_without_minutes: int = Field(
        ge=0, description="`tennis_match` activities without a duration: they add 0 minutes."
    )
    match_minutes_source: Source | None = Field(
        description="Least certain source among the counted match activities; null without any."
    )
    serves_estimated_from_sets: int = Field(
        ge=0,
        description=(
            "`sets x serves_per_set_assumed` over the sessions that have sets and no stated "
            "match serve count; 0 when none. An estimate, shown next to `serves.total` (the "
            "stated count) and never added into it."
        ),
    )
    sets_behind_serve_estimate: int = Field(
        ge=0, description="The sets the serve estimate is built from."
    )
    serves_per_set_assumed: int = Field(
        ge=1, description="The assumption behind the estimate (a population default)."
    )
    serves_estimate_confidence: float | None = Field(
        ge=0.0, le=1.0, description="Fixed placeholder for the estimate; null when it is 0."
    )
    serves_estimate_source: Source | None = Field(
        description="Source of the estimate's input (the reported sets); null when it is 0."
    )
    previous_week_sets: int | None = Field(
        ge=0, description="Sets in the week before; null when that week has no session."
    )
    previous_week_match_minutes: float | None = Field(
        ge=0.0, description="Match minutes in the week before; null when it has no session."
    )
    games_played: int = Field(
        default=0,
        ge=0,
        description=(
            "2026-12-04: sum of the games the athlete entered on the week's matches "
            "(`matches.games_played`). Entered by hand; never worked out from a score."
        ),
    )
    matches_without_games: int = Field(
        default=0,
        ge=0,
        description="Matches of the week with no games entered: they add 0 to `games_played`.",
    )
    previous_week_games_played: int | None = Field(
        default=None,
        ge=0,
        description="Games entered in the week before; null when that week has no session.",
    )
    serves_estimate_label: str = "Estimated"
    serves_estimate_note: str = Field(
        default=(
            "Assumes about 40 serves per set. Counts per set vary a lot between players and "
            "are usually lower in women's matches."
        ),
        description="Fixed explanation of the sets-based serve estimate (engine 0.8.0).",
    )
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


class RegionalReference(BaseModel):
    """What a region's level and colour are scaled against (2026-12-02, docs/LOAD_MODEL.md
    section 6.15): the largest values the athlete's own recent weeks reached, so a light week
    no longer reaches the top band. Built from the shown week plus those of the 4 previous
    weeks that have a logged session. Values are on the regional scale (never a share of the
    session load, never a limit or a target)."""

    model_config = ConfigDict(extra="forbid")

    weeks: int = Field(
        ge=0,
        le=4,
        description=(
            "How many of the 4 previous weeks have a logged session and so stand behind the "
            "reference. 0: only the shown week (regions are compared with each other)."
        ),
    )
    region: float = Field(
        ge=0.0,
        description="Largest weekly total of any single mapped region (whole_body excluded).",
    )
    region_day: float = Field(
        ge=0.0,
        description="Largest single-day total of any single mapped region (whole_body excluded).",
    )
    whole_body: float = Field(ge=0.0, description="Largest weekly total of `whole_body`.")
    by_load_type: dict[str, float] = Field(
        description="Per load type: the largest weekly value of any single mapped region."
    )
    whole_body_by_load_type: dict[str, float] = Field(
        description="Per load type: the largest weekly value of `whole_body`."
    )


class StructureLoad(BaseModel):
    """One muscle, tendon, fascia or ligament's part of its region's estimate (engine 0.6.0,
    docs/LOAD_MODEL.md section 13). The region's value shared out by knowledge-base shares
    that are expert estimates pending a sport scientist's review: no validated method exists
    for splitting load between the muscles of a region. Relative AU, not a force."""

    model_config = ConfigDict(extra="forbid")

    structure_id: str
    region_id: str
    value: float = Field(
        gt=0.0,
        description=(
            "Arbitrary units (AU) on the regional scale; the values of one region's structures "
            "sum to that region's total. Relative, not a force."
        ),
    )
    share_of_region: float = Field(
        gt=0.0, le=1.0, description="`value` / the region's total, in (0, 1]."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description=(
            "The region's confidence x `STRUCTURE_SPLIT_CONFIDENCE` (0.5): the split adds an "
            "unvalidated step on top of the region estimate."
        ),
    )
    source: Source = Field(description="The source of the region estimate it was split from.")
    display: Literal["group"] = Field(
        default="group",
        description=(
            "How a client shows the row (engine 0.8.0, LOAD_MODEL.md section 13.7): `group` "
            "means shade the structure by its muscle group (`region_id`, with the group's "
            "value from `muscle_view`), never by this row's own `value`. The split is still "
            "computed and stored; it is not shown as a per-muscle number or shade."
        ),
    )


class StructureReference(BaseModel):
    """What a structure's level and colour are scaled against (engine 0.6.0, docs/LOAD_MODEL.md
    section 13.6), built like `RegionalReference`: the shown week plus those of the 4 previous
    weeks that have a logged session. Never a limit or a target."""

    model_config = ConfigDict(extra="forbid")

    weeks: int = Field(
        ge=0,
        le=4,
        description=(
            "How many of the 4 previous weeks have a logged session and so stand behind the "
            "reference. 0: only the shown week (structures are compared with each other)."
        ),
    )
    structure: float = Field(
        ge=0.0, description="Largest weekly value of any single structure in those weeks."
    )


# --- engine 0.8.0: muscle view, session types, strength dose, sites ---------------------------

MUSCLE_LOAD_TYPE = "muscular"
"""The one load type the muscle view reads (docs/LOAD_MODEL.md section 6.17)."""


class SessionMuscleRegion(BaseModel):
    """One muscle group's estimate in a session's muscle view: the region's `muscular` exposure
    only. No `by_day`: that is a weekly aggregate (`MuscleRegion`)."""

    model_config = ConfigDict(extra="forbid")

    region_id: str
    name: str
    value: float = Field(
        gt=0.0, description="Sum of the region's `muscular` exposures (AU); relative, not a force."
    )
    confidence: float = Field(
        ge=0.0, le=1.0, description="Value-weighted mean confidence of those exposures."
    )
    sessions: int = Field(ge=1, description="Distinct sessions with muscular exposure here.")


class MuscleRegion(SessionMuscleRegion):
    """One muscle group's estimate in the weekly muscle view: the same, plus the daily values."""

    by_day: list[RegionDay] = Field(
        description=(
            "The value per day, 7 entries with the dates of `WeeklySummary.days`, summing to "
            "`value`."
        ),
    )


class MuscleReference(BaseModel):
    """What muscle-view levels are scaled against (LOAD_MODEL.md section 6.17): the athlete's
    own highest muscular region value in the shown week and the logged weeks among the 4 before
    it. Never a limit or a target."""

    model_config = ConfigDict(extra="forbid")

    weeks: int = Field(
        ge=0, le=4, description="How many of the 4 previous weeks have a logged session."
    )
    region: float = Field(
        ge=0.0, description="Largest weekly muscular value of any single region in those weeks."
    )
    region_day: float = Field(
        ge=0.0, description="Largest single-day muscular value of any single region."
    )


class MuscleView(BaseModel):
    """The body estimate the app shows from engine 0.8.0: muscle groups only. Per region, the
    exposure of load type `muscular` and nothing else; joint, tendon, impact, deceleration and
    neuromuscular exposure are not part of it (tendon, joint and bone are described by the
    counts in `sites`). `whole_body` is never listed. Values are read from the stored
    exposures; nothing is recomputed."""

    model_config = ConfigDict(extra="forbid")

    load_type: Literal["muscular"] = "muscular"
    regions: list[MuscleRegion] = Field(description="Value desc, then region id.")
    reference: MuscleReference | None = Field(
        description=(
            "The muscle view's own reference. In a session's view it is the reference of the "
            "Monday-to-Sunday week that holds the session; null where that week cannot be read."
        )
    )
    confidence: float | None = Field(
        ge=0.0, le=1.0, description="Value-weighted mean over `regions`; null when empty."
    )
    source: Source | None = Field(
        description="Least certain source of the estimates behind it; null when empty."
    )
    unit: str = "AU"
    label: str = "Estimated"


class SessionMuscleView(MuscleView):
    """`MuscleView` for one session: the same fields, the rows without `by_day`."""

    regions: list[SessionMuscleRegion] = Field(  # type: ignore[assignment]
        description="Value desc, then region id."
    )


SessionType = Literal["court", "match", "gym", "conditioning", "other"]
"""Session-type buckets of the weekly summary (LOAD_MODEL.md section 6.18), from the activity
kinds: `sport_drill` -> court, `match` -> match, `strength` -> gym, `conditioning` ->
conditioning, everything else -> other."""


class SessionTypeLoad(BaseModel):
    """One session type's part of the week (LOAD_MODEL.md section 6.18). Counts and sums of
    what was logged; no limit, no target."""

    model_config = ConfigDict(extra="forbid")

    type: SessionType
    session_rpe_load: float = Field(
        ge=0.0,
        description="Session-RPE load (AU) attributed to this type; the five sum to the "
        "week's `total_session_rpe_load`.",
    )
    minutes: float = Field(ge=0.0, description="Minutes attributed to this type.")
    sessions: int = Field(
        ge=0,
        description=(
            "Sessions with at least one activity of this type. A session with several types "
            "counts once in each, so the five can sum to more than the week's sessions."
        ),
    )


class StrengthLiftTotals(BaseModel):
    """One lift's counts over one week (LOAD_MODEL.md section 16)."""

    model_config = ConfigDict(extra="forbid")

    sets: int = Field(ge=0, description="Sum of the stated sets.")
    reps: int = Field(ge=0, description="Sum of sets x reps over the entries that state both.")
    heaviest_kg: float | None = Field(
        ge=0.0, description="Largest stated weight; null when no entry states one."
    )
    volume_load_kg: float = Field(
        ge=0.0,
        description=(
            "Sum of sets x reps x kg over the entries that state all three. In kg; never "
            "converted to AU and never part of any load estimate."
        ),
    )
    hard_sets: int = Field(
        ge=0,
        description=(
            "Sets of entries that were hard: effort 7 or more, or intensity high / very high "
            "(the entry's own rating, else the session's)."
        ),
    )
    entries: int = Field(ge=0, description="Logged entries of the lift.")
    entries_without_volume: int = Field(
        ge=0,
        description="Entries missing sets, reps or kg: they add nothing to `volume_load_kg`.",
    )


class StrengthLift(StrengthLiftTotals):
    """One lift this week, with the last completed week beside it."""

    canonical_id: str | None = Field(
        description="Knowledge-base id; null for a lift the knowledge base does not know."
    )
    name: str = Field(
        description="Knowledge-base name, or the athlete's own words for an unknown lift."
    )
    previous_week: StrengthLiftTotals | None = Field(
        description=(
            "The same counts over the week before (start-7..start-1); null when that week has "
            "no logged session. A lift absent from a logged week reads as zeros."
        )
    )


class WeeklyStrength(BaseModel):
    """Strength dose of the week as the athlete logged it (engine 0.8.0, LOAD_MODEL.md section
    16): sets, reps, heaviest weight, volume load in kg and hard sets per lift. Reported counts,
    not AU and not a load estimate; no limit, no target. Set by `GET /load/weekly` for the
    athlete's own view."""

    model_config = ConfigDict(extra="forbid")

    lifts: list[StrengthLift] = Field(
        description=(
            "Lifts logged this week or last week (activities of kind `strength`), by this "
            "week's volume load desc, then sets desc, then name."
        )
    )
    sets: int = Field(ge=0)
    volume_load_kg: float = Field(ge=0.0)
    hard_sets: int = Field(ge=0)
    previous_week_logged: bool
    previous_week_sets: int | None = Field(ge=0)
    previous_week_volume_load_kg: float | None = Field(ge=0.0)
    previous_week_hard_sets: int | None = Field(ge=0)
    hard_effort_from: float = Field(description="The effort rating from which a set is hard.")
    unit: str = "kg"
    label: str = "Reported"


SiteBasisOut = Literal["stated", "estimated", "logged"]


class SiteFact(BaseModel):
    """One plain count about a site (LOAD_MODEL.md section 15). `basis` says where it comes
    from: `stated` (a count or a profile answer the athlete gave), `estimated` (one labelled
    estimate built from a stated count) or `logged` (summed from the log). Never a level, a
    share or a comparison with a limit."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    value: float | str = Field(
        description="This week's count; text for a profile fact (e.g. `two_handed`)."
    )
    unit: str | None = Field(description="`serves`, `sets`, `min` or `m`; null for text.")
    basis: SiteBasisOut
    previous_week_value: float | None = Field(
        default=None,
        description=(
            "The same count over the last completed week (start-7..start-1); null when that "
            "week has no logged session, and for text."
        ),
    )


class SiteSummary(BaseModel):
    """A joint, tendon or bone site and the counts logged for it. Defined in the knowledge
    base (`sites.yaml`, expert-set). No estimate is computed for a site."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    facts: list[SiteFact] = Field(min_length=1)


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
    ewma_7: float | None = Field(
        description=(
            "7-day weighted average at the week's end. Engine 0.8.0: it advances only on days "
            "with a session-RPE load or a rest mark; not-logged days are skipped, not counted "
            "as 0 (LOAD_MODEL.md section 6.6). Null when no day was fed."
        )
    )
    ewma_28: float | None = Field(description="The same with a 28-day span.")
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
    coverage: WeekCoverage | None = Field(
        default=None,
        description=(
            "Which days the week's numbers rest on: logged, rest, not logged, still to come "
            "(LOAD_MODEL.md section 6.16). Set by `GET /load/weekly` for the athlete's own "
            "view; null in the engine's own output and in shared views."
        ),
    )
    tennis: WeeklyTennisCounts | None = Field(
        default=None,
        description=(
            "Sets, match minutes and a labelled sets-based serve estimate (LOAD_MODEL.md "
            "section 9.4). Set by `GET /load/weekly` for the athlete's own view; null in the "
            "engine's own output and in shared views."
        ),
    )
    regional_reference: RegionalReference | None = Field(
        default=None,
        description=(
            "What region levels and colours are scaled against: the athlete's own highest "
            "region values in the shown week and the logged weeks among the 4 before it "
            "(LOAD_MODEL.md section 6.15). Set by `GET /load/weekly`; the engine's own "
            "`weekly_summary` output leaves it null."
        ),
    )
    structures: list[StructureLoad] = Field(
        default_factory=list,
        description=(
            "Each region's weekly total shared out between its muscles, tendons, fascia and "
            "ligaments (engine 0.6.0, LOAD_MODEL.md section 13): one row per structure with a "
            "value above 0, largest first then by id. The rows of one region sum to that "
            "region's `total`; `whole_body` has none. Estimates from knowledge-base shares "
            "pending a sport scientist's review, not forces. Set by `GET /load/weekly`; the "
            "engine's own `weekly_summary` output leaves it empty."
        ),
    )
    structure_reference: StructureReference | None = Field(
        default=None,
        description=(
            "What structure levels and colours are scaled against: the athlete's own highest "
            "single structure in the shown week and the logged weeks among the 4 before it "
            "(LOAD_MODEL.md section 13.6). Set by `GET /load/weekly`; the engine's own "
            "`weekly_summary` output leaves it null."
        ),
    )
    sessions_without_load: int | None = Field(
        default=None,
        ge=0,
        description=(
            "How many of the week's `sessions` have no session-RPE load (no duration or no "
            "session RPE): they add 0 AU to every total while their day still counts as "
            "logged. Set by `GET /load/weekly`; the engine's own output leaves it null."
        ),
    )
    four_week_baseline_weeks: int | None = Field(
        default=None,
        ge=0,
        le=4,
        description=(
            "How many of the 4 previous weeks stand behind `change_vs_4_week_average_pct` "
            "(logged, with a session-RPE total above 0). Set by `GET /load/weekly`; the "
            "engine's own output leaves it null."
        ),
    )
    four_week_logged_weeks: int | None = Field(
        default=None,
        ge=0,
        le=4,
        description=(
            "How many of the 4 previous weeks stand behind the regions' and the serves' "
            "`change_vs_4_week_average_pct` (any session logged). Set by `GET /load/weekly`; "
            "the engine's own output leaves it null."
        ),
    )
    ewma_settling_days: int = Field(
        default=42,
        description=(
            "How many fed days the rolling averages need before a client stops calling them "
            "still settling (engine 0.8.0, LOAD_MODEL.md section 6.6). A presentation length, "
            "not a threshold on load."
        ),
    )
    ewma_days_fed: int = Field(
        default=0,
        ge=0,
        description=(
            "Days fed into `ewma_7` and `ewma_28` up to the week's end: days with a "
            "session-RPE load plus days marked as rest. Not-logged days, days whose sessions "
            "all lack a load and days after today are skipped and not counted."
        ),
    )
    muscle_view: MuscleView | None = Field(
        default=None,
        description=(
            "Engine 0.8.0: the week's body estimate as muscle groups only, with its own "
            "reference (LOAD_MODEL.md section 6.17). Set by `GET /load/weekly`; the engine's "
            "own `weekly_summary` output leaves it null."
        ),
    )
    by_session_type: list[SessionTypeLoad] = Field(
        default_factory=list,
        description=(
            "Engine 0.8.0: load, minutes and sessions per session type, always the five types "
            "in the order court, match, gym, conditioning, other (LOAD_MODEL.md section 6.18). "
            "Set by `GET /load/weekly` for the athlete's own view; empty elsewhere."
        ),
    )
    hard_days: int | None = Field(
        default=None,
        ge=0,
        le=7,
        description=(
            "Days of the week with a session whose effort rating is 7 or more. A plain count. "
            "Set by `GET /load/weekly` for the athlete's own view; null elsewhere."
        ),
    )
    rest_days: int | None = Field(
        default=None,
        ge=0,
        le=7,
        description=(
            "Days of the week marked as rest (the same number as `coverage.rest_days`). Set by "
            "`GET /load/weekly` for the athlete's own view; null elsewhere."
        ),
    )
    strength: WeeklyStrength | None = Field(
        default=None,
        description=(
            "Engine 0.8.0: sets, reps, heaviest weight, volume load (kg) and hard sets per "
            "lift, with the week before (LOAD_MODEL.md section 16). Set by `GET /load/weekly` "
            "for the athlete's own view; null elsewhere."
        ),
    )
    sites: list[SiteSummary] = Field(
        default_factory=list,
        description=(
            "Engine 0.8.0: joint, tendon and bone sites described by plain counts of what was "
            "logged, this week and the last completed week (LOAD_MODEL.md section 15). A fact "
            "with nothing logged is omitted, as is a site without facts. Set by `GET "
            "/load/weekly` for the athlete's own view; empty elsewhere."
        ),
    )
    first_session_date: dt.date | None = Field(
        default=None,
        description=(
            "The athlete's earliest session date up to the week's end: the day the EWMA "
            "series starts, so a client can say how many days of data `ewma_7` and `ewma_28` "
            "rest on. Null without any session. Set by `GET /load/weekly`; the engine's own "
            "output leaves it null."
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
    estimator_version: str | None = Field(
        default=None,
        description=(
            "Rulebook, prompt and schema versions of the AI estimator when the estimate has AI "
            "parts (ADR 0003), else null. A row whose value differs from the current one is "
            "stale."
        ),
    )
    estimator_model: str | None = Field(
        default=None, description="Model id behind the AI parts, else null."
    )
    unit: str = "AU"
    label: str = "Estimated"


ActivityEstimateState = Literal["table", "ai_estimated", "ai_pending", "not_estimated"]
NotEstimatedReason = Literal[
    "no_match",
    "unknown_id",
    "missing_quantity",
    "cannot_estimate",
    "check_failed",
    "provider_failed",
    "daily_cap",
    "not_requested",
]
"""`no_match` / `unknown_id`: not in the knowledge base and the AI policy is off (or the row
predates it). `missing_quantity`: no stated minutes, sets or count. The rest are the AI
estimator's `AiReasonCode` values."""


class ActivityExplanation(BaseModel):
    """One row of "How was this calculated?" for one activity of a session."""

    model_config = ConfigDict(extra="forbid")

    position: int = Field(ge=0)
    name_raw: str
    canonical_id: str | None
    name: str | None = Field(description="Knowledge-base name when the id is known.")
    factors: ActivityFactors | None
    unmapped_reason: str | None
    estimate_state: ActivityEstimateState = Field(
        description=(
            "`table`: matched in the knowledge base and computed from its entry. "
            "`ai_estimated`: not in the table; computed from a stored AI profile (`ai`). "
            "`ai_pending`: not in the table; an AI estimate is on its way. "
            "`not_estimated`: no region estimate; `not_estimated_reason` says why."
        )
    )
    not_estimated_reason: NotEstimatedReason | None = None
    ai: AiActivityEstimate | None = Field(
        default=None, description="The AI estimate's inputs, levels and checked values."
    )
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
    regional_reference: RegionalReference | None = Field(
        default=None,
        description=(
            "The `regional_reference` of the Monday-to-Sunday week that contains the session "
            "(LOAD_MODEL.md section 6.15), so a client can scale this session's region values "
            "the same way as the week's. Additive (2026-12-02)."
        ),
    )
    muscle_view: SessionMuscleView | None = Field(
        default=None,
        description=(
            "Engine 0.8.0: this session's body estimate as muscle groups only (the `muscular` "
            "exposures of `estimate.regional`), with the muscle reference of the session's "
            "week (LOAD_MODEL.md section 6.17)."
        ),
    )


class RecomputeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recomputed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    kb_version: str
    engine_version: str
    ai_estimates_scheduled: int = Field(
        default=0,
        ge=0,
        description=(
            "AI estimates scheduled to run after this response (ADR 0003): distinct unmatched "
            "activities without a stored profile, most recent sessions first, within the "
            "daily cap. 0 when the policy is off. No model call is made during the request."
        ),
    )
    ai_estimates_deferred: int = Field(
        default=0, ge=0, description="Distinct activities left for later by the daily cap."
    )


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


class KBStructureOut(BaseModel):
    """One muscle, tendon, fascia or ligament of the knowledge base (KB 0.6.0)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    kind: StructureKind
    region_id: str


class KBStructuresResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kb_version: str
    items: list[KBStructureOut]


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
