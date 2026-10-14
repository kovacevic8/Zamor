/**
 * The 16 mapped regions of a week as one ranked list: value (the total, or one load type when
 * a filter is active), level relative to the largest region (docs/DESIGN.md section 1.4) and the
 * change vs last week (section 1.3). Every screen that colours, ranks or compares regions goes
 * through here so the numbers agree everywhere.
 */
import type { RegionSummary, WeeklySummary } from "@/lib/api/types";
import { loadLevel, type LoadLevel } from "./levels";
import { MAPPED_REGION_IDS, WHOLE_BODY_ID, regionName } from "./regions";
import { roundedChangePct } from "./format";
import { addDays } from "./week";

export type RegionValue = {
  id: string;
  name: string;
  /** The API summary, or an empty one for a region the engine produced nothing for. */
  region: RegionSummary;
  /** The total, or `by_load_type[loadType]` when a filter is active. */
  value: number;
  /** Relative to the largest of the 16 regions in the same period and filter. */
  level: LoadLevel;
  /**
   * Change vs last week in percent: the total's (engine 0.2.4,
   * `RegionSummary.change_vs_previous_week_pct`), or under a load-type filter that load type's
   * (engine 0.3.2, `RegionSummary.by_load_type_change_vs_previous_week_pct[loadType]`). Null
   * without a baseline (see `hadPrevious`).
   */
  deltaPct: number | null;
  /**
   * False when there was no previous week to compare with, so no row can show a delta. Always
   * false under a load-type filter: a null per-type change is hidden, never explained.
   */
  hadPrevious: boolean;
  /** The load-type filter this row was ranked under, or null for the totals. */
  loadType: string | null;
  /**
   * Change vs the athlete's average of the last 4 weeks in percent (engine 0.2.4,
   * `RegionSummary.change_vs_4_week_average_pct`); null without a baseline. Null under a
   * load-type filter.
   */
  fourWeekPct: number | null;
};

export type RankOptions = {
  /**
   * Whether the previous week had anything to compare with (`hasPreviousWeek`). Defaults to
   * "some region has a `change_vs_previous_week_pct`".
   */
  hadPrevious?: boolean;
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
 * All 16 mapped regions, largest first (ties by id), with levels relative to the largest and the
 * engine's deltas against the previous week (per load type under a filter, engine 0.3.2) and the
 * last 4 weeks (totals only). The whole-body stat is left out.
 */
export function rankRegions(regions: RegionSummary[], options: RankOptions = {}): RegionValue[] {
  const loadType = options.loadType ?? null;
  const hadPrevious =
    loadType === null &&
    (options.hadPrevious ?? regions.some((region) => region.change_vs_previous_week_pct !== null));
  const start = options.start ?? weekStartOf(regions);
  const byId = new Map(regions.map((region) => [region.region_id, region]));

  const rows = MAPPED_REGION_IDS.map((id) => {
    const region = byId.get(id) ?? emptyRegion(id, start);
    return { id, region, value: regionValueOf(region, loadType) };
  });
  const max = Math.max(0, ...rows.map((row) => row.value));

  return rows
    .map((row) => ({
      id: row.id,
      name: regionName(row.id, row.region.name),
      region: row.region,
      value: row.value,
      level: loadLevel(row.value, max),
      deltaPct: loadType
        ? (row.region.by_load_type_change_vs_previous_week_pct?.[loadType] ?? null)
        : row.region.change_vs_previous_week_pct,
      hadPrevious,
      loadType,
      fourWeekPct: loadType ? null : row.region.change_vs_4_week_average_pct,
    }))
    .sort((a, b) => b.value - a.value || a.id.localeCompare(b.id));
}

/** The whole-body (systemic) summary of a week, or an empty one aligned with the week when its start is known. */
export function wholeBodyOf(regions: RegionSummary[], start?: string | null): RegionSummary {
  return regions.find((region) => region.region_id === WHOLE_BODY_ID) ?? emptyRegion(WHOLE_BODY_ID, start ?? weekStartOf(regions));
}

export type RegionHighlights = {
  /** The largest region, or null when nothing was logged. */
  mostLoaded: RegionValue | null;
  /** The second largest region with a value, or null (its own level word is shown, never "High" by position). */
  nextHighest: RegionValue | null;
  /** The smallest region that still has a value, or null when at most one region has any. */
  leastLoaded: RegionValue | null;
};

/** The three stat cards of Today (docs/DESIGN.md section 4) from a ranked list. */
export function pickHighlights(ranked: RegionValue[]): RegionHighlights {
  const withValue = ranked.filter((row) => row.value > 0);
  const mostLoaded = withValue[0] ?? null;
  const nextHighest = withValue[1] ?? null;
  const last = withValue[withValue.length - 1] ?? null;
  const leastLoaded = withValue.length > 1 && last !== mostLoaded ? last : null;
  return { mostLoaded, nextHighest, leastLoaded };
}

/**
 * The regions whose value moved most vs last week, largest absolute change first. Only
 * meaningful changes: the region has an estimate this week and its change rounds to 5% or more
 * (a region that dropped to 0, or is "about the same", stays in the full region list instead).
 */
export function biggestChanges(ranked: RegionValue[], limit = 3): RegionValue[] {
  return ranked
    .filter((row) => row.deltaPct !== null && row.value > 0 && (roundedChangePct(row.deltaPct) ?? 0) !== 0)
    .sort((a, b) => Math.abs(b.deltaPct ?? 0) - Math.abs(a.deltaPct ?? 0) || a.id.localeCompare(b.id))
    .slice(0, limit);
}
