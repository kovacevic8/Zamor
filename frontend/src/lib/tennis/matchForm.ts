/**
 * Match entry (docs/API.md "Matches"): the score format mirrors the backend's `normalize_score`
 * and `SCORE_PATTERN` (`backend/app/schemas/tennis.py`) so the form says what is wrong before
 * the request; the server re-validates either way. A match is the athlete's own report: no load
 * number, confidence or source.
 */
import type { MatchCreate, MatchDetail, MatchFormat, MatchIn, MatchOut, MatchPatch, MatchResult, RetiredBy, Surface } from "@/lib/api/types";
import { MATCH_FORMAT_LABELS, MATCH_RESULT_LABELS, RETIRED_BY_SUMMARY_LABELS, SURFACE_LABELS, labelFor } from "@/lib/labels";
import {
  DOUBLES_LABEL,
  GAMES_PLAYED_ERROR,
  NO_SCORE_SUMMARY,
  OPPONENT_LEVEL_HINT,
  RESULT_REQUIRED_ERROR,
  SCORE_ERROR,
  SINGLES_LABEL,
  WALKOVER_ERROR,
} from "./copy";

export const MAX_MATCHES_PER_SESSION = 10;
export const SCORE_MAX_LENGTH = 60;
export const OPPONENT_LEVEL_MAX_LENGTH = 40;
export const GAMES_PLAYED_MAX = 200;
export const WALKOVER_SCORE = "w/o";
export const RETIRED_SCORE_SUFFIX = "ret";

/** ASCII digits only, written as `[0-9]` like the backend (whose Python `\d` would match any digit). */
const SET = String.raw`[0-9]{1,2}-[0-9]{1,2}(?:\([0-9]{1,2}\))?`;
/**
 * 1-5 sets separated by single spaces, optionally ` ret`; or exactly `ret` or `w/o`. Checked
 * against the backend's shared cases in `scoreCases.test.ts`.
 */
export const SCORE_PATTERN = new RegExp(`^(?:${SET}(?: ${SET}){0,4}(?: ret)?|ret|w/o)$`);

/**
 * `normalize_score` in the backend: lowercase, en/em dashes and minus signs -> `-`, commas ->
 * spaces, no spaces around `-` or before `(`, single spaces. `"6-4, 7-6 (5)"` -> `"6-4 7-6(5)"`.
 */
export function normalizeScore(value: string): string {
  let text = value.trim().toLowerCase().replace(/[–—−]/g, "-").replace(/,/g, " ");
  text = text.replace(/\s+/g, " ");
  text = text.replace(/\s*-\s*/g, "-");
  text = text.replace(/\s*\(\s*/g, "(");
  text = text.replace(/\s*\)/g, ")");
  return text.trim();
}

/** Whether a normalised score has the API's shape. */
export function isValidScore(normalised: string): boolean {
  return normalised.length > 0 && normalised.length <= SCORE_MAX_LENGTH && SCORE_PATTERN.test(normalised);
}

/** `score_ends_in_retirement` in the backend: the normalised score is exactly `ret` or ends in ` ret`. */
export function scoreEndsInRetirement(normalised: string | null | undefined): boolean {
  return normalised !== null && normalised !== undefined && normalised.split(" ").at(-1) === RETIRED_SCORE_SUFFIX;
}

/**
 * Whether "who retired" applies (the backend's `retired_by` rule): result Retired, or a score
 * ending in "ret". The chips are shown only then, and the value is sent only then.
 */
export function retiredByApplies(form: Pick<MatchForm, "score" | "result">): boolean {
  return form.result === "retired" || scoreEndsInRetirement(normalizeScore(form.score));
}

/**
 * The editable form of one match. `surface` "" means "the session's surface applies"; `score` ""
 * means "no score" (a result reported without a score is saved with `score: null`).
 */
export type MatchForm = {
  score: string;
  result: MatchResult | "";
  /** Kept while editing even when hidden; sent only when `retiredByApplies`. */
  retired_by: RetiredBy | null;
  opponent_level: string;
  surface: Surface | "";
  self_rating: number | null;
  /** Kept as is (no tournament picker on this form; the tournament screen groups by dates). */
  tournament_id: string | null;
  /**
   * Match detail entered by hand (migration 0030), never proposed by the parser and not part
   * of `MatchIn`: "" / "" / null mean "not said".
   */
  format: MatchFormat | "";
  /** Whole games, kept as typed. */
  games_played: string;
  /** true doubles, false singles, null not said. */
  doubles: boolean | null;
};

export type MatchFormErrors = Partial<Record<"score" | "result" | "opponent_level" | "games_played", string>>;

/** The three hand-entered fields of a match, as the API takes them. */
export type MatchDetailValues = Required<Pick<MatchCreate, "format" | "games_played" | "doubles">>;

export function emptyMatchForm(): MatchForm {
  return {
    score: "",
    result: "",
    retired_by: null,
    opponent_level: "",
    surface: "",
    self_rating: null,
    tournament_id: null,
    format: "",
    games_played: "",
    doubles: null,
  };
}

/** The games field as a whole number 0..200; null when empty; "invalid" otherwise. */
function parseGames(raw: string): number | null | "invalid" {
  const text = raw.trim();
  if (text === "") return null;
  if (!/^[0-9]{1,3}$/.test(text)) return "invalid";
  const value = Number(text);
  return value <= GAMES_PLAYED_MAX ? value : "invalid";
}

export function matchToForm(match: MatchIn | MatchOut | MatchCreate): MatchForm {
  const detail = match as Partial<MatchDetailValues>;
  return {
    score: match.score ?? "",
    result: match.result,
    retired_by: match.retired_by ?? null,
    opponent_level: match.opponent_level ?? "",
    surface: match.surface ?? "",
    self_rating: match.self_rating ?? null,
    tournament_id: match.tournament_id ?? null,
    format: detail.format ?? "",
    games_played: detail.games_played === null || detail.games_played === undefined ? "" : String(detail.games_played),
    doubles: detail.doubles ?? null,
  };
}

export function validateMatchForm(form: MatchForm): MatchFormErrors {
  const errors: MatchFormErrors = {};
  const score = normalizeScore(form.score);
  // The score is optional ("lost in three"): an empty score is saved as null, never invented.
  if (score.length > 0 && !isValidScore(score)) errors.score = SCORE_ERROR;
  if (form.result === "") errors.result = RESULT_REQUIRED_ERROR;
  // Like the backend: `w/o` needs Walkover, and Walkover takes `w/o` or no score.
  if (score.length > 0 && !errors.score && form.result !== "" && (score === WALKOVER_SCORE) !== (form.result === "walkover")) {
    errors.score = WALKOVER_ERROR;
  }
  if (form.opponent_level.trim().length > OPPONENT_LEVEL_MAX_LENGTH) {
    errors.opponent_level = `Up to ${String(OPPONENT_LEVEL_MAX_LENGTH)} characters. ${OPPONENT_LEVEL_HINT}`;
  }
  if (parseGames(form.games_played) === "invalid") errors.games_played = GAMES_PLAYED_ERROR;
  return errors;
}

/** The validated form as a `MatchIn` (call `validateMatchForm` first). */
export function formToMatchIn(form: MatchForm): MatchIn {
  const opponent = form.opponent_level.trim();
  const score = normalizeScore(form.score);
  return {
    score: score.length > 0 ? score : null,
    result: form.result === "" ? "unfinished" : form.result,
    retired_by: retiredByApplies(form) ? form.retired_by : null,
    opponent_level: opponent.length > 0 ? opponent : null,
    surface: form.surface === "" ? null : form.surface,
    self_rating: form.self_rating,
    tournament_id: form.tournament_id,
  };
}

/** The format, games and singles or doubles of a validated form (null: not said). */
export function formToMatchDetail(form: Pick<MatchForm, "format" | "games_played" | "doubles">): MatchDetailValues {
  const games = parseGames(form.games_played);
  return {
    format: form.format === "" ? null : form.format,
    games_played: games === "invalid" ? null : games,
    doubles: form.doubles,
  };
}

/**
 * The validated form as the body of `POST /sessions/{id}/matches`: `MatchIn` plus each detail
 * the athlete entered (one not said is left out, which the API reads as null). Not for
 * `SessionExtras.matches`, which stays `MatchIn` and rejects the three detail keys.
 */
export function formToMatchCreate(form: MatchForm): MatchCreate {
  const detail = formToMatchDetail(form);
  const body: MatchCreate = formToMatchIn(form);
  if (detail.format !== null) body.format = detail.format;
  if (detail.games_played !== null) body.games_played = detail.games_played;
  if (detail.doubles !== null) body.doubles = detail.doubles;
  return body;
}

/**
 * `SessionCreateRequest.match_details` for the matches being saved with a session: one entry,
 * by position, per match with any detail; null when none has, so the request is unchanged.
 */
export function buildMatchDetails(forms: readonly MatchForm[]): MatchDetail[] | null {
  const details = forms.flatMap((form, position) => {
    const detail = formToMatchDetail(form);
    return detail.format === null && detail.games_played === null && detail.doubles === null ? [] : [{ position, ...detail }];
  });
  return details.length > 0 ? details : null;
}

/** The `MatchPatch` that turns the stored match into the form; empty when nothing changed. */
export function matchDiff(before: MatchOut, form: MatchForm): MatchPatch {
  const after = formToMatchIn(form);
  const patch: MatchPatch = {};
  if ((after.score ?? null) !== before.score) patch.score = after.score ?? null;
  if (after.result !== before.result) patch.result = after.result;
  if ((after.retired_by ?? null) !== before.retired_by) patch.retired_by = after.retired_by ?? null;
  if ((after.opponent_level ?? null) !== before.opponent_level) patch.opponent_level = after.opponent_level ?? null;
  if ((after.surface ?? null) !== before.surface) patch.surface = after.surface ?? null;
  if ((after.self_rating ?? null) !== before.self_rating) patch.self_rating = after.self_rating ?? null;
  const detail = formToMatchDetail(form);
  if (detail.format !== (before.format ?? null)) patch.format = detail.format;
  if (detail.games_played !== (before.games_played ?? null)) patch.games_played = detail.games_played;
  if (detail.doubles !== (before.doubles ?? null)) patch.doubles = detail.doubles;
  return patch;
}

/**
 * One line per match: "Won · 6-4 7-6(5) · vs 4.5 · Clay · Your rating 7/10", or
 * "Lost · no score · vs 4.5" when no score was reported, and "· opponent retired" when the
 * athlete said who retired. The surface is the match's own, else the session's
 * (`sessionSurface`), else left out. Match detail, when entered, follows the score:
 * "Won · 6-4 7-6(5) · Best of 3 · Doubles · 23 games · vs 4.5".
 */
export function summarizeMatch(
  match: Pick<MatchIn, "score" | "result" | "retired_by" | "opponent_level" | "surface" | "self_rating"> & Partial<MatchDetailValues>,
  sessionSurface: Surface | null = null,
  /** How the self-rating reads: "Your rating 7/10" for the athlete, "Self-rating 7/10" in a shared view. */
  ratingText: (rating: number) => string = (rating) => `Your rating ${String(rating)}/10`,
): string {
  const parts = [labelFor(MATCH_RESULT_LABELS, match.result), match.score ?? NO_SCORE_SUMMARY];
  if (match.retired_by) parts.push(RETIRED_BY_SUMMARY_LABELS[match.retired_by]);
  if (match.format) parts.push(labelFor(MATCH_FORMAT_LABELS, match.format));
  if (match.doubles !== null && match.doubles !== undefined) parts.push(match.doubles ? DOUBLES_LABEL : SINGLES_LABEL);
  if (match.games_played !== null && match.games_played !== undefined) parts.push(formatGames(match.games_played));
  if (match.opponent_level) parts.push(`vs ${match.opponent_level}`);
  const surface = match.surface ?? sessionSurface;
  if (surface) parts.push(labelFor(SURFACE_LABELS, surface));
  if (match.self_rating !== null && match.self_rating !== undefined) parts.push(ratingText(match.self_rating));
  return parts.join(" · ");
}

/** "1 game" / "23 games". */
export function formatGames(games: number): string {
  return games === 1 ? "1 game" : `${String(games)} games`;
}

/** "Same as the session (Clay)" / "Same as the session" for the match surface select. */
export function sessionSurfaceOptionLabel(sessionSurface: Surface | null): string {
  return sessionSurface ? `Same as the session (${SURFACE_LABELS[sessionSurface]})` : "Same as the session";
}
