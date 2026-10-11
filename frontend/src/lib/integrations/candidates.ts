/**
 * Sessions an imported workout can be linked to by hand (Phase 6 review: "Link to a different
 * session"). `GET /sessions` has no date filter (docs/API.md), so this pages through the
 * athlete's sessions (newest first) until it passes the window, and through their imported
 * workouts to skip sessions already linked to (or created from) one (`409
 * session_already_linked` otherwise; the screen still shows that error if it happens).
 */
import { listSessions, listWorkouts } from "@/lib/api/endpoints";
import type { SessionSummary, WorkoutOut } from "@/lib/api/types";
import { addDays } from "@/lib/load/week";

/** Days either side of the workout's local date. */
export const CANDIDATE_WINDOW_DAYS = 1;
const SESSIONS_PAGE = 100;
const WORKOUTS_PAGE = 200;
/** Safety stop for very long histories (10 x 100 sessions, 10 x 200 workouts). */
const MAX_PAGES = 10;

/** The date window (inclusive) around a workout's local date. */
export function candidateWindow(localDate: string): { from: string; to: string } {
  return { from: addDays(localDate, -CANDIDATE_WINDOW_DAYS), to: addDays(localDate, CANDIDATE_WINDOW_DAYS) };
}

/** Session ids already linked to or created from an imported workout. */
export function linkedSessionIds(workouts: readonly WorkoutOut[]): Set<string> {
  const ids = new Set<string>();
  for (const workout of workouts) {
    if (workout.linked_session_id) ids.add(workout.linked_session_id);
    if (workout.created_session_id) ids.add(workout.created_session_id);
  }
  return ids;
}

function dayDistance(a: string, b: string): number {
  return Math.abs(Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86_400_000;
}

/**
 * Sessions within the window that no workout is linked to, closest day first (the same day,
 * then the day before, then the day after), newest logged first within a day.
 */
export function pickCandidates(sessions: readonly SessionSummary[], linked: ReadonlySet<string>, localDate: string): SessionSummary[] {
  const { from, to } = candidateWindow(localDate);
  return sessions
    .filter((session) => session.session_date >= from && session.session_date <= to && !linked.has(session.id))
    .sort((a, b) => {
      const distance = dayDistance(a.session_date, localDate) - dayDistance(b.session_date, localDate);
      if (distance !== 0) return distance;
      if (a.session_date !== b.session_date) return a.session_date < b.session_date ? -1 : 1;
      return b.created_at.localeCompare(a.created_at);
    });
}

async function sessionsFrom(from: string): Promise<SessionSummary[]> {
  const collected: SessionSummary[] = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const response = await listSessions(SESSIONS_PAGE, page * SESSIONS_PAGE);
    collected.push(...response.items);
    const last = response.items.at(-1);
    if (!last || last.session_date < from || collected.length >= response.total) break;
  }
  return collected;
}

async function allWorkouts(): Promise<WorkoutOut[]> {
  const collected: WorkoutOut[] = [];
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const response = await listWorkouts("all", WORKOUTS_PAGE, page * WORKOUTS_PAGE);
    collected.push(...response.items.map((item) => item.workout));
    if (response.items.length === 0 || collected.length >= response.total) break;
  }
  return collected;
}

/** The candidates for a workout dated `localDate`. */
export async function loadLinkCandidates(localDate: string): Promise<SessionSummary[]> {
  const [sessions, workouts] = await Promise.all([sessionsFrom(candidateWindow(localDate).from), allWorkouts()]);
  return pickCandidates(sessions, linkedSessionIds(workouts), localDate);
}
