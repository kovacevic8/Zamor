/**
 * Number formatting for recovery values, matching the engine's presentation rounding
 * (docs/LOAD_MODEL.md section 11.2: whole bpm / ms / minutes, sleep as "7 h 20 min").
 */
import type { RecoveryMetric } from "@/lib/api/types";

/** Half-up rounding to a whole number, as the engine's templates round. */
function roundHalfUp(value: number): number {
  return Math.floor(value + 0.5);
}

export function sleepText(minutes: number): string {
  const total = roundHalfUp(minutes);
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  if (hours === 0) return `${String(rest)} min`;
  return rest === 0 ? `${String(hours)} h` : `${String(hours)} h ${String(rest)} min`;
}

export function metricValueText(metric: RecoveryMetric, value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "no value";
  if (metric === "sleep_min") return sleepText(value);
  return `${String(roundHalfUp(value))} ${metric === "resting_hr" ? "bpm" : "ms"}`;
}

/** "50 to 53 bpm", "6 h 50 min to 7 h 30 min". */
export function rangeText(metric: RecoveryMetric, low: number | null, high: number | null): string | null {
  if (low === null || high === null) return null;
  if (metric === "sleep_min") return `${sleepText(low)} to ${sleepText(high)}`;
  const unit = metric === "resting_hr" ? "bpm" : "ms";
  return `${String(roundHalfUp(low))} to ${String(roundHalfUp(high))} ${unit}`;
}
