/**
 * Formatting for load estimates. Copy rules (docs/SAFETY_AND_LANGUAGE.md): every value is
 * "Estimated", carries its unit (AU) and is described relative to the athlete's own history
 * ("about 40% above your previous week"), never as a risk or a physiology measurement.
 *
 * Numbers follow the device locale (`@/lib/locale`); tests pin one explicitly.
 */
import { confidenceLabel, type ConfidenceLevel } from "@/components/ui/ConfidenceBadge";
import type { UnmappedReason } from "@/lib/api/types";
import { resolveLocale } from "@/lib/locale";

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
  if (isMissing(pct)) return null;
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return `about the same as your ${baseline}`;
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  const direction = pct > 0 ? "above" : "below";
  return `about ${numberFormat(resolveLocale(locale), 0).format(rounded)}% ${direction} your ${baseline}`;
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
 * A region's or the week's change against the athlete's own average of the last 4 weeks, as the
 * line under the "vs last week" delta (docs/SAFETY_AND_LANGUAGE.md: relative to the athlete's own
 * history):
 *   22  -> "about 20% above your average of the last 4 weeks"
 *   -27 -> "about 25% below your average of the last 4 weeks"
 *   3   -> "about the same as your average of the last 4 weeks"
 *   null -> null (no baseline yet; the line is left out)
 */
export function formatDeltaVs4WeekAverage(pct: number | null | undefined, locale?: string): string | null {
  return describeChange(pct, VS_4_WEEK_AVERAGE, locale);
}

/**
 * The overall-load pill on Today (docs/DESIGN.md section 4):
 *   12 -> "10% above last week", -8 -> "10% below last week", 2 -> "About the same as last week".
 * The direction is a word, so the number carries no sign (the 2026-10-14 polish pass; was
 * "Above last week · +10%").
 * Null when there is no previous week to compare against.
 */
export function describeOverallChange(pct: number | null | undefined, locale?: string): string | null {
  const rounded = roundedChangePct(pct);
  if (rounded === null) return null;
  if (rounded === 0) return "About the same as last week";
  const direction = rounded > 0 ? "above" : "below";
  const magnitude = numberFormat(resolveLocale(locale), 0).format(Math.abs(rounded));
  return `${magnitude}% ${direction} last week`;
}

/**
 * Percentage change of a region between two weeks, from the two totals. Null when the previous
 * week has nothing for the region (there is no baseline to compare against) or both are zero.
 */
export function changePct(current: number, previous: number | null | undefined): number | null {
  if (isMissing(previous) || previous <= 0) return null;
  return ((current - previous) / previous) * 100;
}

/** "Estimated weekly total" — every load label is prefixed, never shown bare. */
export function loadLabel(label: string): string {
  return `${ESTIMATED_LABEL} ${label.charAt(0).toLowerCase()}${label.slice(1)}`;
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
 * Accessible description of one load value: "Quadriceps: 320 AU estimated, medium confidence",
 * or with its level word: "Quadriceps: 320 AU estimated, very high, medium confidence".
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
    : `${formatAu(value, locale)} ${ESTIMATED_LABEL.toLowerCase()}`;
  const levelPart = level ? `${level}, ` : "";
  return `${name}: ${amount}, ${levelPart}${confidenceWord(confidence)}`;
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
