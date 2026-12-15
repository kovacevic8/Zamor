/**
 * The pre-tournament brief (docs/API.md "Tournaments and brief"; Phase 4 decision 4) as plain
 * facts: counts, the estimated session-RPE load, minutes per surface, the previous tournament.
 * No advice, no AI text, no judgement of any number.
 */
import type { BriefWindow, PreviousTournament, ResultCounts, Surface, TournamentBrief } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";
import { MATCH_RESULT_LABELS, SURFACE_LABELS } from "@/lib/labels";
import { formatAu, formatSessionCount } from "@/lib/load/format";
import { dayShort } from "@/lib/load/week";

export function formatMatchCount(count: number): string {
  return count === 1 ? "1 match" : `${String(count)} matches`;
}

/** "Mon 12 Oct – Sun 18 Oct" (one day: "Mon 12 Oct"). */
export function formatDateRange(start: string, end: string): string {
  return start === end ? dayShort(start) : `${dayShort(start)} – ${dayShort(end)}`;
}

/** "Starts in 5 days", "Starts tomorrow", "Starts today", "Started yesterday", "Started 3 days ago". */
export function describeStart(daysUntilStart: number): string {
  if (daysUntilStart > 1) return `Starts in ${String(daysUntilStart)} days`;
  if (daysUntilStart === 1) return "Starts tomorrow";
  if (daysUntilStart === 0) return "Starts today";
  if (daysUntilStart === -1) return "Started yesterday";
  return `Started ${String(-daysUntilStart)} days ago`;
}

/** "Counted up to Sun 11 Oct, the day before the first day." / "... up to today." */
export function describeAsOf(brief: Pick<TournamentBrief, "as_of" | "today">): string {
  return brief.as_of === brief.today
    ? `Counted up to today, ${dayShort(brief.as_of)}.`
    : `Counted up to ${dayShort(brief.as_of)}, the day before the first day.`;
}

/** "Last 7 days: 4 sessions, 1,240 AU, 2 matches" (AC4.3; no "estimated" since Phase 7b, AC7b.13). */
export function describeWindow(label: string, window: BriefWindow): string {
  return `${label}: ${formatSessionCount(window.sessions)}, ${formatAu(window.total_session_rpe_load)}, ${formatMatchCount(window.matches)}`;
}

/** "3 of 4 sessions had a duration and a session RPE." when some had neither; null otherwise. */
export function describeSessionsWithLoad(window: BriefWindow): string | null {
  if (window.sessions === 0 || window.sessions_with_load >= window.sessions) return null;
  return `${String(window.sessions_with_load)} of ${formatSessionCount(window.sessions)} had a duration and a session RPE.`;
}

/** "Last 28 days on clay: 180 min", largest first (then by surface id). */
export function describeSurfaceExposure(exposure: TournamentBrief["surface_exposure_28d"]): string[] {
  return Object.entries(exposure)
    .filter(([, minutes]) => minutes > 0)
    .sort(([a, x], [b, y]) => y - x || a.localeCompare(b))
    .map(([surface, minutes]) => {
      const name = (SURFACE_LABELS as Record<string, string | undefined>)[surface] ?? surface;
      return `Last 28 days on ${name.toLowerCase()}: ${formatDuration(minutes)}`;
    });
}

/** "Matches on clay in the last 28 days: 1"; null when the tournament has no surface. */
export function describeMatchesOnSurface(count: number | null, surface: Surface | null): string | null {
  if (count === null || surface === null) return null;
  return `Matches on ${SURFACE_LABELS[surface].toLowerCase()} in the last 28 days: ${String(count)}`;
}

/** "2 won, 1 lost, 1 walkover" (zero counts left out); "no results" when every count is 0. */
export function describeResults(counts: ResultCounts): string {
  const parts = (Object.keys(MATCH_RESULT_LABELS) as Array<keyof ResultCounts>)
    .filter((key) => counts[key] > 0)
    .map((key) => `${String(counts[key])} ${MATCH_RESULT_LABELS[key].toLowerCase()}`);
  return parts.length > 0 ? parts.join(", ") : "no results";
}

/** "4 matches: 2 won, 1 lost, 1 walkover" / "No matches recorded". */
export function describePreviousTournament(previous: PreviousTournament): string {
  if (previous.matches === 0) return "No matches recorded";
  return `${formatMatchCount(previous.matches)}: ${describeResults(previous.result_summary)}`;
}

export function describeStaleEstimates(count: number): string | null {
  if (count <= 0) return null;
  return count === 1
    ? "1 session in these windows was worked out with an older rule set."
    : `${String(count)} sessions in these windows were worked out with an older rule set.`;
}
