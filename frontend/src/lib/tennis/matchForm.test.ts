import { describe, expect, it } from "vitest";
import type { MatchOut } from "@/lib/api/types";
import { RESULT_REQUIRED_ERROR, SCORE_ERROR, SCORE_REQUIRED_ERROR, WALKOVER_ERROR } from "./copy";
import {
  emptyMatchForm,
  formToMatchIn,
  isValidScore,
  matchDiff,
  matchToForm,
  normalizeScore,
  sessionSurfaceOptionLabel,
  summarizeMatch,
  validateMatchForm,
} from "./matchForm";

describe("normalizeScore (mirrors backend normalize_score)", () => {
  it.each([
    ["6-4, 7-6 (5)", "6-4 7-6(5)"],
    ["W/O", "w/o"],
    ["  6 – 4   3—6  ", "6-4 3-6"],
    ["6−4 RET", "6-4 ret"],
    ["7-6( 5 ) 6-4", "7-6(5) 6-4"],
  ])("%s -> %s", (input, output) => {
    expect(normalizeScore(input)).toBe(output);
  });
});

describe("isValidScore", () => {
  it.each(["6-4", "6-4 7-6(5)", "6-4 3-6 7-6(10) 6-7(3) 7-5", "6-4 2-1 ret", "ret", "w/o", "10-8"])("accepts %s", (score) => {
    expect(isValidScore(score)).toBe(true);
  });

  it.each(["", "6-4 6-4 6-4 6-4 6-4 6-4", "6:4", "won", "6-4 w/o", "ret 6-4", "123-4", "6-4  6-3", "6-4,6-3"])("rejects %s", (score) => {
    expect(isValidScore(score)).toBe(false);
  });

  it("rejects scores over 60 characters", () => {
    expect(isValidScore("7-6(10) 7-6(10) 7-6(10) 7-6(10) 7-6(10) ret".padEnd(61, " "))).toBe(false);
  });
});

describe("validateMatchForm", () => {
  it("requires a score and a result", () => {
    expect(validateMatchForm(emptyMatchForm())).toEqual({ score: SCORE_REQUIRED_ERROR, result: RESULT_REQUIRED_ERROR });
  });

  it("explains the format for a malformed score", () => {
    expect(validateMatchForm({ ...emptyMatchForm(), score: "six four", result: "won" }).score).toBe(SCORE_ERROR);
  });

  it("pairs w/o with walkover, both ways", () => {
    expect(validateMatchForm({ ...emptyMatchForm(), score: "W/O", result: "won" }).score).toBe(WALKOVER_ERROR);
    expect(validateMatchForm({ ...emptyMatchForm(), score: "6-4 6-4", result: "walkover" }).score).toBe(WALKOVER_ERROR);
    expect(validateMatchForm({ ...emptyMatchForm(), score: "w/o", result: "walkover" })).toEqual({});
  });

  it("caps the opponent level at 40 characters", () => {
    expect(validateMatchForm({ ...emptyMatchForm(), score: "6-4", result: "won", opponent_level: "x".repeat(41) }).opponent_level).toMatch(/^Up to 40 characters/);
  });
});

describe("formToMatchIn / matchDiff / summarizeMatch", () => {
  const stored: MatchOut = {
    id: "m-1",
    session_id: "s-1",
    session_date: "2026-10-07",
    position: 0,
    score: "6-4 7-6(5)",
    result: "won",
    opponent_level: "4.5",
    surface: null,
    self_rating: 7,
    tournament_id: null,
    created_at: "2026-10-07T18:00:00Z",
    updated_at: "2026-10-07T18:00:00Z",
  };

  it("sends the normalised score, trimmed words and null for empty fields", () => {
    expect(formToMatchIn({ ...emptyMatchForm(), score: "6-4, 6-3", result: "won", opponent_level: "  club " })).toEqual({
      score: "6-4 6-3",
      result: "won",
      opponent_level: "club",
      surface: null,
      self_rating: null,
      tournament_id: null,
    });
  });

  it("diffs only the changed fields, with explicit nulls for cleared ones", () => {
    expect(matchDiff(stored, matchToForm(stored))).toEqual({});
    expect(matchDiff(stored, { ...matchToForm(stored), opponent_level: "", self_rating: null, surface: "clay" })).toEqual({
      opponent_level: null,
      self_rating: null,
      surface: "clay",
    });
    expect(matchDiff(stored, { ...matchToForm(stored), score: "6-4, 7-6 (5)" })).toEqual({});
  });

  it("summarises a match on one line, with the session's surface as the default", () => {
    expect(summarizeMatch(stored, "clay")).toBe("Won · 6-4 7-6(5) · vs 4.5 · Clay · Your rating 7/10");
    expect(summarizeMatch({ ...stored, surface: "grass", opponent_level: null, self_rating: null }, "clay")).toBe("Won · 6-4 7-6(5) · Grass");
    expect(summarizeMatch({ ...stored, score: "w/o", result: "walkover", opponent_level: null, self_rating: null }, null)).toBe("Walkover · w/o");
    expect(sessionSurfaceOptionLabel("clay")).toBe("Same as the session (Clay)");
    expect(sessionSurfaceOptionLabel(null)).toBe("Same as the session");
  });
});
