/**
 * Athlete-facing wording for the check-in and the soreness log (docs/SAFETY_AND_LANGUAGE.md):
 * ratings are the athlete's own and are only ever compared with the athlete's own usual; no
 * "good" / "bad" verdict (the one use of "good" is the approved end label of the sleep-quality
 * item, "7 very good"), no advice, no alarm framing. The professional-help message itself is never
 * written here: it comes from the API (`SorenessGuidance.message`) and is rendered verbatim.
 */
import type { ComparisonMetric, SleepHoursSummary, SorenessKind, SorenessSide, VsUsual, WellnessCheckin, WellnessComparison, WellnessMetric } from "./types";

export type WellnessMetricSpec = {
  key: WellnessMetric;
  /** Row label on the card. */
  label: string;
  /** Short form for the collapsed line and the "vs your usual" text. */
  short: string;
  /** What 1 and 7 mean for this item; the stored direction (backend/app/schemas/wellness.py). */
  low: string;
  high: string;
};

/**
 * The four metrics in response order (docs/ROADMAP.md Phase 3: sleep quality, fatigue, stress,
 * soreness). Each item labels its own ends (docs/research/medical-biomechanics-review.md 3.7
 * and 4.5): sleep quality runs 1 very poor to 7 very good, the other three 1 none to 7 extreme.
 * Only the labels are new; the stored values keep their meaning.
 */
export const WELLNESS_METRICS: readonly WellnessMetricSpec[] = [
  { key: "sleep_quality", label: "Sleep quality", short: "Sleep", low: "very poor", high: "very good" },
  { key: "fatigue", label: "Fatigue", short: "Fatigue", low: "none", high: "extreme" },
  { key: "stress", label: "Stress", short: "Stress", low: "none", high: "extreme" },
  { key: "soreness", label: "Soreness", short: "Soreness", low: "none", high: "extreme" },
];

export const SCALE_MIN = 1;
export const SCALE_MAX = 7;

/** The end labels of one item's 1-7 row: "1 very poor · 7 very good". */
export function scaleHint(metric: Pick<WellnessMetricSpec, "low" | "high">): string {
  return `${String(SCALE_MIN)} ${metric.low} · ${String(SCALE_MAX)} ${metric.high}`;
}

/** Under a saved check-in or the table of check-ins: what the numbers mean, item by item. */
export const CHECKIN_SCALE_NOTE = "Sleep: 1 very poor to 7 very good. Fatigue, stress and soreness: 1 none to 7 extreme.";
export const NOTE_MAX_CHARS = 500;

export const SEVERITY_MIN = 0;
export const SEVERITY_MAX = 10;
export const SEVERITY_HINT = "0 = none · 10 = worst imaginable";

export const SORENESS_KIND_LABELS: Record<SorenessKind, string> = {
  soreness: "Soreness",
  pain: "Pain",
};

/** Above the reasons under the API's guidance sentence. The reasons themselves are the API's own text. */
export const GUIDANCE_REASONS_LABEL = "Shown because";

/** A side in a running line: "left", "both sides". The form's own labels come from the API. */
export const SIDE_WORDS: Record<SorenessSide, string> = {
  left: "left",
  right: "right",
  both: "both sides",
  centre: "centre",
};

/** "Knee, left" / "Lower back": the name of what a guidance row or an entry is about. */
export function areaWithSide(areaName: string, side: SorenessSide | null | undefined): string {
  return side ? `${areaName}, ${SIDE_WORDS[side]}` : areaName;
}

/** Shown while no comparison can be made: the API compares only from 14 logged days in the last 28. */
export const NO_BASELINE_YET = "Not enough days yet to compare with your usual";
export const COMPARISON_MIN_DAYS = 14;

/** "Not enough days yet to compare with your usual (10 of 14 days logged)". */
export function describeNotEnoughDays(daysUsed: number): string {
  return `${NO_BASELINE_YET} (${String(daysUsed)} of ${String(COMPARISON_MIN_DAYS)} days logged)`;
}

export const SLEEP_HOURS_LABEL = "Hours slept";
export const SLEEP_HOURS_SHORT = "Slept";
export const SLEEP_HOURS_HINT = "Optional. To the nearest half hour.";
export const SLEEP_HOURS_MIN = 0;
export const SLEEP_HOURS_MAX = 16;
export const SLEEP_HOURS_STEP = 0.5;
export const SLEEP_HOURS_INVALID = "Enter hours from 0 to 16, in half hours.";

/** "7.5 h" / "8 h": hours slept as the athlete entered them (half-hour steps), means to one decimal. */
export function formatSleepHours(hours: number): string {
  const rounded = Math.round(hours * 10) / 10;
  return `${Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1)} h`;
}

/** The field's text as a valid value: null when empty, undefined when it is not 0 to 16 in half hours. */
export function parseSleepHours(text: string): number | null | undefined {
  const trimmed = text.trim().replace(",", ".");
  if (trimmed === "") return null;
  const value = Number(trimmed);
  if (!Number.isFinite(value) || value < SLEEP_HOURS_MIN || value > SLEEP_HOURS_MAX) return undefined;
  return Number.isInteger(value * 2) ? value : undefined;
}

/**
 * "Hours slept, 7-day average: 7.5 h (from 5 days)"; with the athlete's own 28-day average when
 * the API has one. Their own numbers only: no target and no recommended amount. Null with no hours.
 */
export function describeSleepSummary(sleep: SleepHoursSummary | null | undefined): string | null {
  if (!sleep || sleep.mean_7d === null || sleep.mean_7d === undefined) return null;
  const days = `from ${String(sleep.days_7d)} ${sleep.days_7d === 1 ? "day" : "days"}`;
  const usual = typeof sleep.mean_28d === "number" ? ` · your last 28 days: ${formatSleepHours(sleep.mean_28d)}` : "";
  return `${SLEEP_HOURS_LABEL}, 7-day average: ${formatSleepHours(sleep.mean_7d)} (${days})${usual}`;
}

const COMPARISON_SHORT: ReadonlyArray<{ key: ComparisonMetric; short: string }> = [
  { key: "sleep_quality", short: "Sleep" },
  { key: "fatigue", short: "Fatigue" },
  { key: "stress", short: "Stress" },
  { key: "soreness", short: "Soreness" },
  { key: "sleep_hours", short: SLEEP_HOURS_LABEL },
];

/**
 * The API's comparison per item, in its own fixed words: "Sleep: about your usual · Fatigue:
 * above your usual · Hours slept: below your usual". Items the API could not compare yet are
 * left out; when none can be compared, the "not enough days yet" line with the days counted.
 * Null when the API sent no comparison at all (an older response).
 */
export function describeComparison(comparison: Partial<Record<ComparisonMetric, WellnessComparison | null>> | null | undefined): string | null {
  const rows = COMPARISON_SHORT.flatMap(({ key, short }) => {
    const found = comparison?.[key];
    return found ? [{ short, found }] : [];
  });
  if (rows.length === 0) return null;
  const compared = rows.filter((row) => row.found.status !== "not_enough_days");
  if (compared.length === 0) return describeNotEnoughDays(Math.max(...rows.map((row) => row.found.days_used)));
  return compared.map((row) => `${row.short}: ${row.found.label}`).join(" · ");
}

/**
 * "Sleep: about your usual · Fatigue: above your usual"; metrics without a baseline are left
 * out, and null when none has one.
 */
export function describeVsUsual(vsUsual: Partial<Record<WellnessMetric, VsUsual | null>>): string | null {
  const parts = WELLNESS_METRICS.flatMap((metric) => {
    const value = vsUsual[metric.key];
    return value ? [`${metric.short}: ${value}`] : [];
  });
  return parts.length > 0 ? parts.join(" · ") : null;
}

type CheckinValues = Pick<WellnessCheckin, WellnessMetric> & { sleep_hours?: number | null };

/** The collapsed line, every value labelled: "Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4 · Slept 7.5 h". */
export function formatCheckinValues(checkin: CheckinValues): string {
  const ratings = WELLNESS_METRICS.map((metric) => `${metric.short} ${String(checkin[metric.key])}`);
  if (typeof checkin.sleep_hours === "number") ratings.push(`${SLEEP_HOURS_SHORT} ${formatSleepHours(checkin.sleep_hours)}`);
  return ratings.join(" · ");
}

/** Accessible version of the collapsed line: "Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7, Hours slept 7.5 h". */
export function describeCheckinValues(checkin: CheckinValues): string {
  const ratings = WELLNESS_METRICS.map((metric) => `${metric.label} ${describeRating(checkin[metric.key], SCALE_MAX)}`);
  if (typeof checkin.sleep_hours === "number") ratings.push(`${SLEEP_HOURS_LABEL} ${formatSleepHours(checkin.sleep_hours)}`);
  return ratings.join(", ");
}

/** "3 of 10" for a severity, "5 of 7" for a rating: the number never stands alone for assistive tech. */
export function describeRating(value: number, max: number): string {
  return `${String(value)} of ${String(max)}`;
}
