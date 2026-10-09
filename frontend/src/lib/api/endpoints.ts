/**
 * Typed functions for every Phase 1 endpoint (docs/API.md). Each one is a thin call to
 * `apiFetch`; request and response types come from the generated schema (`types.ts`).
 * `POST /api/v1/load/preview` is deliberately absent: the Phase 1 UI shows no load (AC1.11).
 */
import { apiFetch } from "./client";
import type {
  ActivityPatch,
  AuthResponse,
  LoginRequest,
  ParseRequest,
  ParseResponse,
  SessionCreateRequest,
  SessionDetail,
  SessionListResponse,
  SignupRequest,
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

export function deleteSession(id: string): Promise<void> {
  return apiFetch<void>(`/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
}
