/**
 * What a number rests on, in facts (docs/DESIGN.md section 16.10; docs/research/app-data-audit.md
 * A5 and A6). Until 2026-12-02 screens showed a Low / Medium / High "confidence" word. That
 * value is the parser model's self-rating times a fixed factor per knowledge-base entry and can
 * never read "High" for a regional number, so it said little about accuracy. Screens now say
 * what was stated, what was assumed and how many activities were matched, from data the app
 * already stores. Nothing here is computed about load; the confidence and source fields stay in
 * every API payload and in "How was this calculated?" as a labelled technical detail.
 */
import type { Source, WeeklySessionRef } from "@/lib/api/types";
import { AI_ESTIMATED_SHORT, formatAiAdjustedCount, formatAiEstimatedCount } from "./format";

/** Region estimates always rest on this. */
export const EXPERT_WEIGHTS_BASIS = "From expert-set weights";
/** The same, when some of the activities were estimated by AI (ADR 0003) instead of from the table. */
export const EXPERT_WEIGHTS_AND_AI_BASIS = "From expert-set weights and AI estimates";
function plural(count: number, one: string, many: string): string {
  return `${String(count)} ${count === 1 ? one : many}`;
}

/**
 * "From expert-set weights · 3 of 4 activities matched"; the weights alone when the counts are not known.
 * With activities estimated by AI the three groups are named, and they add up to the total:
 * "From expert-set weights and AI estimates · 2 of 4 activities matched from the table, 1 estimated by AI, 1 not estimated".
 * `total` counts every activity: matched from the table, estimated by AI, and not estimated.
 */
export function describeRegionBasis(
  matched: number | null | undefined,
  total: number | null | undefined,
  aiEstimated: number | null | undefined = 0,
  aiAdjusted: number | null | undefined = 0,
): string {
  const basis = regionBasisCounts(matched, total, aiEstimated);
  // Table activities whose levels the AI comparison moved: still matched, named on their own.
  return aiAdjusted && aiAdjusted > 0 ? `${basis} · ${formatAiAdjustedCount(aiAdjusted)}` : basis;
}

function regionBasisCounts(matched: number | null | undefined, total: number | null | undefined, aiEstimated: number | null | undefined): string {
  const ai = aiEstimated ?? 0;
  if (matched === null || matched === undefined || total === null || total === undefined || total <= 0) return ai > 0 ? EXPERT_WEIGHTS_AND_AI_BASIS : EXPERT_WEIGHTS_BASIS;
  if (ai > 0) {
    const rest = Math.max(0, total - matched - ai);
    return `${EXPERT_WEIGHTS_AND_AI_BASIS} · ${String(matched)} of ${plural(total, "activity", "activities")} matched from the table, ${formatAiEstimatedCount(ai)}${rest > 0 ? `, ${String(rest)} not estimated` : ""}`;
  }
  return `${EXPERT_WEIGHTS_BASIS} · ${String(matched)} of ${plural(total, "activity", "activities")} matched`;
}

/**
 * Matched and total activities of a week from its session references. Null when any session's
 * stored estimate cannot say how many were matched (an older row, or an older API).
 */
type SessionCounts = Pick<WeeklySessionRef, "matched_activities" | "unmapped"> & { ai_estimated_activities?: number };

export function weekActivityCounts(sessions: readonly SessionCounts[]): { matched: number; total: number } | null {
  let matched = 0;
  let unmapped = 0;
  for (const session of sessions) {
    if (session.matched_activities === null || session.matched_activities === undefined) return null;
    matched += session.matched_activities;
    unmapped += session.unmapped;
  }
  // The API counts an AI-estimated activity in neither `matched_activities` nor `unmapped`.
  return { matched, total: matched + unmapped + weekAiEstimated(sessions) };
}

/** How many of a week's activities were estimated by AI (0 with the policy off). */
export function weekAiEstimated(sessions: readonly { ai_estimated_activities?: number }[]): number {
  return sessions.reduce((sum, session) => sum + (session.ai_estimated_activities ?? 0), 0);
}

export type SessionBasisInput = {
  duration_min: number | null | undefined;
  session_rpe: number | null | undefined;
  /** Where the session's values came from; "Stated" is only said of what the athlete reported. */
  source: Source;
  activities: ReadonlyArray<{ canonical_id?: string | null; assumptions?: readonly string[] | null }>;
  /**
   * How many of the activities without a knowledge-base match were estimated by AI (from the
   * session's load explanation, `estimate_state`). They are then not "not recognised". Omitted or
   * 0 with the policy off and before the estimate has loaded.
   */
  aiEstimated?: number;
};

export type SessionBasis = {
  /** "Stated: duration, effort rating." (or "Logged: …" when the session did not come from the athlete's own report). */
  stated: string | null;
  /** "Not given: effort rating." */
  missing: string | null;
  /** "Assumed: 2 details, listed with the activities." */
  assumed: string | null;
  /** "Not recognised: 1 of 3 activities." */
  unrecognised: string | null;
  /** "Estimated by AI: 1 of 3 activities." Present only when there are any. */
  estimatedByAi?: string;
};

/**
 * What one session's numbers rest on, from the stored session alone: which of the two inputs of
 * the session load are there, how many details the parser assumed (its own list, shown with
 * each activity) and how many activities are not matched to the knowledge base.
 */
export function describeSessionBasis(session: SessionBasisInput): SessionBasis {
  const fields: Array<[string, boolean]> = [
    ["duration", session.duration_min !== null && session.duration_min !== undefined],
    ["effort rating", session.session_rpe !== null && session.session_rpe !== undefined],
  ];
  const present = fields.filter(([, has]) => has).map(([name]) => name);
  const absent = fields.filter(([, has]) => !has).map(([name]) => name);
  const assumptions = session.activities.reduce((sum, activity) => sum + (activity.assumptions?.length ?? 0), 0);
  const unmatched = session.activities.filter((activity) => !activity.canonical_id).length;
  const aiEstimated = Math.min(unmatched, Math.max(0, session.aiEstimated ?? 0));
  const unrecognised = unmatched - aiEstimated;
  const word = session.source === "reported" ? "Stated" : "Logged";
  return {
    stated: present.length > 0 ? `${word}: ${present.join(", ")}.` : null,
    missing: absent.length > 0 ? `Not given: ${absent.join(", ")}.` : null,
    assumed: assumptions > 0 ? `Assumed: ${plural(assumptions, "detail", "details")}, listed with the ${session.activities.length === 1 ? "activity" : "activities"}.` : null,
    unrecognised: unrecognised > 0 ? `Not recognised: ${String(unrecognised)} of ${plural(session.activities.length, "activity", "activities")}.` : null,
    ...(aiEstimated > 0 ? { estimatedByAi: `${AI_ESTIMATED_SHORT}: ${String(aiEstimated)} of ${plural(session.activities.length, "activity", "activities")}.` } : {}),
  };
}

/** The lines of a `SessionBasis` that apply, in reading order. */
export function sessionBasisLines(basis: SessionBasis): string[] {
  return [basis.stated, basis.missing, basis.assumed, basis.estimatedByAi ?? null, basis.unrecognised].filter((line): line is string => line !== null);
}
