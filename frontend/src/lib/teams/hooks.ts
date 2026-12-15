"use client";

/**
 * Data hooks for the Phase 7b team screens, on the typed endpoints, with the usual
 * `{ data, loading, error, reload }` shape. A `404` from a team read is the API's single "not
 * yours to see" answer; `useTeam` turns it into `null` data so the screen shows its calm
 * "nothing to show" state.
 */
import { useEffect } from "react";
import { isApiError } from "@/lib/api/client";
import {
  getTeam,
  getTransitionReport,
  listMembershipInvitations,
  listMemberships,
  listOrganizations,
  listSeasons,
  listTeamInvitations,
  listTeamMembers,
  listTeams,
  listTransitionReports,
} from "@/lib/api/endpoints";
import type {
  MembershipInvitationListResponse,
  MembershipInvitationSentListResponse,
  MembershipListResponse,
  OrganizationListResponse,
  SeasonListResponse,
  TeamListResponse,
  TeamOut,
  TeamRole,
  TeamRosterResponse,
  TransitionReportListResponse,
  TransitionReportOut,
} from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { REPORT_FETCH_ERROR, TEAMS_FETCH_ERROR, TEAM_FETCH_ERROR } from "./copy";

/** Turns the API's `404` into `null` (not visible to the caller); other errors still throw. */
async function nullOn404<T>(request: Promise<T>): Promise<T | null> {
  try {
    return await request;
  } catch (cause: unknown) {
    if (isApiError(cause) && cause.status === 404) return null;
    throw cause;
  }
}

const fetchTeams = () => listTeams();
const fetchOrganizations = () => listOrganizations();
const fetchMemberships = () => listMemberships();
const fetchInvitations = () => listMembershipInvitations();
const fetchReports = () => listTransitionReports();
const fetchTeam = (id: string) => nullOn404(getTeam(id));
const fetchRoster = (id: string) => nullOn404(listTeamMembers(id));
const fetchSeasons = (id: string) => nullOn404(listSeasons(id));
const fetchSent = (id: string) => nullOn404(listTeamInvitations(id));
const fetchReport = (id: string) => nullOn404(getTransitionReport(id));

/** `key` null = not now (for example a minor, for whom every team endpoint is `403 adults_only`). */
export function useTeams(enabled = true): AsyncState<TeamListResponse> {
  return useLoadRequest(enabled ? "teams" : null, fetchTeams, TEAMS_FETCH_ERROR);
}

export function useOrganizations(enabled = true): AsyncState<OrganizationListResponse> {
  return useLoadRequest(enabled ? "organizations" : null, fetchOrganizations, TEAMS_FETCH_ERROR);
}

export function useMemberships(enabled = true): AsyncState<MembershipListResponse> {
  return useLoadRequest(enabled ? "memberships" : null, fetchMemberships, TEAMS_FETCH_ERROR);
}

export function useMembershipInvitations(enabled = true): AsyncState<MembershipInvitationListResponse> {
  return useLoadRequest(enabled ? "membership-invitations" : null, fetchInvitations, TEAMS_FETCH_ERROR);
}

export function useTransitionReports(enabled = true): AsyncState<TransitionReportListResponse> {
  return useLoadRequest(enabled ? "transition-reports" : null, fetchReports, REPORT_FETCH_ERROR);
}

export function useTeam(teamId: string | null): AsyncState<TeamOut | null> {
  return useLoadRequest(teamId, fetchTeam, TEAM_FETCH_ERROR);
}

export function useRoster(teamId: string | null): AsyncState<TeamRosterResponse | null> {
  return useLoadRequest(teamId, fetchRoster, TEAM_FETCH_ERROR);
}

export function useSeasons(teamId: string | null): AsyncState<SeasonListResponse | null> {
  return useLoadRequest(teamId, fetchSeasons, TEAM_FETCH_ERROR);
}

export function useSentInvitations(teamId: string | null): AsyncState<MembershipInvitationSentListResponse | null> {
  return useLoadRequest(teamId, fetchSent, TEAM_FETCH_ERROR);
}

export function useTransitionReport(membershipId: string | null): AsyncState<TransitionReportOut | null> {
  return useLoadRequest(membershipId, fetchReport, REPORT_FETCH_ERROR);
}

// --- What the caller may do (a hint for the UI; the API decides and answers 404 otherwise) -----

/** Roles an inviter may invite (docs/API.md `INVITABLE_BY`, P7-D7). */
export function invitableRoles(myRole: TeamRole | null): TeamRole[] {
  if (myRole === "org_admin" || myRole === "team_manager") {
    return ["athlete", "coach", "s_and_c", "physio", "athletic_trainer", "clinician", "nutritionist", "sport_psychologist", "team_manager"];
  }
  if (myRole === "coach") return ["athlete"];
  return [];
}

export function isActive(team: Pick<TeamOut, "my_status" | "my_role">): boolean {
  // An admin of the organization sees every team; their organization-wide membership is active.
  return team.my_status === "active" || (team.my_role === "org_admin" && team.my_status === null);
}

/** Admins and managers run the team: seasons, pausing and removing members (never their own). */
export function managesTeam(team: Pick<TeamOut, "my_status" | "my_role">): boolean {
  return isActive(team) && (team.my_role === "org_admin" || team.my_role === "team_manager");
}

/** Sees the "invitations waiting" list: admins, managers and coaches (their own). */
export function seesSentInvitations(team: Pick<TeamOut, "my_status" | "my_role">): boolean {
  return isActive(team) && invitableRoles(team.my_role).length > 0;
}

/** Seasons are listed to active members and admins (a paused member gets `404`). */
export function seesSeasons(team: Pick<TeamOut, "my_status" | "my_role">): boolean {
  return isActive(team);
}

// --- Keeping the team switcher in step ---------------------------------------------------------

const TEAMS_CHANGED_EVENT = "zamor:teams-changed";

/** Call after joining, creating or leaving a team, so the header's switcher fetches again. */
export function notifyTeamsChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(TEAMS_CHANGED_EVENT));
}

/** Runs `reload` whenever `notifyTeamsChanged()` is called. */
export function useTeamsChanged(reload: () => void): void {
  useEffect(() => {
    window.addEventListener(TEAMS_CHANGED_EVENT, reload);
    return () => window.removeEventListener(TEAMS_CHANGED_EVENT, reload);
  }, [reload]);
}
