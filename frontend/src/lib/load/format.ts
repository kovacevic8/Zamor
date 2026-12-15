/**
 * Formatting for load estimates. Copy rules (docs/SAFETY_AND_LANGUAGE.md, docs/DESIGN.md 1.1):
 * every value carries its unit (AU) and is described relative to the athlete's own history
 * ("about 40% above your previous week"), never as a risk or a physiology measurement. From
 * Phase 7b (AC7b.13) the app no longer prints the word "Estimated" on a load number; each
 * number has an info control (`LoadInfo`) with its method, confidence and source instead.
 *
 * Numbers follow the device locale (`@/lib/locale`); tests pin one explicitly.
 */
import { confidenceLabel, type ConfidenceLevel } from "@/components/ui/ConfidenceBadge";
import type { UnmappedReason } from "@/lib/api/types";
import { resolveLocale } from "@/lib/locale";

/** Not shown on app load numbers since Phase 7b (AC7b.13); kept for the public website's demo. */
export const ESTIMATED_LABEL = "Estimated";
export const AU_UNIT = "AU";
export const NOT_AVAILABLE = "Not available";
export const CONFIDENCE_NOT_AVAILABLE = "Confidence not available";

const formatters = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: string | undefined, fractionDigits: 0 | 1): Intl.NumberFormat {
  const key = `${locale ?? ""}:${String(fractionDigits)}`;
  let formatter = formatters.get(key);
  if (!formatter) {
    formatter = new Intl.NumberFormat(locale, {
      minimumFractionDigits: fractionDigits,
      maximumFractionDigits: fractionDigits,
    });
    formatters.set(key, formatter);
  }
  return formatter;
}

function isMissing(value: number | null | undefined): value is null | undefined {
  return value === null || value === undefined || !Number.isFinite(value);
}

/** `1240.4` -> `1,240 AU`; `null` -> `Not available`. */
export function formatAu(value: number | null | undefined, locale?: string): string {
  if (isMissing(value)) return NOT_AVAILABLE;
  return `${formatAuNumber(value, locale)} ${AU_UNIT}`;
}

/** The number alone, for compact places such as the body map and the week strip. */
export function formatAuNumber(value: number | null | undefined, locale?: string): string {
  if (isMissing(value)) return "–";
  return numberFormat(resolveLocale(locale), 0).format(Math.round(value));
}

/** A unitless ratio such as monotony: `0.815` -> `0.8`. */
export function formatRatio(value: number | null | undefined, locale?: string): string {
  if (isMissing(value)) return NOT_AVAILABLE;
  return numberFormat(resolveLocale(locale), 1).format(value);
}

/** `72.46` -> `72%`. */
export function formatPct(pct: number | null | undefined, locale?: string): string {
  if (isMissing(pct)) return "–";
  return `${numberFormat(resolveLocale(locale), 0).format(Math.round(pct))}%`;
}

const factorFormatters = new Map<string, Intl.NumberFormat>();

/**
 * An engine factor as the athlete should read it: up to two decimals, no float noise.
 * `8.450000000000001` -> `8.45`, `16.900000000000002` -> `16.9`, `1` -> `1`.
 */
export function formatFactor(value: number | null | undefined, locale?: string): string {
  if (isMissing(value)) return "–";
  const resolved = resolveLocale(locale);
  const key = resolved ?? "";
  let formatter = factorFormatters.get(key);
  if (!formatter) {
    formatter = new Intl.NumberFormat(resolved, { maximumFractionDigits: 2 });
    factorFormatters.set(key, formatter);
  }
  return formatter.format(value);
}

/**
 * What a change is measured against, in the athlete's own words ("about 40% above your previous
 * week"). One 4-week wording everywhere, per region and for the week: "your average of the last
 * 4 weeks" (docs/PROGRESS.md Decisions 2026-10-10, the Phase 2 safety-approved phrasing).
 */
export type ChangeBaseline = "previous week" | "average of the last 4 weeks";

/** Changes under this size read as "about the same". */
export const SAME_THRESHOLD_PCT = 5;

/**
 * Describes a percentage change relative to the athlete's own history, rounded to the nearest 5
 * so the wording never claims false precision:
 *   38  -> "about 40% above your previous week"
 *   -24 -> "about 25% below your previous week"
 *   -18 (4-week baseline) -> "about 20% below your average of the last 4 weeks"
 *   3   -> "about the same as your previous week"
 *   null -> null (nothing to compare against yet)
 */
export function describeChange(
  pct: number | null | undefined,
  baseline: ChangeBaseline = "previous week",
  locale?: string,
): string | null {
  return describeAgainst(pct, `your ${baseline}`, locale);
}

/** `describeChange` against any baseline phrase ("your previous week", "the 1 logged week in the last 4"). */
function describeAgainst(pct: number | null | undefined, phrase: string, locale?: string): string | null {
  if (isMissing(pct)) return null;
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return `about the same as ${phrase}`;
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  const direction = pct > 0 ? "above" : "below";
  return `about ${numberFormat(resolveLocale(locale), 0).format(rounded)}% ${direction} ${phrase}`;
}

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

/** The weeks a "4-week average" can rest on. */
export const FOUR_WEEKS = 4;
/** Shown for a completed week when none of the 4 earlier weeks can be compared with. */
export const NO_EARLIER_WEEKS_MESSAGE = "No earlier weeks to compare with yet.";

/**
 * What a "4-week average" is really built from (docs/research/app-data-audit.md B3), as the
 * phrase after "above" / "below" / "the same as". `weeks` is the API's count of the 4 previous
 * weeks that entered the average (`four_week_baseline_weeks` for the weekly total,
 * `four_week_logged_weeks` for regions and serves):
 *   4, or unknown (an older API) -> "your average of the last 4 weeks"
 *   2 or 3 -> "your average of the 2 logged weeks in the last 4"
 *   1 -> "the 1 logged week in the last 4"
 */
export function fourWeekBaselinePhrase(weeks: number | null | undefined): string {
  if (isMissing(weeks) || weeks >= FOUR_WEEKS || weeks < 1) return `your ${VS_4_WEEK_AVERAGE}`;
  if (weeks === 1) return "the 1 logged week in the last 4";
  return `your average of the ${String(Math.round(weeks))} logged weeks in the last 4`;
}

/**
 * A change against the 4-week baseline, saying how many weeks it is built from:
 *   (22, 4) -> "about 20% above your average of the last 4 weeks"
 *   (22, 2) -> "about 20% above your average of the 2 logged weeks in the last 4"
 *   (-27, 1) -> "about 25% below the 1 logged week in the last 4"
 *   (null, n) -> null
 */
export function describeChangeVs4Weeks(pct: number | null | undefined, weeks: number | null | undefined, locale?: string): string | null {
  return describeAgainst(pct, fourWeekBaselinePhrase(weeks), locale);
}

/** `describeChangeVs4Weeks` as a sentence of its own. */
export function describeChangeVs4WeeksSentence(pct: number | null | undefined, weeks: number | null | undefined, locale?: string): string | null {
  const text = describeChangeVs4Weeks(pct, weeks, locale);
  return text === null ? null : `${capitalise(text)}.`;
}

/**
 * The athlete's own 4-week average weekly total in AU, recovered from the two numbers the API
 * returns: `change = (total - average) / average x 100` (docs/LOAD_MODEL.md section 6.7), so
 * `average = total / (1 + change / 100)`. Null when there is no baseline, or when the shown
 * total is 0 (the change is then -100% whatever the average was).
 */
export function fourWeekAverageAu(total: number | null | undefined, changePctVsAverage: number | null | undefined): number | null {
  if (isMissing(total) || isMissing(changePctVsAverage) || total <= 0) return null;
  const factor = 1 + changePctVsAverage / 100;
  if (factor <= 0) return null;
  return total / factor;
}

/**
 * The athlete's usual week as a short label beside a week in progress, rounded to the nearest
 * 10 AU so it does not claim more precision than an average has:
 *   (1130, -19.3, 4) -> "4-week average · about 1,400 AU"
 *   (1130, -19.3, 2) -> "Average of 2 logged weeks · about 1,400 AU"
 * Null without a baseline, and with a single baseline week (that week is "Last week", already shown).
 */
export function usualWeekLine(
  total: number | null | undefined,
  changePctVsAverage: number | null | undefined,
  weeks: number | null | undefined,
  locale?: string,
): string | null {
  const average = fourWeekAverageAu(total, changePctVsAverage);
  if (average === null) return null;
  if (!isMissing(weeks) && weeks < 2) return null;
  const rounded = Math.round(average / 10) * 10;
  const name = isMissing(weeks) || weeks >= FOUR_WEEKS ? "4-week average" : `Average of ${String(Math.round(weeks))} logged weeks`;
  return `${name} \u00b7 about ${formatAu(rounded, locale)}`;
}

/** "2 sessions not counted" (docs/research/app-data-audit.md B1); the reason is on each session. */
export function formatNotCounted(count: number): string {
  return `${count === 1 ? "1 session" : `${String(count)} sessions`} not counted`;
}

/** `describeChange` with a capital first letter, for a line of its own. */
export function describeChangeSentence(
  pct: number | null | undefined,
  baseline: ChangeBaseline = "previous week",
  locale?: string,
): string | null {
  const text = describeChange(pct, baseline, locale);
  if (text === null) return null;
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

/** The typographic minus used for negative deltas ("−6% vs last week"). */
export const MINUS = "\u2212";

/** "vs last week" is the only comparison in Phase 2 (docs/DESIGN.md section 1.3). */
export const VS_LAST_WEEK = "vs last week";
export const ABOUT_THE_SAME_AS_LAST_WEEK = "about the same as last week";

/**
 * A change rounded the way the wording does: to the nearest 5, and 0 when it is under
 * `SAME_THRESHOLD_PCT` either way. Null when there is nothing to compare against.
 */
export function roundedChangePct(pct: number | null | undefined): number | null {
  if (isMissing(pct)) return null;
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return 0;
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  return pct > 0 ? rounded : -rounded;
}

/** `38` -> `+40%`, `-6` -> `−5%`, `3` -> `0%`; null when missing. */
export function formatSignedPct(pct: number | null | undefined, locale?: string): string | null {
  const rounded = roundedChangePct(pct);
  if (rounded === null) return null;
  const magnitude = numberFormat(resolveLocale(locale), 0).format(Math.abs(rounded));
  if (rounded === 0) return `${magnitude}%`;
  return `${rounded > 0 ? "+" : MINUS}${magnitude}%`;
}

/**
 * A region's or the week's delta as a short neutral line (docs/DESIGN.md section 1.3):
 *   38  -> "+40% vs last week"
 *   -6  -> "−5% vs last week"
 *   3   -> "about the same as last week"
 *   null -> null
 */
export function formatDeltaVsLastWeek(pct: number | null | undefined, locale?: string): string | null {
  const rounded = roundedChangePct(pct);
  if (rounded === null) return null;
  if (rounded === 0) return ABOUT_THE_SAME_AS_LAST_WEEK;
  return `${formatSignedPct(rounded, locale) ?? ""} ${VS_LAST_WEEK}`;
}

/** The 4-week baseline wording, per region and for the week (docs/DESIGN.md section 1.3). */
export const VS_4_WEEK_AVERAGE = "average of the last 4 weeks";

/**
 * The overall-load pill on Today (docs/DESIGN.md section 4):
 *   12 -> "Above last week · +10%", -8 -> "Below last week · −10%", 2 -> "About the same as last week".
 * Null when there is no previous week to compare against.
 */
export function describeOverallChange(pct: number | null | undefined, locale?: string): string | null {
  const rounded = roundedChangePct(pct);
  if (rounded === null) return null;
  if (rounded === 0) return "About the same as last week";
  const direction = rounded > 0 ? "Above" : "Below";
  return `${direction} last week · ${formatSignedPct(rounded, locale) ?? ""}`;
}

/**
 * Percentage change of a region between two weeks, from the two totals. Null when the previous
 * week has nothing for the region (there is no baseline to compare against) or both are zero.
 */
export function changePct(current: number, previous: number | null | undefined): number | null {
  if (isMissing(previous) || previous <= 0) return null;
  return ((current - previous) / previous) * 100;
}

/**
 * The label of a load number as shown ("Weekly total"). Until Phase 7b it was prefixed
 * "Estimated"; now the number's info control says it is an estimate (AC7b.13).
 */
export function loadLabel(label: string): string {
  return label;
}

/** "High confidence" / "Medium confidence" / "Low confidence" / "Confidence not available". */
export function confidenceWord(value: number | null | undefined): string {
  if (isMissing(value)) return CONFIDENCE_NOT_AVAILABLE;
  const level: ConfidenceLevel = confidenceLabel(Math.min(1, Math.max(0, value)));
  return `${level.toLowerCase()} confidence`;
}

/** "3 of 7 days logged" */
export function formatDaysLogged(daysLogged: number, total = 7): string {
  return `${String(daysLogged)} of ${String(total)} days logged`;
}

export function formatSessionCount(count: number): string {
  return count === 1 ? "1 session" : `${String(count)} sessions`;
}

/**
 * Accessible description of one load value: "Quadriceps: 320 AU, medium confidence", or with
 * its level word: "Quadriceps: 320 AU, very high, medium confidence" (no "estimated" since
 * Phase 7b, AC7b.13).
 */
export function describeEstimate(
  name: string,
  value: number | null | undefined,
  confidence: number | null | undefined,
  level?: string | null,
  locale?: string,
): string {
  const amount = isMissing(value)
    ? "no estimate yet"
    : formatAu(value, locale);
  const levelPart = level ? `${level}, ` : "";
  return `${name}: ${amount}, ${levelPart}${confidenceWord(confidence)}`;
}

/**
 * Accessible description of one region (2026-12-02): its level in words, then its share of the
 * athlete's reference. "Quadriceps: very high, about 85%"; a region with nothing reads "Chest:
 * no estimate yet". No AU figure (a regional value is an expert-set estimate on its own scale)
 * and no confidence word (docs/DESIGN.md 16.10: what the estimates rest on is said once, in
 * facts, beside the group).
 */
export function describeRegionEstimate(name: string, share: string | null, level?: string | null): string {
  const levelPart = level ? `${level}, ` : "";
  return `${name}: ${levelPart}${share ?? "no estimate yet"}`;
}

const UNMAPPED_REASON_TEXT: Record<UnmappedReason, string> = {
  no_match: "We couldn't match this to an activity we know.",
  unknown_id: "The matched activity is not in the current knowledge base.",
  missing_quantity: "We need a duration, a count or sets and reps to estimate this.",
};

/**
 * The plain-words version of an engine "unmapped" reason, switched on the stable `reason_code`
 * (docs/API.md). A code this build does not know yet (a newer backend) falls back to `reason`,
 * the engine's own text, and then to the code itself, so the athlete always sees something.
 */
export function describeUnmappedReason(reasonCode: UnmappedReason, reason?: string): string {
  const text = (UNMAPPED_REASON_TEXT as Record<string, string | undefined>)[reasonCode];
  return text ?? reason ?? reasonCode;
}

/**
 * The AI load estimator (ADR 0003). It ships switched off: every field below then has its
 * default (`ai_state` null, no `ai` on an activity, 0 scheduled) and nothing here is shown.
 */
type UnmappedAiFields = {
  reason_code: UnmappedReason;
  reason?: string;
  ai_state?: "pending" | "not_estimated" | null;
  ai_reason_code?: string | null;
};

/** Shown once beside an AI-estimated activity; the source badge reads `SOURCE_LABELS.ai_estimated`. */
export const AI_ESTIMATED_NOTE = "Estimated by an AI model under written rules and checked by the program.";
/** The short form, for counts and chips. */
export const AI_ESTIMATED_SHORT = "Estimated by AI";
export const AI_PENDING_TEXT = "An AI estimate is on its way. It will appear after you refresh this page.";
export const AI_PENDING_SHORT = "AI estimate on its way";

const AI_NOT_ESTIMATED_TEXT: Record<string, string> = {
  missing_quantity: "Add minutes, sets and reps, or a count so this can be estimated.",
  cannot_estimate: "This could not be placed on the body map from its description.",
  check_failed: "This could not be estimated this time. Recompute tries again later.",
  provider_failed: "This could not be estimated this time. Recompute tries again later.",
  daily_cap: "Today's limit of AI estimates is reached. Recompute tomorrow to request one.",
  not_requested: "No AI estimate has been requested yet. Recompute to request one.",
};

/** Reason codes for which Recompute asks for an estimate again (so the action is offered). */
const AI_RETRY_CODES: ReadonlySet<string> = new Set(["check_failed", "provider_failed", "daily_cap", "not_requested"]);

/** True when Recompute can request an AI estimate for an activity in this state. */
export function canRequestAiEstimate(aiState: string | null | undefined, aiReasonCode: string | null | undefined): boolean {
  return aiState === "not_estimated" && typeof aiReasonCode === "string" && AI_RETRY_CODES.has(aiReasonCode);
}

/**
 * Why an unmatched activity has no estimate, in one plain sentence. With `ai_state` null (the
 * AI policy is off, or the row predates it) this is `describeUnmappedReason`, word for word.
 * `pending` says an estimate is on its way; `not_estimated` switches on `ai_reason_code`, and a
 * code this build does not know falls back to the table reason.
 */
export function describeUnmappedState(item: UnmappedAiFields): string {
  if (item.ai_state === "pending") return AI_PENDING_TEXT;
  if (item.ai_state === "not_estimated" && item.ai_reason_code) {
    const text = AI_NOT_ESTIMATED_TEXT[item.ai_reason_code];
    if (text) return text;
  }
  return describeUnmappedReason(item.reason_code, item.reason);
}

/** "2 AI answers were compared." How many answers of the model stand behind one estimate. */
export function describeAiSamples(sampleCount: number): string {
  return sampleCount === 1 ? "1 AI answer was checked." : `${String(sampleCount)} AI answers were compared.`;
}

/** "1 estimated by AI"; the count form used in lists and basis lines. */
export function formatAiEstimatedCount(count: number): string {
  return `${String(count)} estimated by AI`;
}

/**
 * What Recompute did about AI estimates, or null when it requested none (always, with the
 * policy off). No model call runs during the request, so the estimates appear on a later load.
 */
export function describeRecomputeNote(response: { ai_estimates_scheduled?: number; ai_estimates_deferred?: number }): string | null {
  const scheduled = response.ai_estimates_scheduled ?? 0;
  const deferred = response.ai_estimates_deferred ?? 0;
  const parts: string[] = [];
  if (scheduled > 0) {
    parts.push(
      scheduled === 1
        ? "1 AI estimate was requested. It will appear after you refresh this page."
        : `${String(scheduled)} AI estimates were requested. They will appear after you refresh this page.`,
    );
  }
  if (deferred > 0) {
    if (scheduled > 0) parts.push(deferred === 1 ? "1 more waits for tomorrow's limit." : `${String(deferred)} more wait for tomorrow's limit.`);
    else parts.push(deferred === 1 ? "1 AI estimate waits for tomorrow's limit." : `${String(deferred)} AI estimates wait for tomorrow's limit.`);
  }
  return parts.length > 0 ? parts.join(" ") : null;
}

/**
 * Policy `always` (ADR 0003): the AI answers are also compared with the table for an activity
 * the table knows. The activity stays matched from the table; levels move by one at most.
 */
/** Over the changed levels of a table activity. */
export const AI_ADJUSTED_NOTE = "The description gave a reason to move some levels by one.";

/** "3 AI answers were compared with the table and agreed with it. No number changed." */
export function describeAiConfirmed(sampleCount: number): string {
  const answers = sampleCount === 1 ? "1 AI answer was" : `${String(sampleCount)} AI answers were`;
  return `${answers} compared with the table and agreed with it. No number changed.`;
}

/**
 * One changed level, with names already resolved: "Quadriceps, muscular: level 4 in the table,
 * level 5 used". A used level of 0 means the cell was left out; a table level of 0 means the
 * table does not list it.
 */
export function describeAiAdjustedCell(regionLabel: string, loadTypeLabel: string, tableLevel: number, level: number): string {
  const table = tableLevel <= 0 ? "not in the table" : `level ${String(tableLevel)} in the table`;
  const used = level <= 0 ? "left out of this estimate" : `level ${String(level)} used`;
  return `${regionLabel}, ${loadTypeLabel.toLowerCase()}: ${table}, ${used}`;
}

/** "1 adjusted by AI"; only activities whose levels did change are counted. */
export function formatAiAdjustedCount(count: number): string {
  return `${String(count)} adjusted by AI`;
}
