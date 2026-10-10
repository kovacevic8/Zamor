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
export type Units = Schemas["Units"];

// Auth
export type SignupRequest = Schemas["SignupRequest"];
export type LoginRequest = Schemas["LoginRequest"];
export type AuthResponse = Schemas["AuthResponse"];
export type UserOut = Schemas["UserOut"];
export type AthleteOut = Schemas["AthleteOut"];
export type ErrorDetail = Schemas["ErrorDetail"];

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
export type SportShare = Schemas["SportShare"];
export type Contributor = Schemas["Contributor"];
export type RegionSummary = Schemas["RegionSummary"];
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
