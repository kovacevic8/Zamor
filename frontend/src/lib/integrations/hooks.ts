"use client";

/**
 * Data hooks for the Phase 6 screens (imports, reconciliation, recovery, analyses, Ask Zamor) on
 * the typed endpoints, through the shared `useLoadRequest` (`{ data, loading, error, reload }`,
 * a 401 redirects to /login). Unit tests mock the endpoints with `src/test/fixtureEndpoints.ts`.
 */
import { getAssociations, getCoachQAStatus, getRecovery, listConnections, listWorkouts } from "@/lib/api/endpoints";
import type { AssociationsResponse, CoachQAStatus, ConnectionsResponse, RecoveryResponse, WorkoutListResponse, WorkoutStatusFilter } from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { INSIGHTS_FETCH_ERROR } from "@/lib/insights/copy";
import { RECOVERY_FETCH_ERROR } from "@/lib/recovery/copy";
import { STATUS_FETCH_ERROR } from "@/lib/ask/copy";
import type { SessionSummary } from "@/lib/api/types";
import { loadLinkCandidates } from "./candidates";
import { CANDIDATES_FETCH_ERROR, CONNECTIONS_FETCH_ERROR, WORKOUTS_FETCH_ERROR } from "./copy";

const fetchWorkouts = (key: string) => {
  const [status = "unreviewed", limit = "50"] = key.split(":");
  return listWorkouts(status as WorkoutStatusFilter, Number(limit), 0);
};
const fetchCandidates = (key: string) => loadLinkCandidates(key.split(":")[1] ?? "");
const fetchRecovery = () => getRecovery();
const fetchAssociations = () => getAssociations();
const fetchCoachStatus = () => getCoachQAStatus();
const fetchConnections = () => listConnections();

/** `GET /imports/workouts?status=&limit=` (first page). `null` status fetches nothing. */
export function useWorkouts(status: WorkoutStatusFilter | null, limit: number = 50): AsyncState<WorkoutListResponse> {
  return useLoadRequest(status === null ? null : `${status}:${String(limit)}`, fetchWorkouts, WORKOUTS_FETCH_ERROR);
}

/** Sessions a workout dated `localDate` can be linked to by hand; `null` fetches nothing. */
export function useLinkCandidates(localDate: string | null): AsyncState<SessionSummary[]> {
  return useLoadRequest(localDate === null ? null : `candidates:${localDate}`, fetchCandidates, CANDIDATES_FETCH_ERROR);
}

/** `GET /recovery`. */
export function useRecovery(): AsyncState<RecoveryResponse> {
  return useLoadRequest("recovery", fetchRecovery, RECOVERY_FETCH_ERROR);
}

/** `GET /insights/associations`. */
export function useAssociations(): AsyncState<AssociationsResponse> {
  return useLoadRequest("associations", fetchAssociations, INSIGHTS_FETCH_ERROR);
}

/** `GET /coach-qa/status`. */
export function useCoachQAStatus(): AsyncState<CoachQAStatus> {
  return useLoadRequest("coach-qa-status", fetchCoachStatus, STATUS_FETCH_ERROR);
}

/** `GET /connections`: every known provider with `enabled` and the connection status. */
export function useConnections(): AsyncState<ConnectionsResponse> {
  return useLoadRequest("connections", fetchConnections, CONNECTIONS_FETCH_ERROR);
}
