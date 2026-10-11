/**
 * The backend's shared match-score cases (`backend/tests/fixtures/score_cases.json`, also run by
 * `backend/tests/test_score_cases.py`): the form's `normalizeScore` + `isValidScore` must reach
 * the same outcome as the API's `normalize_score` + `SCORE_PATTERN` for every case, so the
 * client never accepts a score the server rejects, or the reverse. `normalized: null` = invalid.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { SCORE_ERROR, WALKOVER_ERROR } from "./copy";
import { emptyMatchForm, formToMatchIn, isValidScore, normalizeScore, validateMatchForm, WALKOVER_SCORE } from "./matchForm";

type ScoreCase = { input: string; normalized: string | null };

const CASES_PATH = join(__dirname, "..", "..", "..", "..", "backend", "tests", "fixtures", "score_cases.json");
const CASES = JSON.parse(readFileSync(CASES_PATH, "utf8")) as ScoreCase[];

/** The client's outcome for one input: the normalised score, or null when the form rejects it. */
function clientOutcome(input: string): string | null {
  const normalised = normalizeScore(input);
  return isValidScore(normalised) ? normalised : null;
}

describe("shared score cases (backend/tests/fixtures/score_cases.json)", () => {
  it("has cases, both valid and invalid", () => {
    expect(CASES.length).toBeGreaterThan(10);
    expect(CASES.some((item) => item.normalized === null)).toBe(true);
    expect(CASES.some((item) => item.normalized !== null)).toBe(true);
  });

  it.each(CASES.map((item) => [JSON.stringify(item.input), item] as const))("%s", (_, item) => {
    expect(clientOutcome(item.input)).toBe(item.normalized);

    // The form agrees: a valid score raises no score error with a matching result, an invalid one does.
    const result = item.normalized === WALKOVER_SCORE ? "walkover" : "won";
    const form = { ...emptyMatchForm(), score: item.input, result } as const;
    const errors = validateMatchForm(form);
    if (item.normalized === null && normalizeScore(item.input).length === 0) {
      // An empty score string is invalid for the API, but the form never sends one: an empty
      // score field means "no score" and is sent as null (Phase 5 T0 decision 1).
      expect(errors.score).toBeUndefined();
      expect(formToMatchIn(form).score).toBeNull();
    } else if (item.normalized === null) {
      expect(errors.score).toBe(SCORE_ERROR);
    } else {
      expect(errors.score).toBeUndefined();
      expect(errors.score).not.toBe(WALKOVER_ERROR);
    }
  });
});
