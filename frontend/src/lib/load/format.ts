/**
 * Formatting for load estimates. Copy rules (docs/SAFETY_AND_LANGUAGE.md): every value is
 * "Estimated", carries its unit (AU) and is described relative to the athlete's own history
 * ("about 40% above your previous week"), never as a risk or a physiology measurement.
 */
import { confidenceLabel, type ConfidenceLevel } from "@/components/ui/ConfidenceBadge";

export const ESTIMATED_LABEL = "Estimated";
export const AU_UNIT = "AU";
export const NOT_AVAILABLE = "Not available";
export const CONFIDENCE_NOT_AVAILABLE = "Confidence not available";

/** Numbers use a fixed locale so the thousands separator is the same on every device and in tests. */
const integerFormat = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const oneDecimalFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

/** `1240.4` -> `1,240 AU`; `null` -> `Not available`. */
export function formatAu(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return NOT_AVAILABLE;
  return `${integerFormat.format(Math.round(value))} ${AU_UNIT}`;
}

/** The number alone, for compact places such as the body map and the week strip. */
export function formatAuNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  return integerFormat.format(Math.round(value));
}

/** A unitless ratio such as monotony: `0.815` -> `0.8`. */
export function formatRatio(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return NOT_AVAILABLE;
  return oneDecimalFormat.format(value);
}

/** `72.46` -> `72%`. */
export function formatPct(pct: number | null | undefined): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return "–";
  return `${integerFormat.format(Math.round(pct))}%`;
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
): string | null {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) return null;
  if (Math.abs(pct) < SAME_THRESHOLD_PCT) return `about the same as your ${baseline}`;
  const rounded = Math.round(Math.abs(pct) / 5) * 5;
  const direction = pct > 0 ? "above" : "below";
  return `about ${integerFormat.format(rounded)}% ${direction} your ${baseline}`;
}

/** `describeChange` with a capital first letter, for a line of its own. */
export function describeChangeSentence(
  pct: number | null | undefined,
  baseline: ChangeBaseline = "previous week",
): string | null {
  const text = describeChange(pct, baseline);
  if (text === null) return null;
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
}

/** "Estimated weekly total" — every load label is prefixed, never shown bare. */
export function loadLabel(label: string): string {
  return `${ESTIMATED_LABEL} ${label.charAt(0).toLowerCase()}${label.slice(1)}`;
}

/** "High confidence" / "Medium confidence" / "Low confidence" / "Confidence not available". */
export function confidenceWord(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return CONFIDENCE_NOT_AVAILABLE;
  }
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
): string {
  const amount =
    value === null || value === undefined || !Number.isFinite(value)
      ? "no estimate yet"
      : `${formatAu(value)} ${ESTIMATED_LABEL.toLowerCase()}`;
  return `${name}: ${amount}, ${confidenceWord(confidence)}`;
}

/** The plain-words version of an engine "unmapped" reason. The raw reason stays in the title. */
export function describeUnmappedReason(reason: string): string {
  if (reason.startsWith("no confident knowledge-base match")) {
    return "We couldn't match this to an activity we know.";
  }
  if (reason.startsWith("unknown canonical_id")) {
    return "The matched activity is not in the current knowledge base.";
  }
  if (reason.startsWith("missing quantity")) {
    return "We need a duration, a count or sets and reps to estimate this.";
  }
  return reason;
}
