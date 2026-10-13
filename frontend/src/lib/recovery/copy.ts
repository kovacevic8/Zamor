/**
 * Copy for the Phase 6 recovery screen (`/recovery`, docs/LOAD_MODEL.md section 11.2). Every
 * value is measured, described against the athlete's own last 28 days: no score, no verdict,
 * no good/bad or "recovered" wording, no advice. The per-metric sentence is the engine's fixed
 * template, rendered verbatim.
 */
import type { RecoveryMetric, SourceApp } from "@/lib/api/types";

export const RECOVERY_TITLE = "Recovery";
export const RECOVERY_INTRO =
  "Measured values from your connected apps and Apple Health, each compared with your own last 28 days. They describe your data. They aren't a score or a judgement.";
export const RECOVERY_LINK = "Resting heart rate, heart rate variability and sleep";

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
  "Apple Health and your connected apps measure heart rate variability in different ways, so each has its own card. Don't compare the numbers.";

export function usualRangeLine(range: string): string {
  return `Your usual range: ${range} (the 28 days before your latest value).`;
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
  "Connect an app or import a file from Apple Health to see your resting heart rate, heart rate variability and sleep here.";
export const CONNECT_LINK = "Connect data";

export const RECOVERY_FETCH_ERROR = "Couldn't fetch your recovery values. Please try again.";
export const TRY_AGAIN = "Try again";

export function engineLine(version: string): string {
  return `Engine version ${version}`;
}
