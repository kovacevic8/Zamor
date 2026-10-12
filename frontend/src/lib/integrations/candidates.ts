/**
 * Sessions an imported workout can be linked to by hand (Phase 6 review: "Link to a different
 * session"). One `GET /sessions?from=<day-1>&to=<day+1>&limit=100` (hardening H2) gives the
 * window; sessions with `wearable_linked` (already linked to, or created from, an imported
 * workout) are skipped (`409 session_already_linked` otherwise; the screen still shows that
 * error if it happens).
 */
import { listSessions } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { addDays } from "@/lib/load/week";

/** Days either side of the workout's local date. */
export const CANDIDATE_WINDOW_DAYS = 1;
/** The API's largest page; three days of sessions fit in it with room to spare. */
export const CANDIDATE_LIMIT = 100;

/** The date window (inclusive) around a workout's local date. */
export function candidateWindow(localDate: string): { from: string; to: string } {
  return { from: addDays(localDate, -CANDIDATE_WINDOW_DAYS), to: addDays(localDate, CANDIDATE_WINDOW_DAYS) };
}

function dayDistance(a: string, b: string): number {
  return Math.abs(Date.parse(`${a}T00:00:00Z`) - Date.parse(`${b}T00:00:00Z`)) / 86_400_000;
}

/**
 * Sessions within the window that no workout is linked to, closest day first (the same day,
 * then the day before, then the day after), newest logged first within a day.
 */
export function pickCandidates(sessions: readonly SessionSummary[], localDate: string): SessionSummary[] {
  const { from, to } = candidateWindow(localDate);
  return sessions
    .filter((session) => session.session_date >= from && session.session_date <= to && !session.wearable_linked)
    .sort((a, b) => {
      const distance = dayDistance(a.session_date, localDate) - dayDistance(b.session_date, localDate);
      if (distance !== 0) return distance;
      if (a.session_date !== b.session_date) return a.session_date < b.session_date ? -1 : 1;
      return b.created_at.localeCompare(a.created_at);
    });
}

/** The candidates for a workout dated `localDate`. */
export async function loadLinkCandidates(localDate: string): Promise<SessionSummary[]> {
  const response = await listSessions(CANDIDATE_LIMIT, 0, candidateWindow(localDate));
  return pickCandidates(response.items, localDate);
}
