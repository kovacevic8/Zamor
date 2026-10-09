/**
 * Typed functions for every endpoint the UI calls (docs/API.md). Each one is a thin call to
 * `apiFetch`; request and response types come from the generated schema (`types.ts`).
 * `POST /api/v1/load/preview` is deliberately absent: it is a stateless tool for tests, and the
 * UI only ever shows stored estimates.
 */
import { apiFetch } from "./client";
import type {
  ActivityPatch,
  AuthResponse,
  KBActivitiesResponse,
  LoginRequest,
  ParseRequest,
  ParseResponse,
  RecomputeResponse,
  SessionCreateRequest,
  SessionDetail,
  SessionListResponse,
  SessionLoadExplanation,
  SessionPatch,
  SignupRequest,
  WeeklySummary,
} from "./types";

export const DEFAULT_PAGE_SIZE = 20;

export function signup(body: SignupRequest): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/signup", { method: "POST", body });
}

export function login(body: LoginRequest): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/login", { method: "POST", body });
}

/** Clears the auth cookie. Idempotent on the server (204 even when not logged in). */
export function logout(): Promise<void> {
  return apiFetch<void>("/auth/logout", { method: "POST" });
}

export function me(): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/me");
}

/** Turns free text into a draft. Saves nothing except a parse run. */
export function parseSession(body: ParseRequest): Promise<ParseResponse> {
  return apiFetch<ParseResponse>("/sessions/parse", { method: "POST", body });
}

export function createSession(body: SessionCreateRequest): Promise<SessionDetail> {
  return apiFetch<SessionDetail>("/sessions", { method: "POST", body });
}

export function listSessions(
  limit: number = DEFAULT_PAGE_SIZE,
  offset: number = 0,
): Promise<SessionListResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiFetch<SessionListResponse>(`/sessions?${query.toString()}`);
}

export function getSession(id: string): Promise<SessionDetail> {
  return apiFetch<SessionDetail>(`/sessions/${encodeURIComponent(id)}`);
}

/** Corrects one activity; only the keys present in `patch` are applied (explicit null clears). */
export function patchActivity(
  id: string,
  position: number,
  patch: ActivityPatch,
): Promise<SessionDetail> {
  return apiFetch<SessionDetail>(
    `/sessions/${encodeURIComponent(id)}/activities/${String(position)}`,
    { method: "PATCH", body: patch },
  );
}

/**
 * Corrects the session-level fields (`session_rpe`, `duration_min`, `surface`, `notes`); only
 * the keys present in `patch` are applied, an explicit null clears. Records one correction per
 * changed field and recomputes the session's estimate.
 */
export function patchSession(id: string, patch: SessionPatch): Promise<SessionDetail> {
  return apiFetch<SessionDetail>(`/sessions/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: patch,
  });
}

export function deleteSession(id: string): Promise<void> {
  return apiFetch<void>(`/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
}

// --- Load intelligence (Phase 2) -------------------------------------------------------------

/** The week starting `start` (`YYYY-MM-DD`, required by the API): totals, regions, sessions, unmapped. */
export function getWeeklyLoad(start: string): Promise<WeeklySummary> {
  const query = new URLSearchParams({ start });
  return apiFetch<WeeklySummary>(`/load/weekly?${query.toString()}`);
}

/** "How was this calculated?" for one session: the stored estimate plus one row per activity. */
export function getSessionLoad(id: string): Promise<SessionLoadExplanation> {
  return apiFetch<SessionLoadExplanation>(`/load/sessions/${encodeURIComponent(id)}`);
}

/** Recomputes the athlete's stale estimates (`force` recomputes every session). */
export function recomputeLoad(force: boolean = false): Promise<RecomputeResponse> {
  const query = new URLSearchParams({ force: String(force) });
  return apiFetch<RecomputeResponse>(`/load/recompute?${query.toString()}`, { method: "POST" });
}

/** The knowledge-base activities for the "help us understand this drill" picker. */
export function listKbActivities(): Promise<KBActivitiesResponse> {
  return apiFetch<KBActivitiesResponse>("/kb/activities");
}
