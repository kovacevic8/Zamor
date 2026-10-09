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
import { addDays, weekEnd } from "@/lib/load/week";
import type {
  ActivityFactors,
  Contribution,
  KBActivitiesResponse,
  LoadEstimate,
  RecomputeResponse,
  RegionExposure,
  RegionSummary,
  SessionDetail,
  SessionLoadExplanation,
  WeeklySessionRef,
  WeeklySummary,
} from "@/lib/api/types";

export const FIXTURE_KB_VERSION = "0.1.0";
export const FIXTURE_ENGINE_VERSION = "0.2.2";
export const FIXTURE_WEEK_START = "2026-10-05";
export const FIXTURE_EMPTY_WEEK_START = "2026-09-28";
export const FIXTURE_STALE_WEEK_START = "2026-09-21";

export const FIXTURE_SESSION_IDS = {
  monday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a01",
  wednesday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02",
  saturday: "0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a03",
} as const;

export const FIXTURE_UNMAPPED_NAME = "red-ball footwork";

function region(
  region_id: string,
  name: string,
  by_load_type: Record<string, number>,
  contributors: Array<[canonical_id: string, name: string, value: number, pct: number, sessions: number]>,
  confidence: number,
  sessions: number,
): RegionSummary {
  const total = contributors.reduce((sum, [, , value]) => sum + value, 0);
  return {
    region_id,
    name,
    total,
    confidence,
    by_load_type,
    top_contributors: contributors.map(([canonical_id, cname, value, pct, s]) => ({
      canonical_id,
      name: cname,
      value,
      pct,
      sessions: s,
    })),
    sessions,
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

/** The week's sessions in date order (`WeeklySummary.sessions`). */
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
};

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
    sessions: week.sessions.map((item) => ({ ...item, session_date: moved(item.session_date) })),
    unmapped: week.unmapped.map((item) => ({ ...item, session_date: moved(item.session_date) })),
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
        contributions: [{ activity_index: factors.activity_index, canonical_id: factors.canonical_id, value }],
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

export const SESSION_LOAD_ESTIMATE_FIXTURE: LoadEstimate = {
  session_id: FIXTURE_SESSION_IDS.wednesday,
  session_date: "2026-10-07",
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
  session_rpe_load: 630,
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
      assumptions: ["Could not match 'red-ball footwork' to a known drill."],
      exposures: [],
    },
  ],
  formula: SESSION_LOAD_FORMULA,
  kb_version: FIXTURE_KB_VERSION,
  engine_version: FIXTURE_ENGINE_VERSION,
};

// --- Knowledge base -------------------------------------------------------------------------

/** The 26 Phase 1 knowledge-base activities (backend/knowledge_base/activities/*.yaml). */
export const KB_ACTIVITIES_FIXTURE: KBActivitiesResponse = {
  kb_version: FIXTURE_KB_VERSION,
  items: [
    { id: "tennis_serve_practice", name: "Serve practice", sport: "tennis", kind: "sport_drill", base_unit: "count" },
    { id: "tennis_side_to_side_drill", name: "Side-to-side groundstroke drill", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "tennis_groundstroke_rally", name: "Groundstroke rallying", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "tennis_volley_drill", name: "Volley drill", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "tennis_return_drill", name: "Return of serve drill", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "tennis_point_play", name: "Point play / practice sets", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "tennis_match", name: "Tennis match", sport: "tennis", kind: "match", base_unit: "minutes" },
    { id: "tennis_footwork_drill", name: "Tennis footwork drill", sport: "tennis", kind: "sport_drill", base_unit: "minutes" },
    { id: "back_squat", name: "Back squat", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "trap_bar_deadlift", name: "Trap-bar deadlift", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "romanian_deadlift", name: "Romanian deadlift", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "bulgarian_split_squat", name: "Bulgarian split squat", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "bench_press", name: "Bench press", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "overhead_press", name: "Overhead press", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "pull_up", name: "Pull-up", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "pallof_press", name: "Pallof press", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "nordic_curl", name: "Nordic hamstring curl", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "copenhagen_plank", name: "Copenhagen plank", sport: "strength", kind: "strength", base_unit: "reps" },
    { id: "shoulder_band_routine", name: "Shoulder band routine", sport: "other", kind: "mobility", base_unit: "minutes" },
    { id: "general_mobility", name: "Mobility / stretching", sport: "other", kind: "mobility", base_unit: "minutes" },
    { id: "easy_run", name: "Easy run", sport: "running", kind: "conditioning", base_unit: "minutes" },
    { id: "interval_run", name: "Running intervals", sport: "running", kind: "conditioning", base_unit: "minutes" },
    { id: "hill_sprints", name: "Hill sprints", sport: "running", kind: "conditioning", base_unit: "count" },
    { id: "flat_sprints", name: "Flat sprints / accelerations", sport: "running", kind: "conditioning", base_unit: "count" },
    { id: "jump_rope", name: "Jump rope", sport: "other", kind: "conditioning", base_unit: "minutes" },
    { id: "easy_bike", name: "Easy cycling", sport: "other", kind: "conditioning", base_unit: "minutes" },
  ],
};

export const RECOMPUTE_FIXTURE: RecomputeResponse = {
  recomputed: 2,
  skipped: 1,
  kb_version: "0.2.0",
  engine_version: FIXTURE_ENGINE_VERSION,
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
  overall_confidence: 0.85,
  source: "reported",
  created_at: "2026-10-07T18:30:00Z",
  updated_at: "2026-10-07T18:30:00Z",
  notes: null,
  original_text: "side to side 20 min hard, then points for 45, red-ball footwork to finish",
  parse_run_id: "3c9e5d1f-7a2b-4c8d-9e0f-6b5a4c3d2e19",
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
};
