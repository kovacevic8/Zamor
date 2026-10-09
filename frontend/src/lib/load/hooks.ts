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
  recompute: () => void;
} {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [recomputing, setRecomputing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const recompute = useCallback(() => {
    setRecomputing(true);
    setError(null);
    recomputeLoad(false)
      .then(() => {
        setRecomputing(false);
        onDone();
      })
      .catch((cause: unknown) => {
        if (redirectIfUnauthorized(cause)) return;
        setError(messageFrom(cause, RECOMPUTE_ERROR));
        setRecomputing(false);
      });
  }, [onDone, redirectIfUnauthorized]);

  return { recomputing, error, recompute };
}
