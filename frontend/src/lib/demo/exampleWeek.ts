/**
 * The example week behind the landing page (docs/DESIGN.md sections 8 and 9): a deterministic,
 * fully typed `WeeklySummary` for a tennis player, plus the previous week so every
 * "vs last week" delta is arithmetic on two totals, never a literal. It is never a real
 * athlete's data and is always shown labelled "Example week".
 *
 * Every number is an estimate in AU (`label: "Estimated"`, `unit: "AU"`), confidence 0.7,
 * source `reported`. The region totals and deltas are the table in section 9; the shoulder's
 * contributors and load types are the ones named there; the other regions' splits are
 * plausible for the week below (the sessions behind `days` and `sessions`):
 *
 *   Mon  tennis    90 min, RPE 7 -> 630 AU
 *   Tue  strength  60 min, RPE 6 -> 360 AU
 *   Wed  tennis   120 min, RPE 8 -> 960 AU
 *   Thu  rest
 *   Fri  tennis    75 min, RPE 6 -> 450 AU
 *   Sat  tennis    90 min, RPE 7 -> 630 AU
 *   Sun  mobility  30 min, RPE 3 ->  90 AU
 */
import type {
  DailyLoad,
  RegionSummary,
  Source,
  Sport,
  SportShare,
  WeeklySessionRef,
  WeeklySummary,
} from "@/lib/api/types";
import { changePct } from "@/lib/load/format";
import { addDays } from "@/lib/load/week";
import {
  BODY_REGION_NAMES,
  BODY_REGION_SHORT_NAMES,
  MAPPED_REGION_IDS,
  WHOLE_BODY_ID,
  type BodyRegionId,
} from "@/lib/load/regions";

/** The landing page is English copy with the design's own numbers ("1,240 AU"); it never follows the device locale. */
export const EXAMPLE_LOCALE = "en-GB";
/** The caption on every phone visual: this is never a real athlete's data. */
export const EXAMPLE_LABEL = "Example week";
export const EXAMPLE_CONFIDENCE = 0.7;
export const EXAMPLE_SOURCE: Source = "reported";
export const EXAMPLE_KB_VERSION = "0.1.0";
export const EXAMPLE_ENGINE_VERSION = "0.2.3";
export const EXAMPLE_WEEK_START = "2026-10-05";
export const PREVIOUS_WEEK_START = "2026-09-28";

export const DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

/** Short region names for tight visuals (heatmap rows, list rows): the app's own short names. */
export const EXAMPLE_SHORT_NAMES: Record<BodyRegionId, string> = BODY_REGION_SHORT_NAMES;

/** A knowledge-base activity: canonical id, display name, sessions it appeared in this week. */
type Activity = readonly [canonicalId: string, name: string, sessions: number];

const SERVES: Activity = ["tennis_serve_practice", "Serve practice", 3];
const POINT_PLAY: Activity = ["tennis_point_play", "Point play", 4];
const SIDE_TO_SIDE: Activity = ["tennis_side_to_side_drill", "Side-to-side drill", 3];
const RALLY: Activity = ["tennis_groundstroke_rally", "Groundstroke rallying", 2];
const FOOTWORK: Activity = ["tennis_footwork_drill", "Footwork drill", 2];
const OHP: Activity = ["overhead_press", "Overhead press", 1];
const BAND: Activity = ["shoulder_band_routine", "Shoulder band routine", 2];
const DEADLIFT: Activity = ["trap_bar_deadlift", "Trap-bar deadlift", 1];
const SQUAT: Activity = ["back_squat", "Back squat", 1];
const RDL: Activity = ["romanian_deadlift", "Romanian deadlift", 1];
const NORDIC: Activity = ["nordic_curl", "Nordic hamstring curl", 1];
const COPENHAGEN: Activity = ["copenhagen_plank", "Copenhagen plank", 1];
const PALLOF: Activity = ["pallof_press", "Pallof press", 1];
const BENCH: Activity = ["bench_press", "Bench press", 1];
const PULL_UP: Activity = ["pull_up", "Pull-up", 1];

type Weights7 = readonly [number, number, number, number, number, number, number];

type RegionSpec = {
  id: BodyRegionId;
  /** This week's total (section 9). */
  total: number;
  /** Last week's total, chosen so the computed delta rounds to the section 9 figure. */
  previousTotal: number;
  /** Load types in descending order with relative weights. */
  byLoadType: ReadonlyArray<readonly [type: string, weight: number]>;
  /** Contributors in descending order with relative weights (shares of the total). */
  contributors: ReadonlyArray<readonly [activity: Activity, weight: number]>;
  sessions: number;
  /** How the total spreads over Mon..Sun (relative weights; Thursday is a rest day). */
  byDay: Weights7;
};

/*
 * Section 9, in order. The previous totals are the literal inputs; the test checks that the
 * change computed from the two totals (`changePct`) rounds to the table: +38, +12, +5, +9, +15, +22, +3, -4, +6, +2, 0, +7, +10, +4, +1, -6.
 */
const REGION_SPECS: readonly RegionSpec[] = [
  {
    id: "shoulder",
    total: 1240,
    previousTotal: 899,
    byLoadType: [["repetition", 32], ["rotational", 25], ["joint", 19], ["tendon", 14], ["muscular", 10]],
    contributors: [[SERVES, 52], [OHP, 21], [POINT_PLAY, 14], [BAND, 13]],
    sessions: 5,
    byDay: [18, 21, 27, 0, 12, 18, 4],
  },
  {
    id: "forearm_wrist",
    total: 990,
    previousTotal: 884,
    byLoadType: [["repetition", 55], ["muscular", 45]],
    contributors: [[POINT_PLAY, 40], [SERVES, 30], [RALLY, 20], [DEADLIFT, 10]],
    sessions: 5,
    byDay: [22, 10, 28, 0, 14, 24, 2],
  },
  {
    id: "quadriceps",
    total: 960,
    previousTotal: 914,
    byLoadType: [["muscular", 50], ["deceleration", 40], ["neuromuscular", 10]],
    contributors: [[POINT_PLAY, 38], [SIDE_TO_SIDE, 30], [SQUAT, 22], [DEADLIFT, 10]],
    sessions: 5,
    byDay: [20, 24, 24, 0, 12, 20, 0],
  },
  {
    id: "calves",
    total: 950,
    previousTotal: 872,
    byLoadType: [["muscular", 40], ["tendon", 35], ["impact", 25]],
    contributors: [[POINT_PLAY, 42], [SIDE_TO_SIDE, 28], [SERVES, 20], [FOOTWORK, 10]],
    sessions: 5,
    byDay: [22, 4, 30, 0, 14, 28, 2],
  },
  {
    id: "trunk_obliques",
    total: 930,
    previousTotal: 809,
    byLoadType: [["rotational", 70], ["muscular", 30]],
    contributors: [[SERVES, 45], [POINT_PLAY, 30], [RALLY, 15], [PALLOF, 10]],
    sessions: 5,
    byDay: [22, 10, 28, 0, 14, 24, 2],
  },
  {
    id: "hip_adductors",
    total: 880,
    previousTotal: 721,
    byLoadType: [["muscular", 55], ["deceleration", 45]],
    contributors: [[SIDE_TO_SIDE, 45], [POINT_PLAY, 35], [COPENHAGEN, 20]],
    sessions: 4,
    byDay: [24, 10, 28, 0, 14, 24, 0],
  },
  {
    id: "hip_glutes",
    total: 860,
    previousTotal: 835,
    byLoadType: [["muscular", 60], ["deceleration", 40]],
    contributors: [[POINT_PLAY, 35], [DEADLIFT, 30], [SIDE_TO_SIDE, 25], [RDL, 10]],
    sessions: 5,
    byDay: [18, 32, 20, 0, 10, 18, 2],
  },
  {
    id: "hamstrings",
    total: 650,
    previousTotal: 677,
    byLoadType: [["muscular", 80], ["neuromuscular", 20]],
    contributors: [[RDL, 40], [DEADLIFT, 30], [NORDIC, 20], [POINT_PLAY, 10]],
    sessions: 3,
    byDay: [10, 50, 14, 0, 8, 14, 4],
  },
  {
    id: "achilles",
    total: 640,
    previousTotal: 604,
    byLoadType: [["tendon", 60], ["impact", 40]],
    contributors: [[POINT_PLAY, 45], [SIDE_TO_SIDE, 30], [FOOTWORK, 25]],
    sessions: 4,
    byDay: [22, 2, 30, 0, 16, 28, 2],
  },
  {
    id: "lumbar",
    total: 640,
    previousTotal: 627,
    byLoadType: [["rotational", 40], ["muscular", 35], ["joint", 25]],
    contributors: [[SERVES, 40], [DEADLIFT, 35], [POINT_PLAY, 25]],
    sessions: 5,
    byDay: [18, 30, 22, 0, 12, 16, 2],
  },
  {
    id: "hip_flexors",
    total: 610,
    previousTotal: 610,
    byLoadType: [["muscular", 65], ["deceleration", 35]],
    contributors: [[SIDE_TO_SIDE, 45], [POINT_PLAY, 35], [FOOTWORK, 20]],
    sessions: 4,
    byDay: [22, 6, 30, 0, 14, 26, 2],
  },
  {
    id: "upper_back",
    total: 600,
    previousTotal: 561,
    byLoadType: [["muscular", 70], ["joint", 30]],
    contributors: [[PULL_UP, 40], [OHP, 25], [DEADLIFT, 20], [BAND, 15]],
    sessions: 3,
    byDay: [8, 60, 10, 0, 6, 10, 6],
  },
  {
    id: "chest",
    total: 590,
    previousTotal: 536,
    byLoadType: [["muscular", 75], ["joint", 25]],
    contributors: [[BENCH, 60], [SERVES, 25], [OHP, 15]],
    sessions: 3,
    byDay: [10, 60, 12, 0, 6, 10, 2],
  },
  {
    id: "knee",
    total: 560,
    previousTotal: 538,
    byLoadType: [["joint", 45], ["deceleration", 35], ["impact", 20]],
    contributors: [[POINT_PLAY, 40], [SIDE_TO_SIDE, 30], [SQUAT, 30]],
    sessions: 5,
    byDay: [20, 20, 26, 0, 12, 22, 0],
  },
  {
    id: "ankle_foot",
    total: 510,
    previousTotal: 505,
    byLoadType: [["deceleration", 55], ["impact", 45]],
    contributors: [[POINT_PLAY, 45], [SIDE_TO_SIDE, 35], [FOOTWORK, 20]],
    sessions: 4,
    byDay: [22, 4, 30, 0, 16, 28, 0],
  },
  {
    id: "elbow",
    total: 300,
    previousTotal: 319,
    byLoadType: [["repetition", 50], ["joint", 30], ["tendon", 20]],
    contributors: [[SERVES, 55], [POINT_PLAY, 30], [OHP, 15]],
    sessions: 4,
    byDay: [22, 8, 30, 0, 14, 26, 0],
  },
  // KB 0.5.0: the five regions that complete the body. All below the elbow's total, so the
  // order and the levels of the sixteen regions above are unchanged.
  {
    id: "upper_arm",
    total: 290,
    previousTotal: 282,
    byLoadType: [["muscular", 45], ["repetition", 35], ["tendon", 20]],
    contributors: [[SERVES, 40], [PULL_UP, 25], [OHP, 20], [BENCH, 15]],
    sessions: 5,
    byDay: [20, 14, 28, 0, 12, 22, 4],
  },
  {
    id: "hand",
    total: 280,
    previousTotal: 271,
    byLoadType: [["repetition", 55], ["muscular", 30], ["tendon", 15]],
    contributors: [[POINT_PLAY, 35], [SERVES, 30], [RALLY, 20], [DEADLIFT, 15]],
    sessions: 5,
    byDay: [22, 10, 28, 0, 14, 24, 2],
  },
  {
    id: "foot",
    total: 270,
    previousTotal: 268,
    byLoadType: [["impact", 55], ["deceleration", 30], ["tendon", 15]],
    contributors: [[POINT_PLAY, 45], [SIDE_TO_SIDE, 35], [FOOTWORK, 20]],
    sessions: 4,
    byDay: [22, 4, 30, 0, 16, 28, 0],
  },
  {
    id: "shin",
    total: 260,
    previousTotal: 252,
    byLoadType: [["impact", 50], ["deceleration", 35], ["muscular", 15]],
    contributors: [[POINT_PLAY, 45], [SIDE_TO_SIDE, 35], [FOOTWORK, 20]],
    sessions: 4,
    byDay: [22, 4, 30, 0, 16, 28, 0],
  },
  {
    id: "neck",
    total: 150,
    previousTotal: 150,
    byLoadType: [["muscular", 60], ["repetition", 40]],
    contributors: [[SERVES, 60], [OHP, 25], [DEADLIFT, 15]],
    sessions: 4,
    byDay: [24, 8, 30, 0, 12, 24, 2],
  },
];

/** "Whole body (systemic)" is a stat under the map, never a shape (docs/DESIGN.md section 4). */
const WHOLE_BODY_SPEC: RegionSpec = {
  id: WHOLE_BODY_ID,
  total: 860,
  previousTotal: 780,
  byLoadType: [["metabolic", 60], ["neuromuscular", 40]],
  contributors: [[POINT_PLAY, 45], [SIDE_TO_SIDE, 25], [SQUAT, 15], [SERVES, 15]],
  sessions: 6,
  byDay: [20, 12, 30, 0, 14, 20, 4],
};

/**
 * Splits `total` by `weights` into non-negative integers that sum exactly to `total`
 * (largest remainder: floors first, then one unit to each of the largest fractional parts,
 * later entries first on a tie). A zero weight always yields 0.
 */
export function splitByWeights(total: number, weights: readonly number[]): number[] {
  const sum = weights.reduce((acc, weight) => acc + weight, 0);
  if (weights.length === 0 || sum <= 0) return weights.map(() => 0);
  const exact = weights.map((weight) => (total * weight) / sum);
  const values = exact.map((value) => Math.floor(value));
  let remainder = total - values.reduce((acc, value) => acc + value, 0);
  const order = exact
    .map((value, index) => ({ index, fraction: value - Math.floor(value) }))
    .sort((a, b) => b.fraction - a.fraction || b.index - a.index);
  for (const { index } of order) {
    if (remainder <= 0) break;
    if ((weights[index] ?? 0) <= 0) continue;
    values[index] = (values[index] ?? 0) + 1;
    remainder -= 1;
  }
  return values;
}

/** Share of a total in percent, two decimals, as the API reports `pct`. */
function pctOf(value: number, total: number): number {
  if (total <= 0) return 0;
  return Math.round((value / total) * 10000) / 100;
}

function buildRegion(spec: RegionSpec, total: number, start: string, previous: number | null): RegionSummary {
  const typeValues = splitByWeights(total, spec.byLoadType.map(([, weight]) => weight));
  const contributorValues = splitByWeights(total, spec.contributors.map(([, weight]) => weight));
  const dayValues = splitByWeights(total, spec.byDay);
  return {
    region_id: spec.id,
    name: BODY_REGION_NAMES[spec.id],
    total,
    confidence: EXAMPLE_CONFIDENCE,
    by_load_type: Object.fromEntries(spec.byLoadType.map(([type], index) => [type, typeValues[index] ?? 0])),
    top_contributors: spec.contributors.map(([[canonical_id, name, sessions]], index) => {
      const value = contributorValues[index] ?? 0;
      return { canonical_id, name, provenance: "table" as const, value, pct: pctOf(value, total), sessions };
    }),
    sessions: spec.sessions,
    // Engine 0.2.4: the region's change vs the week before, as the API computes it.
    change_vs_previous_week_pct: previous === null ? null : changePct(total, previous),
    change_vs_4_week_average_pct: null,
    // `RegionSummary.by_day` (engine 0.2.3): the total spread over Mon..Sun, summing exactly.
    by_day: dayValues.map((value, index) => ({ date: addDays(start, index), total: value })),
    surface_adjusted: false,
  };
}

type SessionSpec = { day: number; sport: Sport; load: number };

const SESSION_SPECS: readonly SessionSpec[] = [
  { day: 0, sport: "tennis", load: 630 },
  { day: 1, sport: "strength", load: 360 },
  { day: 2, sport: "tennis", load: 960 },
  { day: 4, sport: "tennis", load: 450 },
  { day: 5, sport: "tennis", load: 630 },
  { day: 6, sport: "other", load: 90 },
];

const PREVIOUS_SESSION_SPECS: readonly SessionSpec[] = [
  { day: 0, sport: "tennis", load: 540 },
  { day: 1, sport: "strength", load: 360 },
  { day: 2, sport: "tennis", load: 720 },
  { day: 4, sport: "tennis", load: 450 },
  { day: 5, sport: "tennis", load: 480 },
  { day: 6, sport: "other", load: 90 },
];

const SPORT_ORDER: readonly Sport[] = ["tennis", "strength", "other"];

function sessionId(start: string, index: number): string {
  // A stable, obviously synthetic UUID per example session.
  const suffix = String(index + 1).padStart(12, "0");
  return `${start.replaceAll("-", "")}-0000-4000-8000-${suffix}`;
}

/** Population standard deviation, as the engine's monotony uses it (docs/LOAD_MODEL.md). */
function populationSd(values: readonly number[]): number {
  const mean = values.reduce((acc, value) => acc + value, 0) / values.length;
  const variance = values.reduce((acc, value) => acc + (value - mean) ** 2, 0) / values.length;
  return Math.sqrt(variance);
}

type WeekInput = {
  start: string;
  sessions: readonly SessionSpec[];
  totalOf: (spec: RegionSpec) => number;
  /** Each region's total the week before, for its `change_vs_previous_week_pct`; null for none. */
  previousOf: (spec: RegionSpec) => number | null;
  previousTotal: number | null;
};

function buildWeek({ start, sessions, totalOf, previousOf, previousTotal }: WeekInput): WeeklySummary {
  const dayLoads = DAY_LABELS.map((_, day) =>
    sessions.filter((session) => session.day === day).reduce((acc, session) => acc + session.load, 0),
  );
  const days: DailyLoad[] = dayLoads.map((load, day) => ({
    date: addDays(start, day),
    session_rpe_load: load,
    sessions: sessions.filter((session) => session.day === day).length,
    logged: load > 0,
  }));
  const total = dayLoads.reduce((acc, load) => acc + load, 0);
  const daysLogged = days.filter((day) => day.logged).length;
  const sd = populationSd(dayLoads);
  const monotony = sd > 0 ? total / DAY_LABELS.length / sd : null;

  const sportMix: SportShare[] = SPORT_ORDER.flatMap((sport) => {
    const load = sessions.filter((session) => session.sport === sport).reduce((acc, s) => acc + s.load, 0);
    return load > 0 ? [{ sport, session_rpe_load: load, pct: pctOf(load, total) }] : [];
  });

  const sessionRefs: WeeklySessionRef[] = sessions.map((session, index) => ({
    session_id: sessionId(start, index),
    session_date: addDays(start, session.day),
    sport: session.sport,
    session_rpe_load: session.load,
    confidence: EXAMPLE_CONFIDENCE,
    source: EXAMPLE_SOURCE,
    stale: false,
    unmapped: 0,
    ai_estimated_activities: 0,
  }));

  return {
    start,
    end: addDays(start, 6),
    days,
    total_session_rpe_load: total,
    days_logged: daysLogged,
    completeness: daysLogged / DAY_LABELS.length,
    monotony,
    strain: monotony === null ? null : total * monotony,
    ewma_settling_days: 42,
    ewma_days_fed: 0,
    ewma_7: null,
    ewma_28: null,
    change_vs_previous_week_pct: previousTotal === null ? null : changePct(total, previousTotal),
    change_vs_4_week_average_pct: null,
    sport_mix: sportMix,
    regions: [WHOLE_BODY_SPEC, ...REGION_SPECS].map((spec) =>
      buildRegion(spec, totalOf(spec), start, previousOf(spec)),
    ),
    sessions: sessionRefs,
    unmapped: [],
    surface_adjusted: false,
    // The landing page shows no serve card; an empty count keeps the example week a valid summary.
    serves: {
      total: 0,
      by_day: days.map((day) => ({ date: day.date, total: 0 })),
      sessions: 0,
      change_vs_previous_week_pct: null,
      change_vs_4_week_average_pct: null,
      confidence: null,
      source: null,
      unit: "serves",
      label: "Reported",
    },
    stale_estimates: 0,
    kb_version: EXAMPLE_KB_VERSION,
    engine_version: EXAMPLE_ENGINE_VERSION,
    unit: "AU",
    label: "Estimated",
    confidence: EXAMPLE_CONFIDENCE,
    source: EXAMPLE_SOURCE,
  };
}

const PREVIOUS_TOTAL = PREVIOUS_SESSION_SPECS.reduce((acc, session) => acc + session.load, 0);

/** Last week: the baseline every "vs last week" figure on the landing page is computed against. */
export const previousWeek: WeeklySummary = buildWeek({
  start: PREVIOUS_WEEK_START,
  sessions: PREVIOUS_SESSION_SPECS,
  totalOf: (spec) => spec.previousTotal,
  previousOf: () => null,
  previousTotal: null,
});

/** The example week itself (docs/DESIGN.md section 9). */
export const exampleWeek: WeeklySummary = buildWeek({
  start: EXAMPLE_WEEK_START,
  sessions: SESSION_SPECS,
  totalOf: (spec) => spec.total,
  previousOf: (spec) => spec.previousTotal,
  previousTotal: PREVIOUS_TOTAL,
});

/** The region singled out in the hero and the region detail (section 8.2 and 8.4). */
export const EXAMPLE_FEATURED_REGION: BodyRegionId = "shoulder";

export function exampleRegion(regionId: string, week: WeeklySummary = exampleWeek): RegionSummary {
  const region = week.regions.find((candidate) => candidate.region_id === regionId);
  if (!region) throw new Error(`No example region ${regionId}`);
  return region;
}

/** The ids the dataset must cover, for the invariants test. */
export const EXAMPLE_REGION_IDS: readonly BodyRegionId[] = MAPPED_REGION_IDS;
