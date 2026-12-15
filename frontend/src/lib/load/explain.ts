/**
 * Builds the content of the "How was this calculated?" panel from the API responses, in plain
 * words (docs/LOAD_MODEL.md). Since 2026-12-03 the prose is two short lines (what the number is,
 * the rule) and the rest is data; the method in full is on the Science page. Three sources share one shape so `ExplainPanel` stays generic:
 * a week-level statistic, one body region of the week, and one session's estimate.
 */
import type {
  ActivityExplanation,
  ActivityFactors,
  AiActivityEstimate,
  RegionExposure,
  RegionSummary,
  SessionLoadExplanation,
  Source,
  UnmappedReason,
  WeeklySessionRef,
  WeeklySummary,
} from "@/lib/api/types";
import { INTENSITY_LABELS, SOURCE_LABELS, SPORT_LABELS, humanize, labelFor } from "@/lib/labels";
import {
  AI_ADJUSTED_NOTE,
  AI_ESTIMATED_NOTE,
  AI_PENDING_TEXT,
  confidenceWord,
  describeAiAdjustedCell,
  describeAiConfirmed,
  describeAiSamples,
  describeUnmappedState,
  formatAiEstimatedCount,
  formatAu,
  formatAuNumber,
  formatDaysLogged,
  formatFactor,
  formatPct,
} from "./format";
import { coverageParts } from "./coverage";
import { isAiRef } from "./kb";
import type { ScienceAnchor } from "./method";
import { loadTypeLabel, regionName } from "./regions";

/**
 * A raw regional value in the technical sheet: "42 region units". Region values are an
 * expert-set estimate on their own scale, so they are not labelled AU here either; the screens
 * show them as a share of the athlete's reference (`lib/load/reference.ts`).
 */
export function formatRegionUnits(value: number): string {
  const rounded = formatAuNumber(value);
  return `${rounded} region ${Math.round(value) === 1 ? "unit" : "units"}`;
}

/**
 * An activity the knowledge base does not know, estimated from a stored AI profile (ADR 0003).
 * Only what the athlete may see: no model id, no versions, no profile reference, no model text.
 */
export type ExplainAiEstimate = {
  /** Always `ai_estimated`; shown with the source badge ("Filled in by AI"). */
  source: Source;
  /** "Estimated by an AI model under written rules and checked by the program." */
  note: string;
  /** "3 AI answers were compared." */
  samples: string;
  /** "Calves, muscular: level 4 of 5, 12 region units, low confidence (45%)", largest first. */
  levelLines: string[];
};

/**
 * What the AI answers did to an activity the table knows (policy `always`). `changedLines`
 * empty: they agreed with the table and `note` says so. Otherwise `note` says why levels moved,
 * the lines list them, and the source badge and sample count are shown. No model id, versions
 * or profile reference.
 */
export type ExplainAiAdjustment = {
  note: string;
  /** "Quadriceps, muscular: level 4 in the table, level 5 used". */
  changedLines: string[];
  /** `ai_estimated` when a level changed, for the source badge; null when the table was confirmed. */
  source: Source | null;
  /** "3 AI answers were compared."; null when confirmed (the count is in `note`). */
  samples: string | null;
};

export type ExplainActivity = {
  key: string;
  /** What the athlete wrote. */
  nameRaw: string;
  /** Knowledge-base name when matched. */
  mappedName: string | null;
  /**
   * Plain-words factor lines ("Amount: 20 minutes", ...). Empty when unmapped. The surface factor
   * and the dominant-side share are stored with the estimate but not listed (medical-biomechanics
   * review 2.2: too weakly supported to announce).
   */
  factorLines: string[];
  /** The engine's reason text when the activity produced nothing; `unmappedReasonCode` is the stable key. */
  unmappedReason: string | null;
  unmappedReasonCode: UnmappedReason | null;
  assumptions: string[];
  /** Per-region totals this activity produced, largest first. */
  regionLines: string[];
  /** Set when the activity was estimated by AI; its factors are in `factorLines`. */
  ai?: ExplainAiEstimate | null;
  /**
   * Set under the AI policy for an activity with no estimate: that one is on its way, or the
   * plain reason there is none. Shown in place of the "Not matched" line. Null with the policy off.
   */
  aiStateText?: string | null;
  /** Set for a table activity that the AI answers were compared with; absent otherwise. */
  aiAdjustment?: ExplainAiAdjustment;
};

export type ExplainUnmapped = {
  name: string;
  /** The engine's reason text (kept for the title attribute). */
  reason: string;
  /** Stable key: `no_match`, `unknown_id`, `missing_quantity`. */
  reasonCode: UnmappedReason;
  /** The AI state's sentence (`describeUnmappedState`); absent with the policy off, when the table reason is shown. */
  text?: string;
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
  /** Number of activities of that session estimated by AI (0 with the policy off). */
  aiEstimated?: number;
};

export type ExplainContent = {
  /** The stat being explained, e.g. "Weekly total". */
  subject: string;
  /** One short sentence on what the number means. */
  summary: string;
  /** The rule in one short line. */
  rule: string;
  /** The section of the Science page that explains this number. */
  scienceAnchor: ScienceAnchor;
  /** The engine's own formula text (docs/LOAD_MODEL.md section 6.2), when the API sent one. */
  formulaRaw: string | null;
  activities: ExplainActivity[];
  /** The sessions behind a week-level number (empty for region and session explanations). */
  sessions: ExplainSession[];
  /** Short lines of facts about this number (counts, splits, what is missing); may be empty. */
  facts: string[];
  unmapped: ExplainUnmapped[];
  kbVersion: string;
  engineVersion: string;
  confidence: number | null;
  /** What `confidence` describes, before its badge; "Overall" when omitted. */
  confidenceLabel?: string;
};

/** Monotony and strain are no longer explained on screens (2026-12-02); the API still returns them. */
export type WeekStatKey = "total" | "ewma_7" | "ewma_28";

/** A week's confidence is that of its body-region estimates, so the weekly sheet says so. */
export const WEEK_CONFIDENCE_LABEL = "Body-region estimates";

export const WEEK_STAT_SUBJECTS: Record<WeekStatKey, string> = {
  total: "Weekly total",
  ewma_7: "Rolling daily average (7 days)",
  ewma_28: "Rolling daily average (28 days)",
};

/** The rule behind each kind of number, one short line; the full method is on the Science page. */
const SESSION_LOAD_RULE = "Session load = minutes \u00d7 session RPE (0\u201310).";
const WEEKLY_TOTAL_RULE = "Weekly total = every session load in the week, added up.";
const EWMA_RULE = "A running daily average; recent days count more.";
const REGION_RULE = "Each matched activity \u00d7 the expert-set weight for the region, added up.";

const WEEK_STAT_SUMMARY: Record<WeekStatKey, string> = {
  total: "How much training was logged this week, in relative units.",
  ewma_7: "Your average daily load over about the last 7 days.",
  ewma_28: "Your average daily load over about the last 28 days.",
};

const WEEK_STAT_RULE: Record<WeekStatKey, string> = {
  total: WEEKLY_TOTAL_RULE,
  ewma_7: EWMA_RULE,
  ewma_28: EWMA_RULE,
};

/**
 * The facts behind every week-level number, as short lines of counts (never a sentence about
 * the method: that is on the Science page): the days of the week by state, and how many
 * activities or sessions are left out or out of date.
 */
export function weekFacts(week: WeeklySummary): string[] {
  const lines = [[formatDaysLogged(week.days_logged), ...(week.coverage ? coverageParts(week.coverage) : [])].join(" \u00b7 ")];
  const aiEstimated = week.sessions.reduce((sum, session) => sum + (session.ai_estimated_activities ?? 0), 0);
  if (aiEstimated > 0) {
    lines.push(`${String(aiEstimated)} ${aiEstimated === 1 ? "activity" : "activities"} estimated by AI`);
  }
  if (week.unmapped.length > 0) {
    lines.push(week.unmapped.length === 1 ? "1 activity not matched" : `${String(week.unmapped.length)} activities not matched`);
  }
  if (week.stale_estimates > 0) {
    lines.push(week.stale_estimates === 1 ? "1 session on an older rule set" : `${String(week.stale_estimates)} sessions on an older rule set`);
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
    aiEstimated: item.ai_estimated_activities ?? 0,
  }));
}

/** `text` only under the AI policy; with `ai_state` null the row is exactly what it always was. */
function aiText(item: Parameters<typeof describeUnmappedState>[0]): { text?: string } {
  return item.ai_state ? { text: describeUnmappedState(item) } : {};
}

function weekUnmapped(week: WeeklySummary): ExplainUnmapped[] {
  return week.unmapped.map((item) => ({
    name: item.name_raw,
    reason: item.reason,
    reasonCode: item.reason_code,
    ...aiText(item),
  }));
}

export function explainWeekStat(week: WeeklySummary, stat: WeekStatKey): ExplainContent {
  const facts = weekFacts(week);
  if (stat === "total" && week.sport_mix.length > 0) {
    facts.push(`By sport: ${sportMixLines(week).join("; ")}`);
  }
  return {
    subject: WEEK_STAT_SUBJECTS[stat],
    summary: WEEK_STAT_SUMMARY[stat],
    rule: WEEK_STAT_RULE[stat],
    scienceAnchor: stat === "total" ? "session-load" : "trends",
    formulaRaw: null,
    activities: [],
    sessions: explainSessions(week.sessions),
    facts,
    unmapped: weekUnmapped(week),
    kbVersion: week.kb_version,
    engineVersion: week.engine_version,
    confidence: week.confidence,
    confidenceLabel: WEEK_CONFIDENCE_LABEL,
  };
}

/**
 * `allTypes`: the region passed is the muscle view's (docs/DESIGN.md 16.20), while the API's
 * contributor values cover every kind of load, so each contributor line says so instead of
 * reading as a share of the muscular estimate on screen.
 */
export function explainRegion(week: WeeklySummary, region: RegionSummary, options: { allTypes?: boolean } = {}): ExplainContent {
  const name = regionName(region.region_id, region.name);
  return {
    subject: name,
    summary: `Estimated exposure of ${name.toLowerCase()} this week, from matched activities.`,
    rule: REGION_RULE,
    scienceAnchor: "body-regions",
    formulaRaw: null,
    activities: region.top_contributors.map((contributor) => ({
      key: contributor.canonical_id,
      nameRaw: contributor.name,
      mappedName: contributor.name,
      factorLines: [
        // An AI contributor carries the backend's generic name; its `ai:` id is never resolved or shown.
        ...(contributor.provenance === "ai" || isAiRef(contributor.canonical_id) ? [AI_ESTIMATED_NOTE] : []),
        options.allTypes
          ? `Contributed ${formatRegionUnits(contributor.value)} across all kinds of load (${formatPct(contributor.pct)} of the region's total)`
          : `Contributed ${formatRegionUnits(contributor.value)} (${formatPct(contributor.pct)} of this region)`,
        contributor.sessions === 1 ? "In 1 session" : `In ${String(contributor.sessions)} sessions`,
      ],
      unmappedReason: null,
      unmappedReasonCode: null,
      assumptions: [],
      regionLines: [],
    })),
    sessions: [],
    // No "By load type" split (medical-biomechanics review 4.2, 2026-12-04: "Type of load" removed).
    facts: weekFacts(week),
    unmapped: weekUnmapped(week),
    kbVersion: week.kb_version,
    engineVersion: week.engine_version,
    confidence: region.confidence,
  };
}

function amountLine(factors: Pick<ActivityFactors, "base_unit" | "base_units">): string {
  const amount = formatFactor(factors.base_units);
  switch (factors.base_unit) {
    case "minutes":
      return `Amount: ${amount} minutes`;
    case "reps":
      return `Amount: ${amount} reps (sets x reps)`;
    case "sets":
      return `Amount: ${amount} sets`;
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
  return regionTotals(exposures).map(({ regionId, value }) => `${regionName(regionId)}: ${formatRegionUnits(value)}`);
}

/**
 * The factors of an AI-estimated activity, in the words of `describeFactors`. There is no
 * knowledge-base match line: the activity is not in the table.
 */
export function describeAiFactors(ai: AiActivityEstimate): string[] {
  const intensity = labelFor(INTENSITY_LABELS, ai.intensity);
  return [
    amountLine(ai),
    `Intensity: ${intensity} (${ai.intensity_defaulted ? "assumed" : "from what you logged"}), x${formatFactor(ai.intensity_multiplier)}`,
    `Unit scale for this activity: x${formatFactor(ai.unit_scale)}`,
    `Scaled units: ${formatFactor(ai.scaled_units)}`,
    `Confidence: ${formatPct(ai.confidence * 100)} (${confidenceWord(ai.confidence)})`,
  ];
}

/** One line per region and load type of an AI estimate: level (n of 5), checked value, confidence. */
export function describeAiLevels(ai: AiActivityEstimate): string[] {
  return [...ai.levels]
    .sort((a, b) => b.value - a.value || a.region_id.localeCompare(b.region_id) || a.load_type.localeCompare(b.load_type))
    .map(
      (level) =>
        `${regionName(level.region_id)}, ${loadTypeLabel(level.load_type).toLowerCase()}: level ${String(level.level)} of 5, ${formatRegionUnits(level.value)}, ${confidenceWord(level.confidence)} (${formatPct(level.confidence * 100)})`,
    );
}

/** What the panel shows of an AI estimate. The model id, versions and profile reference are left out on purpose. */
export function explainAiEstimate(ai: AiActivityEstimate): ExplainAiEstimate {
  return {
    source: ai.source,
    note: AI_ESTIMATED_NOTE,
    samples: describeAiSamples(ai.sample_count),
    levelLines: describeAiLevels(ai),
  };
}

type AiAdjustment = NonNullable<ActivityFactors["ai_adjustment"]>;

/** The AI comparison of a table activity, in plain lines. */
export function explainAiAdjustment(adjustment: AiAdjustment): ExplainAiAdjustment {
  if (adjustment.changed.length === 0) {
    return { note: describeAiConfirmed(adjustment.sample_count), changedLines: [], source: null, samples: null };
  }
  return {
    note: AI_ADJUSTED_NOTE,
    changedLines: adjustment.changed.map((cell) =>
      describeAiAdjustedCell(regionName(cell.region_id), loadTypeLabel(cell.load_type), cell.table_level, cell.level),
    ),
    source: "ai_estimated",
    samples: describeAiSamples(adjustment.sample_count),
  };
}

/** How many activities of a session had a level changed by the AI comparison (confirmed ones are not counted). */
export function countAiAdjusted(activities: readonly Pick<ActivityExplanation, "factors">[]): number {
  return activities.filter((activity) => (activity.factors?.ai_adjustment?.changed.length ?? 0) > 0).length;
}

type SessionUnmapped = SessionLoadExplanation["estimate"]["regional"]["unmapped"][number];

/**
 * The AI-policy sentence for an activity without an estimate, or null when the policy is off
 * for it (then the panel keeps the "Not matched" line as it always was).
 */
function aiStateTextOf(activity: ActivityExplanation, unmapped: SessionUnmapped | undefined): string | null {
  if (activity.estimate_state === "ai_pending") return AI_PENDING_TEXT;
  if (activity.estimate_state !== "not_estimated") return null;
  if (unmapped?.ai_state) return describeUnmappedState(unmapped);
  // No unmapped row to read the state from: only the estimator's own codes mark the policy as on.
  const reason = activity.not_estimated_reason;
  if (reason && reason !== "no_match" && reason !== "unknown_id" && reason !== "missing_quantity") {
    return describeUnmappedState({ reason_code: "no_match", reason: activity.unmapped_reason ?? undefined, ai_state: "not_estimated", ai_reason_code: reason });
  }
  return null;
}

export function explainSession(explanation: SessionLoadExplanation): ExplainContent {
  const { estimate } = explanation;
  const unmappedByIndex = new Map(estimate.regional.unmapped.map((item) => [item.activity_index, item] as const));
  const reasonCodeByIndex = new Map(
    estimate.regional.unmapped.map((item) => [item.activity_index, item.reason_code] as const),
  );
  const facts: string[] = [];
  if (estimate.session_rpe_load === null) facts.push("No session load: duration or effort rating missing");
  if (estimate.stale) facts.push("Worked out with an older rule set");
  const aiEstimated = explanation.activities.filter((activity) => activity.estimate_state === "ai_estimated").length;
  if (aiEstimated > 0) facts.push(`${formatAiEstimatedCount(aiEstimated)}: ${String(aiEstimated)} of ${String(explanation.activities.length)} ${explanation.activities.length === 1 ? "activity" : "activities"}`);
  const aiAdjusted = countAiAdjusted(explanation.activities);
  if (aiAdjusted > 0) facts.push(`${String(aiAdjusted)} of ${String(explanation.activities.length)} ${explanation.activities.length === 1 ? "activity" : "activities"} adjusted by AI`);
  return {
    subject: "This session",
    summary: "Session load from duration and effort, plus estimated exposure by body region.",
    rule: SESSION_LOAD_RULE,
    scienceAnchor: "session-load",
    formulaRaw: explanation.formula,
    activities: explanation.activities.map((activity) => {
      const ai = activity.estimate_state === "ai_estimated" && activity.ai ? activity.ai : null;
      return {
      key: `${String(activity.position)}-${activity.name_raw}`,
      nameRaw: activity.name_raw,
      // The KB display name; an id the current KB no longer knows is shown as readable words.
      // An `ai:` reference is not a knowledge-base id and is never turned into a name.
      mappedName: activity.name ?? (activity.canonical_id && !isAiRef(activity.canonical_id) ? humanize(activity.canonical_id) : null),
      factorLines: activity.factors ? describeFactors(activity.factors) : ai ? describeAiFactors(ai) : [],
      unmappedReason: activity.unmapped_reason,
      unmappedReasonCode:
        activity.unmapped_reason === null ? null : (reasonCodeByIndex.get(activity.position) ?? null),
      assumptions: activity.assumptions,
      // An AI estimate lists its regions with level, value and confidence instead.
      regionLines: ai ? [] : regionLinesOf(activity.exposures),
      ai: ai ? explainAiEstimate(ai) : null,
      aiStateText: aiStateTextOf(activity, unmappedByIndex.get(activity.position)),
      ...(activity.factors?.ai_adjustment ? { aiAdjustment: explainAiAdjustment(activity.factors.ai_adjustment) } : {}),
      };
    }),
    sessions: [],
    facts,
    unmapped: estimate.regional.unmapped.map((item) => ({
      name: item.name_raw,
      reason: item.reason,
      reasonCode: item.reason_code,
      ...aiText(item),
    })),
    kbVersion: explanation.kb_version,
    engineVersion: explanation.engine_version,
    confidence: estimate.confidence,
  };
}
