/**
 * TEMPORARY hand-written types for the Phase 3 endpoints.
 *
 * The backend for these endpoints is built in parallel (docs/PROGRESS.md "Phase 3 — plan",
 * tasks T1, T2 and T4), so the generated schema (`src/lib/api/schema.d.ts`) does not have them
 * yet. Every shape below is copied from the plan's "Fixed interfaces" and must not drift from
 * it. In T5b, `npm run gen:api` regenerates the schema and this file is replaced by aliases
 * into `components["schemas"]` in `src/lib/api/types.ts`, like every Phase 1 and 2 type; the
 * fixtures in `src/test/phase3Fixtures.ts` are then type-checked against the real contract.
 */
import type { ParseResponse, RegionSummary } from "@/lib/api/types";

// --- Personal vocabulary (`/api/v1/vocabulary`) ----------------------------------------------

/** A phrase the athlete confirmed maps to one knowledge-base activity (exact matches skip the LLM). */
export type VocabularyItem = {
  id: string;
  /** The phrase as the backend normalised it (lower case, collapsed whitespace). */
  phrase_normalized: string;
  canonical_id: string;
  /** The knowledge-base activity's display name, so the UI never shows a bare id. */
  activity_name: string;
  /** ISO timestamp. */
  confirmed_at: string;
};

export type VocabularyListResponse = {
  kb_version: string;
  items: VocabularyItem[];
};

/** `POST /vocabulary` upserts by normalised phrase. */
export type VocabularyCreateRequest = {
  phrase: string;
  canonical_id: string;
};

// --- Daily wellness check-in (`/api/v1/wellness`) --------------------------------------------

export type WellnessMetric = "sleep_quality" | "fatigue" | "stress" | "soreness";

/** How today compares with the athlete's own 28-day mean; null until three days are logged. */
export type VsUsual = "about your usual" | "above your usual" | "below your usual";

/** `PUT /wellness/{date}`: the four 1-7 ratings and an optional note (<= 500 characters). */
export type WellnessUpsertRequest = {
  sleep_quality: number;
  fatigue: number;
  stress: number;
  soreness: number;
  note: string | null;
};

export type WellnessBaseline = {
  metric: WellnessMetric;
  /** The 28-day mean over logged days; null under three logged days. */
  mean_28d: number | null;
  days_logged: number;
};

export type WellnessCheckin = WellnessUpsertRequest & {
  /** `YYYY-MM-DD` */
  date: string;
  /** Per metric, this day against the athlete's 28-day mean before it; null under three earlier days. */
  vs_usual: Record<WellnessMetric, VsUsual | null>;
  /** The means this day was compared with (the backend sends them; optional until T5b confirms). */
  baselines?: WellnessBaseline[];
};

/** `GET /wellness?start=&end=` (at most 90 days). */
export type WellnessRangeResponse = {
  items: WellnessCheckin[];
  baselines: WellnessBaseline[];
  start: string;
  end: string;
};

// --- Soreness and pain log (`/api/v1/soreness`) ----------------------------------------------

export type SorenessKind = "soreness" | "pain";

/** Why the professional-help guidance is shown: pain >= 7/10, or pain on 3+ consecutive days. */
export type GuidanceReason = "severe" | "persistent";

/**
 * Computed server-side (AC3.4). `message` is one backend constant that passed the safety
 * checker; the UI renders it verbatim and never substitutes its own wording.
 */
export type SorenessGuidance = {
  show: boolean;
  reasons: GuidanceReason[];
  message: string | null;
};

export type SorenessCreateRequest = {
  /** `YYYY-MM-DD` */
  date: string;
  /** A knowledge-base body region id (`src/lib/load/regions.ts`). */
  region_id: string;
  /** 0-10 */
  severity: number;
  kind: SorenessKind;
  note: string | null;
};

export type SorenessEntry = SorenessCreateRequest & {
  id: string;
  region_name: string;
  guidance: SorenessGuidance;
};

/** `GET /soreness?start=&end=`: the entries plus the current guidance per region. */
export type SorenessRangeResponse = {
  items: SorenessEntry[];
  start: string;
  end: string;
  guidance_by_region: Record<string, SorenessGuidance>;
};

// --- Weekly narrative report (`/api/v1/reports/weekly`) --------------------------------------

/**
 * `ok`: the model's paragraphs passed the safety checker and every claim cites a session.
 * `fallback`: the checker rejected the text; `paragraphs` carries the backend's SAFE_FALLBACK.
 * `unavailable`: nothing could be generated (no model, no sessions); nothing to render but a notice.
 */
export type ReportStatus = "ok" | "fallback" | "unavailable";

export type ReportParagraph = {
  text: string;
  /** The sessions this paragraph relies on (AC3.5); the UI links each one. */
  session_ids: string[];
};

export type WeeklyReport = {
  week_start: string;
  status: ReportStatus;
  paragraphs: ReportParagraph[];
  model: string;
  prompt_version: string;
  /** ISO timestamp, or null when nothing was generated. */
  generated_at: string | null;
  errors: string[];
};

// --- Additions to existing responses ---------------------------------------------------------

/** How a draft was produced: the model, an exact vocabulary match, or a replay of the last session. */
export type ParsePath = "llm" | "vocabulary" | "repeat";

/** `POST /sessions/parse` gains `path`; optional here until the schema is regenerated in T5b. */
export type ParseResponseWithPath = ParseResponse & { path?: ParsePath };

/** Engine 0.2.4: per-region deltas with the same null rules as the week-level fields. */
export type RegionBaselines = {
  change_vs_previous_week_pct?: number | null;
  change_vs_4_week_average_pct?: number | null;
};

export type RegionSummaryWithBaselines = RegionSummary & RegionBaselines;

/** Reads the engine 0.2.4 fields off a region; both are absent on older summaries. */
export function regionBaselines(region: RegionSummary): Required<RegionBaselines> {
  const extended = region as RegionSummaryWithBaselines;
  return {
    change_vs_previous_week_pct: extended.change_vs_previous_week_pct ?? null,
    change_vs_4_week_average_pct: extended.change_vs_4_week_average_pct ?? null,
  };
}
