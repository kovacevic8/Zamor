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
