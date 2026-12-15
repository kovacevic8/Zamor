"use client";

/**
 * Data hooks for the Phase 3 screens (check-in, soreness log, saved phrases, weekly
 * narrative), on the typed endpoints in `@/lib/api/endpoints`. Reads return
 * `{ data, loading, error, reload }` through the Phase 2 `useLoadRequest`; the mutation hooks
 * return a named async function plus `busy` / `error`. A 401 from the API redirects to /login
 * (`useUnauthorizedRedirect`) instead of surfacing as an error, like every other screen. The
 * unit tests mock the endpoints module with `src/test/fixtureEndpoints.ts`.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { isApiError, type ApiError } from "@/lib/api/client";
import {
  createSoreness,
  createVocabulary,
  deleteSoreness as deleteSorenessEndpoint,
  deleteVocabulary,
  getSafetyInfo,
  getSoreness,
  getSorenessAreas,
  getWeeklyReport,
  getWellness,
  listVocabulary,
  putWellness,
  regenerateWeeklyReport,
} from "@/lib/api/endpoints";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { addDays } from "@/lib/load/week";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import type {
  BodyAreasResponse,
  SafetyNotesResponse,
  SorenessCreateRequest,
  SorenessCreateResponse,
  SorenessRangeResponse,
  VocabularyItem,
  VocabularyListResponse,
  WeeklyReport,
  WellnessCheckin,
  WellnessRangeResponse,
  WellnessUpsertRequest,
} from "./types";

export type DateRange = { start: string; end: string };

/** How much history the Body screen and /you show. */
export const RECENT_DAYS = 14;

/** The `RECENT_DAYS` days ending on `end` (inclusive). */
export function lastDaysRange(end: string, days: number = RECENT_DAYS): DateRange {
  return { start: addDays(end, -(days - 1)), end };
}

function rangeKey(range: DateRange | null): string | null {
  return range ? `${range.start}..${range.end}` : null;
}

function rangeFromKey(key: string): DateRange {
  const [start = "", end = ""] = key.split("..");
  return { start, end };
}

export const VOCABULARY_FETCH_ERROR = "Couldn't fetch your saved phrases. Please try again.";
export const WELLNESS_FETCH_ERROR = "Couldn't fetch your check-ins. Please try again.";
export const SORENESS_FETCH_ERROR = "Couldn't fetch your soreness and pain entries. Please try again.";
export const REPORT_FETCH_ERROR = "Couldn't fetch this week's summary. Please try again.";

const fetchVocabulary = () => listVocabulary();
const fetchWellness = (key: string) => {
  const { start, end } = rangeFromKey(key);
  return getWellness(start, end);
};
const fetchSoreness = (key: string) => {
  const { start, end } = rangeFromKey(key);
  return getSoreness(start, end);
};
const fetchReport = (start: string) => getWeeklyReport(start);

/** `GET /vocabulary`: the athlete's saved phrases, sorted by phrase. */
export function useVocabulary(): AsyncState<VocabularyListResponse> {
  return useLoadRequest("vocabulary", fetchVocabulary, VOCABULARY_FETCH_ERROR);
}

/** `GET /wellness?start=&end=` for `range` (null = not known yet, nothing is fetched). */
export function useWellness(range: DateRange | null): AsyncState<WellnessRangeResponse> {
  return useLoadRequest(rangeKey(range), fetchWellness, WELLNESS_FETCH_ERROR);
}

/** `GET /soreness?start=&end=` for `range` (null = not known yet, nothing is fetched). */
export function useSoreness(range: DateRange | null): AsyncState<SorenessRangeResponse> {
  return useLoadRequest(rangeKey(range), fetchSoreness, SORENESS_FETCH_ERROR);
}

export const BODY_AREAS_FETCH_ERROR = "Couldn't fetch the list of body areas. Please try again.";
const fetchBodyAreas = () => getSorenessAreas();
const fetchSafetyInfo = () => getSafetyInfo();

/** `GET /soreness/areas`: the 18 body areas, sides, training answers and ticks (null `enabled` = not fetched). */
export function useBodyAreas(enabled = true): AsyncState<BodyAreasResponse> {
  return useLoadRequest(enabled ? "body-areas" : null, fetchBodyAreas, BODY_AREAS_FETCH_ERROR);
}

/** `GET /safety-info`: the two static notes. A failure shows nothing (the notes are extra, never a blocker). */
export function useSafetyNotes(enabled = true): AsyncState<SafetyNotesResponse> {
  return useLoadRequest(enabled ? "safety-info" : null, fetchSafetyInfo, "");
}

/** `GET /reports/weekly?start=`: the week's narrative (generated on first view). */
export function useWeeklyReport(start: string | null): AsyncState<WeeklyReport> {
  return useLoadRequest(start, fetchReport, REPORT_FETCH_ERROR);
}

// --- Mutations -------------------------------------------------------------------------------

export type MutationState<Args extends unknown[], Result> = {
  /** Runs the request; resolves to null after a failure (see `error`) or a 401 redirect. */
  run: (...args: Args) => Promise<Result | null>;
  busy: boolean;
  error: string | null;
  /** HTTP status of the last failure (0 for a network error), null after a success. */
  status: number | null;
  /** API error code of the last failure (e.g. `email_not_verified`), null otherwise. */
  code: string | null;
  clearError: () => void;
};

/**
 * One in-flight request with its error. `describe` can turn a specific `ApiError` into
 * athlete-facing copy (the 429 of "Regenerate"); any other API message is shown as the server
 * wrote it, and anything else becomes `fallback`.
 */
export function useMutation<Args extends unknown[], Result>(
  fn: (...args: Args) => Promise<Result>,
  fallback: string,
  describe?: (status: number, code: string, error: ApiError) => string | null,
): MutationState<Args, Result> {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const fnRef = useRef(fn);
  const describeRef = useRef(describe);

  useEffect(() => {
    fnRef.current = fn;
    describeRef.current = describe;
  }, [fn, describe]);

  const run = useCallback(
    async (...args: Args): Promise<Result | null> => {
      setBusy(true);
      setError(null);
      setStatus(null);
      setCode(null);
      try {
        const result = await fnRef.current(...args);
        setBusy(false);
        return result;
      } catch (cause: unknown) {
        setBusy(false);
        if (redirectIfUnauthorized(cause)) return null;
        if (isApiError(cause)) {
          setStatus(cause.status);
          setCode(cause.code);
          setError(describeRef.current?.(cause.status, cause.code, cause) ?? cause.message);
        } else {
          setStatus(0);
          setError(fallback);
        }
        return null;
      }
    },
    [fallback, redirectIfUnauthorized],
  );

  const clearError = useCallback(() => {
    setError(null);
    setStatus(null);
    setCode(null);
  }, []);

  return { run, busy, error, status, code, clearError };
}

export const CHECKIN_SAVE_ERROR = "Couldn't save your check-in. Please try again.";
export const SORENESS_SAVE_ERROR = "Couldn't save that entry. Please try again.";
export const SORENESS_DELETE_ERROR = "Couldn't delete that entry. Please try again.";
export const PHRASE_SAVE_ERROR = "Couldn't save that phrase. Please try again.";
export const PHRASE_DELETE_ERROR = "Couldn't delete that phrase. Please try again.";
export const REGENERATE_ERROR = "Couldn't write the summary again. Please try again.";
/** The 429 of `POST /reports/weekly/regenerate` (three manual regenerations per day). */
export const REGENERATE_LIMIT_MESSAGE = "You can regenerate again tomorrow.";

/** `PUT /wellness/{date}` */
export function useSaveCheckin(): {
  saveCheckin: (date: string, body: WellnessUpsertRequest) => Promise<WellnessCheckin | null>;
  saving: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(putWellness, CHECKIN_SAVE_ERROR);
  return { saveCheckin: run, saving: busy, error, clearError };
}

/** `POST /soreness` */
export function useLogSoreness(): {
  logSoreness: (body: SorenessCreateRequest) => Promise<SorenessCreateResponse | null>;
  saving: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(createSoreness, SORENESS_SAVE_ERROR);
  return { logSoreness: run, saving: busy, error, clearError };
}

/** `DELETE /soreness/{id}` */
export function useDeleteSoreness(): {
  deleteSoreness: (id: string) => Promise<void | null>;
  deleting: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(deleteSorenessEndpoint, SORENESS_DELETE_ERROR);
  return { deleteSoreness: run, deleting: busy, error, clearError };
}

/**
 * The 422 code of `POST /vocabulary` for a repeat phrase ("the usual", "same as last time"):
 * those words replay a session, so they can't be saved. Its API message is shown as written.
 */
export const RESERVED_PHRASE_CODE = "reserved_phrase";

/** A "Remember this" phrase that was not saved; `message` is the API's wording for a reserved phrase, else null. */
export type PhraseNotSaved = { phrase: string; message: string | null };

export type RememberOutcome = { ok: true; item: VocabularyItem } | ({ ok: false } & PhraseNotSaved);

/**
 * `POST /vocabulary` ("Remember this"). Resolves to the saved item or to why it was not saved:
 * a `reserved_phrase` 422 carries the API's message; anything else carries null (the screens
 * then use their generic "couldn't be saved for next time" copy). A 401 redirects to /login.
 */
export function useRememberPhrase(): {
  rememberPhrase: (phrase: string, canonicalId: string) => Promise<RememberOutcome>;
  saving: boolean;
  error: string | null;
  clearError: () => void;
} {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rememberPhrase = useCallback(
    async (phrase: string, canonicalId: string): Promise<RememberOutcome> => {
      setSaving(true);
      setError(null);
      try {
        const item = await createVocabulary({ phrase, canonical_id: canonicalId });
        setSaving(false);
        return { ok: true, item };
      } catch (cause: unknown) {
        setSaving(false);
        if (redirectIfUnauthorized(cause)) return { ok: false, phrase, message: null };
        const reserved = isApiError(cause) && cause.code === RESERVED_PHRASE_CODE ? cause.message : null;
        setError(reserved ?? PHRASE_SAVE_ERROR);
        return { ok: false, phrase, message: reserved };
      }
    },
    [redirectIfUnauthorized],
  );

  const clearError = useCallback(() => setError(null), []);
  return { rememberPhrase, saving, error, clearError };
}

/** `DELETE /vocabulary/{id}` */
export function useForgetPhrase(): {
  forgetPhrase: (id: string) => Promise<void | null>;
  deleting: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(deleteVocabulary, PHRASE_DELETE_ERROR);
  return { forgetPhrase: run, deleting: busy, error, clearError };
}

function describeRegenerateError(status: number): string | null {
  return status === 429 ? REGENERATE_LIMIT_MESSAGE : null;
}

/** `POST /reports/weekly/regenerate?start=`; a 429 reads "You can regenerate again tomorrow." */
export function useRegenerateReport(): {
  regenerateReport: (start: string) => Promise<WeeklyReport | null>;
  regenerating: boolean;
  error: string | null;
  /** True after a 429: the daily limit is spent, the button is disabled. */
  limitReached: boolean;
  clearError: () => void;
} {
  const { run, busy, error, status, clearError } = useMutation(regenerateWeeklyReport, REGENERATE_ERROR, describeRegenerateError);
  return { regenerateReport: run, regenerating: busy, error, limitReached: status === 429, clearError };
}

/**
 * Remembers several phrases after a session was saved ("Remember this" toggles). Runs them all
 * and resolves to the phrases that could not be saved, each with the API's message when it was
 * a reserved phrase; nothing here blocks the session.
 */
export async function rememberPhrases(
  remember: (phrase: string, canonicalId: string) => Promise<RememberOutcome>,
  items: ReadonlyArray<{ phrase: string; canonicalId: string }>,
): Promise<PhraseNotSaved[]> {
  const results = await Promise.all(items.map((item) => remember(item.phrase, item.canonicalId)));
  return results.flatMap((result) => (result.ok ? [] : [{ phrase: result.phrase, message: result.message }]));
}

/**
 * The sentence for phrases that were not saved: the API's own message for a reserved phrase
 * (`“the usual”: That phrase is used for repeating a session, so it can't be saved.`), and
 * `generic(phrases)` for the rest. Empty for no failures.
 */
export function describePhrasesNotSaved(
  failures: readonly PhraseNotSaved[],
  generic: (phrases: readonly string[]) => string,
): string {
  const reserved = failures.flatMap((failure) => (failure.message ? [`“${failure.phrase}”: ${failure.message}`] : []));
  const other = failures.filter((failure) => !failure.message).map((failure) => failure.phrase);
  return [...(other.length > 0 ? [generic(other)] : []), ...reserved].join(" ");
}
