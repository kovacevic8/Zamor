/**
 * Number formatting for recovery values, matching the engine's presentation rounding
 * (docs/LOAD_MODEL.md section 11.2: whole bpm / ms). Sleep is shown to the nearest 15 minutes
 * ("7 h 15 min"): consumer sleep time is within about an hour of the laboratory at best, so
 * minutes would claim a precision it does not have (docs/research/medical-biomechanics-review.md
 * 4.6). Display only; the stored and API values are unchanged.
 */
import type { RecoveryMetric } from "@/lib/api/types";

/** Half-up rounding to a whole number, as the engine's templates round. */
function roundHalfUp(value: number): number {
  return Math.floor(value + 0.5);
}

/** Sleep minutes to the nearest quarter hour, half-up. */
export function roundToQuarterHour(minutes: number): number {
  return roundHalfUp(minutes / 15) * 15;
}

export function sleepText(minutes: number): string {
  const total = roundToQuarterHour(minutes);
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

/** "50 to 53 bpm", "6 h 45 min to 7 h 30 min". */
export function rangeText(metric: RecoveryMetric, low: number | null, high: number | null): string | null {
  if (low === null || high === null) return null;
  if (metric === "sleep_min") return `${sleepText(low)} to ${sleepText(high)}`;
  const unit = metric === "resting_hr" ? "bpm" : "ms";
  return `${String(roundHalfUp(low))} to ${String(roundHalfUp(high))} ${unit}`;
}
