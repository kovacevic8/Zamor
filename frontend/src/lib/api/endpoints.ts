/**
 * Typed functions for every endpoint the UI calls (docs/API.md). Each one is a thin call to
 * `apiFetch`; request and response types come from the generated schema (`types.ts`).
 * `POST /api/v1/load/preview` is deliberately absent: it is a stateless tool for tests, and the
 * UI only ever shows stored estimates.
 */
import { apiFetch, apiFetchFile, apiUpload, type ApiFile, type ApiUploadOptions } from "./client";
import type {
  AddAsSessionRequest,
  ConnectionStartResponse,
  ConnectionSyncResponse,
  ConnectionsResponse,
  Provider,
  AssociationsResponse,
  CoachAskResponse,
  CoachQAStatus,
  ImportJobAccepted,
  ImportJobOut,
  LinkRequest,
  RecoveryResponse,
  SourceApp,
  WorkoutListResponse,
  WorkoutOut,
  WorkoutStatusFilter,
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
  MatchCreate,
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
  RestDay,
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
  InvitationAcceptRequest,
  InvitationDecision,
  InvitationListResponse,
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
  LegalDocument,
  LegalKind,
  LegalVersions,
  VerifyEmailRequest,
  PasswordResetRequest,
  PasswordResetConfirm,
  ChangeEmailRequest,
  ConfirmEmailChangeRequest,
  RequestAccepted,
  MembershipEndResponse,
  MembershipInvitationCreate,
  MembershipInvitationDecision,
  MembershipInvitationListResponse,
  MembershipInvitationSent,
  MembershipInvitationSentListResponse,
  MembershipListResponse,
  MembershipOut,
  OrganizationCreate,
  OrganizationListResponse,
  OrganizationOut,
  SeasonCreate,
  SeasonListResponse,
  SeasonOut,
  TeamCreate,
  TeamListResponse,
  TeamOut,
  TeamRosterResponse,
  TransitionReportListResponse,
  TransitionReportOut,
  ReceivedSummaryListResponse,
  RecipientOptionsResponse,
  RecordApproveRequest,
  RecordCapabilities,
  RecordCreate,
  RecordListResponse,
  RecordOut,
  RecordRevision,
  RecordStatus,
  RecordType,
  RecordVersionListResponse,
  RestrictionSharePreview,
  HealthProblemIn,
  HealthProblemListResponse,
  HealthProblemOut,
  MeasurementIn,
  MeasurementKind,
  MeasurementKindsResponse,
  MeasurementListResponse,
  MeasurementOut,
} from "./types";
import type { IllnessNoteIn, IllnessNoteListResponse, IllnessNoteOut, IllnessOptionsResponse } from "./types";
import type {
  BodyAreasResponse,
  SafetyNotesResponse,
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

/** `GET /legal/{privacy|terms}` (public): the owner-written document as Markdown. */
export function getLegalDocument(kind: LegalKind): Promise<LegalDocument> {
  return apiFetch<LegalDocument>(`/legal/${kind}`);
}

/** `GET /legal` (public): the current terms and privacy versions signup must send. */
export function getLegalVersions(): Promise<LegalVersions> {
  return apiFetch<LegalVersions>("/legal");
}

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

/** `POST /auth/verify-email` (public): 204; `400 invalid_token` for any unusable link. */
export function verifyEmail(body: VerifyEmailRequest): Promise<void> {
  return apiFetch<void>("/auth/verify-email", { method: "POST", body });
}

/** `POST /auth/resend-verification`: 204; `429 rate_limited`, `503 email_unavailable`. */
export function resendVerification(): Promise<void> {
  return apiFetch<void>("/auth/resend-verification", { method: "POST" });
}

/** `POST /auth/password-reset/request` (public): always 202 (never reveals an account); 429. */
export function requestPasswordReset(body: PasswordResetRequest): Promise<RequestAccepted> {
  return apiFetch<RequestAccepted>("/auth/password-reset/request", { method: "POST", body });
}

/**
 * `POST /auth/password-reset/confirm` (public): 204, every device is signed out (this browser's
 * cookie is cleared); `400 invalid_token`.
 */
export function confirmPasswordReset(body: PasswordResetConfirm): Promise<void> {
  return apiFetch<void>("/auth/password-reset/confirm", { method: "POST", body });
}

/** `POST /auth/change-email`: 202 (a link goes to the new address); 400 `wrong_password`, 422 `email_unchanged`, 429. */
export function changeEmail(body: ChangeEmailRequest): Promise<RequestAccepted> {
  return apiFetch<RequestAccepted>("/auth/change-email", { method: "POST", body });
}

/** `POST /auth/confirm-email-change` (public): 204; `409 email_taken`, `400 invalid_token`. */
export function confirmEmailChange(body: ConfirmEmailChangeRequest): Promise<void> {
  return apiFetch<void>("/auth/confirm-email-change", { method: "POST", body });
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

/** Optional inclusive local-date filter for `GET /sessions` (hardening H2; at most 366 days). */
export type SessionDateRange = { from?: string; to?: string };

export function listSessions(
  limit: number = DEFAULT_PAGE_SIZE,
  offset: number = 0,
  range: SessionDateRange = {},
): Promise<SessionListResponse> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (range.from) query.set("from", range.from);
  if (range.to) query.set("to", range.to);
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

/** Marks `date` (`YYYY-MM-DD`, not after today) as a rest day. Idempotent. */
export function markRestDay(date: string): Promise<RestDay> {
  return apiFetch<RestDay>(`/rest-days/${encodeURIComponent(date)}`, { method: "PUT" });
}

/** Removes the rest-day mark of `date`. */
export function unmarkRestDay(date: string): Promise<void> {
  return apiFetch<void>(`/rest-days/${encodeURIComponent(date)}`, { method: "DELETE" });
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

/** The fixed lists the pain log is entered from: the 18 body areas, sides, training answers and ticks. */
export function getSorenessAreas(): Promise<BodyAreasResponse> {
  return apiFetch<BodyAreasResponse>("/soreness/areas");
}

/** The two static safety notes (`head_knock`, `exertion_symptoms`); the text is rendered verbatim. */
export function getSafetyInfo(): Promise<SafetyNotesResponse> {
  return apiFetch<SafetyNotesResponse>("/safety-info");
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
export function createMatch(sessionId: string, body: MatchCreate): Promise<MatchOut> {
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

/** "Shared with N people" and the pending / needs-review / waiting-to-accept counts. */
export function getSharingSummary(): Promise<SharingSummary> {
  return apiFetch<SharingSummary>("/sharing/summary");
}

// --- Invitations (launch final L3) ---------------------------------------------------------------
// docs/API.md "Invitations": the grantee's side. Verified email only (`403 email_not_verified`).

/** Invitations addressed to the caller that wait for an answer, newest first. */
export function listInvitations(): Promise<InvitationListResponse> {
  return apiFetch<InvitationListResponse>("/sharing/invitations");
}

/**
 * Accepts an invitation as seen: `body` repeats what the list showed (a `409 invalid_grant_state`
 * if the athlete changed it since). The answer never says whether a guardian's approval follows.
 */
export function acceptInvitation(id: string, body: InvitationAcceptRequest): Promise<InvitationDecision> {
  return apiFetch<InvitationDecision>(`/sharing/invitations/${encodeURIComponent(id)}/accept`, { method: "POST", body });
}

/** Declines an invitation (terminal; the athlete sees "Declined"). */
export function declineInvitation(id: string): Promise<InvitationDecision> {
  return apiFetch<InvitationDecision>(`/sharing/invitations/${encodeURIComponent(id)}/decline`, { method: "POST" });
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

// --- Imports and reconciliation (Phase 6) -----------------------------------------------------
// docs/API.md "Imports (Phase 6)" and "Reconciliation (Phase 6)". An imported workout never counts
// toward any load until the athlete links it to a session or adds it as one.

/**
 * `POST /imports/apple-health` (multipart, field `file`): the Health app's zip or its export.xml.
 * Resolves with `202 {job_id, status: "processing"}` once the upload is on the server; the parse
 * runs in the background (poll `getImportJob`). Synchronous errors: 413 `import_too_large`, 415
 * `unsupported_import_file`, 422 `invalid_import`, 429 `rate_limited` (5 an hour).
 */
export function importAppleHealth(file: File, options: ApiUploadOptions = {}): Promise<ImportJobAccepted> {
  const body = new FormData();
  body.append("file", file, file.name);
  return apiUpload<ImportJobAccepted>("/imports/apple-health", body, options);
}

/** `GET /imports/jobs/{id}`: the caller's own import job; another's or an unknown id is 404. */
export function getImportJob(jobId: string): Promise<ImportJobOut> {
  return apiFetch<ImportJobOut>(`/imports/jobs/${encodeURIComponent(jobId)}`);
}

export const WORKOUTS_PAGE_SIZE = 50;

/** Newest first; unreviewed workouts carry the engine's suggested session (or null). */
export function listWorkouts(
  status: WorkoutStatusFilter = "unreviewed",
  limit: number = WORKOUTS_PAGE_SIZE,
  offset: number = 0,
): Promise<WorkoutListResponse> {
  const query = new URLSearchParams({ status, limit: String(limit), offset: String(offset) });
  return apiFetch<WorkoutListResponse>(`/imports/workouts?${query.toString()}`);
}

/** Confirms the workout is this logged session; the session changes only with `use_wearable_duration`. */
export function linkWorkout(id: string, body: LinkRequest): Promise<WorkoutOut> {
  return apiFetch<WorkoutOut>(`/imports/workouts/${encodeURIComponent(id)}/link`, { method: "POST", body });
}

export function unlinkWorkout(id: string): Promise<WorkoutOut> {
  return apiFetch<WorkoutOut>(`/imports/workouts/${encodeURIComponent(id)}/unlink`, { method: "POST" });
}

/** Logs the workout as a new session: the device's duration and the athlete's session RPE (required). */
export function addWorkoutAsSession(id: string, body: AddAsSessionRequest): Promise<WorkoutOut> {
  return apiFetch<WorkoutOut>(`/imports/workouts/${encodeURIComponent(id)}/add`, { method: "POST", body });
}

export function ignoreWorkout(id: string): Promise<WorkoutOut> {
  return apiFetch<WorkoutOut>(`/imports/workouts/${encodeURIComponent(id)}/ignore`, { method: "POST" });
}

/** Ignored -> unreviewed; also a linked / added workout whose session was deleted. */
export function restoreWorkout(id: string): Promise<WorkoutOut> {
  return apiFetch<WorkoutOut>(`/imports/workouts/${encodeURIComponent(id)}/restore`, { method: "POST" });
}

/** 409 `invalid_workout_state` while it is linked to or was added as an existing session. */
export function deleteWorkout(id: string): Promise<void> {
  return apiFetch<void>(`/imports/workouts/${encodeURIComponent(id)}`, { method: "DELETE" });
}

// --- Recovery and response analyses (Phase 6) -------------------------------------------------

/** Resting heart rate, HRV and sleep against the athlete's own 28-day range (descriptive only). */
export function getRecovery(): Promise<RecoveryResponse> {
  return apiFetch<RecoveryResponse>("/recovery");
}

/** Deletes the caller's imported recovery values of one source app (all of them when omitted). */
export function deleteRecovery(sourceApp?: SourceApp): Promise<void> {
  const query = sourceApp ? `?${new URLSearchParams({ source_app: sourceApp }).toString()}` : "";
  return apiFetch<void>(`/recovery${query}`, { method: "DELETE" });
}

/** The four catalogue associations, in the engine's order, each with n. */
export function getAssociations(): Promise<AssociationsResponse> {
  return apiFetch<AssociationsResponse>("/insights/associations");
}

// --- Provider connections (integrations) ------------------------------------------------------
// docs/API.md "Connections", docs/INTEGRATIONS.md. Owner-only; nothing here returns a token.

/** Every known provider (`whoop`, `garmin`) in a fixed order, with `enabled` and the connection status. */
export function listConnections(): Promise<ConnectionsResponse> {
  return apiFetch<ConnectionsResponse>("/connections");
}

/**
 * Starts the OAuth flow: the caller navigates the browser to `authorize_url`
 * (`window.location.assign`). 409 `provider_disabled`, 429 `rate_limited`.
 */
export function startConnection(provider: Provider, returnTo?: string): Promise<ConnectionStartResponse> {
  return apiFetch<ConnectionStartResponse>(`/connections/${encodeURIComponent(provider)}/start`, {
    method: "POST",
    body: returnTo === undefined ? {} : { return_to: returnTo },
  });
}

/** Pulls recent data now. 409 `provider_disabled` / `not_connected` / `reconnect_required`, 429, 503 `provider_unavailable`. */
export function syncConnection(provider: Provider): Promise<ConnectionSyncResponse> {
  return apiFetch<ConnectionSyncResponse>(`/connections/${encodeURIComponent(provider)}/sync`, { method: "POST" });
}

/** Revokes and forgets the connection; `deleteData` also deletes that source's data not added to a session. Idempotent. */
export function disconnectConnection(provider: Provider, deleteData: boolean): Promise<void> {
  const query = new URLSearchParams({ delete_data: deleteData ? "true" : "false" });
  return apiFetch<void>(`/connections/${encodeURIComponent(provider)}?${query.toString()}`, { method: "DELETE" });
}

// --- Ask Zamor (Phase 6) ----------------------------------------------------------------------
// docs/API.md "Ask Zamor (Phase 6)", docs/COACH_QA.md. Off by default; questions are never stored.

export function getCoachQAStatus(): Promise<CoachQAStatus> {
  return apiFetch<CoachQAStatus>("/coach-qa/status");
}

export function setCoachQAOptIn(enabled: boolean): Promise<CoachQAStatus> {
  return apiFetch<CoachQAStatus>("/coach-qa/opt-in", { method: "PUT", body: { enabled } });
}

/** 409 `coach_qa_not_enabled`, 429 `coach_qa_limit`, 503 `coach_qa_unavailable`; 422 for empty / over 300 characters. */
export function askCoach(question: string): Promise<CoachAskResponse> {
  return apiFetch<CoachAskResponse>("/coach-qa/ask", { method: "POST", body: { question } });
}

// --- Organizations, teams and memberships (Phase 7b) -----------------------------------------
// docs/API.md "Organizations and teams (Phase 7b)". Adults only (`403 adults_only` for a caller
// under 18); anything the caller may not see is `404`. Membership never returns athlete data.

const seg = encodeURIComponent;

/** Creates an organization (and optionally its first team); the caller becomes its admin. */
export function createOrganization(body: OrganizationCreate): Promise<OrganizationOut> {
  return apiFetch<OrganizationOut>("/organizations", { method: "POST", body });
}

export function listOrganizations(): Promise<OrganizationListResponse> {
  return apiFetch<OrganizationListResponse>("/organizations");
}

/** `org_admin` of the organization only. */
export function createTeam(orgId: string, body: TeamCreate): Promise<TeamOut> {
  return apiFetch<TeamOut>(`/organizations/${seg(orgId)}/teams`, { method: "POST", body });
}

/** The team switcher: the caller's teams with their role and status in each. */
export function listTeams(): Promise<TeamListResponse> {
  return apiFetch<TeamListResponse>("/teams");
}

export function getTeam(teamId: string): Promise<TeamOut> {
  return apiFetch<TeamOut>(`/teams/${seg(teamId)}`);
}

export function listSeasons(teamId: string): Promise<SeasonListResponse> {
  return apiFetch<SeasonListResponse>(`/teams/${seg(teamId)}/seasons`);
}

export function createSeason(teamId: string, body: SeasonCreate): Promise<SeasonOut> {
  return apiFetch<SeasonOut>(`/teams/${seg(teamId)}/seasons`, { method: "POST", body });
}

/** Roster: names, roles and statuses only (an athlete member sees the staff and themselves). */
export function listTeamMembers(teamId: string): Promise<TeamRosterResponse> {
  return apiFetch<TeamRosterResponse>(`/teams/${seg(teamId)}/members`);
}

/** Same `201` whether or not the email has an account (enumeration-neutral). */
export function inviteToTeam(teamId: string, body: MembershipInvitationCreate): Promise<MembershipInvitationSent> {
  return apiFetch<MembershipInvitationSent>(`/teams/${seg(teamId)}/invitations`, { method: "POST", body });
}

export function listTeamInvitations(teamId: string): Promise<MembershipInvitationSentListResponse> {
  return apiFetch<MembershipInvitationSentListResponse>(`/teams/${seg(teamId)}/invitations`);
}

export function withdrawTeamInvitation(teamId: string, invitationId: string): Promise<MembershipInvitationSent> {
  return apiFetch<MembershipInvitationSent>(`/teams/${seg(teamId)}/invitations/${seg(invitationId)}/withdraw`, { method: "POST" });
}

/** Team invitations addressed to the caller that still wait. */
export function listMembershipInvitations(): Promise<MembershipInvitationListResponse> {
  return apiFetch<MembershipInvitationListResponse>("/memberships/invitations");
}

/** No body: the role is the invitation's. */
export function acceptMembershipInvitation(id: string): Promise<MembershipOut> {
  return apiFetch<MembershipOut>(`/memberships/invitations/${seg(id)}/accept`, { method: "POST" });
}

export function declineMembershipInvitation(id: string): Promise<MembershipInvitationDecision> {
  return apiFetch<MembershipInvitationDecision>(`/memberships/invitations/${seg(id)}/decline`, { method: "POST" });
}

/** The caller's own memberships, any status. */
export function listMemberships(): Promise<MembershipListResponse> {
  return apiFetch<MembershipListResponse>("/memberships");
}

export function suspendMembership(id: string): Promise<MembershipOut> {
  return apiFetch<MembershipOut>(`/memberships/${seg(id)}/suspend`, { method: "POST" });
}

export function reinstateMembership(id: string): Promise<MembershipOut> {
  return apiFetch<MembershipOut>(`/memberships/${seg(id)}/reinstate`, { method: "POST" });
}

/** Ends a membership and, in the same transaction, every live grant scoped to that team. */
export function endMembership(id: string): Promise<MembershipEndResponse> {
  return apiFetch<MembershipEndResponse>(`/memberships/${seg(id)}/end`, { method: "POST" });
}

export function listTransitionReports(): Promise<TransitionReportListResponse> {
  return apiFetch<TransitionReportListResponse>("/memberships/transition-reports");
}

export function getTransitionReport(membershipId: string): Promise<TransitionReportOut> {
  return apiFetch<TransitionReportOut>(`/memberships/transition-reports/${seg(membershipId)}`);
}

// --- Records (Phase 7b) ----------------------------------------------------------------------
// docs/API.md "Records (Phase 7b)". Versioned notes owned by the subject athlete. Nothing the
// client sends names an author, status, version, source or confidence.

export function getRecordCapabilities(): Promise<RecordCapabilities> {
  return apiFetch<RecordCapabilities>("/records/capabilities");
}

export type RecordListQuery = {
  athleteId?: string;
  teamId?: string;
  recordType?: RecordType;
  status?: RecordStatus;
  from?: string;
  to?: string;
  q?: string;
  limit?: number;
  offset?: number;
};

/** Readable records, one per lineage; `total` counts readable items only. */
export function listRecords(query: RecordListQuery = {}): Promise<RecordListResponse> {
  const params = new URLSearchParams();
  if (query.athleteId) params.set("athlete_id", query.athleteId);
  if (query.teamId) params.set("team_id", query.teamId);
  if (query.recordType) params.set("record_type", query.recordType);
  if (query.status) params.set("status", query.status);
  if (query.from) params.set("from", query.from);
  if (query.to) params.set("to", query.to);
  if (query.q) params.set("q", query.q);
  params.set("limit", String(query.limit ?? DEFAULT_PAGE_SIZE));
  params.set("offset", String(query.offset ?? 0));
  return apiFetch<RecordListResponse>(`/records?${params.toString()}`);
}

/** Version 1 as a draft (visible to its author only). */
export function createRecord(body: RecordCreate): Promise<RecordOut> {
  return apiFetch<RecordOut>("/records", { method: "POST", body });
}

export function getRecord(id: string): Promise<RecordOut> {
  return apiFetch<RecordOut>(`/records/${seg(id)}`);
}

export function listRecordVersions(id: string): Promise<RecordVersionListResponse> {
  return apiFetch<RecordVersionListResponse>(`/records/${seg(id)}/versions`);
}

/** Version n+1 as a draft; the approved version stays visible until this one is approved. */
export function reviseRecord(id: string, body: RecordRevision): Promise<RecordOut> {
  return apiFetch<RecordOut>(`/records/${seg(id)}/revisions`, { method: "POST", body });
}

/** Exactly who will see a restriction-summary draft, which fields and until when. */
export function getSharePreview(id: string): Promise<RestrictionSharePreview> {
  return apiFetch<RestrictionSharePreview>(`/records/${seg(id)}/share-preview`);
}

export function approveRecord(id: string, body: RecordApproveRequest): Promise<RecordOut> {
  return apiFetch<RecordOut>(`/records/${seg(id)}/approve`, { method: "POST", body });
}

export function archiveRecord(id: string): Promise<RecordOut> {
  return apiFetch<RecordOut>(`/records/${seg(id)}/archive`, { method: "POST" });
}

/** A draft, by its author. */
export function deleteRecordDraft(id: string): Promise<void> {
  return apiFetch<void>(`/records/${seg(id)}`, { method: "DELETE" });
}

/** The subject athlete deletes every version of a record about them, for everyone (P7-D15). */
export function deleteRecordLineage(id: string): Promise<void> {
  return apiFetch<void>(`/records/${seg(id)}/lineage`, { method: "DELETE" });
}

export function listReceivedSummaries(): Promise<ReceivedSummaryListResponse> {
  return apiFetch<ReceivedSummaryListResponse>("/records/restriction-summaries/received");
}

/** People who hold a live `restriction_summary` grant from the athlete in that scope (P7-D14). */
export function listRecipientOptions(athleteId: string, teamId: string | null): Promise<RecipientOptionsResponse> {
  const params = new URLSearchParams({ athlete_id: athleteId });
  if (teamId) params.set("team_id", teamId);
  return apiFetch<RecipientOptionsResponse>(`/records/restriction-summaries/recipient-options?${params.toString()}`);
}

// --- Health problems and measurements (2026-12-04): the athlete's own private records -----------

/** The athlete's own health-problem records, newest onset first. Owner-only. */
export function listHealthProblems(): Promise<HealthProblemListResponse> {
  return apiFetch<HealthProblemListResponse>("/health-problems");
}

export function createHealthProblem(body: HealthProblemIn): Promise<HealthProblemOut> {
  return apiFetch<HealthProblemOut>("/health-problems", { method: "POST", body });
}

export function getHealthProblem(id: string): Promise<HealthProblemOut> {
  return apiFetch<HealthProblemOut>(`/health-problems/${seg(id)}`);
}

/** Replaces one record (same body as create). */
export function updateHealthProblem(id: string, body: HealthProblemIn): Promise<HealthProblemOut> {
  return apiFetch<HealthProblemOut>(`/health-problems/${seg(id)}`, { method: "PUT", body });
}

export function deleteHealthProblem(id: string): Promise<void> {
  return apiFetch<void>(`/health-problems/${seg(id)}`, { method: "DELETE" });
}

/** The kinds a measurement can be, with labels and a suggested unit. */
export function listMeasurementKinds(): Promise<MeasurementKindsResponse> {
  return apiFetch<MeasurementKindsResponse>("/measurements/kinds");
}

/** The athlete's own measurements, oldest first, optionally of one kind. Returned as entered. */
export function listMeasurements(kind?: MeasurementKind): Promise<MeasurementListResponse> {
  return apiFetch<MeasurementListResponse>(kind ? `/measurements?${new URLSearchParams({ kind }).toString()}` : "/measurements");
}

export function createMeasurement(body: MeasurementIn): Promise<MeasurementOut> {
  return apiFetch<MeasurementOut>("/measurements", { method: "POST", body });
}

export function updateMeasurement(id: string, body: MeasurementIn): Promise<MeasurementOut> {
  return apiFetch<MeasurementOut>(`/measurements/${seg(id)}`, { method: "PUT", body });
}

export function deleteMeasurement(id: string): Promise<void> {
  return apiFetch<void>(`/measurements/${seg(id)}`, { method: "DELETE" });
}

// --- Illness notes (docs/API.md "Illness notes") -------------------------------------------------
// Owner-only: there is no shared read path.

/** Notes in `start..end` (at most 90 days), oldest first, plus the distinct days that have one. */
export function listIllnessNotes(start: string, end: string): Promise<IllnessNoteListResponse> {
  const query = new URLSearchParams({ start, end });
  return apiFetch<IllnessNoteListResponse>(`/illness-log?${query.toString()}`);
}

/** The fixed lists a note is entered from: symptoms and the training answers, with their labels. */
export function getIllnessOptions(): Promise<IllnessOptionsResponse> {
  return apiFetch<IllnessOptionsResponse>("/illness-log/options");
}

/** Saves a note; the response carries the server's `guidance` for it. */
export function createIllnessNote(body: IllnessNoteIn): Promise<IllnessNoteOut> {
  return apiFetch<IllnessNoteOut>("/illness-log", { method: "POST", body });
}

/** Replaces one note. */
export function updateIllnessNote(id: string, body: IllnessNoteIn): Promise<IllnessNoteOut> {
  return apiFetch<IllnessNoteOut>(`/illness-log/${encodeURIComponent(id)}`, { method: "PUT", body });
}

export function deleteIllnessNote(id: string): Promise<void> {
  return apiFetch<void>(`/illness-log/${encodeURIComponent(id)}`, { method: "DELETE" });
}
