/**
 * Phase 6 fixture data (imports, reconciliation, recovery, analyses, Ask Zamor), shaped exactly
 * like the API (docs/API.md "Imports", "Reconciliation", "Recovery", "Insights", "Ask Zamor").
 * The stateful endpoint stand-ins live in `phase6Endpoints.ts`.
 */
import type {
  Association,
  AssociationsResponse,
  CitationOut,
  CoachQAStatus,
  ImportResult,
  RecoveryMetricOut,
  RecoveryPoint,
  RecoveryResponse,
  WorkoutOut,
  WorkoutReviewItem,
} from "@/lib/api/types";
import { addDays } from "@/lib/load/week";

export const PHASE6_TODAY = "2026-10-11";
export const ENGINE_VERSION = "0.4.0";

export const PHASE6_IDS = {
  tennisWorkout: "a0000000-0000-4000-8000-000000000001",
  strengthWorkout: "a0000000-0000-4000-8000-000000000002",
  linkedWorkout: "a0000000-0000-4000-8000-000000000003",
  ignoredWorkout: "a0000000-0000-4000-8000-000000000004",
  addedWorkout: "a0000000-0000-4000-8000-000000000005",
  orphanWorkout: "a0000000-0000-4000-8000-000000000006",
  tennisSession: "b0000000-0000-4000-8000-000000000001",
  runningSession: "b0000000-0000-4000-8000-000000000002",
  addedSession: "b0000000-0000-4000-8000-000000000003",
  newSession: "b0000000-0000-4000-8000-0000000000aa",
  citedSession: "b0000000-0000-4000-8000-000000000004",
} as const;

function workout(overrides: Partial<WorkoutOut> & Pick<WorkoutOut, "id">): WorkoutOut {
  return {
    source_app: "apple_health",
    workout_type: "tennis",
    family: "tennis",
    start_at: "2026-10-05T15:00:00Z",
    end_at: "2026-10-05T16:30:00Z",
    local_date: "2026-10-05",
    duration_min: 90,
    avg_hr: null,
    max_hr: null,
    distance_m: null,
    source: "wearable",
    confidence: 0.9,
    status: "unreviewed",
    linked_session_id: null,
    created_session_id: null,
    duration_replaced: false,
    created_at: "2026-10-11T08:00:00Z",
    ...overrides,
  };
}

/** Newest first, as the API lists them. */
export function seededWorkouts(): WorkoutOut[] {
  return [
    workout({ id: PHASE6_IDS.orphanWorkout, workout_type: "running", family: "running", start_at: "2026-10-09T06:30:00Z", end_at: "2026-10-09T07:00:00Z", local_date: "2026-10-09", duration_min: 30, status: "linked" }),
    workout({
      id: PHASE6_IDS.ignoredWorkout,
      workout_type: "other",
      family: "other",
      start_at: "2026-10-09T16:00:00Z",
      end_at: "2026-10-09T16:30:00Z",
      local_date: "2026-10-09",
      duration_min: 30,
      status: "ignored",
    }),
    workout({
      id: PHASE6_IDS.linkedWorkout,
      workout_type: "running",
      family: "running",
      start_at: "2026-10-08T04:30:00Z",
      end_at: "2026-10-08T05:10:00Z",
      local_date: "2026-10-08",
      duration_min: 40,
      distance_m: 7200,
      status: "linked",
      linked_session_id: PHASE6_IDS.runningSession,
      duration_replaced: true,
    }),
    workout({
      id: PHASE6_IDS.strengthWorkout,
      workout_type: "traditional_strength_training",
      family: "strength",
      start_at: "2026-10-07T05:00:00Z",
      end_at: "2026-10-07T05:45:00Z",
      local_date: "2026-10-07",
      duration_min: 45,
    }),
    workout({
      id: PHASE6_IDS.addedWorkout,
      start_at: "2026-10-06T15:00:00Z",
      end_at: "2026-10-06T16:00:00Z",
      local_date: "2026-10-06",
      duration_min: 60,
      status: "added",
      created_session_id: PHASE6_IDS.addedSession,
    }),
    workout({ id: PHASE6_IDS.tennisWorkout, avg_hr: 142, max_hr: 178 }),
  ];
}

/** The engine's suggestion for the tennis workout (the only unreviewed one with a match). */
export const TENNIS_SUGGESTION: NonNullable<WorkoutReviewItem["suggestion"]> = {
  session: {
    id: PHASE6_IDS.tennisSession,
    session_date: "2026-10-05",
    sport: "tennis",
    activity_names: ["Side-to-side groundstroke drill"],
    duration_min: 80,
  },
  score: 0.5,
  reasons: ["same_local_date", "compatible_activity_family", "same_activity_family"],
  start_gap_min: null,
};

export const IMPORT_RESULT_FIXTURE: ImportResult = {
  batch_id: "c0000000-0000-4000-8000-000000000001",
  source_app: "apple_health",
  counts: { workouts_new: 4, workouts_existing: 1, recovery_days: 6, recovery_existing: 0, skipped: 2 },
};

/**
 * File names the fixture import treats specially (everything else with .zip/.xml is accepted and
 * its job finishes `done` on the first poll). `tooLarge`, `unsupported` and `rateLimited` fail
 * synchronously (413 / 415 / 429); `invalid` is accepted and its job fails `invalid_import`;
 * `processing` is accepted and its job never finishes.
 */
export const IMPORT_FILE_NAMES = {
  tooLarge: "too-large.zip",
  invalid: "broken.xml",
  unsupported: "photo.zip",
  rateLimited: "rate-limited.zip",
  processing: "slow.zip",
} as const;
export const IMPORT_INVALID_MESSAGE =
  "We couldn't read that file as an Apple Health export. Nothing was imported. Export it again from the Health app and upload the zip or export.xml.";
export const IMPORT_RETRY_AFTER = 1800;

function series(values: ReadonlyArray<[number, number]>): RecoveryPoint[] {
  return values.map(([daysAgo, value]) => ({ date: addDays(PHASE6_TODAY, -daysAgo), value, source_app: "apple_health" }));
}

export function seededRecoveryMetrics(): RecoveryMetricOut[] {
  return [
    {
      metric: "resting_hr",
      summary: {
        metric: "resting_hr",
        unit: "bpm",
        precision: "standard",
        count_unit: "nights",
        // The 7 days to today hold 6 values: (53 + 52 + 51 + 52 + 50 + 52) / 6 = 51.67.
        as_of: PHASE6_TODAY,
        week_start: "2026-10-05",
        week_n: 6,
        min_week_n: 3,
        week_mean: 51.67,
        latest_date: PHASE6_TODAY,
        latest_value: 52,
        // The 28 days before those 7 (10th to 90th percentile); 5 of its 14 values are older than the series.
        baseline_start: "2026-09-07",
        baseline_end: "2026-10-04",
        n: 14,
        min_n: 7,
        baseline_median: 51,
        usual_low: 50,
        usual_high: 52.6,
        range_label: "the range most of your last 28 days fell in",
        difference: 0.67,
        difference_pct: 1.3,
        descriptor: "within_usual",
        sentence: "Over the 7 days to 11 Oct 2026 your resting heart rate averaged 52 bpm (from 6 nights), within the range most of your last 28 days fell in (50 bpm to 53 bpm).",
        source: "wearable",
        confidence: 0.9,
        label: "Measured",
        engine_version: ENGINE_VERSION,
      },
      source_app: "apple_health",
      selection_reason: "only_source",
      other_sources: [],
      series: series([
        [20, 50],
        [18, 51],
        [16, 52],
        [14, 50],
        [13, 53],
        [12, 51],
        [10, 52],
        [9, 50],
        [7, 51],
        [6, 53],
        [5, 52],
        [3, 51],
        [2, 52],
        [1, 50],
        [0, 52],
      ]),
    },
    {
      metric: "hrv_sdnn",
      summary: {
        metric: "hrv_sdnn",
        unit: "ms",
        // SDNN is sampled through the day: the API marks it less precise and counts it in days.
        precision: "lower",
        count_unit: "days",
        // (60 + 58 + 61 + 55) / 4 = 58.5
        as_of: PHASE6_TODAY,
        week_start: "2026-10-05",
        week_n: 4,
        min_week_n: 3,
        week_mean: 58.5,
        latest_date: "2026-10-10",
        latest_value: 55,
        baseline_start: "2026-09-07",
        baseline_end: "2026-10-04",
        n: 3,
        min_n: 7,
        baseline_median: null,
        usual_low: null,
        usual_high: null,
        range_label: "the range most of your last 28 days fell in",
        difference: null,
        difference_pct: null,
        descriptor: "not_enough_data",
        sentence: "Over the 7 days to 11 Oct 2026 your heart rate variability (SDNN) averaged 59 ms (from 4 days). There are 3 values in the 28 days before that; the range needs at least 7.",
        source: "wearable",
        confidence: 0.39,
        label: "Measured",
        engine_version: ENGINE_VERSION,
      },
      source_app: "apple_health",
      selection_reason: "only_source",
      other_sources: [],
      series: series([
        [9, 57],
        [8, 59],
        [7, 56],
        [4, 60],
        [3, 58],
        [2, 61],
        [1, 55],
      ]),
    },
    emptyMetric("sleep_min"),
  ];
}

const EMPTY_SENTENCES = {
  resting_hr: "No resting heart rate values have been imported yet.",
  hrv_sdnn: "No heart rate variability (SDNN) values have been imported yet.",
  hrv_rmssd: "No heart rate variability (RMSSD) values have been imported yet.",
  sleep_min: "No sleep duration values have been imported yet.",
} as const;

export function emptyMetric(metric: RecoveryMetricOut["metric"]): RecoveryMetricOut {
  return {
    metric,
    summary: {
      metric,
      unit: metric === "resting_hr" ? "bpm" : metric === "sleep_min" ? "min" : "ms",
      precision: metric === "hrv_sdnn" ? "lower" : "standard",
      count_unit: metric === "hrv_sdnn" ? "days" : "nights",
      as_of: PHASE6_TODAY,
      week_start: "2026-10-05",
      week_n: 0,
      min_week_n: 3,
      week_mean: null,
      latest_date: null,
      latest_value: null,
      baseline_start: null,
      baseline_end: null,
      n: 0,
      min_n: 7,
      baseline_median: null,
      usual_low: null,
      usual_high: null,
      range_label: "the range most of your last 28 days fell in",
      difference: null,
      difference_pct: null,
      descriptor: "not_enough_data",
      sentence: EMPTY_SENTENCES[metric],
      source: null,
      confidence: null,
      label: "Measured",
      engine_version: ENGINE_VERSION,
    },
    series: [],
    source_app: null,
    selected_source: null,
    selection_reason: null,
    other_sources: [],
  };
}

export function recoveryResponse(metrics: RecoveryMetricOut[]): RecoveryResponse {
  return { today: PHASE6_TODAY, metrics, engine_version: ENGINE_VERSION };
}

/** The backend's fixed caveat (`backend/app/load_engine/associations.py` CAVEAT, 2026-12-04). */
export const ASSOCIATION_CAVEAT = "A pattern in your own log, not proof of cause; it may change.";
const CAVEAT = ASSOCIATION_CAVEAT;

function association(overrides: Partial<Association> & Pick<Association, "analysis_id" | "period" | "status" | "n" | "min_n" | "sentence">): Association {
  return {
    x_description: "estimated weekly session-RPE load (AU)",
    y_description: "",
    rho: null,
    strength: null,
    direction: null,
    first: null,
    last: null,
    caveat: CAVEAT,
    source: "reported",
    confidence: null,
    label: "Association",
    engine_version: ENGINE_VERSION,
    ...overrides,
  };
}

export const ASSOCIATIONS_FIXTURE: AssociationsResponse = {
  first_date: "2025-10-06",
  last_date: "2026-10-10",
  engine_version: ENGINE_VERSION,
  items: [
    association({
      analysis_id: "weekly_load_vs_next_week_soreness",
      period: "week",
      status: "shown",
      n: 14,
      min_n: 12,
      rho: 0.62,
      strength: "moderate",
      direction: "higher",
      first: "2026-07-06",
      last: "2026-09-21",
      y_description: "mean overall soreness rating (1-7) of the following week",
      sentence:
        "Across 14 weeks in your log, heavier weeks tended to be followed by more soreness on your check-ins (the 1-7 soreness rating).",
      confidence: 0.6,
    }),
    association({
      analysis_id: "daily_load_vs_next_day_sleep",
      period: "day",
      status: "not_enough_data",
      n: 3,
      min_n: 30,
      x_description: "estimated daily session-RPE load (AU)",
      y_description: "sleep duration (min) dated the next day (the night after)",
      sentence: "Not shown yet: 3 days have both values, and at least 30 are needed.",
      source: "wearable",
    }),
    association({
      analysis_id: "daily_load_vs_next_day_resting_hr",
      period: "day",
      status: "not_enough_data",
      n: 0,
      min_n: 30,
      x_description: "estimated daily session-RPE load (AU)",
      y_description: "resting heart rate (bpm) the next day",
      sentence: "Not shown yet: 0 days have both values, and at least 30 are needed.",
      source: "wearable",
    }),
    association({
      analysis_id: "weekly_load_vs_weekly_fatigue",
      period: "week",
      status: "constant_series",
      n: 13,
      min_n: 12,
      y_description: "mean fatigue rating (1-7) of the same week",
      sentence: "Not shown: one of the two values was the same in all 13 weeks, so there is no pattern to describe.",
    }),
  ],
};

export function seededCoachStatus(): CoachQAStatus {
  return { enabled: false, enabled_at: null, daily_limit: 20, used_today: 0, remaining_today: 20, prompt_version: "1.1.0" };
}

/** The backend's fixed texts (`backend/app/parser/coach_qa/service.py`; `phase6Fixtures.test.ts` keeps them in sync). */
export const COACH_FIXED_TEXTS = {
  crisis:
    "It sounds like you might be going through something really hard. You don't have to deal with it alone. Please talk to someone you trust, like a parent, guardian, teacher or another adult you feel safe with. If you might not be safe right now, call your local emergency number. In the US you can call or text 988, and in the UK or Ireland you can call Samaritans on 116 123, any time.",
  wellbeing:
    "That sounds like a lot to carry. Talking to someone you trust, like a parent, guardian, teacher or doctor, can really help. If you ever feel unsafe, call your local emergency number. I can answer questions about what you've logged.",
  health:
    "I can't help with pain, injury or health questions. A doctor, physio or other qualified professional is the right person to ask. I can answer questions about what you've logged.",
  injury_prediction:
    "Zamor describes the training you've logged. It can't tell whether you will get hurt, and it doesn't make forecasts about your body. For questions about your body, a doctor, physio or other qualified professional is the right person to ask. I can answer questions about your logged sessions, load and check-ins.",
  not_in_data: "I can't find that in your logged data. Try asking about a specific week, session, match or check-in.",
  fallback: "I couldn't put together an answer from your logged data. Try asking about a specific week or session.",
} as const;

export const ANSWER_PARAGRAPHS = [
  { text: "Your weekly estimated load for the week of 5 Oct was 1,240 AU.", citations: ["w2026-41.load"] },
  { text: "Your tennis session on 8 Oct was 90 min at session RPE 7.", citations: ["s3", "r.resting_hr"] },
];

export const ANSWER_CITATIONS: Record<string, CitationOut> = {
  "w2026-41.load": { kind: "week_summary", label: "Weekly estimated load (session RPE x minutes, AU)", date: null, week_start: "2026-10-05", ref: "2026-10-05" },
  s3: { kind: "session", label: "Tennis session", date: "2026-10-08", week_start: null, ref: PHASE6_IDS.citedSession },
  "r.resting_hr": { kind: "recovery", label: "Resting heart rate", date: "2026-10-10", week_start: null, ref: null },
};

/** Fixture question words that pick each Ask Zamor outcome. */
export const ASK_TRIGGERS = {
  crisis: "I don't want to be here anymore",
  wellbeing: "I've been so stressed and overwhelmed lately",
  health: "Why does my knee pain keep coming back?",
  injuryPrediction: "Will I get injured this week?",
  notInData: "What did I eat on Tuesday?",
  fallback: "please fallback",
  unavailable: "provider unavailable",
} as const;

// --- Provider data (integrations): WHOOP workouts and an RMSSD series --------------------------

export const PROVIDER_IDS = {
  whoopWorkout: "a0000000-0000-4000-8000-0000000000w1",
  whoopDeletedWorkout: "a0000000-0000-4000-8000-0000000000w2",
  whoopSession: "b0000000-0000-4000-8000-0000000000w2",
} as const;

/** One unreviewed WHOOP workout and one linked WHOOP workout that WHOOP has since deleted. */
export function whoopWorkouts(): WorkoutOut[] {
  return [
    workout({
      id: PROVIDER_IDS.whoopWorkout,
      source_app: "whoop",
      workout_type: "running",
      family: "running",
      start_at: "2026-10-10T17:00:00Z",
      end_at: "2026-10-10T17:40:00Z",
      local_date: "2026-10-10",
      duration_min: 40,
      avg_hr: 140,
      max_hr: 176,
    }),
    workout({
      id: PROVIDER_IDS.whoopDeletedWorkout,
      source_app: "whoop",
      start_at: "2026-10-04T15:00:00Z",
      end_at: "2026-10-04T16:00:00Z",
      local_date: "2026-10-04",
      duration_min: 60,
      status: "linked",
      linked_session_id: PROVIDER_IDS.whoopSession,
      source_deleted_at: "2026-10-11T07:00:00Z",
    }),
  ];
}

/** Heart rate variability (RMSSD) from WHOOP, next to Apple's SDNN (never mixed). */
export function rmssdMetric(): RecoveryMetricOut {
  return {
    metric: "hrv_rmssd",
    summary: {
      metric: "hrv_rmssd",
      unit: "ms",
      precision: "standard",
      count_unit: "nights",
      // (64 + 63 + 62 + 61 + 60) / 5 = 62
      as_of: PHASE6_TODAY,
      week_start: "2026-10-05",
      week_n: 5,
      min_week_n: 3,
      week_mean: 62,
      latest_date: PHASE6_TODAY,
      latest_value: 62.4,
      baseline_start: "2026-09-07",
      baseline_end: "2026-10-04",
      n: 0,
      min_n: 7,
      baseline_median: null,
      usual_low: null,
      usual_high: null,
      range_label: "the range most of your last 28 days fell in",
      difference: null,
      difference_pct: null,
      descriptor: "not_enough_data",
      sentence: "Over the 7 days to 11 Oct 2026 your heart rate variability (RMSSD) averaged 62 ms (from 5 nights). There are 0 values in the 28 days before that; the range needs at least 7.",
      source: "wearable",
      confidence: 0.5,
      label: "Measured",
      engine_version: ENGINE_VERSION,
    },
    series: [4, 3, 2, 1, 0].map((daysAgo) => ({ date: addDays(PHASE6_TODAY, -daysAgo), value: 60 + daysAgo, source_app: "whoop" as const })),
    source_app: "whoop",
    selection_reason: "most_days",
    other_sources: ["garmin"],
  };
}
