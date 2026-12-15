/**
 * Named aliases for the Phase 3 schemas (docs/API.md "Vocabulary", "Wellness", "Soreness and
 * pain", "Weekly report (Phase 3)"). Nothing here is hand-written: every type is a lookup into
 * the generated `components["schemas"]` (`src/lib/api/schema.d.ts`, `npm run gen:api`), so a
 * backend change shows up as a type error after regeneration. The names are the ones the
 * Phase 3 screens were built against on fixtures (T5a).
 */
import type { Schemas } from "@/lib/api/types";

// --- Personal vocabulary (`/api/v1/vocabulary`) ----------------------------------------------

/** A phrase the athlete confirmed maps to one knowledge-base activity (exact matches skip the LLM). */
export type VocabularyItem = Schemas["VocabularyEntryOut"];
export type VocabularyListResponse = Schemas["VocabularyListResponse"];
/** `POST /vocabulary` upserts by normalised phrase. */
export type VocabularyCreateRequest = Schemas["VocabularyEntryIn"];

// --- Daily wellness check-in (`/api/v1/wellness`) --------------------------------------------

export type WellnessBaseline = Schemas["WellnessBaseline"];
export type WellnessMetric = WellnessBaseline["metric"];
/** `PUT /wellness/{date}`: the four 1-7 ratings and an optional note (<= 500 characters). */
export type WellnessUpsertRequest = Schemas["WellnessIn"];
/** A check-in with its "vs your usual" descriptors (null under three earlier logged days). */
export type WellnessCheckin = Schemas["WellnessOut"];
/** One value against the athlete's own 28 days before it (status, fixed label, days used). */
export type WellnessComparison = Schemas["WellnessComparison"];
export type ComparisonStatus = WellnessComparison["status"];
/** The four ratings plus hours slept. */
export type ComparisonMetric = WellnessMetric | "sleep_hours";
/** Self-reported hours slept around one date: 7-day mean and the 28 days before. */
export type SleepHoursSummary = Schemas["SleepHoursSummary"];
/** How a day compares with the athlete's own 28-day mean. */
export type VsUsual = NonNullable<WellnessCheckin["vs_usual"][string]>;
/** `GET /wellness?start=&end=` (at most 90 days). */
export type WellnessRangeResponse = Schemas["WellnessRangeResponse"];

// --- Soreness and pain log (`/api/v1/soreness`) ----------------------------------------------

export type SorenessCreateRequest = Schemas["SorenessIn"];
export type SorenessKind = SorenessCreateRequest["kind"];
/**
 * Computed server-side (AC3.4). `message` is one backend constant that passed the safety
 * checker; the UI renders it verbatim and never substitutes its own wording.
 */
export type SorenessGuidance = Schemas["Guidance"];
/** A reason code (`changed_training`, `flag:<tick>`, `several_days`, `over_three_weeks`, `rated_high`, `symptom:<id>`). */
export type GuidanceReason = SorenessGuidance["reasons"][number];
export type SorenessEntry = Schemas["SorenessOut"];
/**
 * `POST /soreness`: the stored entry plus `guidance_today`, the region's guidance as of today
 * (equal to `guidance` for an entry dated today; for a back-filled entry it says at once whether
 * the guidance applies now).
 */
export type SorenessCreateResponse = Schemas["SorenessCreateResponse"];
/** `GET /soreness?start=&end=`: the entries plus the current guidance per region. */
export type SorenessRangeResponse = Schemas["SorenessRangeResponse"];

/** One row of `guidance_by_area`: the guidance for one body area and side. */
export type AreaGuidance = Schemas["AreaGuidance"];
/** One reason behind the fixed sentence: a stable code plus the server's fixed text. */
export type GuidanceReasonDetail = Schemas["GuidanceReasonOut"];
/** `GET /soreness/areas`: the 18 body areas, sides, training answers and ticks, with labels. */
export type BodyAreasResponse = Schemas["BodyAreasResponse"];
export type BodyArea = Schemas["BodyAreaOut"];
export type PainLogOption = Schemas["OptionOut"];
export type SorenessSide = NonNullable<SorenessCreateRequest["side"]>;
export type SorenessParticipation = NonNullable<SorenessCreateRequest["participation"]>;
export type SorenessFlag = NonNullable<SorenessCreateRequest["flags"]>[number];
/** `GET /safety-info`: the two static notes, rendered verbatim. */
export type SafetyNotesResponse = Schemas["SafetyNotesResponse"];
export type SafetyNote = Schemas["SafetyNoteOut"];

// --- Weekly narrative report (`/api/v1/reports/weekly`) --------------------------------------

export type WeeklyReport = Schemas["WeeklyReportResponse"];
export type ReportParagraph = Schemas["WeeklyReportParagraph"];
/** `ok` / `fallback` (the backend's SAFE_FALLBACK paragraph) / `unavailable` (nothing to show). */
export type ReportStatus = WeeklyReport["status"];

// --- Additions to existing responses ---------------------------------------------------------

/** How a draft was produced: the model, an exact vocabulary match, or a replay of the last session. */
export type ParsePath = Schemas["ParseResponse"]["path"];
