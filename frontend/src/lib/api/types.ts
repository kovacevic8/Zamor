/**
 * Named aliases for the generated OpenAPI types (`schema.d.ts`, `npm run gen:api`).
 * Nothing here is hand-written: every type is a lookup into `components["schemas"]`, so a
 * backend change shows up as a type error after regeneration. Enum label maps live in
 * `@/lib/labels`.
 */
import type { components } from "./schema";

export type Schemas = components["schemas"];

// Enums (backend/app/schemas/common.py)
export type Sport = Schemas["Sport"];
export type ActivityKind = Schemas["ActivityKind"];
export type Intensity = Schemas["Intensity"];
export type Source = Schemas["Source"];
export type Surface = Schemas["Surface"];
export type Side = Schemas["Side"];
export type Handedness = Schemas["Handedness"];
export type Backhand = Schemas["Backhand"];
export type Units = Schemas["Units"];

// Auth
export type SignupRequest = Schemas["SignupRequest"];
export type LoginRequest = Schemas["LoginRequest"];
export type AuthResponse = Schemas["AuthResponse"];
export type UserOut = Schemas["UserOut"];
export type AthleteOut = Schemas["AthleteOut"];
/**
 * Phase 7 (docs/API.md "Sport capabilities"): which sport-specific features apply to the athlete,
 * computed server-side from `[primary_sport, *secondary_sports]`. The UI gates tennis navigation,
 * panels and prompts on these flags, never on `primary_sport === "tennis"`.
 */
export type SportCapabilities = Schemas["SportCapabilities"];
export type SportCapability = keyof SportCapabilities;
export type ErrorDetail = Schemas["ErrorDetail"];
// Account emails (launch final L1, docs/API.md "Email links"): verification, reset, email change.
export type VerifyEmailRequest = Schemas["VerifyEmailRequest"];
export type PasswordResetRequest = Schemas["PasswordResetRequest"];
export type PasswordResetConfirm = Schemas["PasswordResetConfirm"];
export type ChangeEmailRequest = Schemas["ChangeEmailRequest"];
export type ConfirmEmailChangeRequest = Schemas["ConfirmEmailChangeRequest"];
export type RequestAccepted = Schemas["RequestAccepted"];

// Account (Phase 6, docs/API.md "Account (Phase 6)"): export and deletion of the caller's own account.
export type ExportFormat = Schemas["ExportFormat"];
export type AccountDeleteRequest = Schemas["AccountDeleteRequest"];

// Parsing
export type ParseRequest = Schemas["ParseRequest"];
export type ParseResponse = Schemas["ParseResponse"];
export type ParsedSession = Schemas["ParsedSession"];
export type ParsedActivity = Schemas["ParsedActivity"];
export type ClarificationQuestion = Schemas["ClarificationQuestion"];
export type ParseFailure = Schemas["ParseFailure"];

// Sessions
export type SessionCreateRequest = Schemas["SessionCreateRequest"];
export type SessionSummary = Schemas["SessionSummary"];
export type SessionDetail = Schemas["SessionDetail"];
export type SessionListResponse = Schemas["SessionListResponse"];
export type ActivityOut = Schemas["ActivityOut"];
export type ActivityPatch = Schemas["ActivityPatch"];
export type CorrectionOut = Schemas["CorrectionOut"];
export type SessionPatch = Schemas["SessionPatch"];

// Load intelligence (Phase 2, backend/app/schemas/load.py). Every value is an estimate in AU.
export type WeeklySummary = Schemas["WeeklySummary"];
export type DailyLoad = Schemas["DailyLoad"];
/** A day the athlete marked as a rest day (`PUT /rest-days/{date}`, 2026-12-02). */
export type RestDay = Schemas["RestDayOut"];
export type SportShare = Schemas["SportShare"];
export type Contributor = Schemas["Contributor"];
export type RegionSummary = Schemas["RegionSummary"];
export type RegionalReference = Schemas["RegionalReference"];
// Engine 0.6.0 (docs/LOAD_MODEL.md section 13): each region's estimate split between its muscles and tendons.
export type StructureLoad = Schemas["StructureLoad"];
// Engine 0.8.0 (docs/LOAD_MODEL.md sections 6.17, 6.18, 15, 16): the muscle view, the week by
// session type, the strength dose and the joint, tendon and bone sites as plain counts.
export type MuscleView = Schemas["MuscleView"];
export type MuscleRegion = Schemas["MuscleRegion"];
export type SessionMuscleView = Schemas["SessionMuscleView"];
export type SessionTypeLoad = Schemas["SessionTypeLoad"];
export type SessionType = SessionTypeLoad["type"];
export type WeeklyStrength = Schemas["WeeklyStrength"];
export type StrengthLift = Schemas["StrengthLift"];
export type SiteSummary = Schemas["SiteSummary"];
export type SiteFact = Schemas["SiteFact"];
export type StructureReference = Schemas["StructureReference"];
/** One day of a region's exposure (`RegionSummary.by_day`, engine >= 0.2.3). */
export type RegionDay = Schemas["RegionDay"];
export type WeeklySessionRef = Schemas["WeeklySessionRef"];
export type UnmappedActivityRef = Schemas["UnmappedActivityRef"];
/** Stable key for why an activity produced no exposure: `no_match`, `unknown_id`, `missing_quantity`. */
export type UnmappedReason = UnmappedActivityRef["reason_code"];
export type LoadEstimate = Schemas["LoadEstimate"];
export type RegionalLoadResult = Schemas["RegionalLoadResult"];
export type RegionExposure = Schemas["RegionExposure"];
export type Contribution = Schemas["Contribution"];
export type UnmappedActivity = Schemas["UnmappedActivity"];
export type ActivityFactors = Schemas["ActivityFactors"];
export type MappingConfidence = Schemas["MappingConfidence"];
export type ActivityExplanation = Schemas["ActivityExplanation"];
/** One activity estimated from a stored AI profile (ADR 0003); every number is the engine's. */
export type AiActivityEstimate = Schemas["AiActivityEstimate"];
export type SessionLoadExplanation = Schemas["SessionLoadExplanation"];
export type RecomputeResponse = Schemas["RecomputeResponse"];
export type KBActivityOut = Schemas["KBActivityOut"];
export type KBActivitiesResponse = Schemas["KBActivitiesResponse"];
export type KBMovementPattern = Schemas["KBMovementPattern"];
/** A region the knowledge-base entry loads, with its largest weight across load types (0..1). */
export type KBRegionWeight = Schemas["KBRegionWeight"];

// Early-access waitlist (public, `POST /api/v1/waitlist`).
export type WaitlistRequest = Schemas["WaitlistRequest"];
export type WaitlistResponse = Schemas["WaitlistResponse"];

// Tennis depth (Phase 4, backend/app/schemas/tennis.py; docs/API.md "Session extras",
// "Matches", "Tournaments and brief", "Equipment"). Matches, tournaments and equipment are the
// athlete's own report: no load number, no confidence, no source.
export type SessionExtras = Schemas["SessionExtras"];
export type TemperatureBand = Schemas["TemperatureBand"];
export type HumidityBand = Schemas["HumidityBand"];
export type MatchResult = Schemas["MatchResult"];
export type RetiredBy = Schemas["RetiredBy"];
export type MatchIn = Schemas["MatchIn"];
export type MatchCreate = Schemas["MatchCreate"];
export type MatchDetail = Schemas["MatchDetail"];
export type MatchFormat = Schemas["MatchFormat"];
export type MatchPatch = Schemas["MatchPatch"];
export type MatchOut = Schemas["MatchOut"];
export type TournamentIn = Schemas["TournamentIn"];
export type TournamentPatch = Schemas["TournamentPatch"];
export type TournamentOut = Schemas["TournamentOut"];
export type TournamentListResponse = Schemas["TournamentListResponse"];
export type TournamentDetail = Schemas["TournamentDetail"];
export type TournamentSessionRef = Schemas["TournamentSessionRef"];
/** Deterministic facts only (no AI text, no advice): Phase 4 decision 4. */
export type TournamentBrief = Schemas["TournamentBrief"];
export type BriefWindow = Schemas["BriefWindow"];
export type PreviousTournament = Schemas["PreviousTournament"];
export type ResultCounts = Schemas["ResultCounts"];
export type EquipmentKind = Schemas["EquipmentKind"];
export type EquipmentEventKind = Schemas["EquipmentEventKind"];
export type TensionUnit = Schemas["TensionUnit"];
export type EquipmentIn = Schemas["EquipmentIn"];
export type EquipmentPatch = Schemas["EquipmentPatch"];
export type EquipmentDetails = Schemas["EquipmentDetails"];
export type EquipmentOut = Schemas["EquipmentOut"];
export type EquipmentDetail = Schemas["EquipmentDetail"];
export type EquipmentListResponse = Schemas["EquipmentListResponse"];
export type EquipmentEventIn = Schemas["EquipmentEventIn"];
export type EquipmentEventOut = Schemas["EquipmentEventOut"];
/** Engine 0.3.0: weekly serve totals, a reported count (unit "serves", label "Reported"). */
export type WeeklyServes = Schemas["WeeklyServes"];
/** Sets, match minutes and the sets-based serve estimate of a week (2026-12-02, LOAD_MODEL.md section 9.4). */
export type WeeklyTennisCounts = Schemas["WeeklyTennisCounts"];
export type ServeDay = Schemas["ServeDay"];
/** Engine 0.3.0: dominant/non-dominant split of an upper-limb region (expert estimate). */
export type SideSplit = Schemas["SideSplit"];

/**
 * `PATCH /auth/profile` body: `handedness` (null clears, Phase 4), `display_name` (launch final),
 * `primary_sport` and/or `secondary_sports` (Phase 7; the list replaces the whole stored list).
 */
export type ProfilePatch = Schemas["ProfilePatch"];

// Sharing (Phase 5, docs/API.md "Sharing (Phase 5)", "Guardian links", "Shared reads",
// "Access log"). Nothing is shared by default; every shared read is recorded for the owner.
export type DataCategory = Schemas["DataCategory"];
export type GrantRole = Schemas["GrantRole"];
export type GrantStatus = Schemas["GrantStatus"];
export type GrantCreate = Schemas["GrantCreate"];
export type GrantPatch = Schemas["GrantPatch"];
export type GrantOut = Schemas["GrantOut"];
export type GrantListResponse = Schemas["GrantListResponse"];
export type SharingSummary = Schemas["SharingSummary"];
// Invitations (launch final L3, docs/API.md "Invitations"): the grantee's side of a grant.
export type InvitationOut = Schemas["InvitationOut"];
export type InvitationListResponse = Schemas["InvitationListResponse"];
export type InvitationDecision = Schemas["InvitationDecision"];
/** Accept "as seen": the role, categories, digest and end date the invitation list showed. */
export type InvitationAcceptRequest = Schemas["InvitationAcceptRequest"];
export type GuardianInviteCreated = Schemas["GuardianInviteCreated"];
export type GuardianLinkStatus = Schemas["GuardianLinkStatus"];
export type GuardianLinkOut = Schemas["GuardianLinkOut"];
export type GuardianLinkListResponse = Schemas["GuardianLinkListResponse"];
export type GuardianRedeemRequest = Schemas["GuardianRedeemRequest"];
export type GuardianMinorOut = Schemas["GuardianMinorOut"];
export type GuardianMinorsResponse = Schemas["GuardianMinorsResponse"];
export type GuardianGrantView = Schemas["GuardianGrantView"];
export type GuardianApproveRequest = Schemas["GuardianApproveRequest"];
export type SharedAthleteOut = Schemas["SharedAthleteOut"];
export type SharedAthletesResponse = Schemas["SharedAthletesResponse"];
export type SharedSessionOut = Schemas["SharedSessionOut"];
export type SharedSessionListResponse = Schemas["SharedSessionListResponse"];
export type SharedMatchListResponse = Schemas["SharedMatchListResponse"];
export type AccessLogItem = Schemas["AccessLogItem"];
export type AccessLogResponse = Schemas["AccessLogResponse"];

// Planning and coach digest (Phase 5, docs/API.md "Planning (Phase 5)", "Coach digest",
// docs/LOAD_MODEL.md section 10). A plan is structure only (a `ParsedSession` without notes,
// clarification or assumptions); a proposal is not a message.
export type PlanStatus = Schemas["PlanStatus"];
export type PlanCreate = Schemas["PlanCreate"];
export type PlannedSessionOut = Schemas["PlannedSessionOut"];
export type PlannedSessionListResponse = Schemas["PlannedSessionListResponse"];
export type PlanAcceptRequest = Schemas["PlanAcceptRequest"];
export type PlanAcceptResponse = Schemas["PlanAcceptResponse"];
export type GroupPlanCreate = Schemas["GroupPlanCreate"];
/** The fixed proposal titles (OpenAPI enum `ProposalTitle`, inlined on `GroupPlanCreate.title`). */
export type ProposalTitle = GroupPlanCreate["title"];
export type GroupPlanOut = Schemas["GroupPlanOut"];
export type GroupPlanListResponse = Schemas["GroupPlanListResponse"];
export type GroupRecipientOut = Schemas["GroupRecipientOut"];
/** Planned vs logged, both engine estimates in AU labelled "Estimated" (LOAD_MODEL 10.2). */
export type PlannedVsActual = Schemas["PlannedVsActual"];
export type RegionPlannedVsActual = Schemas["RegionPlannedVsActual"];
/** The coach exception digest (LOAD_MODEL 10.3): fixed-template, descriptive, never a ranking. */
export type CoachDigestResponse = Schemas["CoachDigestResponse"];
export type CoachDigestItem = Schemas["CoachDigestItem"];
export type DigestEntry = Schemas["DigestEntry"];
export type DigestObservation = Schemas["DigestObservation"];
/** What a coach proposed to a minor, copied to the minor's active guardians (read-only). */
export type GuardianProposalOut = Schemas["GuardianProposalOut"];
export type GuardianProposalListResponse = Schemas["GuardianProposalListResponse"];

// Wearable imports and reconciliation (Phase 6, docs/API.md "Imports", "Reconciliation"). An
// imported workout never counts toward load until the athlete links it or adds it as a session.
export type SourceApp = Schemas["SourceApp"];
export type ImportResult = Schemas["ImportResult"];
export type ImportCounts = Schemas["ImportCounts"];
/** `202` of `POST /imports/apple-health` (launch final L4): the parse runs in the background. */
export type ImportJobAccepted = Schemas["ImportJobAccepted"];
/** `GET /imports/jobs/{id}`: poll until `done` (counts) or `failed` (code and message). */
export type ImportJobOut = Schemas["ImportJobOut"];
export type ImportJobStatus = Schemas["ImportJobStatus"];
export type WorkoutStatus = Schemas["WorkoutStatus"];
export type WorkoutOut = Schemas["WorkoutOut"];
export type WorkoutReviewItem = Schemas["WorkoutReviewItem"];
export type WorkoutListResponse = Schemas["WorkoutListResponse"];
export type LinkSuggestionOut = Schemas["LinkSuggestionOut"];
export type SuggestedSession = Schemas["SuggestedSession"];
export type LinkRequest = Schemas["LinkRequest"];
export type AddAsSessionRequest = Schemas["AddAsSessionRequest"];
/** `GET /imports/workouts?status=`: one status or `all`. */
export type WorkoutStatusFilter = WorkoutStatus | "all";

// Provider connections (integrations, docs/API.md "Connections", docs/INTEGRATIONS.md). Owner-only;
// no token, scope or provider user id ever reaches the client.
export type ConnectionOut = Schemas["ConnectionOut"];
export type ConnectionsResponse = Schemas["ConnectionsResponse"];
export type ConnectionStartResponse = Schemas["ConnectionStartResponse"];
export type ConnectionSyncResponse = Schemas["ConnectionSyncResponse"];
export type Provider = ConnectionOut["provider"];
export type ConnectionStatus = ConnectionOut["status"];
export type ConnectionErrorCode = NonNullable<ConnectionOut["last_error_code"]>;

// Recovery (Phase 6, docs/LOAD_MODEL.md section 11.2): descriptive only, label "Measured".
export type RecoveryResponse = Schemas["RecoveryResponse"];
export type RecoveryMetricOut = Schemas["RecoveryMetricOut"];
export type RecoverySummary = Schemas["RecoverySummary"];
export type RecoveryPoint = Schemas["RecoveryPoint"];
export type RecoveryMetric = RecoveryMetricOut["metric"];

// Response analyses (Phase 6, docs/LOAD_MODEL.md section 11.3): associations only, with n.
export type Association = Schemas["Association"];
export type AssociationsResponse = Schemas["AssociationsResponse"];
export type AnalysisId = Association["analysis_id"];

// Ask Zamor (Phase 6, docs/COACH_QA.md): opt-in Q&A over the athlete's own logged data.
export type CoachQAStatus = Schemas["CoachQAStatus"];
export type CoachQAOptIn = Schemas["CoachQAOptIn"];
export type CoachQuestionIn = Schemas["CoachQuestionIn"];
export type CoachAskResponse = Schemas["CoachAskResponse"];
export type CoachAnswer = Schemas["CoachAnswer"];
export type AnswerParagraph = Schemas["AnswerParagraph"];
export type CitationOut = Schemas["CitationOut"];
export type RedirectKind = NonNullable<CoachAnswer["redirect_kind"]>;

// Legal (launch final L1, docs/API.md "Legal"): public, no auth.
export type LegalDocument = Schemas["LegalDocumentOut"];
/** `GET /legal`: the current versions signup must send as accepted. */
export type LegalVersions = Schemas["LegalVersionsOut"];
export type LegalKind = "privacy" | "terms";

// Organizations, teams and the shared record (Phase 7b, docs/API.md "Organizations and teams
// (Phase 7b)", "Records (Phase 7b)"). Membership is not consent: nothing here carries athlete
// data except a record the caller may read.
export type PrimaryUse = UserOut["primary_use"];
export type TeamRole = Schemas["TeamRole"];
export type MembershipStatus = Schemas["MembershipStatus"];
export type MembershipEndedReason = NonNullable<Schemas["MembershipOut"]["ended_reason"]>;
export type OrganizationCreate = Schemas["OrganizationCreate"];
export type OrganizationOut = Schemas["OrganizationOut"];
export type OrganizationListResponse = Schemas["OrganizationListResponse"];
export type TeamCreate = Schemas["TeamCreate"];
export type TeamOut = Schemas["TeamOut"];
export type TeamListResponse = Schemas["TeamListResponse"];
export type SeasonCreate = Schemas["SeasonCreate"];
export type SeasonOut = Schemas["SeasonOut"];
export type SeasonListResponse = Schemas["SeasonListResponse"];
export type RosterMemberOut = Schemas["RosterMemberOut"];
export type TeamRosterResponse = Schemas["TeamRosterResponse"];
export type MembershipInvitationCreate = Schemas["MembershipInvitationCreate"];
export type MembershipInvitationSent = Schemas["MembershipInvitationSent"];
export type MembershipInvitationSentListResponse = Schemas["MembershipInvitationSentListResponse"];
export type MembershipInvitationOut = Schemas["MembershipInvitationOut"];
export type MembershipInvitationListResponse = Schemas["MembershipInvitationListResponse"];
export type MembershipInvitationDecision = Schemas["MembershipInvitationDecision"];
export type MembershipOut = Schemas["MembershipOut"];
export type MembershipListResponse = Schemas["MembershipListResponse"];
export type MembershipEndResponse = Schemas["MembershipEndResponse"];
export type TransitionGrantItem = Schemas["TransitionGrantItem"];
export type TransitionSummaryItem = Schemas["TransitionSummaryItem"];
export type TransitionReportOut = Schemas["TransitionReportOut"];
export type TransitionReportListResponse = Schemas["TransitionReportListResponse"];

export type RecordType = Schemas["RecordType"];
export type RecordStatus = Schemas["RecordStatus"];
export type RecordCapabilities = Schemas["RecordCapabilities"];
export type PracticeNoteCreate = Schemas["PracticeNoteCreate"];
export type ClinicalNoteCreate = Schemas["ClinicalNoteCreate"];
export type RestrictionSummaryCreate = Schemas["RestrictionSummaryCreate"];
export type NutritionNoteCreate = Schemas["NutritionNoteCreate"];
export type PsychNoteCreate = Schemas["PsychNoteCreate"];
/** `POST /records` body, discriminated by `record_type`. */
export type RecordCreate = PracticeNoteCreate | ClinicalNoteCreate | RestrictionSummaryCreate | NutritionNoteCreate | PsychNoteCreate;
/** `POST /records/{id}/revisions` body, discriminated by `record_type`. */
export type RecordRevision =
  | Schemas["PracticeNoteRevision"]
  | Schemas["ClinicalNoteRevision"]
  | Schemas["RestrictionSummaryRevision"]
  | Schemas["NutritionNoteRevision"]
  | Schemas["PsychNoteRevision"];
export type RestrictionSummaryPayload = Schemas["RestrictionSummaryPayload"];
export type RecordListResponse = Schemas["RecordListResponse"];
/** One record version as the caller may see it (`RecordOut`, discriminated by `record_type`). */
export type RecordOut = RecordListResponse["items"][number];
export type RestrictionSummaryOut = Schemas["RestrictionSummaryOut"];
export type RecordVersionListResponse = Schemas["RecordVersionListResponse"];
export type RecordApproveRequest = Schemas["RecordApproveRequest"];
export type RestrictionShareConfirmation = Schemas["RestrictionShareConfirmation"];
export type RestrictionSharePreview = Schemas["RestrictionSharePreview"];
export type SummaryField = RestrictionSharePreview["fields_shown"][number];
export type RecipientOut = Schemas["RecipientOut"];
export type RecipientOptionsResponse = Schemas["RecipientOptionsResponse"];
export type ReceivedSummaryListResponse = Schemas["ReceivedSummaryListResponse"];

// Health problems and measurements (2026-12-04, docs/API.md): the athlete's own private records.
// No cause or condition-name field exists; a measurement is returned exactly as entered.
export type HealthProblemIn = Schemas["HealthProblemIn"];
export type HealthProblemOut = Schemas["HealthProblemOut"];
export type HealthProblemListResponse = Schemas["HealthProblemListResponse"];
export type HealthProblemSide = NonNullable<HealthProblemOut["side"]>;
export type DaysMissedBand = HealthProblemOut["days_missed_band"];
export type MeasurementIn = Schemas["MeasurementIn"];
export type MeasurementOut = Schemas["MeasurementOut"];
export type MeasurementListResponse = Schemas["MeasurementListResponse"];
export type MeasurementKind = MeasurementOut["kind"];
export type MeasurementKindOut = Schemas["MeasurementKindOut"];
export type MeasurementKindsResponse = Schemas["MeasurementKindsResponse"];

// Illness notes (docs/API.md "Illness notes", 2026-12-04): symptoms ticked on one day, whether
// the athlete trained, an optional private note. Owner-only; `guidance` is the server's.
export type IllnessNoteIn = Schemas["IllnessNoteIn"];
export type IllnessNoteOut = Schemas["IllnessNoteOut"];
export type IllnessNoteListResponse = Schemas["IllnessNoteListResponse"];
export type IllnessOptionsResponse = Schemas["IllnessOptionsResponse"];
export type IllnessSymptom = IllnessNoteIn["symptoms"][number];
export type IllnessTrained = IllnessNoteIn["trained"];
export type IllnessGuidance = IllnessNoteOut["guidance"];
