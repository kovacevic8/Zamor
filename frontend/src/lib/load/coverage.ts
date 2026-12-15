/**
 * Which days a week's numbers rest on (docs/LOAD_MODEL.md section 6.16, docs/DESIGN.md section
 * 16.11). Every day is in one of four states: a session was logged, the athlete marked it as a
 * rest day, nothing was logged, or the day is still to come. A rest day and a day not logged
 * both add 0 AU; these words only say which is which. Wording is neutral: no streaks, no
 * reminders, nothing about what the athlete ought to log.
 */
import type { DailyLoad, WeeklySummary } from "@/lib/api/types";

export type DayState = NonNullable<DailyLoad["state"]>;
export type WeekCoverage = NonNullable<WeeklySummary["coverage"]>;

export const DAY_STATE_LABEL: Record<DayState, string> = {
  logged: "Session logged",
  rest: "Rest day",
  not_logged: "Not logged",
  upcoming: "Still to come",
};

/** The short mark printed where a day has no bar: text, so the state never rests on colour alone. */
export const DAY_STATE_MARK: Record<Exclude<DayState, "logged">, string> = {
  rest: "Rest",
  not_logged: "–",
  upcoming: "·",
};

/** The marks that need a key, as legend items beside a chart ("Rest" names itself). */
export const DAY_STATE_LEGEND_ITEMS: ReadonlyArray<{ mark: string; label: string }> = [
  { mark: DAY_STATE_MARK.not_logged, label: DAY_STATE_LABEL.not_logged },
  { mark: DAY_STATE_MARK.upcoming, label: DAY_STATE_LABEL.upcoming },
];

export const MARK_REST_DAY = "Mark as rest day";
export const REMOVE_REST_DAY = "Remove rest day";
export const REST_DAY_ERROR = "Couldn't save that. Please try again.";
export const DAYS_WITHOUT_SESSION_HEADING = "Days without a session";

/**
 * The day's state: the API's (`DailyLoad.state`, the athlete's own view), else `logged` for a
 * day with a session and null where the API does not say (a shared view, an older API).
 */
export function dayStateOf(day: DailyLoad): DayState | null {
  if (day.state) return day.state;
  return day.logged ? "logged" : null;
}

/** For accessible names: "rest day", "not logged", "still to come"; "nothing logged" when the API does not say. */
export function dayStateWords(day: DailyLoad): string {
  const state = dayStateOf(day);
  if (state === "rest") return "rest day";
  if (state === "not_logged") return "not logged";
  if (state === "upcoming") return "still to come";
  return "nothing logged";
}

function days(count: number): string {
  return count === 1 ? "1 day" : `${String(count)} days`;
}

/** "1 rest day", "2 days not logged", "3 days still to come": the parts that are not zero. */
export function coverageParts(coverage: WeekCoverage): string[] {
  const parts: string[] = [];
  if (coverage.rest_days > 0) parts.push(coverage.rest_days === 1 ? "1 rest day" : `${String(coverage.rest_days)} rest days`);
  if (coverage.days_not_logged > 0) parts.push(`${days(coverage.days_not_logged)} not logged`);
  if (coverage.days_upcoming > 0) parts.push(`${days(coverage.days_upcoming)} still to come`);
  return parts;
}

/** Under the weekly total of a week with no session at all. */
export const NO_SESSIONS_YET_THIS_WEEK = "No sessions yet";
export const NO_SESSIONS_THAT_WEEK = "No sessions";

/**
 * What the weekly total is built from, as one short label under the number (both views): how
 * many sessions, and what the rest of the week is (rest days, days not logged, days still to
 * come). Counted from the same response; nothing here is a load.
 *   "3 sessions · 1 rest day · 1 day not logged · 2 days still to come"
 *   "3 of 4 sessions · 3 days not logged · 3 days still to come" (one session has no load)
 *   "No sessions yet · 4 days still to come"
 * Without `coverage` (a shared view, an older API) only the sessions are named.
 */
export function weekTotalBasisLabel(
  week: Pick<WeeklySummary, "sessions" | "coverage" | "sessions_without_load">,
  inProgress: boolean,
): string {
  const sessions = week.sessions.length;
  const withoutLoad = Math.min(sessions, week.sessions_without_load ?? week.sessions.filter((session) => session.session_rpe_load === null).length);
  const rest = week.coverage ? coverageParts(week.coverage) : [];
  const counted = sessions - withoutLoad;
  const from =
    sessions === 0
      ? inProgress
        ? NO_SESSIONS_YET_THIS_WEEK
        : NO_SESSIONS_THAT_WEEK
      : withoutLoad > 0
        ? `${String(counted)} of ${String(sessions)} sessions`
        : sessions === 1
          ? "1 session"
          : `${String(sessions)} sessions`;
  return [from, ...rest].join(" \u00b7 ");
}

/** How many of last week's days were not logged; 0 when it had none or the API does not say. */
export function previousWeekDaysNotLogged(coverage: WeekCoverage | null | undefined): number {
  return Math.max(0, coverage?.previous_week_days_not_logged ?? 0);
}

/** Beside a comparison with last week: "Last week: 3 days not logged"; null when it had none. */
export function previousWeekNotLoggedNote(coverage: WeekCoverage | null | undefined): string | null {
  const count = previousWeekDaysNotLogged(coverage);
  return count > 0 ? `Last week: ${days(count)} not logged` : null;
}

/** Beside a comparison with the 4-week average: "4 weeks before: 9 days not logged". */
export function fourWeekNotLoggedNote(coverage: WeekCoverage | null | undefined): string | null {
  const count = coverage?.four_week_days_not_logged ?? 0;
  return count > 0 ? `4 weeks before: ${days(count)} not logged` : null;
}

/** Above the rolling averages when their windows hold days not logged: "Not logged: 2 of last 7 days · 9 of last 28". */
export function trendNotLoggedNote(coverage: WeekCoverage | null | undefined): string | null {
  const short = coverage?.ewma_7_days_not_logged ?? 0;
  const long = coverage?.ewma_28_days_not_logged ?? 0;
  if (short <= 0 && long <= 0) return null;
  return `Not logged: ${String(short)} of last 7 days \u00b7 ${String(long)} of last 28`;
}

/** The elapsed days of the week that have no session: the ones a rest mark can be set on or removed from. */
export function daysWithoutSession(week: Pick<WeeklySummary, "days">): DailyLoad[] {
  return week.days.filter((day) => day.state === "rest" || day.state === "not_logged");
}
