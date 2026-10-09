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

export type ChangeBaseline = "previous week" | "4-week average";

/** Changes under this size read as "about the same". */
export const SAME_THRESHOLD_PCT = 5;

/**
 * Describes a percentage change relative to the athlete's own history, rounded to the nearest 5
 * so the wording never claims false precision:
 *   38  -> "about 40% above your previous week"
 *   -24 -> "about 25% below your previous week"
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

/** Accessible description of one load value: "Quadriceps: 320 AU estimated, medium confidence". */
export function describeEstimate(
  name: string,
  value: number | null | undefined,
  confidence: number | null | undefined,
  locale?: string,
): string {
  const amount = isMissing(value)
    ? "no estimate yet"
    : `${formatAu(value, locale)} ${ESTIMATED_LABEL.toLowerCase()}`;
  return `${name}: ${amount}, ${confidenceWord(confidence)}`;
}

const UNMAPPED_REASON_TEXT: Record<UnmappedReason, string> = {
  no_match: "We couldn't match this to an activity we know.",
  unknown_id: "The matched activity is not in the current knowledge base.",
  missing_quantity: "We need a duration, a count or sets and reps to estimate this.",
};

function isUnmappedReason(value: string): value is UnmappedReason {
  return Object.prototype.hasOwnProperty.call(UNMAPPED_REASON_TEXT, value);
}

/**
 * The plain-words version of an engine "unmapped" reason, switched on the stable `reason_code`
 * (docs/API.md). Older estimates only carry the reason text, so its known prefixes are accepted
 * too; anything else falls back to `reason` (the engine's text) and then to the code itself.
 */
export function describeUnmappedReason(reasonCode: string, reason?: string): string {
  if (isUnmappedReason(reasonCode)) return UNMAPPED_REASON_TEXT[reasonCode];
  if (reasonCode.startsWith("no confident knowledge-base match")) return UNMAPPED_REASON_TEXT.no_match;
  if (reasonCode.startsWith("unknown canonical_id")) return UNMAPPED_REASON_TEXT.unknown_id;
  if (reasonCode.startsWith("missing quantity")) return UNMAPPED_REASON_TEXT.missing_quantity;
  return reason ?? reasonCode;
}
