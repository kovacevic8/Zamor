import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./copy";
import { planActivityLines, planSessionLine } from "./summary";
import { planFixture } from "@/test/planningFixtures";

/** Planned vs logged describes a difference; it never judges (docs/API.md comparison). */
const JUDGEMENT = /\bmissed\b|\bfailed\b|\bexceed|\bcompliance\b|\bwarning sign|\bon track\b|\bbehind\b/i;
/** A proposal is not a message (AC5.6). */
const MESSAGING = /\bmessage\b|\binbox\b|\bchat\b|\breply\b|\bcomment/i;

function allStrings(): string[] {
  return Object.values(copy).flatMap((value) => {
    if (typeof value === "string") return [value];
    if (typeof value === "function") {
      const fn = value as (...args: unknown[]) => unknown;
      const samples: unknown[] = [12, -12, 3, "Kim", null, { status: "proposed", is_own: false, planned: 1, actual: 2, change_pct: 50 }];
      return samples.flatMap((sample) => {
        try {
          const result = fn(sample);
          return typeof result === "string" ? [result] : [];
        } catch {
          return [];
        }
      });
    }
    if (value && typeof value === "object") return Object.values(value as object).filter((v): v is string => typeof v === "string");
    return [];
  });
}

describe("planning copy", () => {
  it("has no banned, judging or messaging wording anywhere", () => {
    const strings = allStrings();
    expect(strings.length).toBeGreaterThan(80);
    for (const text of strings) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(JUDGEMENT);
    }
    // "There are no messages." is the one place the word appears, saying none exist.
    for (const text of strings.filter((t) => t !== copy.COACH_INTRO)) expect(text).not.toMatch(MESSAGING);
  });

  it("describes planned vs logged relative to the plan, rounded to 5", () => {
    expect(copy.describePlanChange(20)).toBe("About 20% more than planned");
    expect(copy.describePlanChange(-23)).toBe("About 25% less than planned");
    expect(copy.describePlanChange(4.9)).toBe("About the same as planned");
    expect(copy.describePlanChange(-4.9)).toBe("About the same as planned");
    expect(copy.describePlanChange(null)).toBeNull();
    expect(copy.describePlanChange(Number.NaN)).toBeNull();
  });

  it("explains regions on one side only instead of a -100% or a missing change", () => {
    expect(copy.describeRegionChange({ planned: 0, actual: 40, change_pct: null })).toBe("Not in the plan");
    expect(copy.describeRegionChange({ planned: 90, actual: 0, change_pct: -100 })).toBe("No exposure logged");
    expect(copy.describeRegionChange({ planned: 120, actual: 140, change_pct: 16.7 })).toBe("About 15% more than planned");
  });

  it("counts title characters as the API does (trimmed, code points) and caps at 60", () => {
    expect(copy.titleLength("  Serve block  ")).toBe(11);
    expect(copy.titleLength("🎾🎾")).toBe(2);
    expect(copy.validatePlanTitle("   ")).toBe(copy.TITLE_REQUIRED_ERROR);
    expect(copy.validatePlanTitle("x".repeat(60))).toBeUndefined();
    expect(copy.validatePlanTitle("x".repeat(61))).toBe(copy.TITLE_REQUIRED_ERROR);
    expect(copy.titleCounter(12)).toBe("12/60");
  });

  it("offers exactly the API's fixed proposal titles, in its order", () => {
    expect(copy.PROPOSAL_TITLES).toEqual([
      "Match preparation",
      "Technique session",
      "Serve practice",
      "Footwork and movement",
      "Fitness session",
      "Strength session",
      "Recovery session",
      "Mixed session",
      "Practice match",
      "Tournament week",
    ]);
    expect(copy.isProposalTitle("Serve practice")).toBe(true);
    expect(copy.isProposalTitle("serve practice")).toBe(false);
    expect(copy.isProposalTitle("Planned session")).toBe(false);
    expect(copy.isProposalTitle("toString")).toBe(false);
  });

  it("says who the weekly overview lists: athletes who chose to be included and share Load", () => {
    // The paragraph is gone (trim of 2026-12-03). What stays: each athlete against their own history, and no ranking.
    expect("DIGEST_INTRO" in copy).toBe(false);
    expect(copy.digestThresholdNote(30)).toContain("each athlete's own history");
    expect(copy.DIGEST_ORDER_NOTE).toBe("Fixed order, not ranked.");
    expect(copy.DIGEST_EMPTY_DESCRIPTION).toContain("no athlete is included");
  });

  it("names statuses in words, own plans as plans and proposals as answers", () => {
    expect(copy.planStatusText({ status: "proposed", is_own: true })).toBe("Planned");
    expect(copy.planStatusText({ status: "accepted", is_own: true })).toBe("Logged");
    expect(copy.planStatusText({ status: "declined", is_own: true })).toBe("Dropped");
    expect(copy.planStatusText({ status: "proposed", is_own: false })).toBe("Open");
    expect(copy.planStatusText({ status: "withdrawn", is_own: false })).toBe("Withdrawn by the coach");
    expect(copy.recipientStatusText({ status: null })).toBe("No longer shared");
    expect(copy.recipientStatusText({ status: "proposed" })).toBe("Not answered yet");
    expect(copy.proposedByLine(null)).toBe("Proposed by an account that no longer exists");
  });

  it("keeps the overview's verbatim lines", () => {
    expect(copy.DIGEST_NOT_WARNINGS).toBe("These are descriptions to review, not warnings.");
    expect(copy.MINOR_GUARDIAN_SEES_PROPOSALS).toBe("Your guardian can see proposals sent to you.");
    expect(copy.digestThresholdNote(30)).toMatch(/^Changes over 30%/);
  });
});

describe("plan copy by capability (Phase 7)", () => {
  it("uses a tennis example only with the serve_counts capability, in safe wording", () => {
    expect(copy.planTitleHint(true)).toBe(copy.PLAN_TITLE_HINT);
    expect(copy.planTitleHint(true)).toMatch(/Serve block/);
    expect(copy.planTitleHint(false)).not.toMatch(/serve/i);
    expect(copy.invalidPlanMessage(true)).toBe(copy.INVALID_PLAN_MESSAGE);
    expect(copy.invalidPlanMessage(false)).not.toMatch(/serve/i);
    for (const text of [copy.planTitleHint(false), copy.invalidPlanMessage(false)]) expect(text).not.toMatch(BANNED_WORDING);
  });
});

describe("plan summary", () => {
  it("summarises the session and each activity in plain words", () => {
    const plan = planFixture("2026-10-12");
    expect(planSessionLine(plan)).toBe("Tennis · 60 min · Session RPE 6 · Hard");
    expect(planActivityLines(plan.activities)).toEqual([
      { name: "Groundstroke rally", detail: "40 min · Moderate" },
      { name: "Activity", detail: "20 min" },
    ]);
    expect(planSessionLine({ sport: "tennis", duration_min: null, session_rpe: null, surface: null })).toBe("Tennis");
  });

  it("shows a stored plan's generic unit as (count) and keeps allowlisted units", () => {
    const [first] = planFixture("2026-10-12").activities;
    const activities = [
      { ...first!, name_raw: "Activity", canonical_id: null, duration_min: null, intensity: null, count: 40, count_unit: "count" },
      { ...first!, duration_min: null, intensity: null, count: 30, count_unit: "serves" },
    ];
    expect(planActivityLines(activities).map((line) => line.detail)).toEqual(["40 (count)", "30 serves"]);
  });
});
