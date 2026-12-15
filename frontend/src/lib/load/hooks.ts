"use client";

/**
 * Data hooks for the load screens, on the typed endpoints in `@/lib/api/endpoints`. Each
 * returns `{ data, loading, error, reload }`. The unit tests mock the endpoints module with
 * `src/test/fixtureEndpoints.ts`, which answers from `src/test/loadFixtures.ts`.
 *
 * A 401 from the API redirects to /login (`useUnauthorizedRedirect`) instead of surfacing as an
 * error, matching the Phase 1 screens.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { isApiError } from "@/lib/api/client";
import { describeRecomputeNote } from "@/lib/load/format";
import { addDays } from "@/lib/load/week";
import { getSessionLoad, getWeeklyLoad, listKbActivities, recomputeLoad } from "@/lib/api/endpoints";
import type { KBActivitiesResponse, SessionLoadExplanation, WeeklySummary } from "@/lib/api/types";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export type AsyncState<T> = {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
};

export const LOAD_FETCH_ERROR = "Couldn't fetch your estimates. Please try again.";

function messageFrom(error: unknown, fallback: string): string {
  return isApiError(error) ? error.message : fallback;
}

type Settled<T> = {
  key: string;
  attempt: number;
  data: T | null;
  error: string | null;
};

/**
 * Runs `fetcher` whenever `key` changes (or `reload` is called). A null `key` means "nothing
 * to fetch yet" (for example the week start has not been resolved on the client).
 * `loading` is derived: true until the request for the current key and attempt has settled.
 */
export function useLoadRequest<T>(
  key: string | null,
  fetcher: (key: string) => Promise<T>,
  fallbackMessage: string = LOAD_FETCH_ERROR,
): AsyncState<T> {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [settled, setSettled] = useState<Settled<T> | null>(null);
  const [attempt, setAttempt] = useState(0);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  }, [fetcher]);

  useEffect(() => {
    if (key === null) return;
    let cancelled = false;
    fetcherRef
      .current(key)
      .then((result) => {
        if (!cancelled) setSettled({ key, attempt, data: result, error: null });
      })
      .catch((cause: unknown) => {
        if (cancelled || redirectIfUnauthorized(cause)) return;
        setSettled({ key, attempt, data: null, error: messageFrom(cause, fallbackMessage) });
      });
    return () => {
      cancelled = true;
    };
  }, [key, attempt, fallbackMessage, redirectIfUnauthorized]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  const current = settled !== null && settled.key === key && settled.attempt === attempt;
  return {
    data: settled !== null && settled.key === key ? settled.data : null,
    loading: key !== null && !current,
    error: current ? settled.error : null,
    reload,
  };
}

const fetchWeekly = (start: string) => getWeeklyLoad(start);
const fetchSession = (sessionId: string) => getSessionLoad(sessionId);
const fetchKb = () => listKbActivities();

/** `GET /load/weekly?start=` for the week starting `start` (null = not resolved yet). */
export function useWeeklyLoad(start: string | null): AsyncState<WeeklySummary> {
  return useLoadRequest(start, fetchWeekly);
}

/** One of the four weeks behind the region history and the 4-weeks heatmap. */
export type WeekSlot = {
  start: string;
  data: WeeklySummary | null;
  loading: boolean;
  error: string | null;
};

export type RegionHistory = {
  /** Oldest first; empty until `start` is known. */
  weeks: WeekSlot[];
  loading: boolean;
  /** How many of the four weeks failed to load. */
  failed: number;
  /** Fetches the failed weeks again. */
  retry: () => void;
};

const NO_HISTORY: RegionHistory = { weeks: [], loading: false, failed: 0, retry: () => undefined };

/**
 * The four weekly summaries ending with the shown week, for the "Last 28 days" bars and the
 * 4-weeks heatmap (docs/DESIGN.md sections 5 and 6). The shown week is passed in by the screen,
 * which already holds it; the three older weeks are fetched here, and only while `start` is
 * non-null (the screens pass null until the card is shown). The "vs last week" deltas come from
 * the engine (`RegionSummary.change_vs_previous_week_pct`), so no screen fetches the previous
 * week for them.
 * A failed week never blocks the others: the card renders what loaded plus a notice.
 */
export function useRegionHistory(
  start: string | null,
  known: { current: AsyncState<WeeklySummary> },
): RegionHistory {
  const oneBack = useLoadRequest(start === null ? null : addDays(start, -7), fetchWeekly);
  const twoBack = useLoadRequest(start === null ? null : addDays(start, -14), fetchWeekly);
  const threeBack = useLoadRequest(start === null ? null : addDays(start, -21), fetchWeekly);
  if (start === null) return NO_HISTORY;
  const states: Array<[string, AsyncState<WeeklySummary>]> = [
    [addDays(start, -21), threeBack],
    [addDays(start, -14), twoBack],
    [addDays(start, -7), oneBack],
    [start, known.current],
  ];
  const weeks = states.map(([weekStart, state]) => ({
    start: weekStart,
    data: state.data,
    loading: state.loading,
    error: state.error,
  }));
  return {
    weeks,
    loading: weeks.some((week) => week.loading),
    failed: weeks.filter((week) => week.error !== null).length,
    retry: () => {
      for (const [, state] of states) if (state.error !== null) state.reload();
    },
  };
}

/** `GET /load/sessions/{id}`: the explanation of one session's estimate. */
export function useSessionLoad(sessionId: string | null): AsyncState<SessionLoadExplanation> {
  return useLoadRequest(sessionId, fetchSession, "Couldn't fetch the estimate for this session.");
}

/** `GET /kb/activities` for the "help us understand this drill" picker. */
export function useKbActivities(): AsyncState<KBActivitiesResponse> {
  return useLoadRequest("kb", fetchKb, "Couldn't fetch the list of activities.");
}

export const RECOMPUTE_ERROR = "Couldn't refresh the estimates. Please try again.";

/** `POST /load/recompute` for the stale estimates, then `onDone` (usually the week's `reload`). */
export function useRecompute(onDone: () => void): {
  recomputing: boolean;
  error: string | null;
  /** What the last Recompute did about AI estimates (`describeRecomputeNote`); null when nothing. */
  note: string | null;
  recompute: () => void;
} {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [recomputing, setRecomputing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const recompute = useCallback(() => {
    setRecomputing(true);
    setError(null);
    setNote(null);
    recomputeLoad(false)
      .then((response) => {
        setNote(describeRecomputeNote(response));
        setRecomputing(false);
        onDone();
      })
      .catch((cause: unknown) => {
        if (redirectIfUnauthorized(cause)) return;
        setError(messageFrom(cause, RECOMPUTE_ERROR));
        setRecomputing(false);
      });
  }, [onDone, redirectIfUnauthorized]);

  return { recomputing, error, note, recompute };
}
