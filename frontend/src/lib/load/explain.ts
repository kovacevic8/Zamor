/**
 * Builds the content of the "How was this calculated?" panel from the API responses, in plain
 * words (docs/LOAD_MODEL.md). Three sources share one shape so `ExplainPanel` stays generic:
 * a week-level statistic, one body region of the week, and one session's estimate.
 */
import type {
  ActivityFactors,
  RegionExposure,
  RegionSummary,
  SessionLoadExplanation,
  UnmappedReason,
  WeeklySessionRef,
  WeeklySummary,
} from "@/lib/api/types";
import { INTENSITY_LABELS, SOURCE_LABELS, SPORT_LABELS, humanize, labelFor } from "@/lib/labels";
import {
  confidenceWord,
  formatAu,
  formatDaysLogged,
  formatFactor,
  formatPct,
} from "./format";
import { loadTypeLabel, regionName } from "./regions";
import { describeSideShare, describeSurfaceFactor } from "@/lib/tennis/surface";

export type ExplainActivity = {
  key: string;
  /** What the athlete wrote. */
  nameRaw: string;
  /** Knowledge-base name when matched. */
  mappedName: string | null;
  /** Plain-words factor lines ("Amount: 20 minutes", ...). Empty when unmapped. */
  factorLines: string[];
  /**
   * Engine 0.3.0 factors that are unreviewed expert estimates, each line carrying that flag:
   * the surface factor ("Clay: impact x0.9, deceleration x1.1, expert estimate, not yet
   * reviewed") and the dominant-side share. Empty when neither applied.
   */
  estimateNotes: string[];
  /** The engine's reason text when the activity produced nothing; `unmappedReasonCode` is the stable key. */
  unmappedReason: string | null;
  unmappedReasonCode: UnmappedReason | null;
  assumptions: string[];
  /** Per-region totals this activity produced, largest first. */
  regionLines: string[];
};

export type ExplainUnmapped = {
  name: string;
  /** The engine's reason text (kept for the title attribute). */
  reason: string;
  /** Stable key: `no_match`, `unknown_id`, `missing_quantity`. */
  reasonCode: UnmappedReason;
};

/** One session of the week in the weekly explanation, linking back to its detail screen. */
export type ExplainSession = {
  id: string;
  href: string;
  date: string;
  sport: string;
  load: number | null;
  confidence: number | null;
  /** Where the session's inputs came from, as a label ("Reported by you"). */
  source: string;
  stale: boolean;
  /** Number of activities of that session that are not included. */
  unmapped: number;
};

export type ExplainContent = {
  /** The stat being explained, e.g. "Weekly total". */
  subject: string;
  /** One sentence on what the number means. */
  summary: string;
  /** The rule, one line per step. */
  formula: string[];
  /** The engine's own formula text (docs/LOAD_MODEL.md section 6.2), when the API sent one. */
  formulaRaw: string | null;
  activities: ExplainActivity[];
  /** The sessions behind a week-level number (empty for region and session explanations). */
  sessions: ExplainSession[];
  assumptions: string[];
  unmapped: ExplainUnmapped[];
  kbVersion: string;
  engineVersion: string;
  confidence: number | null;
};

export type WeekStatKey = "total" | "monotony" | "strain" | "ewma_7" | "ewma_28";

export const WEEK_STAT_SUBJECTS: Record<WeekStatKey, string> = {
  total: "Weekly total",
  monotony: "Monotony",
  strain: "Strain",
  ewma_7: "Rolling daily average (7 days)",
  ewma_28: "Rolling daily average (28 days)",
};

const SESSION_LOAD_RULE = "Session load = duration (minutes) x session RPE (0-10 scale).";
const WEEKLY_TOTAL_RULE = "Weekly total = the session loads of every session in the week, added up.";
const MONOTONY_RULE =
  "Monotony = average daily total / the day-to-day spread (standard deviation) of the daily totals over the 7 days.";
const STRAIN_RULE = "Strain = weekly total x monotony.";
const EWMA_RULE =
  "Rolling average: each day's total is blended with the previous average, so recent days count more than older ones.";
const REGION_RULE =
  "For each matched activity: amount (minutes, reps or count) x intensity multiplier x unit scale = scaled units.";
const REGION_WEIGHT_RULE =
  "Region exposure = scaled units x the knowledge-base weight for that region and load type, added up across the week.";
const SESSION_REGION_WEIGHT_RULE =
  "Region exposure = scaled units x the knowledge-base weight for that region and load type, added up across the session's activities.";
const CONFIDENCE_RULE =
  "Confidence = the activity's parse confidence x the match factor, x 0.8 when the intensity had to be assumed.";

const WEEK_STAT_SUMMARY: Record<WeekStatKey, string> = {
  total: "How much training was logged this week, in relative units.",
  monotony: "How evenly the week's training was spread across days. Higher means the days were more alike.",
  strain: "The weekly total weighted by how evenly it was spread.",
  ewma_7: "Your estimated average daily total over roughly the last 7 days, measured at the end of this week.",
  ewma_28: "Your estimated average daily total over roughly the last 28 days, measured at the end of this week.",
};

const WEEK_STAT_FORMULA: Record<WeekStatKey, string[]> = {
  total: [SESSION_LOAD_RULE, WEEKLY_TOTAL_RULE],
  monotony: [SESSION_LOAD_RULE, MONOTONY_RULE],
  strain: [SESSION_LOAD_RULE, MONOTONY_RULE, STRAIN_RULE],
  ewma_7: [SESSION_LOAD_RULE, EWMA_RULE, "Window: about 7 days (weight 2/8 on the newest day)."],
  ewma_28: [SESSION_LOAD_RULE, EWMA_RULE, "Window: about 28 days (weight 2/29 on the newest day)."],
};

export const WEEK_CONFIDENCE_ASSUMPTION =
  "The confidence shown is for the knowledge-base matching of this week's activities. Session loads use the durations and RPEs you logged.";

/** Assumptions that apply to every week-level number. */
export function weekAssumptions(week: WeeklySummary): string[] {
  const lines = [
    `${formatDaysLogged(week.days_logged)}. Days with nothing logged count as 0.`,
    "Sessions without a duration or a session RPE add nothing to the session load.",
    "Knowledge-base weights are expert estimates, not measurements.",
    WEEK_CONFIDENCE_ASSUMPTION,
  ];
  if (week.unmapped.length > 0) {
    lines.push(
      week.unmapped.length === 1
        ? "1 activity could not be matched and is not included in the region estimates."
        : `${String(week.unmapped.length)} activities could not be matched and are not included in the region estimates.`,
    );
  }
  if (week.stale_estimates > 0) {
    lines.push(
      week.stale_estimates === 1
        ? "1 session was estimated with an older rule set."
        : `${String(week.stale_estimates)} sessions were estimated with an older rule set.`,
    );
  }
  return lines;
}

function sportMixLines(week: WeeklySummary): string[] {
  return week.sport_mix.map(
    (item) => `${labelFor(SPORT_LABELS, item.sport)}: ${formatAu(item.session_rpe_load)} (${formatPct(item.pct)})`,
  );
}

/** The week's sessions as rows of the weekly explanation, each linking to its detail screen. */
export function explainSessions(sessions: WeeklySessionRef[]): ExplainSession[] {
  return sessions.map((item) => ({
    id: item.session_id,
    href: `/sessions/${encodeURIComponent(item.session_id)}`,
    date: item.session_date,
    sport: labelFor(SPORT_LABELS, item.sport),
    load: item.session_rpe_load,
    confidence: item.confidence,
    source: labelFor(SOURCE_LABELS, item.source),
    stale: item.stale,
    unmapped: item.unmapped,
  }));
}

function weekUnmapped(week: WeeklySummary): ExplainUnmapped[] {
  return week.unmapped.map((item) => ({
    name: item.name_raw,
    reason: item.reason,
    reasonCode: item.reason_code,
  }));
}

export function explainWeekStat(week: WeeklySummary, stat: WeekStatKey): ExplainContent {
  const assumptions = weekAssumptions(week);
  if (stat === "monotony" || stat === "strain") {
    assumptions.push("Monotony is left blank when every day has the same total (the spread is zero).");
  }
  if (stat === "ewma_7" || stat === "ewma_28") {
    assumptions.push("The average runs over your whole history, so earlier weeks count too.");
  }
  if (stat === "total" && week.sport_mix.length > 0) {
    assumptions.push(`By sport: ${sportMixLines(week).join("; ")}.`);
  }
  return {
    subject: WEEK_STAT_SUBJECTS[stat],
    summary: WEEK_STAT_SUMMARY[stat],
    formula: WEEK_STAT_FORMULA[stat],
    formulaRaw: null,
    activities: [],
    sessions: explainSessions(week.sessions),
    assumptions,
    unmapped: weekUnmapped(week),
    kbVersion: week.kb_version,
    engineVersion: week.engine_version,
    confidence: week.confidence,
  };
}

export function explainRegion(week: WeeklySummary, region: RegionSummary): ExplainContent {
  const name = regionName(region.region_id, region.name);
  const byType = Object.entries(region.by_load_type)
    .sort(([, a], [, b]) => b - a)
    .map(([type, value]) => `${loadTypeLabel(type)}: ${formatAu(value)}`);
  return {
    subject: name,
    summary: `Estimated exposure of ${name.toLowerCase()} across the week, from the activities matched to the knowledge base.`,
    formula: [REGION_RULE, REGION_WEIGHT_RULE, CONFIDENCE_RULE],
    formulaRaw: null,
    activities: region.top_contributors.map((contributor) => ({
      key: contributor.canonical_id,
      nameRaw: contributor.name,
      mappedName: contributor.name,
      factorLines: [
        `Contributed ${formatAu(contributor.value)} (${formatPct(contributor.pct)} of this region)`,
        contributor.sessions === 1 ? "In 1 session" : `In ${String(contributor.sessions)} sessions`,
      ],
      estimateNotes: [],
      unmappedReason: null,
      unmappedReasonCode: null,
      assumptions: [],
      regionLines: [],
    })),
    sessions: [],
    assumptions: [
      ...(byType.length > 0 ? [`By load type: ${byType.join("; ")}.`] : []),
      ...weekAssumptions(week),
    ],
    unmapped: weekUnmapped(week),
    kbVersion: week.kb_version,
    engineVersion: week.engine_version,
    confidence: region.confidence,
  };
}

function amountLine(factors: ActivityFactors): string {
  const amount = formatFactor(factors.base_units);
  switch (factors.base_unit) {
    case "minutes":
      return `Amount: ${amount} minutes`;
    case "reps":
      return `Amount: ${amount} reps (sets x reps)`;
    case "count":
      return `Amount: ${amount} (count)`;
  }
}

/** The engine's factors for one activity as short plain-words lines (numbers to two decimals). */
export function describeFactors(factors: ActivityFactors): string[] {
  const intensity = labelFor(INTENSITY_LABELS, factors.intensity);
  return [
    amountLine(factors),
    `Intensity: ${intensity} (${factors.intensity_defaulted ? "assumed" : "from what you logged"}), x${formatFactor(factors.intensity_multiplier)}`,
    `Unit scale for this activity: x${formatFactor(factors.unit_scale)}`,
    `Scaled units: ${formatFactor(factors.scaled_units)}`,
    `Match to the knowledge base: ${factors.mapping_confidence} (x${formatFactor(factors.mapping_factor)})`,
    `Confidence: ${formatPct(factors.confidence * 100)} (${confidenceWord(factors.confidence)})`,
  ];
}

/** The expert-estimate factors of one activity (surface, dominant-side share), each flagged as such. */
export function describeEstimateNotes(factors: ActivityFactors): string[] {
  return [describeSurfaceFactor(factors), describeSideShare(factors)].filter((line): line is string => line !== null);
}

/** Per-region totals and value-weighted confidence from a list of exposures, largest first. */
export function regionTotals(
  exposures: RegionExposure[],
): Array<{ regionId: string; value: number; confidence: number | null }> {
  const totals = new Map<string, { value: number; weighted: number }>();
  for (const row of exposures) {
    const current = totals.get(row.region_id) ?? { value: 0, weighted: 0 };
    current.value += row.value;
    current.weighted += row.value * row.confidence;
    totals.set(row.region_id, current);
  }
  return [...totals.entries()]
    .map(([regionId, { value, weighted }]) => ({
      regionId,
      value,
      confidence: value > 0 ? weighted / value : null,
    }))
    .sort((a, b) => b.value - a.value || a.regionId.localeCompare(b.regionId));
}

function regionLinesOf(exposures: RegionExposure[]): string[] {
  return regionTotals(exposures).map(({ regionId, value }) => `${regionName(regionId)}: ${formatAu(value)}`);
}

export function explainSession(explanation: SessionLoadExplanation): ExplainContent {
  const { estimate } = explanation;
  const reasonCodeByIndex = new Map(
    estimate.regional.unmapped.map((item) => [item.activity_index, item.reason_code] as const),
  );
  const assumptions: string[] = [
    estimate.session_rpe_load === null
      ? "No session load: the session is missing a duration or a session RPE."
      : "Session load uses the session's duration and RPE as you logged them.",
    "Knowledge-base weights are expert estimates, not measurements.",
  ];
  if (estimate.stale) {
    assumptions.push("This estimate was computed with an older rule set. Recompute to refresh it.");
  }
  return {
    subject: "This session",
    summary:
      "Session load from duration and RPE, plus the estimated exposure of each body region from the matched activities.",
    formula: [SESSION_LOAD_RULE, REGION_RULE, SESSION_REGION_WEIGHT_RULE, CONFIDENCE_RULE],
    formulaRaw: explanation.formula,
    activities: explanation.activities.map((activity) => ({
      key: `${String(activity.position)}-${activity.name_raw}`,
      nameRaw: activity.name_raw,
      // The KB display name; an id the current KB no longer knows is shown as readable words.
      mappedName: activity.name ?? (activity.canonical_id ? humanize(activity.canonical_id) : null),
      factorLines: activity.factors ? describeFactors(activity.factors) : [],
      estimateNotes: activity.factors ? describeEstimateNotes(activity.factors) : [],
      unmappedReason: activity.unmapped_reason,
      unmappedReasonCode:
        activity.unmapped_reason === null ? null : (reasonCodeByIndex.get(activity.position) ?? null),
      assumptions: activity.assumptions,
      regionLines: regionLinesOf(activity.exposures),
    })),
    sessions: [],
    assumptions,
    unmapped: estimate.regional.unmapped.map((item) => ({
      name: item.name_raw,
      reason: item.reason,
      reasonCode: item.reason_code,
    })),
    kbVersion: explanation.kb_version,
    engineVersion: explanation.engine_version,
    confidence: estimate.confidence,
  };
}
