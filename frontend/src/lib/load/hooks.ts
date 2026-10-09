"use client";

/**
 * Data hooks for the load screens. Each returns `{ data, loading, error, reload }`; the shape is
 * stable so T4b only swaps `loadClient` (see `client.ts`) for the API-backed implementation.
 *
 * A 401 from the API redirects to /login (`useUnauthorizedRedirect`) instead of surfacing as an
 * error, matching the Phase 1 screens.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { isApiError } from "@/lib/api/client";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { loadClient, type LoadClient } from "./client";
import type { KBActivitiesResponse, SessionLoadExplanation, WeeklyLoadResponse } from "./types";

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
  fetcher: (client: LoadClient, key: string) => Promise<T>,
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
      .current(loadClient, key)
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

const fetchWeekly = (client: LoadClient, start: string) => client.getWeeklyLoad(start);
const fetchSession = (client: LoadClient, sessionId: string) => client.getSessionLoad(sessionId);
const fetchKb = (client: LoadClient) => client.listKbActivities();

/** `GET /load/weekly?start=` for the week starting `start` (null = not resolved yet). */
export function useWeeklyLoad(start: string | null): AsyncState<WeeklyLoadResponse> {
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
    loadClient
      .recompute()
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
