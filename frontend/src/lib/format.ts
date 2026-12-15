/**
 * Display formatting helpers. Dates from the API are ISO `YYYY-MM-DD`; timestamps are UTC ISO
 * 8601. Everything is formatted for the device locale (`@/lib/locale`, pinned in tests).
 */
import { resolveLocale } from "@/lib/locale";

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

/** Parses `YYYY-MM-DD` as a local calendar date (no timezone shift). */
export function parseIsoDate(value: string): Date | null {
  const match = ISO_DATE.exec(value);
  if (!match) return null;
  const [, y, m, d] = match;
  const date = new Date(Number(y), Number(m) - 1, Number(d));
  return Number.isNaN(date.getTime()) ? null : date;
}

/** `2026-09-28` -> `Mon 28 Sep 2026`. Falls back to the raw string. */
export function formatDate(value: string, locale?: string): string {
  const date = parseIsoDate(value);
  if (!date) return value;
  return new Intl.DateTimeFormat(resolveLocale(locale), {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

/** The Today header line: `Thursday, 9 Oct` (device locale; `Thursday, Oct 9` in en-US). */
export function formatTodayLabel(date: Date, locale?: string): string {
  return new Intl.DateTimeFormat(resolveLocale(locale), {
    weekday: "long",
    day: "numeric",
    month: "short",
  }).format(date);
}

/** ISO timestamp -> `28 Sep 2026, 10:05` in the device timezone. Falls back to the raw string. */
export function formatDateTime(value: string, locale?: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(resolveLocale(locale), {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/** `45` -> `45 min`; `90.5` -> `90.5 min`; null -> `duration not set`. */
export function formatDuration(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "duration not set";
  const rounded = Math.round(minutes * 10) / 10;
  return `${String(rounded)} min`;
}

/**
 * A count with its unit: `40 serves`. The API replaces a unit it does not allow in a shared or
 * planned payload with the generic `"count"`; that reads as `40 (count)`, not `40 count`.
 * No unit: just the number.
 */
export function formatCount(count: number, unit: string | null | undefined): string {
  const trimmed = (unit ?? "").trim();
  if (trimmed.length === 0) return String(count);
  if (trimmed.toLowerCase() === "count") return `${String(count)} (count)`;
  return `${String(count)} ${trimmed}`;
}

export function formatActivityCount(count: number): string {
  return count === 1 ? "1 activity" : `${String(count)} activities`;
}

/** A value from a corrections row, shown as text. `null` reads as "empty". */
export function formatCorrectionValue(value: unknown): string {
  if (value === null || value === undefined) return "empty";
  if (typeof value === "string") return value.length === 0 ? "empty" : value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) return value.length === 0 ? "empty" : value.map(String).join(", ");
  return JSON.stringify(value);
}

/** An ISO timestamp as its local calendar day: `2026-11-24T09:00:00Z` -> `Tue 24 Nov 2026` (Phase 7b). */
export function formatInstantDate(value: string, locale?: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const iso = `${String(date.getFullYear())}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  return formatDate(iso, locale);
}
