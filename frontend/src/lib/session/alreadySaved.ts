/**
 * Hardening H1: one parse run backs at most one session, so a repeated save of the same draft
 * (a double submit, or a retry after the first request did reach the server) answers
 * `409 parse_run_already_used` and stores nothing. The client treats that as "already saved"
 * (docs/API.md, POST /sessions) and looks for the stored session to open it.
 */
import { isApiError } from "@/lib/api/client";
import { getSession, listSessions } from "@/lib/api/endpoints";
import type { SessionCreateRequest } from "@/lib/api/types";
import { addDays } from "@/lib/load/week";

export const PARSE_RUN_ALREADY_USED = "parse_run_already_used";
/** The API's wording, used if a response comes without a message. */
export const ALREADY_SAVED_MESSAGE = "This session has already been saved.";
/** How many of the newest sessions in the window are opened to compare their parse run. */
export const ALREADY_SAVED_LOOKUPS = 5;

export function isAlreadySaved(error: unknown): boolean {
  return isApiError(error) && error.code === PARSE_RUN_ALREADY_USED;
}

/**
 * The id of the stored session behind `request.parse_run_id`, or null when it can't be found
 * (no parse run, nothing in the window, or a request failed). Looks at the request's date (or
 * the days around `today` when the date was left to the server, whose timezone may differ),
 * newest logged first. Never throws.
 */
export async function findSavedSession(request: SessionCreateRequest, today: string): Promise<string | null> {
  const parseRunId = request.parse_run_id;
  if (!parseRunId) return null;
  const date = request.session.session_date;
  const range = date ? { from: date, to: date } : { from: addDays(today, -1), to: addDays(today, 1) };
  try {
    const page = await listSessions(ALREADY_SAVED_LOOKUPS * 4, 0, range);
    const newest = [...page.items].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, ALREADY_SAVED_LOOKUPS);
    for (const summary of newest) {
      const detail = await getSession(summary.id);
      if (detail.parse_run_id === parseRunId) return detail.id;
    }
  } catch {
    return null;
  }
  return null;
}
