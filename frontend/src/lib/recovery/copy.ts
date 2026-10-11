/**
 * Copy for the Phase 6 recovery screen (`/recovery`, docs/LOAD_MODEL.md section 11.2). Every
 * value is measured, described against the athlete's own last 28 days: no score, no verdict,
 * no good/bad or "recovered" wording, no advice. The per-metric sentence is the engine's fixed
 * template, rendered verbatim.
 */
import type { RecoveryMetric, SourceApp } from "@/lib/api/types";

export const RECOVERY_TITLE = "Recovery";
export const RECOVERY_INTRO =
  "Measured values from Apple Health, each compared with your own last 28 days. They describe your data. They aren't a score or a judgement.";
export const RECOVERY_LINK = "Resting heart rate, heart rate variability and sleep";

export const METRIC_TITLES: Record<RecoveryMetric, string> = {
  resting_hr: "Resting heart rate",
  hrv_sdnn: "Heart rate variability (SDNN)",
  sleep_min: "Sleep time",
};

export const MEASURED_LABEL = "Measured";

export const SOURCE_APP_NAMES: Record<SourceApp, string> = {
  apple_health: "Apple Health",
  health_connect: "Health Connect",
};

/** "From Apple Health", "From Apple Health and Health Connect". */
export function fromSourceApps(apps: readonly SourceApp[]): string | null {
  const unique = [...new Set(apps)].sort();
  if (unique.length === 0) return null;
  return `From ${unique.map((app) => SOURCE_APP_NAMES[app]).join(" and ")}`;
}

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
export const EMPTY_TEXT = "Import a file from Apple Health to see your resting heart rate, heart rate variability and sleep here.";
export const CONNECT_LINK = "Connect data";

export const RECOVERY_FETCH_ERROR = "Couldn't fetch your recovery values. Please try again.";
export const TRY_AGAIN = "Try again";

export function engineLine(version: string): string {
  return `Engine version ${version}`;
}
