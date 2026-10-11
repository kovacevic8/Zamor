/**
 * Typed functions for every endpoint the UI calls (docs/API.md). Each one is a thin call to
 * `apiFetch`; request and response types come from the generated schema (`types.ts`).
 * `POST /api/v1/load/preview` is deliberately absent: it is a stateless tool for tests, and the
 * UI only ever shows stored estimates.
 */
import { apiFetch, apiFetchFile, type ApiFile } from "./client";
import type {
  AccountDeleteRequest,
  ExportFormat,
  ActivityPatch,
  AuthResponse,
  EquipmentDetail,
  EquipmentEventIn,
  EquipmentEventOut,
  EquipmentIn,
  EquipmentListResponse,
  EquipmentPatch,
  MatchIn,
  MatchOut,
  MatchPatch,
  ProfilePatch,
  TournamentDetail,
  TournamentIn,
  TournamentListResponse,
  TournamentOut,
  TournamentPatch,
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
  AccessLogResponse,
  GrantCreate,
  GrantListResponse,
  GrantOut,
  GrantPatch,
  GuardianApproveRequest,
  GuardianGrantView,
  GuardianInviteCreated,
  GuardianLinkListResponse,
  GuardianLinkOut,
  GuardianMinorOut,
  GuardianMinorsResponse,
  SharedAthletesResponse,
  SharedMatchListResponse,
  SharedSessionListResponse,
  SharingSummary,
  CoachDigestResponse,
  GroupPlanCreate,
  GroupPlanListResponse,
  GroupPlanOut,
  GuardianProposalListResponse,
  PlanAcceptRequest,
  PlanAcceptResponse,
  PlanCreate,
  PlannedSessionListResponse,
  PlannedSessionOut,
  PlannedVsActual,
} from "./types";
import type {
  SorenessCreateRequest,
  SorenessCreateResponse,
  SorenessRangeResponse,
  VocabularyCreateRequest,
  VocabularyItem,
  VocabularyListResponse,
  WeeklyReport,
  WellnessCheckin,
  WellnessRangeResponse,
  WellnessUpsertRequest,
} from "@/lib/phase3/types";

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

/**
 * Turns free text into a draft. Saves nothing except a parse run. The response says which
 * `path` produced the draft: the model, a saved phrase, or a replay of the last session.
 */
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
 * Corrects the session-level fields (`session_rpe`, `duration_min`, `surface`, `notes`, and the
 * Phase 4 weather context `temperature_band`, `humidity_band`, `indoor`); only the keys present
 * in `patch` are applied, an explicit null clears. Records one correction per changed field and
 * recomputes the session's estimate (weather never changes it).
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

// --- Athlete memory and self-report (Phase 3) ---------------------------------------------------
// docs/API.md "Vocabulary", "Wellness", "Soreness and pain", "Weekly report (Phase 3)"; the
// types are aliases into the generated schema (`@/lib/phase3/types`).

/** The athlete's confirmed phrases, newest first. */
export function listVocabulary(): Promise<VocabularyListResponse> {
  return apiFetch<VocabularyListResponse>("/vocabulary");
}

/** Remembers a phrase as one knowledge-base activity (upserts by normalised phrase). */
export function createVocabulary(body: VocabularyCreateRequest): Promise<VocabularyItem> {
  return apiFetch<VocabularyItem>("/vocabulary", { method: "POST", body });
}

export function deleteVocabulary(id: string): Promise<void> {
  return apiFetch<void>(`/vocabulary/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/** Saves (or replaces) the check-in for `date` and returns it with its "vs your usual" descriptors. */
export function putWellness(date: string, body: WellnessUpsertRequest): Promise<WellnessCheckin> {
  return apiFetch<WellnessCheckin>(`/wellness/${encodeURIComponent(date)}`, { method: "PUT", body });
}

/** Check-ins in `start..end` (at most 90 days) plus the 28-day baselines as of `end`. */
export function getWellness(start: string, end: string): Promise<WellnessRangeResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<WellnessRangeResponse>(`/wellness?${query.toString()}`);
}

export function deleteWellness(date: string): Promise<void> {
  return apiFetch<void>(`/wellness/${encodeURIComponent(date)}`, { method: "DELETE" });
}

/** Logs soreness or pain for one region; the response carries the server's `guidance` and `guidance_today`. */
export function createSoreness(body: SorenessCreateRequest): Promise<SorenessCreateResponse> {
  return apiFetch<SorenessCreateResponse>("/soreness", { method: "POST", body });
}

/** Entries in `start..end` plus the current guidance per region. */
export function getSoreness(start: string, end: string): Promise<SorenessRangeResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<SorenessRangeResponse>(`/soreness?${query.toString()}`);
}

export function deleteSoreness(id: string): Promise<void> {
  return apiFetch<void>(`/soreness/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/** The cached narrative for the week starting `start` (generated on first view). */
export function getWeeklyReport(start: string): Promise<WeeklyReport> {
  const query = new URLSearchParams({ start });
  return apiFetch<WeeklyReport>(`/reports/weekly?${query.toString()}`);
}

/** Writes the week's narrative again; 429 `regenerate_limit` once the daily limit (3 per UTC day) is reached. */
export function regenerateWeeklyReport(start: string): Promise<WeeklyReport> {
  const query = new URLSearchParams({ start });
  return apiFetch<WeeklyReport>(`/reports/weekly/regenerate?${query.toString()}`, { method: "POST" });
}

// --- Tennis depth (Phase 4) ------------------------------------------------------------------
// docs/API.md "Matches", "Tournaments and brief", "Equipment". Matches, tournaments and
// equipment are the athlete's own report: no load number, confidence or source on them.

/** Appends a match to a session (at most 10 per session: 422 `too_many_matches`). */
export function createMatch(sessionId: string, body: MatchIn): Promise<MatchOut> {
  return apiFetch<MatchOut>(`/sessions/${encodeURIComponent(sessionId)}/matches`, { method: "POST", body });
}

/** Only the keys present are applied; an explicit null clears a nullable field. */
export function patchMatch(id: string, body: MatchPatch): Promise<MatchOut> {
  return apiFetch<MatchOut>(`/matches/${encodeURIComponent(id)}`, { method: "PATCH", body });
}

export function deleteMatch(id: string): Promise<void> {
  return apiFetch<void>(`/matches/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/** The athlete's tournaments, newest `start_date` first. */
export function listTournaments(limit: number = DEFAULT_PAGE_SIZE, offset: number = 0): Promise<TournamentListResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiFetch<TournamentListResponse>(`/tournaments?${query.toString()}`);
}

export function createTournament(body: TournamentIn): Promise<TournamentOut> {
  return apiFetch<TournamentOut>("/tournaments", { method: "POST", body });
}

/** The tournament with its matches, sessions and the deterministic brief. */
export function getTournament(id: string): Promise<TournamentDetail> {
  return apiFetch<TournamentDetail>(`/tournaments/${encodeURIComponent(id)}`);
}

export function patchTournament(id: string, body: TournamentPatch): Promise<TournamentOut> {
  return apiFetch<TournamentOut>(`/tournaments/${encodeURIComponent(id)}`, { method: "PATCH", body });
}

/** Its matches stay with their sessions (unlinked). */
export function deleteTournament(id: string): Promise<void> {
  return apiFetch<void>(`/tournaments/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/** Active items first, then racket, strings, shoes, then oldest first. */
export function listEquipment(): Promise<EquipmentListResponse> {
  return apiFetch<EquipmentListResponse>("/equipment");
}

export function createEquipment(body: EquipmentIn): Promise<EquipmentDetail> {
  return apiFetch<EquipmentDetail>("/equipment", { method: "POST", body });
}

export function getEquipment(id: string): Promise<EquipmentDetail> {
  return apiFetch<EquipmentDetail>(`/equipment/${encodeURIComponent(id)}`);
}

/** `name`, `details` (replaced whole) and `active`; the kind is fixed. */
export function patchEquipment(id: string, body: EquipmentPatch): Promise<EquipmentDetail> {
  return apiFetch<EquipmentDetail>(`/equipment/${encodeURIComponent(id)}`, { method: "PATCH", body });
}

export function deleteEquipment(id: string): Promise<void> {
  return apiFetch<void>(`/equipment/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/** Restrung, replaced, started using or retired on `date` (not after today: 422 `date_in_future`). */
export function createEquipmentEvent(equipmentId: string, body: EquipmentEventIn): Promise<EquipmentEventOut> {
  return apiFetch<EquipmentEventOut>(`/equipment/${encodeURIComponent(equipmentId)}/events`, { method: "POST", body });
}

export function deleteEquipmentEvent(id: string): Promise<void> {
  return apiFetch<void>(`/equipment/events/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/**
 * Sets or clears the athlete's dominant hand (`PATCH /auth/profile`). Returns the refreshed
 * `AuthResponse`; the screens re-read `GET /auth/me` through the athlete provider.
 */
export function updateProfile(body: ProfilePatch): Promise<AuthResponse> {
  return apiFetch<AuthResponse>("/auth/profile", { method: "PATCH", body });
}

// --- Sharing (Phase 5) -----------------------------------------------------------------------
// docs/API.md "Sharing (Phase 5)", "Guardian links", "Shared reads", "Access log". Every denial
// of a shared read is the same 404 `not_found` (no grant, pending, revoked, expired, another
// category); every allowed read is recorded in the owner's access log.

/** Every grant the caller made (any status), newest first. */
export function listGrants(): Promise<GrantListResponse> {
  return apiFetch<GrantListResponse>("/sharing/grants");
}

/** Shares named categories with one account in one role until `ends_at` (a minor's coach grant waits for a guardian). */
export function createGrant(body: GrantCreate): Promise<GrantOut> {
  return apiFetch<GrantOut>("/sharing/grants", { method: "POST", body });
}

/** Categories, end date, purpose or digest; any PATCH (even `{}`) records the 18th-birthday review. */
export function patchGrant(id: string, body: GrantPatch): Promise<GrantOut> {
  return apiFetch<GrantOut>(`/sharing/grants/${encodeURIComponent(id)}`, { method: "PATCH", body });
}

/** Stops sharing; the grantee is denied on the next request. Idempotent. */
export function revokeGrant(id: string): Promise<GrantOut> {
  return apiFetch<GrantOut>(`/sharing/grants/${encodeURIComponent(id)}/revoke`, { method: "POST" });
}

/** "Shared with N people" and the pending / needs-review counts. */
export function getSharingSummary(): Promise<SharingSummary> {
  return apiFetch<SharingSummary>("/sharing/summary");
}

/** "Who viewed what": the caller's own access log, newest first. */
export function getAccessLog(limit: number = 50, offset: number = 0): Promise<AccessLogResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiFetch<AccessLogResponse>(`/sharing/access-log?${query.toString()}`);
}

/** Minor only: a one-time guardian code (shown once, valid 7 days). */
export function createGuardianInvite(): Promise<GuardianInviteCreated> {
  return apiFetch<GuardianInviteCreated>("/sharing/guardian-invites", { method: "POST" });
}

/** Minor only: the caller's guardian links, newest first. */
export function listGuardianLinks(): Promise<GuardianLinkListResponse> {
  return apiFetch<GuardianLinkListResponse>("/sharing/guardian-links");
}

/** Minor: accept a redeemed link; it becomes active after the 48-hour cooling-off. */
export function acceptGuardianLink(id: string): Promise<GuardianLinkOut> {
  return apiFetch<GuardianLinkOut>(`/sharing/guardian-links/${encodeURIComponent(id)}/accept`, { method: "POST" });
}

/** Minor: cancel a pending, cooling-off or active link (also stops sharing with that guardian). */
export function cancelGuardianLink(id: string): Promise<GuardianLinkOut> {
  return apiFetch<GuardianLinkOut>(`/sharing/guardian-links/${encodeURIComponent(id)}/cancel`, { method: "POST" });
}

/** Adult: redeem a minor's code (case, spaces and dashes ignored); 404 for an unknown, used or expired code. */
export function redeemGuardianCode(code: string): Promise<GuardianMinorOut> {
  return apiFetch<GuardianMinorOut>("/guardian/redeem", { method: "POST", body: { code } });
}

/** The caller's live guardian links, with the minor's coach / S&C / physio grants while active. */
export function listGuardianMinors(): Promise<GuardianMinorsResponse> {
  return apiFetch<GuardianMinorsResponse>("/guardian/minors");
}

/**
 * Content-bound approval: the body repeats the grant view the guardian saw. `409
 * invalid_grant_state` when it changed since (or is not pending, or `is_you`); nothing changes.
 */
export function approveGuardianGrant(id: string, body: GuardianApproveRequest): Promise<GuardianGrantView> {
  return apiFetch<GuardianGrantView>(`/guardian/grants/${encodeURIComponent(id)}/approve`, { method: "POST", body });
}

/** Revokes (or, while pending, declines) a linked minor's coach / S&C / physio grant. */
export function revokeGuardianGrant(id: string): Promise<GuardianGrantView> {
  return apiFetch<GuardianGrantView>(`/guardian/grants/${encodeURIComponent(id)}/revoke`, { method: "POST" });
}

/**
 * Every planning proposal sent to a minor the caller is actively linked to as guardian
 * (read-only transparency; no grant needed, 404 for anyone else or a link that is not active).
 */
export function listGuardianProposals(minorAthleteId: string): Promise<GuardianProposalListResponse> {
  return apiFetch<GuardianProposalListResponse>(`/guardian/minors/${encodeURIComponent(minorAthleteId)}/proposals`);
}

/** The guardian ends their own link. */
export function cancelGuardianSideLink(id: string): Promise<GuardianMinorOut> {
  return apiFetch<GuardianMinorOut>(`/guardian/links/${encodeURIComponent(id)}/cancel`, { method: "POST" });
}

/** Athletes who currently share something with the caller (not logged: no athlete data). */
export function listSharedAthletes(): Promise<SharedAthletesResponse> {
  return apiFetch<SharedAthletesResponse>("/shared/athletes");
}

/** `training`: sessions without notes, original text or corrections. */
export function getSharedSessions(athleteId: string, limit: number = DEFAULT_PAGE_SIZE, offset: number = 0): Promise<SharedSessionListResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiFetch<SharedSessionListResponse>(`/shared/athletes/${encodeURIComponent(athleteId)}/sessions?${query.toString()}`);
}

/** `load`: the same `WeeklySummary` as the owner's `GET /load/weekly`. */
export function getSharedWeeklyLoad(athleteId: string, start: string): Promise<WeeklySummary> {
  const query = new URLSearchParams({ start });
  return apiFetch<WeeklySummary>(`/shared/athletes/${encodeURIComponent(athleteId)}/load/weekly?${query.toString()}`);
}

/** `wellness`: check-ins with every note null. */
export function getSharedWellness(athleteId: string, start: string, end: string): Promise<WellnessRangeResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<WellnessRangeResponse>(`/shared/athletes/${encodeURIComponent(athleteId)}/wellness?${query.toString()}`);
}

/** `soreness`: entries with every note null, plus the guidance per region. */
export function getSharedSoreness(athleteId: string, start: string, end: string): Promise<SorenessRangeResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<SorenessRangeResponse>(`/shared/athletes/${encodeURIComponent(athleteId)}/soreness?${query.toString()}`);
}

/** `matches`: newest session first, opponent level null. */
export function getSharedMatches(athleteId: string, limit: number = DEFAULT_PAGE_SIZE, offset: number = 0): Promise<SharedMatchListResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  return apiFetch<SharedMatchListResponse>(`/shared/athletes/${encodeURIComponent(athleteId)}/matches?${query.toString()}`);
}

// --- Planning and coach digest (Phase 5) -----------------------------------------------------
// docs/API.md "Planning (Phase 5)" and "Coach digest". Proposals are planned sessions, not
// messages: the only words a coach writes are the title (1-60 characters, safety-checked:
// 422 `invalid_plan`). Every permission denial is the same 404.

/** Coach: one planned session proposed to each named athlete (all or nothing). */
export function createGroupPlan(body: GroupPlanCreate): Promise<GroupPlanOut> {
  return apiFetch<GroupPlanOut>("/planning/groups", { method: "POST", body });
}

/** Coach: the caller's groups, newest planned date first; a recipient who stopped sharing training has null name and status. */
export function listGroupPlans(): Promise<GroupPlanListResponse> {
  return apiFetch<GroupPlanListResponse>("/planning/groups");
}

/** Coach: every still-open proposal of the group becomes withdrawn (idempotent). */
export function withdrawGroupPlan(id: string): Promise<GroupPlanOut> {
  return apiFetch<GroupPlanOut>(`/planning/groups/${encodeURIComponent(id)}/withdraw`, { method: "POST" });
}

/** Athlete: a plan of their own (`is_own: true`). */
export function createOwnPlan(body: PlanCreate): Promise<PlannedSessionOut> {
  return apiFetch<PlannedSessionOut>("/planning/plans", { method: "POST", body });
}

/** Athlete: own plans and proposals dated `start..end` (inclusive, at most 92 days), any status. */
export function listPlans(start: string, end: string): Promise<PlannedSessionListResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<PlannedSessionListResponse>(`/planning/plans?${query.toString()}`);
}

/** Athlete: open proposals from accounts that still have access, by planned date. */
export function listProposals(): Promise<PlannedSessionListResponse> {
  return apiFetch<PlannedSessionListResponse>("/planning/proposals");
}

/** Athlete: logs the plan (as planned, or the athlete's `adjustments`) as their own session. */
export function acceptProposal(id: string, body: PlanAcceptRequest = {}): Promise<PlanAcceptResponse> {
  return apiFetch<PlanAcceptResponse>(`/planning/proposals/${encodeURIComponent(id)}/accept`, { method: "POST", body });
}

export function declineProposal(id: string): Promise<PlannedSessionOut> {
  return apiFetch<PlannedSessionOut>(`/planning/proposals/${encodeURIComponent(id)}/decline`, { method: "POST" });
}

/** Planned vs logged for an accepted plan (the athlete, or the proposing coach through a `load` grant). */
export function getPlanComparison(id: string): Promise<PlannedVsActual> {
  return apiFetch<PlannedVsActual>(`/planning/proposals/${encodeURIComponent(id)}/comparison`);
}

/** Coach: the exception digest for the week starting `start`. */
export function getCoachDigest(start: string): Promise<CoachDigestResponse> {
  const query = new URLSearchParams({ start });
  return apiFetch<CoachDigestResponse>(`/coach/digest?${query.toString()}`);
}

// --- Account (Phase 6) ------------------------------------------------------------------------

/**
 * `GET /account/export?format=`: the caller's own data as a download (JSON, a zip of CSV files,
 * or a PDF). Generated on request; 429 `rate_limited` with `retryAfter` beyond 5 an hour.
 */
export function exportAccount(format: ExportFormat): Promise<ApiFile> {
  const query = new URLSearchParams({ format });
  return apiFetchFile(`/account/export?${query.toString()}`);
}

/**
 * `POST /account/delete`: deletes the caller's account and everything about it, immediately;
 * 204 and the auth cookie is cleared. A wrong password is `401 invalid_credentials` (the
 * session is still valid), 429 `rate_limited` shares the login limiter.
 */
export function deleteAccount(body: AccountDeleteRequest): Promise<void> {
  return apiFetch<void>("/account/delete", { method: "POST", body });
}
