import { describe, expect, it } from "vitest";
import type { Sport } from "@/lib/api/types";
import { SPORT_LABELS, SPORT_OPTIONS } from "@/lib/labels";
import { BANNED_WORDING } from "@/test/wording";
import { ALL_CAPABILITIES, CAPABILITY_KEYS, NO_CAPABILITIES, hasAnyCapability } from "./capabilities";
import * as COPY from "./copy";
import {
  FALLBACK_SPORTS,
  SPORT_EXAMPLES,
  athleteSports,
  logExamples,
  logPlaceholder,
  parseFailureMessage,
  shortExample,
} from "./examples";
import { sameSports, toggleSport, validateSports } from "./sportsForm";

const EVERY_SPORT = Object.keys(SPORT_LABELS) as Sport[];

describe("sport labels (Phase 7)", () => {
  it("has a friendly label for every Sport value, tennis first, Other last", () => {
    expect(SPORT_OPTIONS[0]).toEqual({ value: "tennis", label: "Tennis" });
    expect(SPORT_OPTIONS.at(-1)).toEqual({ value: "other", label: "Other" });
    expect(SPORT_LABELS.track_field).toBe("Track & field");
    expect(SPORT_LABELS.softball).toBe("Softball");
    expect(SPORT_LABELS.volleyball).toBe("Volleyball");
    expect(SPORT_LABELS.cycling).toBe("Cycling");
    for (const option of SPORT_OPTIONS) expect(option.label).not.toMatch(/_/);
  });
});

describe("capabilities", () => {
  it("NO_CAPABILITIES has every flag off and ALL_CAPABILITIES every flag on", () => {
    for (const key of CAPABILITY_KEYS) {
      expect(NO_CAPABILITIES[key]).toBe(false);
      expect(ALL_CAPABILITIES[key]).toBe(true);
    }
    expect(CAPABILITY_KEYS).toEqual(["matches", "tournaments", "equipment", "surface", "serve_counts", "asymmetry"]);
    expect(hasAnyCapability(NO_CAPABILITIES)).toBe(false);
    expect(hasAnyCapability({ ...NO_CAPABILITIES, surface: true })).toBe(true);
  });
});

describe("validateSports", () => {
  it("needs a main sport and accepts an empty list of other sports", () => {
    expect(validateSports("", [])).toEqual({ ok: false, errors: { primary_sport: COPY.PRIMARY_SPORT_REQUIRED } });
    expect(validateSports("golf", [])).toEqual({ ok: true, values: { primary_sport: "golf", secondary_sports: [] } });
  });

  it("keeps the athlete's order, drops repeats, allows exactly 5, refuses 6", () => {
    const ok = validateSports("golf", ["cycling", "running", "cycling", "strength", "swimming", "soccer"]);
    expect(ok).toEqual({ ok: true, values: { primary_sport: "golf", secondary_sports: ["cycling", "running", "strength", "swimming", "soccer"] } });
    const six = validateSports("golf", ["cycling", "running", "strength", "swimming", "soccer", "tennis"]);
    expect(six.ok).toBe(false);
    if (!six.ok) expect(six.errors.secondary_sports).toBe(COPY.SECONDARY_SPORTS_TOO_MANY);
  });

  it("refuses the main sport in the list with the API's sports_conflict wording", () => {
    const result = validateSports("tennis", ["tennis"]);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.secondary_sports).toBe(COPY.SPORTS_CONFLICT_MESSAGE);
  });

  it("toggleSport adds at the end and removes in place; sameSports is order-sensitive", () => {
    expect(toggleSport(["running"], "golf")).toEqual(["running", "golf"]);
    expect(toggleSport(["running", "golf"], "running")).toEqual(["golf"]);
    expect(sameSports(["running", "golf"], ["running", "golf"])).toBe(true);
    expect(sameSports(["running", "golf"], ["golf", "running"])).toBe(false);
    expect(sameSports([], [])).toBe(true);
  });
});

describe("Today prompt examples", () => {
  it("has two or three lines for every sport and none of them uses banned or body wording", () => {
    for (const sport of EVERY_SPORT) {
      const lines = SPORT_EXAMPLES[sport];
      expect(lines.length, sport).toBeGreaterThanOrEqual(2);
      expect(lines.length, sport).toBeLessThanOrEqual(3);
      for (const line of lines) {
        expect(line, sport).not.toMatch(BANNED_WORDING);
        expect(line, sport).not.toMatch(/\b(pain|sore|hurt|load|AU)\b/i);
      }
    }
  });

  it("the fallback is strength, with no tennis wording", () => {
    expect(FALLBACK_SPORTS).toEqual(["strength"]);
    for (const line of logExamples(FALLBACK_SPORTS)) expect(line).not.toMatch(/tennis|serve|clay|court|racket/i);
    expect(logPlaceholder([])).toBe(logPlaceholder(FALLBACK_SPORTS));
    expect(parseFailureMessage([])).not.toMatch(/tennis/);
  });

  it("a tennis athlete gets the tennis lines, with the pre-Phase 7 placeholder first", () => {
    expect(logExamples(["tennis"])).toEqual([...SPORT_EXAMPLES.tennis]);
    expect(logPlaceholder(["tennis"])).toMatch(/^e\.g\. 90 min on clay, side to side drills, then 3x8 squats at 60 kg\n/);
    expect(shortExample(["tennis"])).toBe("60 min tennis, felt hard");
    expect(parseFailureMessage(["tennis"])).toBe(
      "We couldn't read that. Try describing it differently, for example: “60 min tennis, felt hard”. Your text is still here.",
    );
  });

  it("mixes the sports round robin, main sport first, without repeats", () => {
    expect(logExamples(["swimming", "running", "strength"])).toEqual([
      SPORT_EXAMPLES.swimming[0],
      SPORT_EXAMPLES.running[0],
      SPORT_EXAMPLES.strength[0],
    ]);
    expect(logExamples(["swimming", "running"])).toEqual([SPORT_EXAMPLES.swimming[0], SPORT_EXAMPLES.running[0], SPORT_EXAMPLES.swimming[1]]);
    // Baseball and softball share a line; it is shown once.
    expect(new Set(logExamples(["baseball", "softball"], 6)).size).toBe(logExamples(["baseball", "softball"], 6).length);
  });

  it("athleteSports is the main sport then the others, and the fallback without a profile", () => {
    expect(athleteSports(null)).toEqual(FALLBACK_SPORTS);
    expect(athleteSports({ primary_sport: "golf", secondary_sports: ["running", "golf", "cycling"] })).toEqual(["golf", "running", "cycling"]);
  });

  it("every example reads as a swimmer, runner or golfer would never see a tennis line", () => {
    for (const sport of EVERY_SPORT.filter((value) => value !== "tennis")) {
      for (const line of logExamples([sport])) expect(line, sport).not.toMatch(/\btennis\b|\bclay\b|\bracket\b/i);
    }
  });
});

describe("sport copy", () => {
  it("has no banned wording", () => {
    for (const value of Object.values(COPY)) {
      if (typeof value === "string") expect(value).not.toMatch(BANNED_WORDING);
    }
  });
});
