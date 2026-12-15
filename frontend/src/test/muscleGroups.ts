import type { MuscleView, Source } from "@/lib/api/types";
import { muscleWeek } from "@/lib/load/muscleView";
import { rankRegions, type RegionValue } from "@/lib/load/regionValues";
import { regionName } from "@/lib/load/regions";

export type TestGroups = { reference?: number | null; weeks?: number; confidence?: number; source?: Source };

/** A `WeeklySummary.muscle_view` with the given muscular value per region id (engine order: value desc, then id). */
export function muscleViewWith(values: Readonly<Record<string, number>>, { reference, weeks = 4, confidence = 0.3, source = "ai_estimated" }: TestGroups = {}): MuscleView {
  const regions = Object.entries(values)
    .map(([region_id, value]) => ({ region_id, name: regionName(region_id), value, confidence, sessions: 1, by_day: [] }))
    .sort((a, b) => b.value - a.value || a.region_id.localeCompare(b.region_id));
  const largest = Math.max(0, ...regions.map((row) => row.value));
  return {
    load_type: "muscular",
    regions,
    reference: reference === null ? null : { weeks, region: reference ?? largest, region_day: reference ?? largest },
    confidence: regions.length > 0 ? confidence : null,
    source: regions.length > 0 ? source : null,
    unit: "AU",
    label: "Estimated",
  };
}

/**
 * What the Body screen hands the Detailed body: the muscle groups of a week, ranked through the
 * same `muscleWeek` and `rankRegions` the screens use, from a muscular value per region id.
 */
export function muscleGroupsWith(values: Readonly<Record<string, number>>, options: TestGroups = {}): RegionValue[] {
  const muscles = muscleWeek({ regions: [], muscle_view: muscleViewWith(values, options) });
  return rankRegions(muscles.regions, { reference: muscles.reference });
}

/** A response as an older backend sent it: the same object without the named fields (absent, not null). */
export function withoutFields<T extends object, K extends keyof T>(value: T, ...keys: K[]): T {
  const copy = { ...value };
  for (const key of keys) delete copy[key];
  return copy;
}
