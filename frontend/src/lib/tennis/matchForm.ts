/**
 * Match entry (docs/API.md "Matches"): the score format mirrors the backend's `normalize_score`
 * and `SCORE_PATTERN` (`backend/app/schemas/tennis.py`) so the form says what is wrong before
 * the request; the server re-validates either way. A match is the athlete's own report: no load
 * number, confidence or source.
 */
import type { MatchIn, MatchOut, MatchPatch, MatchResult, Surface } from "@/lib/api/types";
import { MATCH_RESULT_LABELS, SURFACE_LABELS, labelFor } from "@/lib/labels";
import {
  OPPONENT_LEVEL_HINT,
  RESULT_REQUIRED_ERROR,
  SCORE_ERROR,
  SCORE_REQUIRED_ERROR,
  WALKOVER_ERROR,
} from "./copy";

export const MAX_MATCHES_PER_SESSION = 10;
export const SCORE_MAX_LENGTH = 60;
export const OPPONENT_LEVEL_MAX_LENGTH = 40;
export const WALKOVER_SCORE = "w/o";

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

/** The editable form of one match. `surface` "" means "the session's surface applies". */
export type MatchForm = {
  score: string;
  result: MatchResult | "";
  opponent_level: string;
  surface: Surface | "";
  self_rating: number | null;
  /** Kept as is (no tournament picker on this form; the tournament screen groups by dates). */
  tournament_id: string | null;
};

export type MatchFormErrors = Partial<Record<"score" | "result" | "opponent_level", string>>;

export function emptyMatchForm(): MatchForm {
  return { score: "", result: "", opponent_level: "", surface: "", self_rating: null, tournament_id: null };
}

export function matchToForm(match: MatchIn | MatchOut): MatchForm {
  return {
    score: match.score,
    result: match.result,
    opponent_level: match.opponent_level ?? "",
    surface: match.surface ?? "",
    self_rating: match.self_rating ?? null,
    tournament_id: match.tournament_id ?? null,
  };
}

export function validateMatchForm(form: MatchForm): MatchFormErrors {
  const errors: MatchFormErrors = {};
  const score = normalizeScore(form.score);
  if (score.length === 0) errors.score = SCORE_REQUIRED_ERROR;
  else if (!isValidScore(score)) errors.score = SCORE_ERROR;
  if (form.result === "") errors.result = RESULT_REQUIRED_ERROR;
  if (!errors.score && form.result !== "" && (score === WALKOVER_SCORE) !== (form.result === "walkover")) {
    errors.score = WALKOVER_ERROR;
  }
  if (form.opponent_level.trim().length > OPPONENT_LEVEL_MAX_LENGTH) {
    errors.opponent_level = `Up to ${String(OPPONENT_LEVEL_MAX_LENGTH)} characters. ${OPPONENT_LEVEL_HINT}`;
  }
  return errors;
}

/** The validated form as a `MatchIn` (call `validateMatchForm` first). */
export function formToMatchIn(form: MatchForm): MatchIn {
  const opponent = form.opponent_level.trim();
  return {
    score: normalizeScore(form.score),
    result: form.result === "" ? "unfinished" : form.result,
    opponent_level: opponent.length > 0 ? opponent : null,
    surface: form.surface === "" ? null : form.surface,
    self_rating: form.self_rating,
    tournament_id: form.tournament_id,
  };
}

/** The `MatchPatch` that turns the stored match into the form; empty when nothing changed. */
export function matchDiff(before: MatchOut, form: MatchForm): MatchPatch {
  const after = formToMatchIn(form);
  const patch: MatchPatch = {};
  if (after.score !== before.score) patch.score = after.score;
  if (after.result !== before.result) patch.result = after.result;
  if ((after.opponent_level ?? null) !== before.opponent_level) patch.opponent_level = after.opponent_level ?? null;
  if ((after.surface ?? null) !== before.surface) patch.surface = after.surface ?? null;
  if ((after.self_rating ?? null) !== before.self_rating) patch.self_rating = after.self_rating ?? null;
  return patch;
}

/**
 * One line per match: "Won · 6-4 7-6(5) · vs 4.5 · Clay · Your rating 7/10". The surface is
 * the match's own, else the session's (`sessionSurface`), else left out.
 */
export function summarizeMatch(
  match: Pick<MatchIn, "score" | "result" | "opponent_level" | "surface" | "self_rating">,
  sessionSurface: Surface | null = null,
): string {
  const parts = [labelFor(MATCH_RESULT_LABELS, match.result), match.score];
  if (match.opponent_level) parts.push(`vs ${match.opponent_level}`);
  const surface = match.surface ?? sessionSurface;
  if (surface) parts.push(labelFor(SURFACE_LABELS, surface));
  if (match.self_rating !== null && match.self_rating !== undefined) parts.push(`Your rating ${String(match.self_rating)}/10`);
  return parts.join(" · ");
}

/** "Same as the session (Clay)" / "Same as the session" for the match surface select. */
export function sessionSurfaceOptionLabel(sessionSurface: Surface | null): string {
  return sessionSurface ? `Same as the session (${SURFACE_LABELS[sessionSurface]})` : "Same as the session";
}
