"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { isApiError } from "@/lib/api/client";
import { me } from "@/lib/api/endpoints";
import type { AthleteOut, Handedness, Sport, SportCapabilities, UserOut } from "@/lib/api/types";
import { ALL_CAPABILITIES, NO_CAPABILITIES } from "@/lib/sport/capabilities";
import { athleteSports } from "@/lib/sport/examples";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export type AthleteState =
  | { status: "loading"; athlete: null; user: null }
  | { status: "ready"; athlete: AthleteOut; user: UserOut }
  | { status: "error"; athlete: null; user: null; message: string };

type AthleteContextValue = AthleteState & { refresh: () => void };

const AthleteContext = createContext<AthleteContextValue | null>(null);

/**
 * Loads `GET /auth/me` once for the signed-in shell and shares the athlete profile and the
 * account (`user`: email and, from launch final, `email_verified`).
 */
export function AthleteProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AthleteState>({ status: "loading", athlete: null, user: null });
  const [attempt, setAttempt] = useState(0);
  const redirectIfUnauthorized = useUnauthorizedRedirect();

  useEffect(() => {
    let cancelled = false;
    me()
      .then((response) => {
        if (!cancelled) setState({ status: "ready", athlete: response.athlete, user: response.user });
      })
      .catch((error: unknown) => {
        if (cancelled || redirectIfUnauthorized(error)) return;
        const message = isApiError(error) ? error.message : "Couldn't load your profile.";
        setState({ status: "error", athlete: null, user: null, message });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt, redirectIfUnauthorized]);

  const refresh = useCallback(() => setAttempt((n) => n + 1), []);

  return (
    <AthleteContext.Provider value={{ ...state, refresh }}>{children}</AthleteContext.Provider>
  );
}

export function useAthlete(): AthleteContextValue {
  const value = useContext(AthleteContext);
  if (!value) {
    throw new Error("useAthlete must be used inside <AthleteProvider>");
  }
  return value;
}

/** The signed-in athlete when ready, else null (also outside the provider, e.g. in unit tests). */
export function useOptionalAthlete(): AthleteOut | null {
  return useContext(AthleteContext)?.athlete ?? null;
}

/** The signed-in account (email, `email_verified`) when ready, else null (also outside the provider). */
export function useOptionalUser(): UserOut | null {
  return useContext(AthleteContext)?.user ?? null;
}

/** Re-fetches `GET /auth/me` (e.g. after the dominant hand changed); a no-op outside the provider. */
export function useRefreshAthlete(): () => void {
  const refresh = useContext(AthleteContext)?.refresh;
  return refresh ?? noop;
}

function noop(): void {}

/**
 * The athlete's dominant hand: `"left"` / `"right"`, `null` when not set, `undefined` while the
 * profile is loading or outside the provider (callers then show nothing rather than a prompt).
 */
export function useAthleteHandedness(): Handedness | null | undefined {
  const value = useContext(AthleteContext);
  if (!value || value.status !== "ready") return undefined;
  return value.athlete.handedness;
}

/**
 * Phase 7 (docs/API.md "Sport capabilities"): which sport-specific screens, panels and prompts
 * apply to the signed-in athlete. Inside the shell the API's flags decide, and nothing is on
 * until the profile has loaded (`NO_CAPABILITIES`), so a non-tennis athlete never sees a tennis
 * panel flash in. Outside the provider (no athlete to gate on: component tests, previews) every
 * flag is on, which is the pre-Phase 7 behaviour. Never gate on `primary_sport` instead.
 */
export function useAthleteCapabilities(): SportCapabilities {
  const value = useContext(AthleteContext);
  if (!value) return ALL_CAPABILITIES;
  return value.status === "ready" ? value.athlete.capabilities : NO_CAPABILITIES;
}

/**
 * The signed-in athlete's sports, main sport first (`FALLBACK_SPORTS` while loading or outside
 * the provider), for sport-matched examples in the Today prompt.
 */
export function useAthleteSports(): readonly Sport[] {
  return athleteSports(useContext(AthleteContext)?.athlete);
}
