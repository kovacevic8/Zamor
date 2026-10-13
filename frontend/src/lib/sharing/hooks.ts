"use client";

/**
 * Data hooks for the Phase 5 sharing screens, on the typed endpoints (`@/lib/api/endpoints`),
 * with the same `{ data, loading, error, reload }` shape as every other screen. Shared reads
 * (grantee side) turn the API's single denial, `404 not_found`, into `{ notShared: true }` so the
 * screen can show its calm "nothing to show" state instead of an error.
 */
import { isApiError } from "@/lib/api/client";
import {
  getAccessLog,
  getSharedMatches,
  getSharedSessions,
  getSharedSoreness,
  getSharedWeeklyLoad,
  getSharedWellness,
  getSharingSummary,
  listGrants,
  listGuardianLinks,
  listGuardianMinors,
  listInvitations,
  listSharedAthletes,
} from "@/lib/api/endpoints";
import type {
  AccessLogResponse,
  GrantListResponse,
  GuardianLinkListResponse,
  GuardianMinorsResponse,
  InvitationListResponse,
  SharedAthletesResponse,
  SharedMatchListResponse,
  SharedSessionListResponse,
  SharingSummary,
  WeeklySummary,
} from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import type { SorenessRangeResponse, WellnessRangeResponse } from "@/lib/phase3/types";
import {
  GRANTS_FETCH_ERROR,
  GUARDIAN_LINKS_FETCH_ERROR,
  GUARDIAN_MINORS_FETCH_ERROR,
  HISTORY_FETCH_ERROR,
  INVITATIONS_FETCH_ERROR,
  SHARED_FETCH_ERROR,
  SHARED_VIEW_ERROR,
} from "./copy";

export const SUMMARY_FETCH_ERROR = "Couldn't fetch your sharing summary.";
export const ACCESS_LOG_PAGE_SIZE = 50;

const fetchSummary = () => getSharingSummary();
const fetchGrants = () => listGrants();
const fetchGuardianLinks = () => listGuardianLinks();
const fetchGuardianMinors = () => listGuardianMinors();
const fetchSharedAthletes = () => listSharedAthletes();
const fetchAccessLog = (key: string) => getAccessLog(ACCESS_LOG_PAGE_SIZE, Number(key.split(":")[1] ?? 0));

/** `GET /sharing/summary` (`key` null = not now, e.g. inside the provider that already fetched it). */
export function useSharingSummaryRequest(key: string | null): AsyncState<SharingSummary> {
  return useLoadRequest(key, fetchSummary, SUMMARY_FETCH_ERROR);
}

export function useGrants(): AsyncState<GrantListResponse> {
  return useLoadRequest("grants", fetchGrants, GRANTS_FETCH_ERROR);
}

/** Minor side only (`enabled` false for adults: the list is theirs to see only while under 18). */
export function useGuardianLinks(enabled: boolean): AsyncState<GuardianLinkListResponse> {
  return useLoadRequest(enabled ? "guardian-links" : null, fetchGuardianLinks, GUARDIAN_LINKS_FETCH_ERROR);
}

export function useGuardianMinors(): AsyncState<GuardianMinorsResponse> {
  return useLoadRequest("guardian-minors", fetchGuardianMinors, GUARDIAN_MINORS_FETCH_ERROR);
}

export function useSharedAthletes(): AsyncState<SharedAthletesResponse> {
  return useLoadRequest("shared-athletes", fetchSharedAthletes, SHARED_FETCH_ERROR);
}

/** `GET /sharing/invitations`, or `{ gated: true }` while the caller's email is not confirmed (`403 email_not_verified`). */
export type InvitationsResult = { gated: false; data: InvitationListResponse } | { gated: true };

const fetchInvitations = async (): Promise<InvitationsResult> => {
  try {
    return { gated: false, data: await listInvitations() };
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 403 && cause.code === "email_not_verified") return { gated: true };
    throw cause;
  }
};

export function useInvitations(): AsyncState<InvitationsResult> {
  return useLoadRequest("invitations", fetchInvitations, INVITATIONS_FETCH_ERROR);
}

/** One page of the access log at `offset`. */
export function useAccessLog(offset: number): AsyncState<AccessLogResponse> {
  return useLoadRequest(`access-log:${String(offset)}`, fetchAccessLog, HISTORY_FETCH_ERROR);
}

// --- Shared reads (grantee side) -------------------------------------------------------------

export type SharedResult<T> = { notShared: false; data: T } | { notShared: true };

/** A 404 from a shared read is "not shared with you (any more)", never an error to retry. */
async function orNotShared<T>(request: Promise<T>): Promise<SharedResult<T>> {
  try {
    return { notShared: false, data: await request };
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 404) return { notShared: true };
    throw cause;
  }
}

function parts(key: string): string[] {
  return key.split("|");
}

const fetchSharedSessions = (key: string) => orNotShared(getSharedSessions(parts(key)[0] ?? ""));
const fetchSharedLoad = (key: string) => {
  const [id = "", start = ""] = parts(key);
  return orNotShared(getSharedWeeklyLoad(id, start));
};
const fetchSharedWellness = (key: string) => {
  const [id = "", start = "", end = ""] = parts(key);
  return orNotShared(getSharedWellness(id, start, end));
};
const fetchSharedSoreness = (key: string) => {
  const [id = "", start = "", end = ""] = parts(key);
  return orNotShared(getSharedSoreness(id, start, end));
};
const fetchSharedMatches = (key: string) => orNotShared(getSharedMatches(parts(key)[0] ?? ""));

export function useSharedSessions(athleteId: string): AsyncState<SharedResult<SharedSessionListResponse>> {
  return useLoadRequest(athleteId, fetchSharedSessions, SHARED_VIEW_ERROR);
}

export function useSharedWeeklyLoad(athleteId: string, start: string | null): AsyncState<SharedResult<WeeklySummary>> {
  return useLoadRequest(start ? `${athleteId}|${start}` : null, fetchSharedLoad, SHARED_VIEW_ERROR);
}

export function useSharedWellness(athleteId: string, range: { start: string; end: string } | null): AsyncState<SharedResult<WellnessRangeResponse>> {
  return useLoadRequest(range ? `${athleteId}|${range.start}|${range.end}` : null, fetchSharedWellness, SHARED_VIEW_ERROR);
}

export function useSharedSoreness(athleteId: string, range: { start: string; end: string } | null): AsyncState<SharedResult<SorenessRangeResponse>> {
  return useLoadRequest(range ? `${athleteId}|${range.start}|${range.end}` : null, fetchSharedSoreness, SHARED_VIEW_ERROR);
}

export function useSharedMatches(athleteId: string): AsyncState<SharedResult<SharedMatchListResponse>> {
  return useLoadRequest(athleteId, fetchSharedMatches, SHARED_VIEW_ERROR);
}
