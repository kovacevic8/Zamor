/**
 * The body estimate the app shows since engine 0.8.0: muscle groups only (docs/DESIGN.md 16.20,
 * docs/LOAD_MODEL.md section 6.17; medical-biomechanics review 4.2, "draw a number only on the
 * tissue it describes"). `WeeklySummary.muscle_view` carries, per region, the `muscular` load
 * type and nothing else, with its own reference: the athlete's highest muscular value in the
 * shown week or the logged weeks among the 4 before it. Tendon, joint and bone are not part of
 * it; they are described by counts (`sites.ts`).
 *
 * The region screens (the figure, "Carrying the most", the region list, the heat map, the
 * region detail) were written against `RegionSummary` and `RegionalReference`. This module
 * presents the muscle view in those shapes, so every screen paints the muscular estimate
 * through the same ranking, levels and rounding as before, and none reads the all-types totals.
 */
import type { RegionSummary, RegionalReference, SessionLoadExplanation, Source, WeeklySummary } from "@/lib/api/types";
import { loadLevel, type LoadLevel } from "./levels";
import { shareOf } from "./reference";
import { regionName } from "./regions";

export const MUSCLE_LOAD_TYPE = "muscular";

/** Under the body figure, on every screen that draws it (impl spec F2.1). */
export const MUSCLE_ESTIMATE_CAPTION = "Which muscle groups your logged activities involved, estimated from expert-set weights. Not a measurement.";
/** The heading over the figure and the first layer of Body, Detailed. */
export const MUSCLES_HEADING = "Muscles";
export const MUSCLE_ESTIMATE_EYEBROW = "Muscle groups, estimated";
/** A response without `muscle_view` (an older backend): nothing is painted from the all-types totals. */
export const NO_MUSCLE_VIEW_MESSAGE = "No muscle estimate for this week yet.";
/** The session card when the response carries no muscle view (an older API). */
export const NO_SESSION_MUSCLE_VIEW_MESSAGE = "No muscle estimate for this session yet.";

type WeekWithMuscles = Pick<WeeklySummary, "regions"> & Partial<Pick<WeeklySummary, "muscle_view">>;

export type MuscleWeek = {
  /** One `RegionSummary` per muscle group with a muscular value: `total` is the muscular value. */
  regions: RegionSummary[];
  /** The muscle view's own reference in the `RegionalReference` shape; null when the API sent none. */
  reference: RegionalReference | null;
  /** False when the response carried no `muscle_view`. */
  available: boolean;
  confidence: number | null;
  source: Source | null;
};

/**
 * The week's muscle view as region summaries. `total`, `by_day`, `confidence` and `sessions`
 * are the muscle view's own; `top_contributors` are the region's activities ("What built it":
 * the API lists them per region, not per load type, so no share is shown beside them in the
 * muscle view). Changes vs earlier weeks, the side split and the surface flag are not carried:
 * no screen shows them.
 */
export function muscleWeek(week: WeekWithMuscles | null | undefined): MuscleWeek {
  const view = week?.muscle_view;
  if (!week || !view) return { regions: [], reference: null, available: false, confidence: null, source: null };
  const allTypes = new Map(week.regions.map((region) => [region.region_id, region]));
  const regions = view.regions.map((row): RegionSummary => ({
    region_id: row.region_id,
    name: regionName(row.region_id, row.name),
    total: row.value,
    confidence: row.confidence,
    change_vs_previous_week_pct: null,
    change_vs_4_week_average_pct: null,
    by_load_type: { [MUSCLE_LOAD_TYPE]: row.value },
    top_contributors: allTypes.get(row.region_id)?.top_contributors ?? [],
    sessions: row.sessions,
    by_day: row.by_day,
    surface_adjusted: false,
  }));
  const reference: RegionalReference | null = view.reference
    ? {
        weeks: view.reference.weeks,
        region: view.reference.region,
        region_day: view.reference.region_day,
        whole_body: 0,
        by_load_type: { [MUSCLE_LOAD_TYPE]: view.reference.region },
        whole_body_by_load_type: {},
      }
    : null;
  return { regions, reference, available: true, confidence: view.confidence ?? null, source: view.source ?? null };
}

export type SessionMuscleRow = {
  regionId: string;
  name: string;
  value: number;
  confidence: number;
  /** `value` over the reference of the session's week (never below the session's own largest group). */
  share: number;
  level: LoadLevel;
};

export type SessionMuscles = {
  rows: SessionMuscleRow[];
  /** Earlier logged weeks behind the reference; null when the API sent none (the session's own largest group is used). */
  weeks: number | null;
  available: boolean;
};

/** A session's muscle view (`SessionLoadExplanation.muscle_view`), largest group first, on its week's reference. */
export function sessionMuscles(explanation: Partial<Pick<SessionLoadExplanation, "muscle_view">> | null | undefined): SessionMuscles {
  const view = explanation?.muscle_view;
  if (!view) return { rows: [], weeks: null, available: false };
  const ownMax = Math.max(0, ...view.regions.map((row) => row.value));
  const scale = Math.max(ownMax, view.reference?.region ?? 0);
  const rows = [...view.regions]
    .sort((a, b) => b.value - a.value || a.region_id.localeCompare(b.region_id))
    .map((row) => ({
      regionId: row.region_id,
      name: regionName(row.region_id, row.name),
      value: row.value,
      confidence: row.confidence,
      share: shareOf(row.value, scale),
      level: loadLevel(row.value, scale),
    }));
  return { rows, weeks: view.reference ? view.reference.weeks : null, available: true };
}
