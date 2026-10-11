/**
 * Copy for the Phase 6 analyses screen (`/insights`, "Patterns in your data"; docs/LOAD_MODEL.md
 * section 11.3). Associations only, always with n and the engine's caveat; never causal, never
 * a prediction; the result sentences are the engine's fixed templates, rendered verbatim.
 */
import type { AnalysisId } from "@/lib/api/types";

export const INSIGHTS_TITLE = "Patterns in your data";
export const INSIGHTS_INTRO =
  "How two things in your own logged data moved together. A pattern here describes your past data only.";
export const INSIGHTS_LINK = "How your load and your check-ins moved together";

export const ANALYSIS_TITLES: Record<AnalysisId, string> = {
  weekly_load_vs_next_week_soreness: "Weekly load and next week's soreness",
  daily_load_vs_next_day_sleep: "Daily load and the next night's sleep",
  daily_load_vs_next_day_resting_hr: "Daily load and next day's resting heart rate",
  weekly_load_vs_weekly_fatigue: "Weekly load and fatigue in the same week",
};

export const ASSOCIATION_LABEL = "Association";

function unit(period: "week" | "day", n: number): string {
  if (period === "week") return n === 1 ? "week" : "weeks";
  return n === 1 ? "day" : "days";
}

export function basedOnLine(n: number, period: "week" | "day"): string {
  return `Based on ${String(n)} ${unit(period, n)} with both values.`;
}

/** Verbatim shape from the task: "Not enough data yet (n of min_n)", with the unit. */
export function notEnoughDataLine(n: number, minN: number, period: "week" | "day"): string {
  return `Not enough data yet (${String(n)} of ${String(minN)} ${unit(period, minN)})`;
}

export function periodLine(first: string, last: string): string {
  return `Looks at your data from ${first} to ${last}.`;
}

export const INSIGHTS_FETCH_ERROR = "Couldn't fetch your patterns. Please try again.";

export function engineLine(version: string): string {
  return `Engine version ${version}`;
}
