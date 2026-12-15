/**
 * Session timing and context (docs/API.md "Session timing and context", migration 0030; the
 * medical-biomechanics review sections 4.1, 4.3 and 4.6): the start time, the three ratings the
 * athlete keeps for their own record, how long after the session the effort was rated, the hours
 * since the previous session, the average heart rate as a share of the entered maximum, the
 * conditions as one tag, and a distance entered by hand. Every line is a description of what was
 * logged: none is an input to a load number, and none carries a level, a zone or advice.
 */
import type { HumidityBand, SessionDetail, SessionPatch } from "@/lib/api/types";
import { TEMPERATURE_BAND_LABELS } from "@/lib/labels";
import type { Weather } from "@/lib/tennis/weather";

// --- Start time ------------------------------------------------------------------------------

export const START_TIME_LABEL = "Start time";
export const START_TIME_ERROR = "Enter the start time as hours and minutes, like 07:15.";

const HOURS_MINUTES = /^([01]\d|2[0-3]):([0-5]\d)(?::\d{2}(?:\.\d+)?)?$/;

/** `"07:15:00"` (the API) or `"07:15"` (the time field) as `"07:15"`; `""` when empty or not a time. */
export function startTimeToInput(value: string | null | undefined): string {
  const match = HOURS_MINUTES.exec((value ?? "").trim());
  return match ? `${match[1] ?? ""}:${match[2] ?? ""}` : "";
}

/** Whether the time field holds nothing or a time of day. */
export function isValidStartTime(raw: string): boolean {
  return raw.trim() === "" || HOURS_MINUTES.test(raw.trim());
}

// --- The athlete's own three ratings ----------------------------------------------------------

export type DifferentialField = "effort_legs" | "effort_upper_body" | "effort_breathing";

export const DIFFERENTIAL_HEADING = "How hard was it on…";
export const DIFFERENTIAL_NOTE = "For your own record; not used in any number.";
export const DIFFERENTIAL_SAVE_ERROR = "Couldn't save the rating. Please try again.";
export const DIFFERENTIAL_PARTS: ReadonlyArray<{ field: DifferentialField; label: string }> = [
  { field: "effort_legs", label: "Legs" },
  { field: "effort_upper_body", label: "Upper body" },
  { field: "effort_breathing", label: "Breathing" },
] satisfies ReadonlyArray<{ field: keyof SessionPatch; label: string }>;

/** "7 of 10" beside a row, so a saved rating is never shown by the highlight alone. */
export function describeDifferentialValue(value: number): string {
  return `${String(value)} of 10`;
}

/** The accessible name of a row's clear button ("Clear legs rating"). */
export function clearDifferentialLabel(label: string): string {
  return `Clear ${label.toLowerCase()} rating`;
}

// --- Derived lines ---------------------------------------------------------------------------

/**
 * "Rated 30 hours after" when the API says the effort was rated more than a day after the
 * session ended (`rating_recalled`); null otherwise. Without a known end the API gives no
 * hours, so the line says only what is certain.
 */
export function describeRatingDelay(session: Pick<SessionDetail, "rating_recalled" | "rating_delay_hours">): string | null {
  if (session.rating_recalled !== true) return null;
  const hours = session.rating_delay_hours;
  if (hours === null || hours === undefined) return "Rated more than a day after";
  return `Rated ${String(Math.round(hours))} hours after`;
}

/** "18 h after your previous session"; null when the API could not tell. */
export function describeSincePrevious(hours: number | null | undefined): string | null {
  if (hours === null || hours === undefined) return null;
  const whole = Math.round(hours);
  return whole < 1 ? "Less than 1 h after your previous session" : `${String(whole)} h after your previous session`;
}

/** "Average heart rate: 78% of your entered maximum". A description only: no zone, no band. */
export function describeAverageHeartRate(pct: number | null | undefined): string | null {
  if (pct === null || pct === undefined) return null;
  return `Average heart rate: ${String(Math.round(pct))}% of your entered maximum`;
}

// --- Conditions tag --------------------------------------------------------------------------

const HUMIDITY_TAG_WORDS: Record<HumidityBand, string> = {
  low: "low humidity",
  moderate: "moderate humidity",
  high: "humid",
};

/**
 * The stored conditions as one tag beside effort and load: "Hot · humid · outdoors". Plain
 * words for the bands the session already carries; null when none was noted. No multiplier
 * and no advice: the estimate does not change with it.
 */
export function heatTag(weather: Weather): string | null {
  const words: string[] = [];
  if (weather.temperature_band) words.push(TEMPERATURE_BAND_LABELS[weather.temperature_band].toLowerCase());
  if (weather.humidity_band) words.push(HUMIDITY_TAG_WORDS[weather.humidity_band]);
  if (weather.indoor !== null) words.push(weather.indoor ? "indoors" : "outdoors");
  const [first, ...rest] = words;
  if (first === undefined) return null;
  return [first.charAt(0).toUpperCase() + first.slice(1), ...rest].join(" · ");
}

/** The tag's label for assistive technology and the heading of the block. */
export const SESSION_CONTEXT_LABEL = "Timing and conditions";

// --- Distance entered by hand ----------------------------------------------------------------

export const DISTANCE_LABEL = "Distance (km)";
export const DISTANCE_SUMMARY_LABEL = "Distance";
export const DISTANCE_MAX_KM = 1000;
export const DISTANCE_ERRORS = {
  invalid: "Enter the distance as a number.",
  range: "Enter a distance above 0 and up to 1000 km.",
} as const;

/** Metres as the kilometres typed in the form: 5200 -> "5.2". */
export function metresToKmInput(metres: number | null | undefined): string {
  if (metres === null || metres === undefined) return "";
  return String(Math.round(metres) / 1000);
}

/** Kilometres as whole metres (5.2 -> 5200), so a round trip through the form changes nothing. */
export function kmToMetres(km: number): number {
  return Math.round(km * 1000);
}

/** "5.2 km", "8 km", "0.4 km": at most two decimals, none when whole. */
export function formatDistanceKm(metres: number): string {
  return `${String(Math.round(metres / 10) / 100)} km`;
}
