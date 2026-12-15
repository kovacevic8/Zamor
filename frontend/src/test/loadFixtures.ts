/**
 * Fixture data typed against the generated API schema (`@/lib/api/types`), for the unit tests
 * of the load screens and the session-detail load card. `fixtureEndpoints.ts` serves it in
 * place of `@/lib/api/endpoints`; the screens themselves call the API.
 *
 * The week is 2026-10-05 (Monday) to 2026-10-11 with three sessions:
 *   Mon  tennis   60 min, RPE 6 -> 360 AU  (serves, rallying)
 *   Wed  tennis   90 min, RPE 7 -> 630 AU  (side-to-side, point play, "red-ball footwork" unmapped)
 *   Sat  strength 75 min, RPE 5 -> 375 AU  (squat, RDL, nordics, pallof, copenhagen)
 * Every region's contributors sum to 100% and the numbers follow docs/LOAD_MODEL.md.
 * `redateWeek` moves the week so navigation works end to end; the week starting
 * `FIXTURE_EMPTY_WEEK_START` is empty and `FIXTURE_STALE_WEEK_START` is stale.
 */
import { regionName } from "@/lib/load/regions";
import { addDays, weekEnd } from "@/lib/load/week";
import type {
  ActivityFactors,
  Contribution,
  KBActivitiesResponse,
  KBActivityOut,
  KBRegionWeight,
  LoadEstimate,
  RecomputeResponse,
  RegionExposure,
  SessionDetail,
  SessionLoadExplanation,
  RegionSummary,
  SideSplit,
  SiteSummary,
  SessionTypeLoad,
  WeeklyStrength,
  WeeklyServes,
  WeeklySessionRef,
  WeeklySummary,
} from "@/lib/api/types";
import { changePct } from "@/lib/load/format";

export const FIXTURE_KB_VERSION = "0.1.0";
export const FIXTURE_ENGINE_VERSION = "0.2.4";
export const FIXTURE_WEEK_START = "2026-10-05";
export const FIXTURE_EMPTY_WEEK_START = "2026-09-28";
export const FIXTURE_STALE_WEEK_START = "2026-09-21";

export const FIXTURE_SESSION_IDS = {
  monday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01",
  wednesday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02",
  saturday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a03",
} as const;

export const FIXTURE_UNMAPPED_NAME = "red-ball footwork";

/** Which day (0 = Monday) each knowledge-base activity was logged on in the fixture week. */
const ACTIVITY_DAY: Record<string, number> = {
  tennis_serve_practice: 0,
  tennis_groundstroke_rally: 0,
  tennis_side_to_side_drill: 2,
  tennis_point_play: 2,
  back_squat: 5,
  romanian_deadlift: 5,
  nordic_curl: 5,
  pallof_press: 5,
  copenhagen_plank: 5,
};

/**
 * Each region's change vs the athlete's 4-week average (engine 0.2.4, raw percentages; the UI
 * rounds to the nearest 5). Null where there is no baseline yet. `change_vs_previous_week_pct`
 * is filled in by `fixtureEndpoints.ts` per served week, because it depends on which week the
 * fixture serves before this one (the empty week gives null, a repeat of this week gives 0).
 */
export const FOUR_WEEK_CHANGE_FIXTURE: Record<string, number | null> = {
  whole_body: 14.2,
  quadriceps: 22.4,
  hip_glutes: 3.1,
  shoulder: -18.4,
  trunk_obliques: 8.3,
  knee: 41.0,
  calves: -6.2,
  hip_adductors: 12.5,
  hamstrings: -27.0,
  ankle_foot: null,
};

function region(
  region_id: string,
  name: string,
  by_load_type: Record<string, number>,
  contributors: Array<[canonical_id: string, name: string, value: number, pct: number, sessions: number]>,
  confidence: number,
  sessions: number,
): RegionSummary {
  const total = contributors.reduce((sum, [, , value]) => sum + value, 0);
  // `by_day` (engine 0.2.3): the contributors' values on the day their session happened, so the
  // seven entries always add up to the total and line up with `days`.
  const byDay = Array.from({ length: 7 }, () => 0);
  for (const [canonical_id, , value] of contributors) {
    const day = ACTIVITY_DAY[canonical_id];
    if (day === undefined) throw new Error(`fixture: no day for ${canonical_id}`);
    byDay[day] = (byDay[day] ?? 0) + value;
  }
  return {
    region_id,
    name,
    total,
    confidence,
    by_load_type,
    top_contributors: contributors.map(([canonical_id, cname, value, pct, s]) => ({
      canonical_id,
      name: cname,
      provenance: "table",
      value,
      pct,
      sessions: s,
    })),
    sessions,
    by_day: byDay.map((dayTotal, index) => ({ date: addDays(FIXTURE_WEEK_START, index), total: dayTotal })),
    change_vs_previous_week_pct: null,
    change_vs_4_week_average_pct: FOUR_WEEK_CHANGE_FIXTURE[region_id] ?? null,
    surface_adjusted: false,
  };
}

const SIDE_TO_SIDE = ["tennis_side_to_side_drill", "Side-to-side groundstroke drill"] as const;
const POINT_PLAY = ["tennis_point_play", "Point play / practice sets"] as const;
const SERVES = ["tennis_serve_practice", "Serve practice"] as const;
const RALLY = ["tennis_groundstroke_rally", "Groundstroke rallying"] as const;
const SQUAT = ["back_squat", "Back squat"] as const;
const RDL = ["romanian_deadlift", "Romanian deadlift"] as const;
const NORDIC = ["nordic_curl", "Nordic hamstring curl"] as const;
const PALLOF = ["pallof_press", "Pallof press"] as const;
const COPENHAGEN = ["copenhagen_plank", "Copenhagen plank"] as const;

/**
 * The week's sessions in date order (`WeeklySummary.sessions`), with the knowledge-base ids each
 * contributed (`canonical_ids`, launch final L4; sorted, unmapped activities add none).
 */
export const WEEKLY_SESSIONS_FIXTURE: WeeklySessionRef[] = [
  {
    session_id: FIXTURE_SESSION_IDS.monday,
    session_date: "2026-10-05",
    sport: "tennis",
    session_rpe_load: 360,
    confidence: 0.58,
    source: "reported",
    stale: false,
    unmapped: 0,
    ai_estimated_activities: 0,
    canonical_ids: ["tennis_groundstroke_rally", "tennis_serve_practice"],
  },
  {
    session_id: FIXTURE_SESSION_IDS.wednesday,
    session_date: "2026-10-07",
    sport: "tennis",
    session_rpe_load: 630,
    confidence: 0.66,
    source: "reported",
    stale: false,
    unmapped: 1,
    ai_estimated_activities: 0,
    canonical_ids: ["tennis_point_play", "tennis_side_to_side_drill"],
  },
  {
    session_id: FIXTURE_SESSION_IDS.saturday,
    session_date: "2026-10-10",
    sport: "strength",
    session_rpe_load: 375,
    confidence: 0.72,
    source: "reported",
    stale: false,
    unmapped: 0,
    ai_estimated_activities: 0,
    canonical_ids: ["back_squat", "copenhagen_plank", "nordic_curl", "pallof_press", "romanian_deadlift"],
  },
];

/**
 * Engine 0.3.0 weekly serve totals (docs/LOAD_MODEL.md section 9.2): the Monday serve practice
 * (`count: 80`). Previous week 70 serves (+14.3%), average of the last 4 weeks 102.6 (−22%).
 */
export const SERVES_FIXTURE: WeeklyServes = {
  total: 80,
  by_day: [80, 0, 0, 0, 0, 0, 0].map((total, index) => ({ date: addDays(FIXTURE_WEEK_START, index), total })),
  sessions: 1,
  change_vs_previous_week_pct: 14.29,
  change_vs_4_week_average_pct: -22.0,
  confidence: 0.9,
  source: "reported",
  unit: "serves",
  label: "Reported",
};

/** A week without serves: total 0, null deltas, confidence and source (section 9.3). */
export function emptyServes(start: string): WeeklyServes {
  return {
    total: 0,
    by_day: Array.from({ length: 7 }, (_, index) => ({ date: addDays(start, index), total: 0 })),
    sessions: 0,
    change_vs_previous_week_pct: null,
    change_vs_4_week_average_pct: null,
    confidence: null,
    source: null,
    unit: "serves",
    label: "Reported",
  };
}

/**
 * The shoulder's dominant/non-dominant split for a right-handed athlete (engine 0.3.0, section
 * 8): serve practice 180 AU x 0.8, rally 72 x 0.7, point play 48 x 0.7 -> 228 / 72 AU, 76%.
 */
export const SHOULDER_SIDE_SPLIT_FIXTURE: SideSplit = {
  dominant_side: "right",
  dominant: 228,
  non_dominant: 72,
  unsplit: 0,
  dominant_pct: 76,
  confidence: 0.55,
  unit: "AU",
  label: "Estimated",
};

// --- Engine 0.8.0: muscle view, session types, strength dose, sites ---------------------------

type MuscleView = NonNullable<WeeklySummary["muscle_view"]>;

/**
 * `WeeklySummary.muscle_view` for a set of regions (docs/LOAD_MODEL.md section 6.17): per region
 * the `muscular` load type only, the daily values scaled the same way, value desc then id; the
 * reference is the shown week's own largest group (no earlier week behind it). `whole_body` and
 * regions without muscular exposure are not listed.
 */
export function muscleViewOf(regions: RegionSummary[], weeks = 0): MuscleView {
  const rows = regions
    .filter((item) => item.region_id !== "whole_body" && (item.by_load_type.muscular ?? 0) > 0)
    .map((item) => {
      const value = item.by_load_type.muscular ?? 0;
      const ratio = item.total > 0 ? value / item.total : 0;
      return {
        region_id: item.region_id,
        name: item.name,
        value,
        confidence: item.confidence ?? 0,
        sessions: Math.max(1, item.sessions),
        by_day: item.by_day.map((day) => ({ date: day.date, total: Math.round(day.total * ratio * 100) / 100 })),
      };
    })
    .sort((a, b) => b.value - a.value || a.region_id.localeCompare(b.region_id));
  const total = rows.reduce((sum, row) => sum + row.value, 0);
  return {
    load_type: "muscular",
    regions: rows,
    reference: {
      weeks,
      region: Math.max(0, ...rows.map((row) => row.value)),
      region_day: Math.max(0, ...rows.flatMap((row) => row.by_day.map((day) => day.total))),
    },
    confidence: total > 0 ? Math.round((rows.reduce((sum, row) => sum + row.value * row.confidence, 0) / total) * 100) / 100 : null,
    source: rows.length > 0 ? "reported" : null,
    unit: "AU",
    label: "Estimated",
  };
}

/** The week by session type (LOAD_MODEL.md 6.18): always the five types in this order; the loads sum to 1,365. */
export const BY_SESSION_TYPE_FIXTURE: SessionTypeLoad[] = [
  { type: "court", session_rpe_load: 675, minutes: 105, sessions: 2 },
  { type: "match", session_rpe_load: 315, minutes: 45, sessions: 1 },
  { type: "gym", session_rpe_load: 375, minutes: 75, sessions: 1 },
  { type: "conditioning", session_rpe_load: 0, minutes: 0, sessions: 0 },
  { type: "other", session_rpe_load: 0, minutes: 0, sessions: 0 },
];

/** Saturday's lifts as logged (LOAD_MODEL.md section 16): the nordics state no weight, so they add no volume load. */
export const STRENGTH_FIXTURE: WeeklyStrength = {
  lifts: [
    {
      canonical_id: "back_squat",
      name: "Back squat",
      sets: 4,
      reps: 20,
      heaviest_kg: 80,
      volume_load_kg: 1600,
      hard_sets: 4,
      entries: 1,
      entries_without_volume: 0,
      previous_week: { sets: 3, reps: 15, heaviest_kg: 75, volume_load_kg: 1125, hard_sets: 0, entries: 1, entries_without_volume: 0 },
    },
    {
      canonical_id: "romanian_deadlift",
      name: "Romanian deadlift",
      sets: 3,
      reps: 24,
      heaviest_kg: 60,
      volume_load_kg: 1440,
      hard_sets: 0,
      entries: 1,
      entries_without_volume: 0,
      previous_week: { sets: 0, reps: 0, heaviest_kg: null, volume_load_kg: 0, hard_sets: 0, entries: 0, entries_without_volume: 0 },
    },
    {
      canonical_id: "nordic_curl",
      name: "Nordic hamstring curl",
      sets: 3,
      reps: 15,
      heaviest_kg: null,
      volume_load_kg: 0,
      hard_sets: 3,
      entries: 1,
      entries_without_volume: 1,
      previous_week: { sets: 3, reps: 15, heaviest_kg: null, volume_load_kg: 0, hard_sets: 0, entries: 1, entries_without_volume: 1 },
    },
  ],
  sets: 10,
  volume_load_kg: 3040,
  hard_sets: 7,
  previous_week_logged: true,
  previous_week_sets: 6,
  previous_week_volume_load_kg: 1125,
  previous_week_hard_sets: 0,
  hard_effort_from: 7,
  unit: "kg",
  label: "Reported",
};

/** Joint, tendon and bone sites as plain counts (LOAD_MODEL.md section 15): no level, share or colour. */
export const SITES_FIXTURE: SiteSummary[] = [
  {
    id: "shoulder_elbow",
    name: "Shoulder and elbow (racket arm)",
    facts: [
      { key: "serves_counted", label: "Serves counted", value: 190, unit: "serves", basis: "stated", previous_week_value: 150 },
      { key: "match_serves_estimated", label: "Match serves estimated from sets", value: 120, unit: "serves", basis: "estimated", previous_week_value: 90 },
      { key: "serve_overhead_minutes", label: "Minutes of serve and overhead practice", value: 25, unit: "min", basis: "logged", previous_week_value: 0 },
    ],
  },
  {
    id: "wrist",
    name: "Wrist",
    facts: [
      { key: "court_minutes", label: "Court minutes", value: 150, unit: "min", basis: "logged", previous_week_value: 120 },
      { key: "backhand", label: "Backhand", value: "two_handed", unit: null, basis: "stated", previous_week_value: null },
      { key: "playing_hand", label: "Playing hand", value: "right", unit: null, basis: "stated", previous_week_value: null },
    ],
  },
  {
    id: "knee",
    name: "Knee (front)",
    facts: [
      { key: "running_distance", label: "Running distance", value: 5200, unit: "m", basis: "logged", previous_week_value: null },
      { key: "hard_lower_body_strength_sets", label: "Hard lower-body strength sets", value: 4, unit: "sets", basis: "logged", previous_week_value: null },
    ],
  },
];

export const WEEKLY_LOAD_FIXTURE: WeeklySummary = {
  start: FIXTURE_WEEK_START,
  end: "2026-10-11",
  days: [
    { date: "2026-10-05", session_rpe_load: 360, sessions: 1, logged: true },
    { date: "2026-10-06", session_rpe_load: 0, sessions: 0, logged: false },
    { date: "2026-10-07", session_rpe_load: 630, sessions: 1, logged: true },
    { date: "2026-10-08", session_rpe_load: 0, sessions: 0, logged: false },
    { date: "2026-10-09", session_rpe_load: 0, sessions: 0, logged: false },
    { date: "2026-10-10", session_rpe_load: 375, sessions: 1, logged: true },
    { date: "2026-10-11", session_rpe_load: 0, sessions: 0, logged: false },
  ],
  total_session_rpe_load: 1365,
  days_logged: 3,
  completeness: 3 / 7,
  // mean 195, population SD 239.3 -> 0.815; strain = 1365 x 0.815
  monotony: 0.815,
  strain: 1112.5,
  ewma_7: 248.6,
  ewma_28: 182.3,
  change_vs_previous_week_pct: 38.2,
  change_vs_4_week_average_pct: -18.4,
  sport_mix: [
    { sport: "tennis", session_rpe_load: 990, pct: 72.53 },
    { sport: "strength", session_rpe_load: 375, pct: 27.47 },
  ],
  regions: [
    region(
      "whole_body",
      "Whole body (systemic)",
      { metabolic: 340, neuromuscular: 200 },
      [
        [...SIDE_TO_SIDE, 216, 40, 1],
        [...POINT_PLAY, 135, 25, 1],
        [...SQUAT, 81, 15, 1],
        [...RALLY, 54, 10, 1],
        [...SERVES, 54, 10, 1],
      ],
      0.6,
      3,
    ),
    region(
      "quadriceps",
      "Quadriceps",
      { muscular: 236, deceleration: 146, neuromuscular: 30 },
      [
        [...SIDE_TO_SIDE, 190, 46.1, 1],
        [...SQUAT, 132, 32, 1],
        [...POINT_PLAY, 90, 21.9, 1],
      ],
      0.62,
      2,
    ),
    region(
      "hip_glutes",
      "Glutes and hip abductors",
      { muscular: 230, deceleration: 128 },
      [
        [...SIDE_TO_SIDE, 160, 44.7, 1],
        [...SQUAT, 118, 33, 1],
        [...RDL, 80, 22.3, 1],
      ],
      0.6,
      2,
    ),
    region(
      "shoulder",
      "Shoulder",
      { muscular: 96, joint: 90, repetition: 60, tendon: 54 },
      [
        [...SERVES, 180, 60, 1],
        [...RALLY, 72, 24, 1],
        [...POINT_PLAY, 48, 16, 1],
      ],
      0.55,
      2,
    ),
    region(
      "trunk_obliques",
      "Trunk and obliques",
      { rotational: 190, muscular: 60 },
      [
        [...SERVES, 100, 40, 1],
        [...SIDE_TO_SIDE, 75, 30, 1],
        [...PALLOF, 50, 20, 1],
        [...RALLY, 25, 10, 1],
      ],
      0.58,
      3,
    ),
    region(
      "knee",
      "Knee (incl. patellar tendon)",
      { joint: 110, deceleration: 80, impact: 30, tendon: 20 },
      [
        [...SIDE_TO_SIDE, 120, 50, 1],
        [...SQUAT, 72, 30, 1],
        [...SERVES, 48, 20, 1],
      ],
      0.6,
      3,
    ),
    region(
      "calves",
      "Calves",
      { muscular: 90, tendon: 70, impact: 40 },
      [
        [...SIDE_TO_SIDE, 110, 55, 1],
        [...RALLY, 50, 25, 1],
        [...SERVES, 40, 20, 1],
      ],
      0.57,
      2,
    ),
    region(
      "hip_adductors",
      "Adductors and groin",
      { muscular: 120, deceleration: 60 },
      [
        [...SIDE_TO_SIDE, 135, 75, 1],
        [...COPENHAGEN, 45, 25, 1],
      ],
      0.6,
      2,
    ),
    region(
      "hamstrings",
      "Hamstrings",
      { muscular: 130, neuromuscular: 30 },
      [
        [...RDL, 72, 45, 1],
        [...NORDIC, 48, 30, 1],
        [...SIDE_TO_SIDE, 40, 25, 1],
      ],
      0.66,
      2,
    ),
    region(
      "ankle_foot",
      "Ankle and foot",
      { joint: 60, deceleration: 60 },
      [
        [...SIDE_TO_SIDE, 84, 70, 1],
        [...RALLY, 36, 30, 1],
      ],
      0.6,
      2,
    ),
  ],
  sessions: WEEKLY_SESSIONS_FIXTURE,
  unmapped: [
    {
      session_id: FIXTURE_SESSION_IDS.wednesday,
      session_date: "2026-10-07",
      activity_position: 2,
      name_raw: FIXTURE_UNMAPPED_NAME,
      reason: "no confident knowledge-base match",
      reason_code: "no_match",
    },
  ],
  stale_estimates: 0,
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
  unit: "AU",
  label: "Estimated",
  confidence: 0.6,
  source: "reported",
  serves: SERVES_FIXTURE,
  surface_adjusted: false,
  ewma_settling_days: 42,
  ewma_days_fed: 60,
  by_session_type: BY_SESSION_TYPE_FIXTURE,
  hard_days: 1,
  rest_days: 0,
  strength: STRENGTH_FIXTURE,
  sites: SITES_FIXTURE,
};

WEEKLY_LOAD_FIXTURE.regions = WEEKLY_LOAD_FIXTURE.regions.map((item) =>
  item.region_id === "shoulder" ? { ...item, side_split: SHOULDER_SIDE_SPLIT_FIXTURE } : item,
);
WEEKLY_LOAD_FIXTURE.muscle_view = muscleViewOf(WEEKLY_LOAD_FIXTURE.regions);

/** The same week after a knowledge-base bump: two of the three estimates are stale. */
export const STALE_WEEKLY_LOAD_FIXTURE: WeeklySummary = {
  ...WEEKLY_LOAD_FIXTURE,
  sessions: WEEKLY_SESSIONS_FIXTURE.map((item, index) => ({ ...item, stale: index < 2 })),
  stale_estimates: 2,
  kb_version: "0.2.0",
};

/** A week with nothing logged: every number is zero or null (AC2.3). */
export const EMPTY_WEEKLY_LOAD_FIXTURE: WeeklySummary = {
  start: "2026-09-28",
  end: "2026-10-04",
  days: Array.from({ length: 7 }, (_, i) => ({
    date: `2026-${i < 3 ? "09" : "10"}-${String(i < 3 ? 28 + i : i - 2).padStart(2, "0")}`,
    session_rpe_load: 0,
    sessions: 0,
    logged: false,
  })),
  total_session_rpe_load: 0,
  days_logged: 0,
  completeness: 0,
  monotony: null,
  strain: null,
  ewma_7: null,
  ewma_28: null,
  change_vs_previous_week_pct: null,
  change_vs_4_week_average_pct: null,
  sport_mix: [],
  regions: [],
  sessions: [],
  unmapped: [],
  stale_estimates: 0,
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
  unit: "AU",
  label: "Estimated",
  confidence: null,
  source: null,
  serves: emptyServes("2026-09-28"),
  surface_adjusted: false,
  ewma_settling_days: 42,
  ewma_days_fed: 0,
  muscle_view: muscleViewOf([]),
  by_session_type: BY_SESSION_TYPE_FIXTURE.map((item) => ({ ...item, session_rpe_load: 0, minutes: 0, sessions: 0 })),
  hard_days: 0,
  rest_days: 0,
  strength: null,
  sites: [],
};

/** Moves every date in a fixture week so `start` is its first day. */
export function redateWeek(week: WeeklySummary, start: string): WeeklySummary {
  const offsetOf = (date: string) => week.days.findIndex((day) => day.date === date);
  const moved = (date: string) => {
    const offset = offsetOf(date);
    return offset >= 0 ? addDays(start, offset) : date;
  };
  return {
    ...week,
    start,
    end: weekEnd(start),
    days: week.days.map((day, index) => ({ ...day, date: addDays(start, index) })),
    regions: week.regions.map((region) => ({
      ...region,
      by_day: region.by_day.map((day, index) => ({ ...day, date: addDays(start, index) })),
    })),
    sessions: week.sessions.map((item) => ({ ...item, session_date: moved(item.session_date) })),
    serves: { ...week.serves, by_day: week.serves.by_day.map((day, index) => ({ ...day, date: addDays(start, index) })) },
    unmapped: week.unmapped.map((item) => ({ ...item, session_date: moved(item.session_date) })),
    muscle_view: week.muscle_view
      ? {
          ...week.muscle_view,
          regions: week.muscle_view.regions.map((region) => ({
            ...region,
            by_day: region.by_day.map((day, index) => ({ ...day, date: addDays(start, index) })),
          })),
        }
      : week.muscle_view,
  };
}

// --- Wednesday session explanation ---------------------------------------------------------

/** 20 min side-to-side, intensity "high" reported: 20 x 1.3 x 1.3 = 33.8 scaled units. */
const SIDE_TO_SIDE_FACTORS: ActivityFactors = {
  activity_index: 0,
  canonical_id: "tennis_side_to_side_drill",
  base_unit: "minutes",
  base_units: 20,
  intensity: "high",
  intensity_defaulted: false,
  intensity_multiplier: 1.3,
  unit_scale: 1.3,
  mapping_confidence: "moderate",
  mapping_factor: 0.75,
  scaled_units: 33.8,
  confidence: 0.6375, // 0.85 x 0.75
  // Engine 0.3.0: a tennis activity in a session on a hard court (section 7: every multiplier 1.0).
  surface: "hard",
  surface_multipliers: {
    deceleration: 1,
    joint: 1,
    metabolic: 1,
    muscular: 1,
    neuromuscular: 1,
    repetition: 1,
    rotational: 1,
    tendon: 1,
  },
  dominant_side_share: 0.6,
};

/** 45 min point play, no intensity given: session RPE 7 -> "high": 45 x 1.3 x 1.1 = 64.35. */
const POINT_PLAY_FACTORS: ActivityFactors = {
  activity_index: 1,
  canonical_id: "tennis_point_play",
  base_unit: "minutes",
  base_units: 45,
  intensity: "high",
  intensity_defaulted: false,
  intensity_multiplier: 1.3,
  unit_scale: 1.1,
  mapping_confidence: "moderate",
  mapping_factor: 0.75,
  scaled_units: 64.35,
  confidence: 0.675, // 0.9 x 0.75
  surface: "hard",
  surface_multipliers: {
    deceleration: 1,
    joint: 1,
    metabolic: 1,
    muscular: 1,
    neuromuscular: 1,
    repetition: 1,
    rotational: 1,
    tendon: 1,
  },
  dominant_side_share: 0.7,
};

/**
 * The side-to-side drill's factors had the session been on clay (section 7.3, engine 0.3.2):
 * impact x0.9, every other load type (deceleration included) 1.0.
 */
export const CLAY_SIDE_TO_SIDE_FACTORS: ActivityFactors = {
  ...SIDE_TO_SIDE_FACTORS,
  surface: "clay",
  surface_multipliers: {
    deceleration: 1,
    impact: 0.9,
    joint: 1,
    metabolic: 1,
    muscular: 1,
    neuromuscular: 1,
    repetition: 1,
    rotational: 1,
    tendon: 1,
  },
};

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** scaled units x knowledge-base weight, per activity (docs/LOAD_MODEL.md section 4). */
const WEIGHTS: Record<string, Record<string, Record<string, number>>> = {
  tennis_side_to_side_drill: {
    quadriceps: { muscular: 0.8, deceleration: 1.0 },
    hip_glutes: { muscular: 0.8, deceleration: 0.8 },
    hip_adductors: { muscular: 0.8, deceleration: 0.8 },
    hamstrings: { muscular: 0.4 },
    knee: { joint: 0.6, deceleration: 0.8 },
    calves: { muscular: 0.6, tendon: 0.6 },
    achilles: { tendon: 0.6 },
    ankle_foot: { joint: 0.6, deceleration: 0.6 },
    trunk_obliques: { rotational: 0.6 },
    shoulder: { repetition: 0.4 },
    forearm_wrist: { repetition: 0.4 },
    whole_body: { metabolic: 1.0, neuromuscular: 0.6 },
  },
  tennis_point_play: {
    quadriceps: { muscular: 0.6, deceleration: 0.8 },
    hip_glutes: { muscular: 0.6, deceleration: 0.6 },
    hip_adductors: { muscular: 0.6, deceleration: 0.6 },
    calves: { muscular: 0.6, tendon: 0.6 },
    knee: { joint: 0.4, deceleration: 0.6 },
    ankle_foot: { deceleration: 0.6 },
    trunk_obliques: { rotational: 0.8 },
    shoulder: { muscular: 0.6, repetition: 0.6 },
    forearm_wrist: { repetition: 0.6 },
    whole_body: { metabolic: 0.8, neuromuscular: 0.6 },
  },
};

function activityExposures(factors: ActivityFactors): RegionExposure[] {
  const weights = WEIGHTS[factors.canonical_id] ?? {};
  const rows: RegionExposure[] = [];
  for (const [region_id, byType] of Object.entries(weights)) {
    for (const [load_type, weight] of Object.entries(byType)) {
      const value = round2(factors.scaled_units * weight);
      rows.push({
        region_id,
        load_type,
        value,
        confidence: factors.confidence,
        contributions: [{ activity_index: factors.activity_index, canonical_id: factors.canonical_id, value, provenance: "table" }],
      });
    }
  }
  return rows;
}

/** Sums per-activity exposures into the session's aggregated exposures (value-weighted confidence). */
function aggregateExposures(perActivity: RegionExposure[][]): RegionExposure[] {
  const byKey = new Map<string, RegionExposure>();
  for (const rows of perActivity) {
    for (const row of rows) {
      const key = `${row.region_id}:${row.load_type}`;
      const existing = byKey.get(key);
      if (!existing) {
        byKey.set(key, { ...row, contributions: [...row.contributions] });
        continue;
      }
      const total = existing.value + row.value;
      existing.confidence =
        total === 0 ? 0 : round2((existing.confidence * existing.value + row.confidence * row.value) / total);
      existing.value = round2(total);
      existing.contributions = [...existing.contributions, ...row.contributions] as Contribution[];
    }
  }
  return [...byKey.values()];
}

const SIDE_TO_SIDE_EXPOSURES = activityExposures(SIDE_TO_SIDE_FACTORS);
const POINT_PLAY_EXPOSURES = activityExposures(POINT_PLAY_FACTORS);
const SESSION_EXPOSURES = aggregateExposures([SIDE_TO_SIDE_EXPOSURES, POINT_PLAY_EXPOSURES]);

const REGION_TOTALS: Record<string, number> = {};
for (const row of SESSION_EXPOSURES) {
  REGION_TOTALS[row.region_id] = round2((REGION_TOTALS[row.region_id] ?? 0) + row.value);
}

/** `SessionLoadExplanation.muscle_view`: the session's `muscular` exposures per region, on the session's own largest group. */
function sessionMuscleViewOf(exposures: RegionExposure[]): NonNullable<SessionLoadExplanation["muscle_view"]> {
  const rows = exposures
    .filter((row) => row.load_type === "muscular" && row.region_id !== "whole_body" && row.value > 0)
    .map((row) => ({ region_id: row.region_id, name: regionName(row.region_id), value: row.value, confidence: row.confidence, sessions: 1 }))
    .sort((x, y) => y.value - x.value || x.region_id.localeCompare(y.region_id));
  const largest = Math.max(0, ...rows.map((row) => row.value));
  return {
    load_type: "muscular",
    regions: rows,
    reference: { weeks: 0, region: largest, region_day: largest },
    confidence: rows.length > 0 ? 0.6 : null,
    source: rows.length > 0 ? "reported" : null,
    unit: "AU",
    label: "Estimated",
  };
}

export const SESSION_LOAD_ESTIMATE_FIXTURE: LoadEstimate = {
  session_id: FIXTURE_SESSION_IDS.wednesday,
  session_date: "2026-10-07",
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
  session_rpe_load: 630,
  // Engine 0.3.2: the parse's overall_confidence (SESSION_DETAIL_FIXTURE), as duration and RPE are both logged.
  session_rpe_confidence: 0.85,
  regional: {
    kb_version: FIXTURE_KB_VERSION,
    exposures: SESSION_EXPOSURES,
    region_totals: REGION_TOTALS,
    unmapped: [
      {
        activity_index: 2,
        name_raw: FIXTURE_UNMAPPED_NAME,
        reason: "no confident knowledge-base match",
        reason_code: "no_match",
      },
    ],
    activity_factors: [SIDE_TO_SIDE_FACTORS, POINT_PLAY_FACTORS],
    serve_count: 0,
    serve_confidence: null,
    serve_source: null,
    unit: "AU",
    label: "Estimated relative exposure",
  },
  confidence: 0.66,
  source: "reported",
  computed_at: "2026-10-07T18:30:00Z",
  stale: false,
  unit: "AU",
  label: "Estimated",
};

export const SESSION_LOAD_FORMULA =
  "session load = duration_min x session_rpe; " +
  "exposure = base_units x intensity_multiplier x unit_scale x weight[region][load_type]; " +
  "confidence = activity confidence x mapping_factor x (0.8 if intensity defaulted)";

/**
 * The session's split per upper-limb region (engine 0.3.0, section 8.4), from the activities'
 * dominant-side shares (drill 0.6, point play 0.7): shoulder 13.52 x 0.6 + 77.22 x 0.7 ->
 * 62.17 / 28.57 AU (68.5%); forearm 13.52 x 0.6 + 38.61 x 0.7 -> 35.14 / 16.99 AU (67.4%).
 */
function sessionSideSplit(regionId: string): SideSplit {
  let dominant = 0;
  let nonDominant = 0;
  let weighted = 0;
  for (const factors of [SIDE_TO_SIDE_FACTORS, POINT_PLAY_FACTORS]) {
    const share = factors.dominant_side_share ?? 0;
    const value = Object.values(WEIGHTS[factors.canonical_id]?.[regionId] ?? {}).reduce(
      (sum, weight) => sum + round2(factors.scaled_units * weight),
      0,
    );
    dominant += value * share;
    nonDominant += value * (1 - share);
    weighted += value * factors.confidence;
  }
  const total = dominant + nonDominant;
  return {
    dominant_side: "right",
    dominant: round2(dominant),
    non_dominant: round2(nonDominant),
    unsplit: 0,
    dominant_pct: round2((dominant / total) * 100),
    confidence: round2(weighted / total),
    unit: "AU",
    label: "Estimated",
  };
}

export const SESSION_SIDE_SPLIT_FIXTURE: Record<string, SideSplit> = {
  forearm_wrist: sessionSideSplit("forearm_wrist"),
  shoulder: sessionSideSplit("shoulder"),
};

export const SESSION_LOAD_EXPLANATION_FIXTURE: SessionLoadExplanation = {
  estimate: SESSION_LOAD_ESTIMATE_FIXTURE,
  activities: [
    {
      position: 0,
      name_raw: "side to side 20 min hard",
      canonical_id: "tennis_side_to_side_drill",
      name: "Side-to-side groundstroke drill",
      factors: SIDE_TO_SIDE_FACTORS,
      unmapped_reason: null,
      estimate_state: "table",
      assumptions: ["Took 'hard' as the intensity for this drill."],
      exposures: SIDE_TO_SIDE_EXPOSURES,
    },
    {
      position: 1,
      name_raw: "then points for 45",
      canonical_id: "tennis_point_play",
      name: "Point play / practice sets",
      factors: POINT_PLAY_FACTORS,
      unmapped_reason: null,
      estimate_state: "table",
      assumptions: ["Read '45' as 45 minutes.", "Used the session RPE (7) as the intensity."],
      exposures: POINT_PLAY_EXPOSURES,
    },
    {
      position: 2,
      name_raw: FIXTURE_UNMAPPED_NAME,
      canonical_id: null,
      name: null,
      factors: null,
      unmapped_reason: "no confident knowledge-base match",
      estimate_state: "not_estimated",
      not_estimated_reason: "no_match",
      assumptions: ["Could not match 'red-ball footwork' to a known drill."],
      exposures: [],
    },
  ],
  formula: SESSION_LOAD_FORMULA,
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
  side_split: SESSION_SIDE_SPLIT_FIXTURE,
  muscle_view: sessionMuscleViewOf(SESSION_EXPOSURES),
};

// --- Knowledge base -------------------------------------------------------------------------

/** Movement patterns as `[id, name]`, in knowledge-base order. */
type Movement = readonly [id: string, name: string];
const LATERAL: Movement = ["lateral_push_off", "Lateral push-off"];
const COD: Movement = ["change_of_direction", "Change of direction"];
const BRAKING: Movement = ["deceleration_braking", "Deceleration / braking"];
const ROTATION: Movement = ["trunk_rotation", "Trunk rotation"];
const STRIKE: Movement = ["striking", "Striking (racket or bat)"];
const OVERHEAD: Movement = ["overhead_serve_throw", "Overhead serve / throw"];
const JUMP: Movement = ["jump", "Jump"];
const LANDING: Movement = ["landing", "Landing"];
const SHOULDER_ROTATION: Movement = ["shoulder_rotation", "Shoulder internal/external rotation"];
const SPLIT_STEP: Movement = ["split_step", "Split step"];
const HINGE: Movement = ["hip_hinge", "Hip hinge"];
const SQUAT_MOVE: Movement = ["squat", "Squat"];
const PRESS: Movement = ["vertical_press", "Vertical press"];
const PULL: Movement = ["vertical_pull", "Vertical pull"];
const HPRESS: Movement = ["horizontal_press", "Horizontal press"];
const ANTI_ROTATION: Movement = ["anti_rotation", "Anti-rotation"];
const ADDUCTION: Movement = ["hip_adduction_isometric", "Hip adduction (isometric)"];
const KNEE_FLEX: Movement = ["eccentric_knee_flexion", "Eccentric knee flexion"];
const RUN: Movement = ["running_gait", "Running gait"];
const SPRINT: Movement = ["sprint_acceleration", "Sprint acceleration"];
const HOP: Movement = ["repeated_hop", "Repeated hop"];
const PEDAL: Movement = ["pedalling", "Pedalling"];
const STRETCH: Movement = ["static_stretch", "Static stretch"];
const BAND: Movement = ["band_external_rotation", "Band external rotation"];

/** Region weights as `[region_id, max weight over load types]` (unordered; `kb()` sorts them). */
type Weight = readonly [regionId: string, weight: number];

function kb(
  id: string,
  name: string,
  sport: KBActivityOut["sport"],
  kind: KBActivityOut["kind"],
  base_unit: string,
  movements: readonly Movement[],
  weights: readonly Weight[],
): KBActivityOut {
  const regions: KBRegionWeight[] = weights
    .map(([region_id, weight]) => ({ region_id, name: regionName(region_id), weight }))
    .sort((a, b) => b.weight - a.weight || a.region_id.localeCompare(b.region_id));
  return {
    id,
    name,
    sport,
    kind,
    base_unit,
    movement_patterns: movements.map(([mid, mname]) => ({ id: mid, name: mname })),
    regions,
  };
}

/**
 * The 26 Phase 1 knowledge-base activities (backend/knowledge_base/activities/*.yaml) with their
 * movement patterns and region weights (`GET /kb/activities`, engine 0.2.3). The weights of the
 * two Wednesday drills match `WEIGHTS` below (max over load types).
 */
export const KB_ACTIVITIES_FIXTURE: KBActivitiesResponse = {
  kb_version: FIXTURE_KB_VERSION,
  items: [
    kb("tennis_serve_practice", "Serve practice", "tennis", "sport_drill", "count", [OVERHEAD, ROTATION, JUMP, LANDING, SHOULDER_ROTATION], [
      ["shoulder", 1], ["trunk_obliques", 1], ["elbow", 0.8], ["forearm_wrist", 0.6], ["calves", 0.4], ["lumbar", 0.4], ["whole_body", 0.6],
    ]),
    kb("tennis_side_to_side_drill", "Side-to-side groundstroke drill", "tennis", "sport_drill", "minutes", [LATERAL, COD, BRAKING, ROTATION, STRIKE], [
      ["quadriceps", 1], ["hip_glutes", 0.8], ["hip_adductors", 0.8], ["hamstrings", 0.4], ["knee", 0.8], ["calves", 0.6], ["achilles", 0.6],
      ["ankle_foot", 0.6], ["trunk_obliques", 0.6], ["shoulder", 0.4], ["forearm_wrist", 0.4], ["whole_body", 1],
    ]),
    kb("tennis_groundstroke_rally", "Groundstroke rallying", "tennis", "sport_drill", "minutes", [STRIKE, ROTATION, SPLIT_STEP, LATERAL], [
      ["quadriceps", 0.6], ["trunk_obliques", 0.8], ["shoulder", 0.6], ["forearm_wrist", 0.6], ["calves", 0.6], ["hip_glutes", 0.4], ["whole_body", 0.6],
    ]),
    kb("tennis_volley_drill", "Volley drill", "tennis", "sport_drill", "minutes", [SPLIT_STEP, STRIKE, LATERAL], [
      ["quadriceps", 0.6], ["shoulder", 0.6], ["forearm_wrist", 0.6], ["calves", 0.4], ["whole_body", 0.5],
    ]),
    kb("tennis_return_drill", "Return of serve drill", "tennis", "sport_drill", "minutes", [SPLIT_STEP, STRIKE, ROTATION], [
      ["quadriceps", 0.6], ["trunk_obliques", 0.6], ["shoulder", 0.5], ["forearm_wrist", 0.6], ["whole_body", 0.5],
    ]),
    kb("tennis_point_play", "Point play / practice sets", "tennis", "sport_drill", "minutes", [LATERAL, COD, BRAKING, ROTATION, STRIKE], [
      ["quadriceps", 0.8], ["hip_glutes", 0.6], ["hip_adductors", 0.6], ["calves", 0.6], ["knee", 0.6], ["ankle_foot", 0.6],
      ["trunk_obliques", 0.8], ["shoulder", 0.6], ["forearm_wrist", 0.6], ["whole_body", 0.8],
    ]),
    kb("tennis_match", "Tennis match", "tennis", "match", "minutes", [LATERAL, COD, BRAKING, ROTATION, STRIKE, OVERHEAD], [
      ["quadriceps", 0.8], ["hip_glutes", 0.6], ["hip_adductors", 0.6], ["calves", 0.6], ["knee", 0.6], ["trunk_obliques", 0.8], ["shoulder", 0.8], ["whole_body", 1],
    ]),
    kb("tennis_footwork_drill", "Tennis footwork drill", "tennis", "sport_drill", "minutes", [SPLIT_STEP, LATERAL, COD, HOP], [
      ["calves", 0.8], ["achilles", 0.8], ["ankle_foot", 0.8], ["quadriceps", 0.6], ["hip_adductors", 0.5], ["whole_body", 0.6],
    ]),
    kb("back_squat", "Back squat", "strength", "strength", "reps", [SQUAT_MOVE], [
      ["quadriceps", 1], ["hip_glutes", 0.9], ["lumbar", 0.5], ["knee", 0.6], ["hamstrings", 0.3], ["whole_body", 0.6],
    ]),
    kb("trap_bar_deadlift", "Trap-bar deadlift", "strength", "strength", "reps", [HINGE, SQUAT_MOVE], [
      ["hip_glutes", 1], ["quadriceps", 0.8], ["hamstrings", 0.6], ["lumbar", 0.6], ["forearm_wrist", 0.5], ["whole_body", 0.6],
    ]),
    kb("romanian_deadlift", "Romanian deadlift", "strength", "strength", "reps", [HINGE], [
      ["hamstrings", 1], ["hip_glutes", 0.8], ["lumbar", 0.6], ["forearm_wrist", 0.4], ["whole_body", 0.4],
    ]),
    kb("bulgarian_split_squat", "Bulgarian split squat", "strength", "strength", "reps", [SQUAT_MOVE], [
      ["quadriceps", 1], ["hip_glutes", 0.8], ["hip_adductors", 0.5], ["knee", 0.6], ["whole_body", 0.5],
    ]),
    kb("bench_press", "Bench press", "strength", "strength", "reps", [HPRESS], [
      ["chest", 1], ["shoulder", 0.7], ["elbow", 0.5], ["whole_body", 0.4],
    ]),
    kb("overhead_press", "Overhead press", "strength", "strength", "reps", [PRESS], [
      ["shoulder", 1], ["upper_back", 0.6], ["elbow", 0.5], ["trunk_obliques", 0.4], ["whole_body", 0.4],
    ]),
    kb("pull_up", "Pull-up", "strength", "strength", "reps", [PULL], [
      ["upper_back", 1], ["forearm_wrist", 0.7], ["shoulder", 0.6], ["elbow", 0.5], ["whole_body", 0.4],
    ]),
    kb("pallof_press", "Pallof press", "strength", "strength", "reps", [ANTI_ROTATION], [
      ["trunk_obliques", 1], ["shoulder", 0.3], ["whole_body", 0.2],
    ]),
    kb("nordic_curl", "Nordic hamstring curl", "strength", "strength", "reps", [KNEE_FLEX], [
      ["hamstrings", 1], ["knee", 0.4], ["whole_body", 0.3],
    ]),
    kb("copenhagen_plank", "Copenhagen plank", "strength", "strength", "reps", [ADDUCTION], [
      ["hip_adductors", 1], ["trunk_obliques", 0.5], ["whole_body", 0.2],
    ]),
    kb("shoulder_band_routine", "Shoulder band routine", "other", "mobility", "minutes", [BAND, SHOULDER_ROTATION], [
      ["shoulder", 0.6], ["upper_back", 0.4], ["whole_body", 0.1],
    ]),
    kb("general_mobility", "Mobility / stretching", "other", "mobility", "minutes", [STRETCH], [
      ["hamstrings", 0.3], ["hip_flexors", 0.3], ["lumbar", 0.2], ["whole_body", 0.1],
    ]),
    kb("easy_run", "Easy run", "running", "conditioning", "minutes", [RUN], [
      ["calves", 0.6], ["achilles", 0.6], ["quadriceps", 0.5], ["hamstrings", 0.4], ["knee", 0.5], ["ankle_foot", 0.5], ["whole_body", 0.8],
    ]),
    kb("interval_run", "Running intervals", "running", "conditioning", "minutes", [RUN, SPRINT], [
      ["calves", 0.8], ["achilles", 0.8], ["hamstrings", 0.7], ["quadriceps", 0.6], ["knee", 0.6], ["ankle_foot", 0.6], ["whole_body", 1],
    ]),
    kb("hill_sprints", "Hill sprints", "running", "conditioning", "count", [SPRINT], [
      ["calves", 0.9], ["achilles", 0.9], ["hamstrings", 0.8], ["hip_glutes", 0.8], ["quadriceps", 0.7], ["whole_body", 1],
    ]),
    kb("flat_sprints", "Flat sprints / accelerations", "running", "conditioning", "count", [SPRINT], [
      ["hamstrings", 1], ["calves", 0.8], ["achilles", 0.8], ["hip_glutes", 0.7], ["hip_flexors", 0.6], ["whole_body", 1],
    ]),
    kb("jump_rope", "Jump rope", "other", "conditioning", "minutes", [HOP, LANDING], [
      ["calves", 0.9], ["achilles", 0.9], ["ankle_foot", 0.7], ["forearm_wrist", 0.3], ["whole_body", 0.7],
    ]),
    kb("easy_bike", "Easy cycling", "other", "conditioning", "minutes", [PEDAL], [
      ["quadriceps", 0.6], ["hip_glutes", 0.4], ["calves", 0.3], ["whole_body", 0.7],
    ]),
  ],
};

export const RECOMPUTE_FIXTURE: RecomputeResponse = {
  recomputed: 2,
  skipped: 1,
  kb_version: "0.2.0",
  engine_version: FIXTURE_ENGINE_VERSION,
  ai_estimates_scheduled: 0,
  ai_estimates_deferred: 0,
};

// --- The Wednesday session as `GET /sessions/{id}` returns it ---------------------------------

const ACTIVITY_DEFAULTS = {
  sets: null,
  reps: null,
  load_kg: null,
  count: null,
  count_unit: null,
  side: null,
  rpe: null,
  source: "reported",
  assumptions: [],
} as const;

/** The stored session behind `SESSION_LOAD_EXPLANATION_FIXTURE`, for the detail-screen tests. */
export const SESSION_DETAIL_FIXTURE: SessionDetail = {
  id: FIXTURE_SESSION_IDS.wednesday,
  session_date: "2026-10-07",
  sport: "tennis",
  duration_min: 90,
  session_rpe: 7,
  surface: "hard",
  activity_count: 3,
  match_count: 0,
  overall_confidence: 0.85,
  source: "reported",
  created_at: "2026-10-07T18:30:00Z",
  updated_at: "2026-10-07T18:30:00Z",
  notes: null,
  wearable_linked: false,
  original_text: "side to side 20 min hard, then points for 45, red-ball footwork to finish",
  parse_run_id: "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
  // Migration 0030: always present on the owner's detail, null until entered or derivable.
  start_time: null,
  rpe_rated_at: null,
  effort_legs: null,
  effort_upper_body: null,
  effort_breathing: null,
  hours_since_previous_session: null,
  rating_delay_hours: null,
  rating_recalled: null,
  avg_hr_pct_of_max: null,
  activities: [
    {
      ...ACTIVITY_DEFAULTS,
      id: "a0000000-0000-4000-8000-000000000001",
      position: 0,
      name_raw: "side to side 20 min hard",
      canonical_id: "tennis_side_to_side_drill",
      kind: "sport_drill",
      duration_min: 20,
      intensity: "high",
      confidence: 0.85,
      assumptions: ["Took 'hard' as the intensity for this drill."],
    },
    {
      ...ACTIVITY_DEFAULTS,
      id: "a0000000-0000-4000-8000-000000000002",
      position: 1,
      name_raw: "then points for 45",
      canonical_id: "tennis_point_play",
      kind: "sport_drill",
      duration_min: 45,
      intensity: null,
      confidence: 0.9,
      assumptions: ["Read '45' as 45 minutes.", "Used the session RPE (7) as the intensity."],
    },
    {
      ...ACTIVITY_DEFAULTS,
      id: "a0000000-0000-4000-8000-000000000003",
      position: 2,
      name_raw: FIXTURE_UNMAPPED_NAME,
      canonical_id: null,
      kind: "sport_drill",
      duration_min: null,
      intensity: null,
      confidence: 0.4,
      assumptions: ["Could not match 'red-ball footwork' to a known drill."],
    },
  ],
  corrections: [],
  matches: [],
  temperature_band: null,
  humidity_band: null,
  indoor: null,
};

/**
 * The regions with `change_vs_previous_week_pct` as the engine would compute it (engine 0.2.4,
 * docs/LOAD_MODEL.md 6.9) against a previous week given as region totals: null when the region
 * had 0 or nothing there.
 */
export function withPreviousWeekTotals(regions: RegionSummary[], previousTotals: Record<string, number>): RegionSummary[] {
  return regions.map((region) => ({
    ...region,
    change_vs_previous_week_pct: changePct(region.total, previousTotals[region.region_id] ?? null),
  }));
}

/**
 * Per-load-type changes vs last week (engine 0.3.2) for the load-type filter: quadriceps
 * deceleration +40%, knee deceleration -100% (dropped to zero this week: set to 0 here), hip_glutes
 * deceleration new this week (null), every other present load type 0%.
 */
export function regionsWithLoadTypeDeltas(regions: RegionSummary[] = WEEKLY_LOAD_FIXTURE.regions): RegionSummary[] {
  return regions.map((region) => {
    const byLoadType = { ...region.by_load_type };
    const changes: Record<string, number | null> = Object.fromEntries(Object.keys(byLoadType).map((type) => [type, 0]));
    if (region.region_id === "quadriceps") changes.deceleration = 40;
    if (region.region_id === "hip_glutes") changes.deceleration = null;
    if (region.region_id === "knee") {
      byLoadType.deceleration = 0;
      changes.deceleration = -100;
    }
    return { ...region, by_load_type: byLoadType, by_load_type_change_vs_previous_week_pct: changes };
  });
}

/**
 * The fixture regions against a previous week with quadriceps 300 (so +37%), hamstrings 200
 * (−20%), calves 0 (no baseline) and every other region unchanged (0%, or null at 0 AU).
 */
export function regionsVsFixturePreviousWeek(regions: RegionSummary[] = WEEKLY_LOAD_FIXTURE.regions): RegionSummary[] {
  const previous: Record<string, number> = Object.fromEntries(regions.map((region) => [region.region_id, region.total]));
  previous.quadriceps = 300;
  previous.hamstrings = 200;
  previous.calves = 0;
  return withPreviousWeekTotals(regions, previous);
}
