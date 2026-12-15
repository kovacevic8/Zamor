import { describe, expect, it } from "vitest";
import type { MatchOut } from "@/lib/api/types";
import { GAMES_PLAYED_ERROR, RESULT_REQUIRED_ERROR, SCORE_ERROR, WALKOVER_ERROR } from "./copy";
import {
  buildMatchDetails,
  emptyMatchForm,
  formToMatchCreate,
  formToMatchDetail,
  formToMatchIn,
  isValidScore,
  matchDiff,
  matchToForm,
  normalizeScore,
  retiredByApplies,
  scoreEndsInRetirement,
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
  it("requires a result; the score is optional", () => {
    expect(validateMatchForm(emptyMatchForm())).toEqual({ result: RESULT_REQUIRED_ERROR });
    expect(validateMatchForm({ ...emptyMatchForm(), result: "lost" })).toEqual({});
    expect(validateMatchForm({ ...emptyMatchForm(), score: "   ", result: "won" })).toEqual({});
  });

  it("allows a walkover without a score, but w/o still needs Walkover", () => {
    expect(validateMatchForm({ ...emptyMatchForm(), result: "walkover" })).toEqual({});
    expect(validateMatchForm({ ...emptyMatchForm(), score: "w/o", result: "lost" }).score).toBe(WALKOVER_ERROR);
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
    retired_by: null,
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
      retired_by: null,
      opponent_level: "club",
      surface: null,
      self_rating: null,
      tournament_id: null,
    });
  });

  it("sends null for an empty score (a result without a score is never given an invented one)", () => {
    expect(formToMatchIn({ ...emptyMatchForm(), score: "  ", result: "lost" }).score).toBeNull();
    expect(matchToForm({ ...stored, score: null, result: "lost" }).score).toBe("");
  });

  it("sends retired_by only for a retirement (result Retired or a score ending in ret)", () => {
    const base = { ...emptyMatchForm(), retired_by: "opponent" as const };
    expect(formToMatchIn({ ...base, result: "retired" }).retired_by).toBe("opponent");
    expect(formToMatchIn({ ...base, score: "6-4 2-1 RET", result: "won" }).retired_by).toBe("opponent");
    expect(formToMatchIn({ ...base, score: "ret", result: "lost" }).retired_by).toBe("opponent");
    // Hidden chips: the kept value is dropped, never sent.
    expect(formToMatchIn({ ...base, score: "6-4 6-2", result: "won" }).retired_by).toBeNull();
    expect(formToMatchIn({ ...base, result: "lost" }).retired_by).toBeNull();
  });

  it("knows when the who-retired chips apply", () => {
    expect(scoreEndsInRetirement("6-4 2-1 ret")).toBe(true);
    expect(scoreEndsInRetirement("ret")).toBe(true);
    expect(scoreEndsInRetirement("6-4 6-2")).toBe(false);
    expect(scoreEndsInRetirement(null)).toBe(false);
    expect(retiredByApplies({ score: "", result: "retired" })).toBe(true);
    expect(retiredByApplies({ score: "6-4 1-0 Ret ", result: "lost" })).toBe(true);
    expect(retiredByApplies({ score: "6-4", result: "won" })).toBe(false);
    expect(retiredByApplies({ score: "", result: "" })).toBe(false);
  });

  it("diffs the score and who retired, clearing them with explicit nulls", () => {
    const retired: MatchOut = { ...stored, score: "6-4 2-1 ret", result: "won", retired_by: "opponent" };
    expect(matchDiff(retired, matchToForm(retired))).toEqual({});
    expect(matchDiff(retired, { ...matchToForm(retired), score: "" })).toEqual({ score: null, retired_by: null });
    expect(matchDiff(retired, { ...matchToForm(retired), retired_by: "self" })).toEqual({ retired_by: "self" });
    expect(matchDiff({ ...stored, score: null }, matchToForm(stored))).toEqual({ score: "6-4 7-6(5)" });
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
    expect(summarizeMatch({ ...stored, score: null, result: "lost", self_rating: null }, null)).toBe("Lost · no score · vs 4.5");
    expect(summarizeMatch({ ...stored, score: "6-4 2-1 ret", result: "won", retired_by: "opponent", opponent_level: null, self_rating: null }, null)).toBe(
      "Won · 6-4 2-1 ret · opponent retired",
    );
    expect(summarizeMatch({ ...stored, score: null, result: "retired", retired_by: "self", opponent_level: null, self_rating: null }, null)).toBe(
      "Retired · no score · you retired",
    );
    expect(sessionSurfaceOptionLabel("clay")).toBe("Same as the session (Clay)");
    expect(sessionSurfaceOptionLabel(null)).toBe("Same as the session");
  });
});

describe("match detail entered by hand (2026-12-04, migration 0030)", () => {
  const base = { ...emptyMatchForm(), score: "6-4 6-3", result: "won" as const };
  const stored: MatchOut = {
    id: "m-1",
    session_id: "s-1",
    session_date: "2026-10-07",
    position: 0,
    score: "6-4 6-3",
    result: "won",
    retired_by: null,
    opponent_level: null,
    surface: null,
    self_rating: null,
    tournament_id: null,
    format: "best_of_3",
    games_played: 19,
    doubles: false,
    created_at: "2026-10-07T18:00:00Z",
    updated_at: "2026-10-07T18:00:00Z",
  };

  it("starts not said, and reads a stored match into the form", () => {
    expect(emptyMatchForm()).toMatchObject({ format: "", games_played: "", doubles: null });
    expect(matchToForm(stored)).toMatchObject({ format: "best_of_3", games_played: "19", doubles: false });
    // A parser-proposed match (`MatchIn`) carries none of the three.
    expect(matchToForm({ score: "6-4", result: "won" })).toMatchObject({ format: "", games_played: "", doubles: null });
  });

  it("accepts whole games from 0 to 200 and rejects anything else", () => {
    for (const games of ["", "0", "19", "200", " 23 "]) expect(validateMatchForm({ ...base, games_played: games }).games_played).toBeUndefined();
    for (const games of ["201", "-1", "12.5", "many", "1e2"]) expect(validateMatchForm({ ...base, games_played: games }).games_played).toBe(GAMES_PLAYED_ERROR);
  });

  it("never puts the detail in a MatchIn (extras.matches rejects the three keys)", () => {
    const body = formToMatchIn({ ...base, format: "pro_set", games_played: "14", doubles: true });
    expect(body).not.toHaveProperty("format");
    expect(body).not.toHaveProperty("games_played");
    expect(body).not.toHaveProperty("doubles");
  });

  it("adds what was entered to the create body, and leaves out what was not said", () => {
    expect(formToMatchDetail({ format: "", games_played: "", doubles: null })).toEqual({ format: null, games_played: null, doubles: null });
    expect(formToMatchCreate({ ...base, format: "pro_set", games_played: "14", doubles: true })).toEqual({
      ...formToMatchIn(base),
      format: "pro_set",
      games_played: 14,
      doubles: true,
    });
    expect(formToMatchCreate({ ...base, games_played: "0", doubles: false })).toEqual({ ...formToMatchIn(base), games_played: 0, doubles: false });
    expect(formToMatchCreate(base)).toEqual(formToMatchIn(base));
  });

  it("builds match_details by position, or null when no match has any", () => {
    expect(buildMatchDetails([base, { ...base, format: "best_of_5" }, { ...base, doubles: false, games_played: "30" }])).toEqual([
      { position: 1, format: "best_of_5", games_played: null, doubles: null },
      { position: 2, format: null, games_played: 30, doubles: false },
    ]);
    expect(buildMatchDetails([base, base])).toBeNull();
    expect(buildMatchDetails([])).toBeNull();
  });

  it("patches only the detail that changed, with an explicit null when cleared", () => {
    const form = matchToForm(stored);
    expect(matchDiff(stored, form)).toEqual({});
    expect(matchDiff(stored, { ...form, format: "tiebreak_sets" })).toEqual({ format: "tiebreak_sets" });
    expect(matchDiff(stored, { ...form, games_played: "" })).toEqual({ games_played: null });
    expect(matchDiff(stored, { ...form, doubles: true })).toEqual({ doubles: true });
    expect(matchDiff(stored, { ...form, format: "", doubles: null })).toEqual({ format: null, doubles: null });
    // A match stored before migration 0030 (no keys) and an untouched form: nothing to send.
    const older: MatchOut = { ...stored };
    delete older.format;
    delete older.games_played;
    delete older.doubles;
    expect(matchDiff(older, matchToForm(older))).toEqual({});
  });

  it("shows the detail in the one-line summary, after the score", () => {
    expect(summarizeMatch(stored)).toBe("Won · 6-4 6-3 · Best of 3 · Singles · 19 games");
    expect(summarizeMatch({ ...stored, format: "pro_set", doubles: true, games_played: 1, opponent_level: "4.5", surface: "clay" })).toBe(
      "Won · 6-4 6-3 · Pro set · Doubles · 1 game · vs 4.5 · Clay",
    );
    expect(summarizeMatch({ ...stored, format: null, doubles: null, games_played: 0 })).toBe("Won · 6-4 6-3 · 0 games");
    expect(summarizeMatch({ ...stored, format: "other", doubles: null, games_played: null })).toBe("Won · 6-4 6-3 · Other");
  });
});
