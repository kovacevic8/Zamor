"use client";

/**
 * Data hooks for the planning screens (`{ data, loading, error, reload }`, as everywhere else).
 * Reads that can be denied (a comparison, a guardian's copy of proposals) turn the API's single
 * denial, 404, into `{ notShared: true }` so the screen shows its calm "nothing to show" state.
 */
import { isApiError } from "@/lib/api/client";
import {
  getCoachDigest,
  getPlanComparison,
  listGroupPlans,
  listGuardianProposals,
  listPlans,
  listProposals,
} from "@/lib/api/endpoints";
import type {
  CoachDigestResponse,
  GroupPlanListResponse,
  GuardianProposalListResponse,
  PlannedSessionListResponse,
  PlannedSessionOut,
  PlannedVsActual,
} from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { addDays } from "@/lib/load/week";
import type { SharedResult } from "@/lib/sharing/hooks";
import {
  DIGEST_FETCH_ERROR,
  GROUPS_FETCH_ERROR,
  GUARDIAN_PROPOSALS_ERROR,
  PLANS_FETCH_ERROR,
  PROPOSALS_FETCH_ERROR,
  PVA_FETCH_ERROR,
} from "./copy";

/** The /plans window: 30 days back to 60 days ahead (the API allows at most 92 days). */
export const PLANS_DAYS_BACK = 30;
export const PLANS_DAYS_AHEAD = 60;
/** How far either side of a session's date its plan is looked for (91 days in all). */
export const SESSION_PLAN_WINDOW_DAYS = 45;

async function orNotShared<T>(request: Promise<T>): Promise<SharedResult<T>> {
  try {
    return { notShared: false, data: await request };
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 404) return { notShared: true };
    throw cause;
  }
}

const fetchProposals = () => listProposals();
const fetchGroups = () => listGroupPlans();
const fetchPlans = (key: string) => {
  const [start = "", end = ""] = key.split("|");
  return listPlans(start, end);
};
const fetchComparison = (key: string) => orNotShared(getPlanComparison(key));
const fetchDigest = (key: string) => getCoachDigest(key);
const fetchGuardianProposals = (key: string) => orNotShared(listGuardianProposals(key));

/** Open proposals to the caller. */
export function useProposals(): AsyncState<PlannedSessionListResponse> {
  return useLoadRequest("proposals", fetchProposals, PROPOSALS_FETCH_ERROR);
}

/** The caller's planned sessions around `today` (null until the device date is known). */
export function usePlans(today: string | null): AsyncState<PlannedSessionListResponse> {
  const key = today ? `${addDays(today, -PLANS_DAYS_BACK)}|${addDays(today, PLANS_DAYS_AHEAD)}` : null;
  return useLoadRequest(key, fetchPlans, PLANS_FETCH_ERROR);
}

/** The plan accepted into session `sessionId` (null when there is none in the window). */
export function useSessionPlan(sessionId: string, sessionDate: string | null): AsyncState<PlannedSessionOut | null> {
  const key = sessionDate
    ? `${addDays(sessionDate, -SESSION_PLAN_WINDOW_DAYS)}|${addDays(sessionDate, SESSION_PLAN_WINDOW_DAYS)}|${sessionId}`
    : null;
  return useLoadRequest(key, fetchSessionPlan, PLANS_FETCH_ERROR);
}

async function fetchSessionPlan(key: string): Promise<PlannedSessionOut | null> {
  const [start = "", end = "", sessionId = ""] = key.split("|");
  const plans = await listPlans(start, end);
  return plans.items.find((plan) => plan.status === "accepted" && plan.accepted_session_id === sessionId) ?? null;
}

/** Planned vs logged for an accepted plan (`id` null = not now). */
export function usePlanComparison(id: string | null): AsyncState<SharedResult<PlannedVsActual>> {
  return useLoadRequest(id, fetchComparison, PVA_FETCH_ERROR);
}

/** Coach: the caller's group proposals. */
export function useGroupPlans(): AsyncState<GroupPlanListResponse> {
  return useLoadRequest("group-plans", fetchGroups, GROUPS_FETCH_ERROR);
}

/** Coach: the weekly overview for the week starting `start`. */
export function useCoachDigest(start: string | null): AsyncState<CoachDigestResponse> {
  return useLoadRequest(start, fetchDigest, DIGEST_FETCH_ERROR);
}

/** Guardian: every proposal sent to a linked minor (`minorId` null = not now, e.g. the link is not active). */
export function useGuardianProposals(minorId: string | null): AsyncState<SharedResult<GuardianProposalListResponse>> {
  return useLoadRequest(minorId, fetchGuardianProposals, GUARDIAN_PROPOSALS_ERROR);
}
