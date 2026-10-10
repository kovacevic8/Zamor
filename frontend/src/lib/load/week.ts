/**
 * Week navigation helpers. A week is 7 days from `start`; the UI defaults `start` to Monday of
 * the current week in the device timezone (docs/PROGRESS.md, Phase 2 decisions). All dates are
 * `YYYY-MM-DD` local calendar dates, never shifted through UTC. Labels follow the device locale
 * (`@/lib/locale`); the examples below are `en-GB`, which the tests pin.
 */
import { parseIsoDate } from "@/lib/format";
import { resolveLocale } from "@/lib/locale";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export function toIsoDate(date: Date): string {
  const y = String(date.getFullYear()).padStart(4, "0");
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function isIsoDate(value: string | null | undefined): value is string {
  if (!value || !ISO_DATE.test(value)) return false;
  const parsed = parseIsoDate(value);
  return parsed !== null && toIsoDate(parsed) === value;
}

/** Monday of the week containing `date` (local time). */
export function mondayOf(date: Date): string {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  const day = copy.getDay(); // 0 = Sunday
  const offset = day === 0 ? -6 : 1 - day;
  copy.setDate(copy.getDate() + offset);
  return toIsoDate(copy);
}

export function addDays(iso: string, days: number): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  date.setDate(date.getDate() + days);
  return toIsoDate(date);
}

export function weekEnd(start: string): string {
  return addDays(start, 6);
}

/** The `?start=` value to use: the valid parameter, else Monday of the current week. */
export function resolveWeekStart(param: string | null | undefined, now: Date = new Date()): string {
  return isIsoDate(param) ? param : mondayOf(now);
}

export function isCurrentWeek(start: string, now: Date = new Date()): boolean {
  return start === mondayOf(now);
}

/** `2026-10-05` -> `Mon 5 Oct – Sun 11 Oct 2026` */
export function formatWeekRange(start: string, locale?: string): string {
  const first = parseIsoDate(start);
  const last = parseIsoDate(weekEnd(start));
  if (!first || !last) return `${start} – ${weekEnd(start)}`;
  const short = new Intl.DateTimeFormat(resolveLocale(locale), { weekday: "short", day: "numeric", month: "short" });
  return `${short.format(first)} – ${short.format(last)} ${String(last.getFullYear())}`;
}

/** `2026-10-05` -> `Mon` */
export function weekdayShort(iso: string, locale?: string): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  return new Intl.DateTimeFormat(resolveLocale(locale), { weekday: "short" }).format(date);
}

/** `2026-10-06` -> `Tuesday` (the heatmap's accessible column names). */
export function weekdayLong(iso: string, locale?: string): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  return new Intl.DateTimeFormat(resolveLocale(locale), { weekday: "long" }).format(date);
}

/** `2026-10-05` -> `5 Oct` (column labels of the 4-weeks grid and the 28-day bars). */
export function dayMonthShort(iso: string, locale?: string): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  return new Intl.DateTimeFormat(resolveLocale(locale), { day: "numeric", month: "short" }).format(date);
}

/** `2026-10-05` -> `Mon 5 Oct` */
export function dayShort(iso: string, locale?: string): string {
  const date = parseIsoDate(iso);
  if (!date) return iso;
  return new Intl.DateTimeFormat(resolveLocale(locale), {
    weekday: "short",
    day: "numeric",
    month: "short",
  }).format(date);
}

/** Day of month only, for the week strip: `2026-10-05` -> `5`. */
export function dayOfMonth(iso: string): string {
  const date = parseIsoDate(iso);
  return date ? String(date.getDate()) : iso;
}
