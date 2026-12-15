/**
 * Copy for the Phase 6 recovery screen (`/recovery`, docs/LOAD_MODEL.md section 11.2). Every
 * value is measured; the 7-day average is described against the athlete's own range over the 28
 * days before those 7: no score, no verdict,
 * no good/bad or "recovered" wording, no advice. The per-metric sentence is the engine's fixed
 * template, rendered verbatim.
 */
import type { RecoveryMetric, SourceApp } from "@/lib/api/types";

export const RECOVERY_TITLE = "Recovery";
export const RECOVERY_INTRO =
  "7-day averages of measured values, compared with your own last 28 days.";

export const METRIC_TITLES: Record<RecoveryMetric, string> = {
  resting_hr: "Resting heart rate",
  hrv_sdnn: "Heart rate variability (SDNN)",
  hrv_rmssd: "Heart rate variability (RMSSD)",
  sleep_min: "Sleep time",
};

export const MEASURED_LABEL = "Measured";

export const SOURCE_APP_NAMES: Record<SourceApp, string> = {
  apple_health: "Apple Health",
  health_connect: "Health Connect",
  whoop: "WHOOP",
  garmin: "Garmin",
};

/** Fixed display order (the engine's tie order, then the file imports). */
const SOURCE_ORDER: readonly SourceApp[] = ["whoop", "garmin", "apple_health", "health_connect"];

/**
 * The recovery card's source line from the API's selection (`source_app`, `other_sources`):
 * "From WHOOP", "From WHOOP · also from Apple Health and Garmin", "From WHOOP · also from Garmin,
 * Apple Health and Health Connect". The other sources are stored
 * but not used in the summary or series.
 */
export function sourceLine(sourceApp: SourceApp | null | undefined, otherSources: readonly SourceApp[] | undefined): string | null {
  if (!sourceApp) return null;
  const main = `From ${SOURCE_APP_NAMES[sourceApp]}`;
  const present = new Set((otherSources ?? []).filter((app) => app !== sourceApp));
  const others = SOURCE_ORDER.filter((app) => present.has(app));
  if (others.length === 0) return main;
  return `${main} · also from ${listText(others.map((app) => SOURCE_APP_NAMES[app]))}`;
}

/** "A", "A and B", "A, B and C". */
function listText(names: readonly string[]): string {
  if (names.length <= 2) return names.join(" and ");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1] ?? ""}`;
}

/** Shown on Recovery when both heart rate variability cards (SDNN and RMSSD) have values. */
export const HRV_TWO_CARDS_NOTE =
  "Two ways of measuring heart rate variability. Don't compare the numbers.";

/**
 * The name of the range when the API sends none: the engine's `range_label`
 * (`backend/app/load_engine/recovery.py` RANGE_LABEL), capitalised. The range is the 10th to 90th
 * percentile of the 28 days before the 7 days being averaged: about 8 in 10 of those days fall
 * inside it. Never "your usual range", and no longer "the middle half" (that named the 25th to
 * 75th percentile band the API sent until 2026-12-04).
 */
export const RANGE_LABEL = "The range most of your last 28 days fell in";

/** "The range most of your last 28 days fell in: 50 to 53 bpm", with the API's own label when it sends one. */
export function rangeLine(range: string, label?: string | null): string {
  const text = label && label.length > 0 ? `${label.charAt(0).toUpperCase()}${label.slice(1)}` : RANGE_LABEL;
  return `${text}: ${range}`;
}

/** The word the API counts a metric's values in (`count_unit`): nights, or days for SDNN, which is sampled through the day. */
export type CountUnit = "nights" | "days";

function countText(n: number, unit: CountUnit | null | undefined): string {
  const word = unit === "days" ? "day" : "night";
  return `${String(n)} ${n === 1 ? word : `${word}s`}`;
}

/**
 * How many values the range rests on (the API's `n`), in place of a confidence badge
 * (docs/research/medical-biomechanics-review.md 2.5): "From 14 nights", "From 1 night"; "From 3
 * days" when the API counts the metric in days.
 */
export function fromNightsLine(n: number, unit?: CountUnit | null): string {
  return `From ${countText(n, unit)}`;
}

/** Under the headline number (the API's `week_mean` and `week_n`): "7-day average · from 6 nights". */
export function weekAverageLine(n: number, unit?: CountUnit | null): string {
  return `7-day average · from ${countText(n, unit)}`;
}

/** In place of the headline when the last 7 days hold too few values (the API's `not_enough_nights`). */
export function notEnoughNightsLine(n: number, minN: number, unit?: CountUnit | null): string {
  return `Not enough ${unit === "days" ? "days" : "nights"} this week (${String(n)} of ${String(minN)})`;
}

/** The most recent single value, as context beside the 7-day average: "Latest: 52 bpm". */
export function latestLine(value: string): string {
  return `Latest: ${value}`;
}

/**
 * Shown on a card only when the API marks the metric `precision: "lower"` (impl spec E6: HRV
 * recorded as SDNN, which Apple Health samples through the day); see `isLowerPrecision`.
 */
export const LOWER_PRECISION_LABEL = "Less precise; trend only";

/**
 * True when the API says this metric is less precise (`summary.precision`); decided by the API
 * alone, never by the metric's name here.
 */
export function isLowerPrecision(metric: { summary?: unknown } & object): boolean {
  const own = (metric as { precision?: unknown }).precision;
  const summary = (metric.summary as { precision?: unknown } | null | undefined)?.precision;
  return own === "lower" || summary === "lower";
}

export function notEnoughDataLine(n: number, minN: number): string {
  return `Not enough data yet (${String(n)} of ${String(minN)} values)`;
}

export const SPARKLINE_CAPTION = "Last 28 days";
export const SPARKLINE_EMPTY = "No values in the last 28 days.";
export const SHOW_VALUES = "Show the values";
export function sparklineSummary(title: string, count: number): string {
  return `${title}, last 28 days: ${String(count)} ${count === 1 ? "value" : "values"}. The list of values follows.`;
}

export const EMPTY_HEADING = "Nothing imported yet";
export const EMPTY_TEXT =
  "Connect an app or import from Apple Health.";
export const CONNECT_LINK = "Connect data";

export const RECOVERY_FETCH_ERROR = "Couldn't fetch your recovery values. Please try again.";
export const TRY_AGAIN = "Try again";

export function engineLine(version: string): string {
  return `Engine version ${version}`;
}
