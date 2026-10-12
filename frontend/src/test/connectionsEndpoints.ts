/**
 * Stateful stand-ins for the provider connection endpoints (docs/API.md "Connections"),
 * re-exported by `fixtureEndpoints.ts` and reset by its `resetFixtureState()`.
 *
 * Seeded like a server with WHOOP configured and Garmin not: WHOOP `not_connected`, Garmin
 * `enabled: false`. `setFixtureConnection(provider, change)` puts a provider in any state.
 * `startConnection` answers a consent URL (`FIXTURE_AUTHORIZE_URL`) or 409 `provider_disabled`;
 * `queueConnectionError(fn, status, code)` makes the next call of one function fail. Sync moves
 * `last_sync_at` to `FIXTURE_SYNC_AT` and answers `FIXTURE_SYNC_COUNTS` (Garmin, a push model,
 * answers zero counts and keeps `last_sync_at`: its data arrives later as notifications); `disconnectConnection`
 * resets the provider to `not_connected` (204, idempotent).
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { ConnectionOut, ConnectionStartResponse, ConnectionSyncResponse, ConnectionsResponse, ImportCounts, Provider } from "@/lib/api/types";

export const FIXTURE_AUTHORIZE_URL = "https://provider.example/oauth/authorize?state=fixture";
export const FIXTURE_CONNECTED_AT = "2026-10-01T09:00:00Z";
export const FIXTURE_LAST_SYNC_AT = "2026-10-11T08:15:00Z";
export const FIXTURE_SYNC_AT = "2026-10-11T10:30:00Z";
export const FIXTURE_SYNC_COUNTS: ImportCounts = { workouts_new: 2, workouts_existing: 1, recovery_days: 3, recovery_existing: 0, skipped: 0 };

const ZERO_COUNTS: ImportCounts = { workouts_new: 0, workouts_existing: 0, recovery_days: 0, recovery_existing: 0, skipped: 0 };

function notConnected(provider: Provider, enabled: boolean): ConnectionOut {
  return { provider, enabled, status: "not_connected", connected_at: null, last_sync_at: null, last_error_code: null };
}

function seeded(): Record<Provider, ConnectionOut> {
  return { whoop: notConnected("whoop", true), garmin: notConnected("garmin", false) };
}

let connections = seeded();
/** `GET /connections` `backfill_days` (the server's default is 30). */
let backfillDays = 30;
/** The next WHOOP sync answers `complete: false` (the time budget ran out mid-window). */
let syncIncomplete = false;

export function setFixtureSyncIncomplete(): void {
  syncIncomplete = true;
}
type Queued = { status: number; code: string; retryAfter?: number };
const queued = new Map<string, Queued>();

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

/** The API's message for the codes the fixtures answer (the screens show their own words). */
const MESSAGES: Record<string, string> = {
  provider_disabled: "This provider is not available.",
  not_connected: "This provider is not connected.",
  reconnect_required: "Connect this provider again.",
  rate_limited: "Too many requests. Please try again later.",
  provider_unavailable: "The provider is not answering. Please try again later.",
};

function fail(status: number, code: string, retryAfter?: number): Promise<never> {
  return Promise.reject(new ApiError({ status, code, message: MESSAGES[code] ?? "Something went wrong. Please try again.", retryAfter }));
}

function takeQueued(name: string): Queued | undefined {
  const next = queued.get(name);
  queued.delete(name);
  return next;
}

/** A connected provider as the API reports it after a successful connect and backfill. */
export function activeConnection(provider: Provider, change: Partial<ConnectionOut> = {}): ConnectionOut {
  return {
    provider,
    enabled: true,
    status: "active",
    connected_at: FIXTURE_CONNECTED_AT,
    last_sync_at: FIXTURE_LAST_SYNC_AT,
    last_error_code: null,
    ...change,
  };
}

export function setFixtureConnection(provider: Provider, change: Partial<ConnectionOut>): void {
  connections = { ...connections, [provider]: { ...connections[provider], ...change, provider } };
}

export function setFixtureBackfillDays(days: number): void {
  backfillDays = days;
}

export function fixtureConnection(provider: Provider): ConnectionOut {
  return { ...connections[provider] };
}

/** The next call of `fn` ("list", "start", "sync", "disconnect") fails with this status and code. */
export function queueConnectionError(fn: "list" | "start" | "sync" | "disconnect", status: number, code: string, retryAfter?: number): void {
  queued.set(fn, { status, code, retryAfter });
}

export const listConnections = vi.fn((): Promise<ConnectionsResponse> => {
  const error = takeQueued("list");
  if (error) return fail(error.status, error.code, error.retryAfter);
  return settle({ providers: [{ ...connections.whoop }, { ...connections.garmin }], backfill_days: backfillDays });
});

export const startConnection = vi.fn((provider: Provider, returnTo?: string): Promise<ConnectionStartResponse> => {
  void returnTo;
  const error = takeQueued("start");
  if (error) return fail(error.status, error.code, error.retryAfter);
  if (!connections[provider].enabled) return fail(409, "provider_disabled");
  return settle({ authorize_url: FIXTURE_AUTHORIZE_URL });
});

export const syncConnection = vi.fn((provider: Provider): Promise<ConnectionSyncResponse> => {
  const error = takeQueued("sync");
  if (error) return fail(error.status, error.code, error.retryAfter);
  const current = connections[provider];
  if (!current.enabled) return fail(409, "provider_disabled");
  if (current.status === "not_connected") return fail(409, "not_connected");
  if (current.status === "error" || current.status === "revoked") return fail(409, "reconnect_required");
  if (provider === "garmin") {
    connections = { ...connections, garmin: { ...current, last_error_code: null } };
    return settle({ connection: { ...connections.garmin }, counts: { ...ZERO_COUNTS }, complete: true });
  }
  connections = { ...connections, [provider]: { ...current, last_sync_at: FIXTURE_SYNC_AT, last_error_code: null } };
  const complete = !syncIncomplete;
  syncIncomplete = false;
  return settle({ connection: { ...connections[provider] }, counts: { ...FIXTURE_SYNC_COUNTS }, complete });
});

export const disconnectConnection = vi.fn((provider: Provider, deleteData: boolean): Promise<void> => {
  void deleteData;
  const error = takeQueued("disconnect");
  if (error) return fail(error.status, error.code, error.retryAfter);
  connections = { ...connections, [provider]: notConnected(provider, connections[provider].enabled) };
  return settle(undefined);
});

export const CONNECTION_FIXTURE_FNS = [listConnections, startConnection, syncConnection, disconnectConnection] as const;

export function resetConnectionsFixtureState(): void {
  connections = seeded();
  backfillDays = 30;
  syncIncomplete = false;
  queued.clear();
  for (const fn of CONNECTION_FIXTURE_FNS) fn.mockClear();
}
