/**
 * Copy for the Phase 6 analyses screen (`/insights`, "Patterns in your data"; docs/LOAD_MODEL.md
 * section 11.3). Associations only, always with n and the engine's caveat; never causal, never
 * a prediction; the result sentences are the engine's fixed templates, rendered verbatim.
 */
import type { AnalysisId } from "@/lib/api/types";

export const INSIGHTS_TITLE = "Patterns in your data";
export const INSIGHTS_INTRO =
  "How two things in your log moved together. Past data only.";

export const ANALYSIS_TITLES: Record<AnalysisId, string> = {
  weekly_load_vs_next_week_soreness: "Weekly load and next week's check-in soreness",
  daily_load_vs_next_day_sleep: "Daily load and the next night's sleep",
  daily_load_vs_next_day_resting_hr: "Daily load and next day's resting heart rate",
  weekly_load_vs_weekly_fatigue: "Weekly load and check-in fatigue in the same week",
};

export const ASSOCIATION_LABEL = "Association";

function unit(period: "week" | "day", n: number): string {
  if (period === "week") return n === 1 ? "week" : "weeks";
  return n === 1 ? "day" : "days";
}

/**
 * The API's `not_enough_data` status in words, with n and the minimum, both from the API (12
 * weeks / 30 days since 2026-12-04; never hard-coded here): "Not enough to tell yet (9 of 12 weeks)".
 */
export function notEnoughDataLine(n: number, minN: number, period: "week" | "day"): string {
  return `Not enough to tell yet (${String(n)} of ${String(minN)} ${unit(period, minN)})`;
}

/**
 * Which two series an analysis reads, in the API's own words (`x_description`,
 * `y_description`), so each analysis names the measure it uses: the 1-7 check-in soreness
 * rating, not the 0 to 10 pain log. Null when the API sends neither.
 */
export function comparesLine(x: string, y: string): string | null {
  const parts = [x.trim(), y.trim()].filter((part) => part.length > 0);
  if (parts.length === 0) return null;
  return `Compares ${parts.join(" with ")}.`;
}

export function periodLine(first: string, last: string): string {
  return `${first} to ${last}`;
}

export const INSIGHTS_FETCH_ERROR = "Couldn't fetch your patterns. Please try again.";

export function engineLine(version: string): string {
  return `Engine version ${version}`;
}
