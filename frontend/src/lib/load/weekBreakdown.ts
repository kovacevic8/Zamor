/**
 * The week's plain counts added by engine 0.8.0 (docs/DESIGN.md 16.20; docs/LOAD_MODEL.md
 * sections 6.18 and 16; medical-biomechanics review 4.1): the load by session type, hard days
 * and rest days, and the strength work as logged. Counts and sums of what the athlete entered:
 * no limit, no target and no wording about what a count means. All four are own-view only; a
 * shared view gets none and the blocks are hidden.
 */
import type { SessionType, SessionTypeLoad, StrengthLift, WeeklyStrength, WeeklySummary } from "@/lib/api/types";
import { resolveLocale } from "@/lib/locale";
import { formatAu } from "./format";

export const SESSION_TYPES_HEADING = "By session type";
export const SESSION_TYPE_LABELS: Record<SessionType, string> = {
  court: "Court",
  match: "Match",
  gym: "Gym",
  conditioning: "Conditioning",
  other: "Other",
};
export const HARD_DAYS_LABEL = "Hard days";
export const REST_DAYS_LABEL = "Rest days";
/** What a hard day is, as a short label under the count. */
export const HARD_DAYS_HINT = "Days with a session rated 7 or more";
export const REST_DAYS_HINT = "Days you marked as rest";
export const STRENGTH_HEADING = "Strength this week";
/** Volume load is kilograms lifted, as logged: never AU and never part of a load estimate. */
export const STRENGTH_CAPTION = "As you logged it. Volume load is sets × reps × kg; it is not part of the load in AU.";
export const VOLUME_LOAD_LABEL = "Volume load";
export const SETS_LABEL = "Sets";
export const HARD_SETS_LABEL = "Hard sets";
export const LAST_WEEK_LABEL = "last week";
export const LIFTS_LABEL = "Lifts this week and last week";

type WeekCounts = Partial<Pick<WeeklySummary, "by_session_type" | "hard_days" | "rest_days" | "strength">>;

/** The session types to draw: those with a session this week, in the API's order. Empty in a shared view. */
export function sessionTypeRows(week: WeekCounts | null | undefined): SessionTypeLoad[] {
  const rows = Array.isArray(week?.by_session_type) ? week.by_session_type : [];
  return rows.filter((row) => row.sessions > 0 || row.session_rpe_load > 0 || row.minutes > 0);
}

/** Hard days and rest days when the API sent them (own view), else null. */
export function dayCounts(week: WeekCounts | null | undefined): { hard: number; rest: number } | null {
  if (typeof week?.hard_days !== "number" || typeof week.rest_days !== "number") return null;
  return { hard: week.hard_days, rest: week.rest_days };
}

/** The strength block when there is anything to show (a lift this week or last week), else null. */
export function strengthOf(week: WeekCounts | null | undefined): WeeklyStrength | null {
  const strength = week?.strength ?? null;
  return strength && strength.lifts.length > 0 ? strength : null;
}

function number(value: number, digits = 0, locale?: string): string {
  return new Intl.NumberFormat(resolveLocale(locale), { maximumFractionDigits: digits }).format(value);
}

/** "3,040 kg" */
export function formatKg(value: number, locale?: string): string {
  return `${number(value, value < 100 && !Number.isInteger(value) ? 1 : 0, locale)} kg`;
}

/** "105 min" */
export function formatMinutes(value: number, locale?: string): string {
  return `${number(Math.round(value), 0, locale)} min`;
}

/** "675 AU · 105 min · 2 sessions": one session type's line, every number with its unit. */
export function describeSessionType(row: SessionTypeLoad, locale?: string): string {
  return `${formatAu(row.session_rpe_load)} · ${formatMinutes(row.minutes, locale)} · ${String(row.sessions)} ${row.sessions === 1 ? "session" : "sessions"}`;
}

/** A session type's share of the week's largest type, 0..1, for its bar (a length, not a level). */
export function sessionTypeBar(row: SessionTypeLoad, rows: readonly SessionTypeLoad[]): number {
  const largest = Math.max(0, ...rows.map((item) => item.session_rpe_load));
  return largest > 0 ? Math.min(1, row.session_rpe_load / largest) : 0;
}

/** "4 sets · 20 reps · heaviest 80 kg · volume load 1,600 kg · 4 hard sets"; parts without a value are left out. */
export function describeLift(lift: Pick<StrengthLift, "sets" | "reps" | "heaviest_kg" | "volume_load_kg" | "hard_sets">, locale?: string): string {
  const parts = [`${String(lift.sets)} ${lift.sets === 1 ? "set" : "sets"}`];
  if (lift.reps > 0) parts.push(`${number(lift.reps, 0, locale)} reps`);
  if (typeof lift.heaviest_kg === "number") parts.push(`heaviest ${formatKg(lift.heaviest_kg, locale)}`);
  if (lift.volume_load_kg > 0) parts.push(`${VOLUME_LOAD_LABEL.toLowerCase()} ${formatKg(lift.volume_load_kg, locale)}`);
  if (lift.hard_sets > 0) parts.push(`${String(lift.hard_sets)} hard ${lift.hard_sets === 1 ? "set" : "sets"}`);
  return parts.join(" · ");
}

/** "last week: 3 sets · 15 reps · …", "last week: none", or null when last week was not logged. */
export function describeLiftLastWeek(lift: Pick<StrengthLift, "previous_week">, locale?: string): string | null {
  const previous = lift.previous_week;
  if (!previous) return null;
  return `${LAST_WEEK_LABEL}: ${previous.sets > 0 || previous.entries > 0 ? describeLift(previous, locale) : "none"}`;
}

/** "last week 1,125 kg" beside a total; null when last week was not logged. */
export function lastWeekText(value: number | null | undefined, format: (value: number) => string): string | null {
  return typeof value === "number" ? `${LAST_WEEK_LABEL} ${format(value)}` : null;
}
