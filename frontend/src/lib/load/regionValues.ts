/**
 * The 21 mapped regions of a week as one ranked list: value (the total, or one load type when
 * a filter is active) and level compared with the athlete's own reference (docs/DESIGN.md 16.9).
 * Every screen that colours, ranks or compares regions goes
 * through here so the numbers agree everywhere.
 */
import type { RegionSummary, RegionalReference, WeeklySummary } from "@/lib/api/types";
import { loadLevel, type LoadLevel } from "./levels";
import { scaleOf, shareOf } from "./reference";
import { MAPPED_REGION_IDS, WHOLE_BODY_ID, regionName } from "./regions";
import { addDays } from "./week";

export type RegionValue = {
  id: string;
  name: string;
  /** The API summary, or an empty one for a region the engine produced nothing for. */
  region: RegionSummary;
  /** The total, or `by_load_type[loadType]` when a filter is active. */
  value: number;
  /** From `share` and the unchanged band cut-offs (`lib/load/levels.ts`). */
  level: LoadLevel;
  /**
   * `value` over the reference: the athlete's highest region in the shown week or the logged
   * weeks among the 4 before it (`lib/load/reference.ts`), under the same filter. 0..1.
   */
  share: number;
  /** Earlier logged weeks behind the reference; 0 = none; null = the API sent no reference. */
  referenceWeeks: number | null;
  /** The load-type filter this row was ranked under, or null for the totals. */
  loadType: string | null;
};

export type RankOptions = {
  /** `WeeklySummary.regional_reference`: what levels and shares are compared with. */
  reference?: RegionalReference | null;
  /** A load-type id to filter by, or null for the totals. */
  loadType?: string | null;
  /**
   * The week's start, so a region the engine produced nothing for gets seven zero `by_day`
   * entries aligned with the week. Inferred from the other regions' `by_day` when omitted.
   */
  start?: string | null;
};

/** The week start the regions' `by_day` entries begin on, if any region has them. */
export function weekStartOf(regions: RegionSummary[]): string | undefined {
  return regions.find((region) => region.by_day.length > 0)?.by_day[0]?.date;
}

/**
 * A region the engine produced nothing for this week, so screens can still show it as 0. With
 * a week `start` the seven `by_day` entries are zero days; without one the list is empty.
 */
export function emptyRegion(regionId: string, start?: string): RegionSummary {
  return {
    region_id: regionId,
    name: regionName(regionId),
    total: 0,
    confidence: null,
    by_load_type: {},
    top_contributors: [],
    sessions: 0,
    change_vs_previous_week_pct: null,
    change_vs_4_week_average_pct: null,
    surface_adjusted: false,
    by_day: start ? Array.from({ length: 7 }, (_, index) => ({ date: addDays(start, index), total: 0 })) : [],
  };
}

/**
 * True when the week before `week` was logged, so a region without a delta means "no estimate
 * last week" rather than "nothing to compare with". Uses `previous_week.logged` (launch final L4,
 * the engine's own rule) when the response carries it; otherwise falls back to "the engine set
 * the week-level change, or some region's change", which it does only for a logged previous week
 * (that fallback misses a logged week whose load was all 0).
 */
export function hasPreviousWeek(week: Pick<WeeklySummary, "change_vs_previous_week_pct" | "regions" | "previous_week">): boolean {
  if (week.previous_week) return week.previous_week.logged;
  return (
    week.change_vs_previous_week_pct !== null ||
    week.regions.some((region) => region.change_vs_previous_week_pct !== null)
  );
}

/** The value a region contributes under the current filter. */
export function regionValueOf(region: RegionSummary | undefined, loadType: string | null | undefined): number {
  if (!region) return 0;
  if (!loadType) return region.total;
  return region.by_load_type[loadType] ?? 0;
}

/**
 * All 21 mapped regions, largest first (ties by id), with levels and shares relative to the
 * reference. No change vs last week or vs the 4-week average is carried: no screen shows a
 * region's percentage change since the medical-biomechanics review (4.2, 2026-12-04). The
 * whole-body summary is left out.
 */
export function rankRegions(regions: RegionSummary[], options: RankOptions = {}): RegionValue[] {
  const loadType = options.loadType ?? null;
  const start = options.start ?? weekStartOf(regions);
  const byId = new Map(regions.map((region) => [region.region_id, region]));

  const rows = MAPPED_REGION_IDS.map((id) => {
    const region = byId.get(id) ?? emptyRegion(id, start);
    return { id, region, value: regionValueOf(region, loadType) };
  });
  const scale = scaleOf(regions, options.reference, loadType);

  return rows
    .map((row) => ({
      id: row.id,
      name: regionName(row.id, row.region.name),
      region: row.region,
      value: row.value,
      level: loadLevel(row.value, scale.region),
      share: shareOf(row.value, scale.region),
      referenceWeeks: scale.weeks,
      loadType,
    }))
    .sort((a, b) => b.value - a.value || a.id.localeCompare(b.id));
}

/** The whole-body (systemic) summary of a week, or an empty one aligned with the week when its start is known. */
export function wholeBodyOf(regions: RegionSummary[], start?: string | null): RegionSummary {
  return regions.find((region) => region.region_id === WHOLE_BODY_ID) ?? emptyRegion(WHOLE_BODY_ID, start ?? weekStartOf(regions));
}
