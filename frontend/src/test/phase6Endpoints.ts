/**
 * Stateful stand-ins for the Phase 6 endpoints, re-exported by `fixtureEndpoints.ts` (so every
 * screen test that mocks `@/lib/api/endpoints` with it gets them) and reset by its
 * `resetFixtureState()`. Behaviour follows docs/API.md:
 *
 * - `importAppleHealth`: reports upload progress (50%, then 100%) and answers `202` with a job id;
 *   `getImportJob` answers that job (`done` with `IMPORT_RESULT_FIXTURE`'s counts on the first
 *   read). The names in `IMPORT_FILE_NAMES` give 413 / 415 / 429, a failed job, or one that
 *   stays `processing`; an unknown job id is 404.
 * - Workouts: link / unlink / add / ignore / restore / delete move a workout between statuses
 *   and refuse the wrong state with 409 `invalid_workout_state`; add requires `session_rpe`.
 * - `deleteRecovery(source)` empties the metrics selected from that source (all metrics with no
 *   source) and drops it from `other_sources`; `setFixtureRecoveryEmpty` empties everything.
 * - Ask Zamor: off until `setCoachQAOptIn(true)`; questions containing an `ASK_TRIGGERS` phrase
 *   pick the outcome; redirects are never counted; past the daily limit 429 `coach_qa_limit`.
 */
import { validationFailure } from "./validationFixtures";
import { vi } from "vitest";
import { ApiError, type ApiUploadOptions } from "@/lib/api/client";
import type {
  AddAsSessionRequest,
  AssociationsResponse,
  CoachAskResponse,
  CoachQAStatus,
  ImportJobAccepted,
  ImportJobOut,
  LinkRequest,
  RecoveryResponse,
  RecoveryMetricOut,
  RedirectKind,
  SourceApp,
  WorkoutListResponse,
  WorkoutOut,
  WorkoutStatusFilter,
} from "@/lib/api/types";
import {
  ANSWER_CITATIONS,
  ANSWER_PARAGRAPHS,
  ASK_TRIGGERS,
  ASSOCIATIONS_FIXTURE,
  COACH_FIXED_TEXTS,
  ENGINE_VERSION,
  IMPORT_FILE_NAMES,
  IMPORT_INVALID_MESSAGE,
  IMPORT_RESULT_FIXTURE,
  IMPORT_RETRY_AFTER,
  PHASE6_IDS,
  PHASE6_TODAY,
  TENNIS_SUGGESTION,
  emptyMetric,
  recoveryResponse,
  seededCoachStatus,
  seededRecoveryMetrics,
  seededWorkouts,
} from "./phase6Fixtures";

let workouts: WorkoutOut[] = seededWorkouts();
let recoveryMetrics: RecoveryMetricOut[] = seededRecoveryMetrics();
let coachStatus: CoachQAStatus = seededCoachStatus();
let importJobs = new Map<string, ImportJobOut>();
let importJobSeq = 0;

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

function fail(status: number, code: string, message: string, retryAfter?: number): Promise<never> {
  return Promise.reject(new ApiError({ status, code, message, retryAfter }));
}

function notFound(): Promise<never> {
  return fail(404, "not_found", "Not found.");
}

function invalidState(): Promise<never> {
  return fail(409, "invalid_workout_state", "This workout has already been reviewed. Undo that first to change it.");
}

function update(id: string, change: (workout: WorkoutOut) => WorkoutOut): Promise<WorkoutOut> {
  const index = workouts.findIndex((item) => item.id === id);
  const current = workouts[index];
  if (!current) return notFound();
  const next = change(current);
  workouts = workouts.map((item, position) => (position === index ? next : item));
  return settle(next);
}

/** Session ids a fixture workout is linked to or was added as (`SessionSummary.wearable_linked`). */
export function wearableLinkedSessionIds(): Set<string> {
  const ids = new Set<string>();
  for (const workout of workouts) {
    if (workout.linked_session_id) ids.add(workout.linked_session_id);
    if (workout.created_session_id) ids.add(workout.created_session_id);
  }
  return ids;
}

// --- Imports ---------------------------------------------------------------------------------

export const importAppleHealth = vi.fn((file: File, options: ApiUploadOptions = {}): Promise<ImportJobAccepted> => {
  options.onProgress?.({ loaded: Math.floor(file.size / 2), total: file.size });
  if (file.name === IMPORT_FILE_NAMES.tooLarge) {
    return fail(413, "import_too_large", "That file is too large to import (the limit is 512 MB). Nothing was imported.");
  }
  if (file.name === IMPORT_FILE_NAMES.unsupported) {
    return fail(415, "unsupported_import_file", "Upload the Apple Health export as a .zip file or as export.xml.");
  }
  if (file.name === IMPORT_FILE_NAMES.rateLimited) {
    return fail(429, "rate_limited", "Too many imports. Please try again later.", IMPORT_RETRY_AFTER);
  }
  options.onProgress?.({ loaded: file.size, total: file.size });
  importJobSeq += 1;
  const jobId = `f0000000-0000-4000-8000-${String(importJobSeq).padStart(12, "0")}`;
  const base: ImportJobOut = {
    job_id: jobId,
    status: "processing",
    source_app: "apple_health",
    counts: null,
    batch_id: null,
    error_code: null,
    error_message: null,
    created_at: `${PHASE6_TODAY}T12:00:00Z`,
    finished_at: null,
  };
  const finished = `${PHASE6_TODAY}T12:00:05Z`;
  const job: ImportJobOut =
    file.name === IMPORT_FILE_NAMES.processing
      ? base
      : file.name === IMPORT_FILE_NAMES.invalid
        ? { ...base, status: "failed", error_code: "invalid_import", error_message: IMPORT_INVALID_MESSAGE, finished_at: finished }
        : { ...base, status: "done", counts: { ...IMPORT_RESULT_FIXTURE.counts }, batch_id: IMPORT_RESULT_FIXTURE.batch_id, finished_at: finished };
  importJobs.set(jobId, job);
  return settle({ job_id: jobId, status: "processing" });
});

export const getImportJob = vi.fn((jobId: string): Promise<ImportJobOut> => {
  const job = importJobs.get(jobId);
  return job ? settle({ ...job }) : notFound();
});

// --- Reconciliation --------------------------------------------------------------------------

export const WORKOUTS_PAGE_SIZE = 50;

export const listWorkouts = vi.fn((status: WorkoutStatusFilter = "unreviewed", limit: number = 50, offset: number = 0): Promise<WorkoutListResponse> => {
  const matching = workouts.filter((item) => status === "all" || item.status === status);
  const page = matching.slice(offset, offset + limit);
  return settle({
    items: page.map((item) => ({
      workout: item,
      suggestion: item.status === "unreviewed" && item.id === PHASE6_IDS.tennisWorkout ? TENNIS_SUGGESTION : null,
    })),
    total: matching.length,
    limit,
    offset,
    engine_version: ENGINE_VERSION,
  });
});

export const linkWorkout = vi.fn((id: string, body: LinkRequest): Promise<WorkoutOut> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  if (current.status !== "unreviewed") return invalidState();
  if (workouts.some((item) => item.linked_session_id === body.session_id || item.created_session_id === body.session_id)) {
    return fail(409, "session_already_linked", "That session is already linked to another imported workout.");
  }
  return update(id, (item) => ({ ...item, status: "linked", linked_session_id: body.session_id, duration_replaced: body.use_wearable_duration }));
});

export const unlinkWorkout = vi.fn((id: string): Promise<WorkoutOut> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  if (current.status !== "linked") return invalidState();
  return update(id, (item) => ({ ...item, status: "unreviewed", linked_session_id: null, duration_replaced: false }));
});

export const addWorkoutAsSession = vi.fn((id: string, body: AddAsSessionRequest): Promise<WorkoutOut> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  if (current.status !== "unreviewed") return invalidState();
  if (!Number.isInteger(body.session_rpe) || body.session_rpe < 0 || body.session_rpe > 10) {
    return Promise.reject(validationFailure("session_rpe", "less_than_equal", "Input should be less than or equal to 10"));
  }
  return update(id, (item) => ({ ...item, status: "added", created_session_id: PHASE6_IDS.newSession }));
});

export const ignoreWorkout = vi.fn((id: string): Promise<WorkoutOut> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  if (current.status !== "unreviewed") return invalidState();
  return update(id, (item) => ({ ...item, status: "ignored" }));
});

export const restoreWorkout = vi.fn((id: string): Promise<WorkoutOut> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  const orphan = (current.status === "linked" && current.linked_session_id === null) || (current.status === "added" && current.created_session_id === null);
  if (current.status !== "ignored" && !orphan) return invalidState();
  return update(id, (item) => ({ ...item, status: "unreviewed", duration_replaced: false }));
});

export const deleteWorkout = vi.fn((id: string): Promise<void> => {
  const current = workouts.find((item) => item.id === id);
  if (!current) return notFound();
  if (current.linked_session_id !== null || current.created_session_id !== null) return invalidState();
  workouts = workouts.filter((item) => item.id !== id);
  return settle(undefined);
});

// --- Recovery and analyses -------------------------------------------------------------------

export const getRecovery = vi.fn((): Promise<RecoveryResponse> => settle(recoveryResponse(recoveryMetrics)));

export const deleteRecovery = vi.fn((sourceApp?: SourceApp): Promise<void> => {
  // One source: a metric that source was selected for empties; others only lose it from
  // `other_sources`. No source: everything empties.
  recoveryMetrics = recoveryMetrics.map((metric) =>
    sourceApp === undefined || metric.source_app === sourceApp
      ? emptyMetric(metric.metric)
      : { ...metric, other_sources: (metric.other_sources ?? []).filter((app) => app !== sourceApp) },
  );
  return settle(undefined);
});

/** Replaces the recovery metrics (e.g. with `rmssdMetric()` from a provider). */
export function setFixtureRecoveryMetrics(metrics: RecoveryMetricOut[]): void {
  recoveryMetrics = metrics;
}

/** Adds workouts (newest first is kept by the caller), e.g. `whoopWorkouts()`. */
export function addFixtureWorkouts(extra: WorkoutOut[]): void {
  workouts = [...extra, ...workouts];
}

export function setFixtureRecoveryEmpty(): void {
  recoveryMetrics = recoveryMetrics.map((metric) => emptyMetric(metric.metric));
}

export const getAssociations = vi.fn((): Promise<AssociationsResponse> => settle(ASSOCIATIONS_FIXTURE));

// --- Ask Zamor -------------------------------------------------------------------------------

export const getCoachQAStatus = vi.fn((): Promise<CoachQAStatus> => settle({ ...coachStatus }));

export const setCoachQAOptIn = vi.fn((enabled: boolean): Promise<CoachQAStatus> => {
  coachStatus = { ...coachStatus, enabled, enabled_at: enabled ? "2026-10-11T09:00:00Z" : coachStatus.enabled_at };
  return settle({ ...coachStatus });
});

export function setFixtureCoachStatus(change: Partial<CoachQAStatus>): void {
  coachStatus = { ...coachStatus, ...change };
}

function fixed(status: "redirected" | "not_in_data" | "fallback", text: string, redirectKind: RedirectKind | null): CoachAskResponse {
  return {
    answer: { status, paragraphs: [{ text, citations: [] }], redirect_kind: redirectKind, prompt_version: "1.1.0" },
    citations: {},
    remaining_today: coachStatus.remaining_today,
  };
}

export const askCoach = vi.fn((question: string): Promise<CoachAskResponse> => {
  if (!coachStatus.enabled) {
    return fail(409, "coach_qa_not_enabled", "Ask Zamor is off. Turn it on in settings to ask questions about your logged training.");
  }
  const text = question.trim();
  if (text.length === 0) return Promise.reject(validationFailure("question", "string_too_short", "String should have at least 1 character"));
  if (text.length > 300) return Promise.reject(validationFailure("question", "string_too_long", "String should have at most 300 characters"));
  // Redirects: no model call, never counted, answered past the limit (docs/COACH_QA.md).
  if (text.includes(ASK_TRIGGERS.crisis)) return settle(fixed("redirected", COACH_FIXED_TEXTS.crisis, "crisis"));
  if (text.includes(ASK_TRIGGERS.wellbeing)) return settle(fixed("redirected", COACH_FIXED_TEXTS.wellbeing, "wellbeing"));
  if (text.includes(ASK_TRIGGERS.injuryPrediction)) return settle(fixed("redirected", COACH_FIXED_TEXTS.injury_prediction, "injury_prediction"));
  if (text.includes(ASK_TRIGGERS.health)) return settle(fixed("redirected", COACH_FIXED_TEXTS.health, "health"));
  if (coachStatus.remaining_today <= 0) {
    return fail(429, "coach_qa_limit", `You can ask Zamor ${String(coachStatus.daily_limit)} questions a day. Please try again tomorrow.`, 3600);
  }
  if (text.includes(ASK_TRIGGERS.unavailable)) {
    coachStatus = { ...coachStatus, used_today: coachStatus.used_today + 1, remaining_today: coachStatus.remaining_today - 1 };
    return fail(503, "coach_qa_unavailable", "Ask Zamor is temporarily unavailable. Please try again shortly.");
  }
  coachStatus = { ...coachStatus, used_today: coachStatus.used_today + 1, remaining_today: coachStatus.remaining_today - 1 };
  if (text.includes(ASK_TRIGGERS.notInData)) return settle(fixed("not_in_data", COACH_FIXED_TEXTS.not_in_data, null));
  if (text.includes(ASK_TRIGGERS.fallback)) return settle(fixed("fallback", COACH_FIXED_TEXTS.fallback, null));
  return settle({
    answer: { status: "answered", paragraphs: ANSWER_PARAGRAPHS.map((p) => ({ ...p, citations: [...p.citations] })), redirect_kind: null, prompt_version: "1.1.0" },
    citations: ANSWER_CITATIONS,
    remaining_today: coachStatus.remaining_today,
  });
});

export const PHASE6_FIXTURE_FNS = [
  importAppleHealth,
  getImportJob,
  listWorkouts,
  linkWorkout,
  unlinkWorkout,
  addWorkoutAsSession,
  ignoreWorkout,
  restoreWorkout,
  deleteWorkout,
  getRecovery,
  deleteRecovery,
  getAssociations,
  getCoachQAStatus,
  setCoachQAOptIn,
  askCoach,
] as const;

export function resetPhase6FixtureState(): void {
  workouts = seededWorkouts();
  recoveryMetrics = seededRecoveryMetrics();
  coachStatus = seededCoachStatus();
  importJobs = new Map();
  importJobSeq = 0;
  for (const fn of PHASE6_FIXTURE_FNS) fn.mockClear();
}
