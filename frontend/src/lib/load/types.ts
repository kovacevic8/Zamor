/**
 * TEMPORARY hand-written DTO types for the Phase 2 load endpoints.
 *
 * These mirror the fixed interfaces in docs/PROGRESS.md ("Phase 2 — plan" > "Fixed interfaces")
 * so the Week and Body screens could be built before the backend endpoints existed (T4a).
 *
 * TODO(T4b): delete this file and replace every import with aliases into the generated
 * `src/lib/api/schema.d.ts` (`npm run gen:api`), exactly like `src/lib/api/types.ts` does for
 * the Phase 1 schemas. Nothing outside `src/lib/load/` and `src/components/load/` should
 * import from here.
 */

/** Arbitrary units: every load value is a relative estimate, never a force. */
export type LoadUnit = "AU";
export type EstimateLabel = "Estimated";

/** One day of the requested week. */
export type DailyLoad = {
  /** `YYYY-MM-DD` */
  date: string;
  session_rpe_load: number;
  sessions: number;
  /** True when at least one session was logged that day. */
  logged: boolean;
};

export type SportMixItem = {
  sport: string;
  session_rpe_load: number;
  /** Share of the weekly total, 0..100. */
  pct: number;
};

export type RegionContributor = {
  canonical_id: string;
  /** Knowledge-base display name. */
  name: string;
  value: number;
  /** Share of the region total, 0..100; the contributors of a region sum to 100 +- 0.1. */
  pct: number;
  sessions: number;
};

export type RegionSummary = {
  region_id: string;
  name: string;
  total: number;
  /** Value-weighted mean of the exposure confidences, null when nothing contributed. */
  confidence: number | null;
  by_load_type: Record<string, number>;
  top_contributors: RegionContributor[];
  sessions: number;
};

export type WeeklyUnmappedActivity = {
  session_id: string;
  session_date: string;
  activity_position: number;
  name_raw: string;
  reason: string;
};

export type WeeklyLoadResponse = {
  start: string;
  end: string;
  days: DailyLoad[];
  total_session_rpe_load: number;
  days_logged: number;
  /** days_logged / 7, 0..1 */
  completeness: number;
  /** Null when the daily spread is zero (undefined by the formula). */
  monotony: number | null;
  strain: number | null;
  ewma_7: number | null;
  ewma_28: number | null;
  change_vs_previous_week_pct: number | null;
  change_vs_4_week_average_pct: number | null;
  sport_mix: SportMixItem[];
  regions: RegionSummary[];
  unmapped: WeeklyUnmappedActivity[];
  /** Number of estimates computed with an older KB or engine version. */
  stale_estimates: number;
  kb_version: string;
  engine_version: string;
  unit: LoadUnit;
  label: EstimateLabel;
  confidence: number | null;
};

export type Contribution = {
  activity_index: number;
  canonical_id: string;
  value: number;
};

export type RegionExposure = {
  region_id: string;
  load_type: string;
  value: number;
  confidence: number;
  contributions: Contribution[];
};

export type UnmappedActivity = {
  activity_index: number;
  name_raw: string;
  reason: string;
};

/** The numbers the engine used for one mapped activity (docs/LOAD_MODEL.md section 4). */
export type ActivityFactors = {
  activity_index: number;
  canonical_id: string;
  base_unit: string;
  base_units: number;
  intensity: string;
  intensity_defaulted: boolean;
  intensity_multiplier: number;
  unit_scale: number;
  mapping_confidence: string;
  mapping_factor: number;
  scaled_units: number;
  confidence: number;
};

export type RegionalLoadResult = {
  kb_version: string;
  exposures: RegionExposure[];
  region_totals: Record<string, number>;
  unmapped: UnmappedActivity[];
  activity_factors: ActivityFactors[];
  unit: string;
  label: string;
};

export type LoadEstimate = {
  session_id: string;
  session_date: string;
  kb_version: string;
  engine_version: string;
  session_rpe_load: number | null;
  regional: RegionalLoadResult;
  confidence: number | null;
  computed_at: string;
  stale: boolean;
  unit: LoadUnit;
  label: EstimateLabel;
};

export type ExplainedActivity = {
  position: number;
  name_raw: string;
  canonical_id: string | null;
  name: string | null;
  factors: ActivityFactors | null;
  unmapped_reason: string | null;
  assumptions: string[];
  exposures: RegionExposure[];
};

export type SessionLoadExplanation = {
  estimate: LoadEstimate;
  activities: ExplainedActivity[];
  formula: string;
  kb_version: string;
  engine_version: string;
};

export type KBActivity = {
  id: string;
  name: string;
  sport: string;
  kind: string;
  base_unit: string;
};

export type KBActivitiesResponse = {
  kb_version: string;
  items: KBActivity[];
};

export type RecomputeResponse = {
  recomputed: number;
  skipped: number;
  kb_version: string;
  engine_version: string;
};
