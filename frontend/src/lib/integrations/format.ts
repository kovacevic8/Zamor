/**
 * Display helpers for imported workouts (docs/API.md "Reconciliation"). Workout types arrive
 * engine-normalised in snake case (`tennis`, `traditional_strength_training`, `other`).
 */
import type { SourceApp, Sport } from "@/lib/api/types";
import { formatDuration, parseIsoDate } from "@/lib/format";
import { SPORT_LABELS } from "@/lib/labels";
import { resolveLocale } from "@/lib/locale";
import { FROM_APPLE_HEALTH, FROM_GARMIN, FROM_HEALTH_CONNECT, FROM_WHOOP } from "./copy";

const WORKOUT_TYPE_LABELS: Readonly<Record<string, string>> = {
  tennis: "Tennis",
  traditional_strength_training: "Strength training",
  functional_strength_training: "Functional strength training",
  hiit: "HIIT",
  high_intensity_interval_training: "HIIT",
  other: "Other workout",
};

/** `traditional_strength_training` -> "Strength training"; unknown types are humanised. */
export function workoutTypeLabel(type: string): string {
  const known = WORKOUT_TYPE_LABELS[type];
  if (known) return known;
  const words = type.replace(/_/g, " ").trim();
  if (words.length === 0) return WORKOUT_TYPE_LABELS.other ?? "Other workout";
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const SOURCE_APP_LABELS: Record<SourceApp, string> = {
  apple_health: FROM_APPLE_HEALTH,
  health_connect: FROM_HEALTH_CONNECT,
  whoop: FROM_WHOOP,
  garmin: FROM_GARMIN,
};

export function sportLabel(sport: Sport): string {
  return SPORT_LABELS[sport];
}

/** `2026-10-06` -> "Tuesday" in the device locale. */
export function weekdayOf(isoDate: string, locale?: string): string {
  const date = parseIsoDate(isoDate);
  if (!date) return isoDate;
  return new Intl.DateTimeFormat(resolveLocale(locale), { weekday: "long" }).format(date);
}

/** Start and end clock times in the device timezone: "17:00 to 18:30" (empty when unreadable). */
export function timeRange(startAt: string, endAt: string, locale?: string): string {
  const start = new Date(startAt);
  const end = new Date(endAt);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return "";
  const format = new Intl.DateTimeFormat(resolveLocale(locale), { hour: "2-digit", minute: "2-digit" });
  return `${format.format(start)} to ${format.format(end)}`;
}

/** Minutes as the rest of the app writes them ("90 min"), whole minutes for device durations. */
export function minutesText(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return formatDuration(minutes);
  return formatDuration(Math.round(minutes));
}

/** ISO timestamp -> "1 Oct 2026" in the device timezone (falls back to the raw string). */
export function dayOf(timestamp: string, locale?: string): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return timestamp;
  return new Intl.DateTimeFormat(resolveLocale(locale), { day: "numeric", month: "short", year: "numeric" }).format(date);
}
