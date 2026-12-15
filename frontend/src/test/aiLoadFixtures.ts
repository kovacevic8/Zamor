/**
 * Fixtures for the AI load estimator (ADR 0003, policy `unmatched`). The estimator ships
 * switched off, so `loadFixtures.ts` carries the off-policy defaults; these builders turn the
 * Wednesday session's unmatched activity ("red-ball footwork", index 2) into each state the API
 * can report. The model id, versions and profile reference hold marker values that no screen
 * may ever show.
 */
import type { AiActivityEstimate, RegionExposure, RegionSummary, SessionLoadExplanation, WeeklySummary } from "@/lib/api/types";
import { FIXTURE_SESSION_IDS, SESSION_LOAD_EXPLANATION_FIXTURE, WEEKLY_LOAD_FIXTURE } from "./loadFixtures";

export const AI_PROFILE_REF = "ai:0123456789abcdef";
export const AI_CONTRIBUTOR_NAME = "Activity estimated by AI";
/** Values that must never reach the screen. */
export const AI_HIDDEN_VALUES = ["hidden-model-id", "rulebook-9.9.1", "prompt-9.9.2", "schema-9.9.3", AI_PROFILE_REF, "0123456789abcdef"] as const;

export const AI_REASON_CODES = ["missing_quantity", "cannot_estimate", "check_failed", "provider_failed", "daily_cap", "not_requested"] as const;
export type AiReasonCodeFixture = (typeof AI_REASON_CODES)[number];

/** 15 minutes x 1.0 (moderate, assumed) x 1.0 = 15 scaled units; value = 15 x level / 5. */
export const AI_ESTIMATE_FIXTURE: AiActivityEstimate = {
  activity_index: 2,
  profile_ref: AI_PROFILE_REF,
  source: "ai_estimated",
  confidence: 0.43,
  base_unit: "minutes",
  base_units: 15,
  intensity: "moderate",
  intensity_defaulted: true,
  intensity_multiplier: 1,
  unit_scale_class: "standard",
  unit_scale: 1,
  scaled_units: 15,
  anchor_id: "tennis_side_to_side_drill",
  anchor_fit: "close",
  levels: [
    { region_id: "ankle_foot", load_type: "impact", level: 3, weight: 0.6, rule: "analogy", value: 9, confidence: 0.4 },
    { region_id: "calves", load_type: "muscular", level: 4, weight: 0.8, rule: "analogy", value: 12, confidence: 0.45 },
  ],
  ranked_regions: [
    { region_id: "calves", value: 12, rank: 1 },
    { region_id: "ankle_foot", value: 9, rank: 2 },
  ],
  structure_emphasis: {},
  model: "hidden-model-id",
  rulebook_version: "rulebook-9.9.1",
  prompt_version: "prompt-9.9.2",
  schema_version: "schema-9.9.3",
  sample_count: 3,
  agreement: 0.9,
  arithmetic_mismatches: 0,
  clamps: 0,
};

const AI_EXPOSURES: RegionExposure[] = AI_ESTIMATE_FIXTURE.levels.map((level) => ({
  region_id: level.region_id,
  load_type: level.load_type,
  value: level.value,
  confidence: level.confidence,
  contributions: [{ activity_index: 2, canonical_id: AI_PROFILE_REF, value: level.value, provenance: "ai" }],
}));

const BASE = SESSION_LOAD_EXPLANATION_FIXTURE;
const [FIRST, SECOND, THIRD] = BASE.activities as [
  SessionLoadExplanation["activities"][number],
  SessionLoadExplanation["activities"][number],
  SessionLoadExplanation["activities"][number],
];

/** The Wednesday session with its third activity estimated by AI: it is no longer in `unmapped`. */
export const AI_ESTIMATED_SESSION_FIXTURE: SessionLoadExplanation = {
  ...BASE,
  estimate: {
    ...BASE.estimate,
    source: "ai_estimated",
    estimator_version: "rulebook-9.9.1/prompt-9.9.2/schema-9.9.3",
    estimator_model: "hidden-model-id",
    regional: {
      ...BASE.estimate.regional,
      exposures: [...BASE.estimate.regional.exposures, ...AI_EXPOSURES],
      unmapped: [],
      ai_estimates: [AI_ESTIMATE_FIXTURE],
    },
  },
  activities: [
    FIRST,
    SECOND,
    {
      ...THIRD,
      unmapped_reason: null,
      estimate_state: "ai_estimated",
      not_estimated_reason: null,
      ai: AI_ESTIMATE_FIXTURE,
      exposures: AI_EXPOSURES,
    },
  ],
  formula: `${BASE.formula}; AI-estimated activities: exposure = base_units x intensity_multiplier x unit_scale x level / 5`,
};

/** The Wednesday session while an AI estimate for its third activity is on its way. */
export const AI_PENDING_SESSION_FIXTURE: SessionLoadExplanation = {
  ...BASE,
  estimate: {
    ...BASE.estimate,
    regional: {
      ...BASE.estimate.regional,
      unmapped: BASE.estimate.regional.unmapped.map((item) => ({ ...item, ai_state: "pending" as const, ai_reason_code: null })),
    },
  },
  activities: [FIRST, SECOND, { ...THIRD, estimate_state: "ai_pending", not_estimated_reason: null }],
};

/** The Wednesday session with no AI estimate for its third activity, for the given reason. */
export function aiNotEstimatedSession(code: AiReasonCodeFixture): SessionLoadExplanation {
  return {
    ...BASE,
    estimate: {
      ...BASE.estimate,
      regional: {
        ...BASE.estimate.regional,
        unmapped: BASE.estimate.regional.unmapped.map((item) => ({ ...item, ai_state: "not_estimated" as const, ai_reason_code: code })),
      },
    },
    activities: [FIRST, SECOND, { ...THIRD, estimate_state: "not_estimated", not_estimated_reason: code }],
  };
}

/** The week's one unmatched activity in a given AI state. */
export function aiUnmappedItems(aiState: "pending" | "not_estimated", code: AiReasonCodeFixture | null = null): WeeklySummary["unmapped"] {
  return WEEKLY_LOAD_FIXTURE.unmapped.map((item) => ({ ...item, ai_state: aiState, ai_reason_code: code }));
}

/** A calves summary whose largest contributor is an AI-estimated activity. */
export const AI_REGION_FIXTURE: RegionSummary = (() => {
  const calves = WEEKLY_LOAD_FIXTURE.regions.find((item) => item.region_id === "calves");
  if (!calves) throw new Error("fixture: no calves region");
  const total = calves.total + 12;
  return {
    ...calves,
    total,
    top_contributors: [
      { canonical_id: AI_PROFILE_REF, name: AI_CONTRIBUTOR_NAME, provenance: "ai" as const, value: 12, pct: (12 / total) * 100, sessions: 1 },
      ...calves.top_contributors.map((item) => ({ ...item, pct: (item.value / total) * 100 })),
    ],
  };
})();

/**
 * The fixture week with the Wednesday activity estimated by AI: nothing is unmatched, the
 * session counts one AI-estimated activity and lists the profile reference among its ids.
 */
export const AI_WEEKLY_LOAD_FIXTURE: WeeklySummary = {
  ...WEEKLY_LOAD_FIXTURE,
  source: "ai_estimated",
  regions: WEEKLY_LOAD_FIXTURE.regions.map((item) => (item.region_id === "calves" ? AI_REGION_FIXTURE : item)),
  unmapped: [],
  sessions: WEEKLY_LOAD_FIXTURE.sessions.map((item) =>
    item.session_id === FIXTURE_SESSION_IDS.wednesday
      ? { ...item, unmapped: 0, matched_activities: 2, ai_estimated_activities: 1, canonical_ids: [AI_PROFILE_REF, ...(item.canonical_ids ?? [])] }
      : { ...item, matched_activities: item.canonical_ids?.length ?? 0 },
  ),
};

// --- Policy `always`: the AI answers compared with a table activity ---------------------------

type AiAdjustmentFixture = NonNullable<NonNullable<SessionLoadExplanation["activities"][number]["factors"]>["ai_adjustment"]>;

const ADJUSTMENT_BASE = {
  profile_ref: AI_PROFILE_REF,
  model: "hidden-model-id",
  rulebook_version: "rulebook-9.9.1",
  prompt_version: "prompt-9.9.2",
  schema_version: "schema-9.9.3",
  agreement: 0.9,
  clamps: 0,
} as const;

/** The answers agreed with the table: nothing changed. */
export const AI_ADJUSTMENT_CONFIRMED: AiAdjustmentFixture = { ...ADJUSTMENT_BASE, changed: [], sample_count: 3 };

/** One level up, one cell left out, one cell the table does not list. */
export const AI_ADJUSTMENT_CHANGED: AiAdjustmentFixture = {
  ...ADJUSTMENT_BASE,
  sample_count: 3,
  changed: [
    { region_id: "quadriceps", load_type: "muscular", table_level: 4, level: 5 },
    { region_id: "calves", load_type: "tendon", table_level: 1, level: 0 },
    { region_id: "ankle_foot", load_type: "impact", table_level: 0, level: 1 },
  ],
};

/**
 * The (policy-off) Wednesday session with the given adjustment on its first, table-matched
 * activity. Its `estimate_state` stays `table`; with changed levels the session's source is
 * `ai_estimated`, and the formula gains the backend's clause.
 */
export function aiAdjustedSession(adjustment: AiAdjustmentFixture): SessionLoadExplanation {
  if (!FIRST.factors) throw new Error("fixture: the first activity has no factors");
  const changed = adjustment.changed.length > 0;
  return {
    ...BASE,
    estimate: { ...BASE.estimate, source: changed ? "ai_estimated" : BASE.estimate.source },
    activities: [{ ...FIRST, factors: { ...FIRST.factors, ai_adjustment: adjustment } }, SECOND, THIRD],
    formula: `${BASE.formula}; a table activity checked by AI: each level within one of the table's`,
  };
}
