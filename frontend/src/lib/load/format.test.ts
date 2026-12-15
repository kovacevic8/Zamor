import { describe, expect, it } from "vitest";
import type { UnmappedReason } from "@/lib/api/types";
import {
  CONFIDENCE_NOT_AVAILABLE,
  NOT_AVAILABLE,
  confidenceWord,
  describeChange,
  describeChangeVs4Weeks,
  describeChangeVs4WeeksSentence,
  formatNotCounted,
  fourWeekBaselinePhrase,
  describeChangeSentence,
  describeEstimate,
  describeOverallChange,
  describeUnmappedReason,
  changePct,
  formatAu,
  formatDeltaVsLastWeek,
  formatSignedPct,
  roundedChangePct,
  formatAuNumber,
  formatDaysLogged,
  formatFactor,
  formatPct,
  formatRatio,
  formatSessionCount,
  loadLabel,
  fourWeekAverageAu,
  usualWeekLine,
} from "./format";

describe("formatAu", () => {
  it("rounds to an integer, separates thousands and appends the unit", () => {
    expect(formatAu(1365)).toBe("1,365 AU");
    expect(formatAu(1240.4)).toBe("1,240 AU");
    expect(formatAu(999.5)).toBe("1,000 AU");
    expect(formatAu(0)).toBe("0 AU");
    expect(formatAu(1234567)).toBe("1,234,567 AU");
  });

  it("reads 'Not available' for missing values", () => {
    expect(formatAu(null)).toBe(NOT_AVAILABLE);
    expect(formatAu(undefined)).toBe(NOT_AVAILABLE);
    expect(formatAu(Number.NaN)).toBe(NOT_AVAILABLE);
  });

  it("has a compact number-only form for the map and the strip", () => {
    expect(formatAuNumber(1365)).toBe("1,365");
    expect(formatAuNumber(null)).toBe("–");
  });
});

describe("formatRatio and formatPct", () => {
  it("shows one decimal for ratios and whole percentages", () => {
    expect(formatRatio(0.815)).toBe("0.8");
    expect(formatRatio(2)).toBe("2.0");
    expect(formatRatio(null)).toBe(NOT_AVAILABLE);
    expect(formatPct(72.53)).toBe("73%");
    expect(formatPct(0)).toBe("0%");
    expect(formatPct(null)).toBe("–");
  });
});

describe("formatFactor", () => {
  it("shows engine factors to at most two decimals, without float noise", () => {
    expect(formatFactor(8.450000000000001)).toBe("8.45");
    expect(formatFactor(16.900000000000002)).toBe("16.9");
    expect(formatFactor(1.3)).toBe("1.3");
    expect(formatFactor(1)).toBe("1");
    expect(formatFactor(0.75)).toBe("0.75");
    expect(formatFactor(64.35)).toBe("64.35");
    expect(formatFactor(1234.5678)).toBe("1,234.57");
    expect(formatFactor(null)).toBe("–");
    expect(formatFactor(Number.NaN)).toBe("–");
  });
});

describe("the 4-week baseline says how many weeks it is built from (audit B3)", () => {
  it("keeps the usual wording for four weeks and when the API does not say", () => {
    expect(fourWeekBaselinePhrase(4)).toBe("your average of the last 4 weeks");
    expect(fourWeekBaselinePhrase(null)).toBe("your average of the last 4 weeks");
    expect(fourWeekBaselinePhrase(undefined)).toBe("your average of the last 4 weeks");
    expect(describeChangeVs4Weeks(22.4, 4)).toBe("about 20% above your average of the last 4 weeks");
  });

  it("names the number of logged weeks when there are fewer than four", () => {
    expect(describeChangeVs4Weeks(22.4, 3)).toBe("about 20% above your average of the 3 logged weeks in the last 4");
    expect(describeChangeVs4Weeks(-27, 2)).toBe("about 25% below your average of the 2 logged weeks in the last 4");
    expect(describeChangeVs4Weeks(-27, 1)).toBe("about 25% below the 1 logged week in the last 4");
    expect(describeChangeVs4Weeks(3, 1)).toBe("about the same as the 1 logged week in the last 4");
    expect(describeChangeVs4WeeksSentence(-18.4, 2)).toBe("About 20% below your average of the 2 logged weeks in the last 4.");
  });

  it("is null without a change, whatever the count", () => {
    expect(describeChangeVs4Weeks(null, 0)).toBeNull();
    expect(describeChangeVs4WeeksSentence(undefined, 2)).toBeNull();
  });
});

describe("formatNotCounted (audit B1)", () => {
  it("counts the sessions without an effort rating or a duration", () => {
    expect(formatNotCounted(1)).toBe("1 session not counted");
    expect(formatNotCounted(3)).toBe("3 sessions not counted");
  });
});

describe("describeChange", () => {
  it("uses relative wording rounded to the nearest 5%", () => {
    expect(describeChange(38.2)).toBe("about 40% above your previous week");
    expect(describeChange(-24)).toBe("about 25% below your previous week");
    expect(describeChange(-18.4, "average of the last 4 weeks")).toBe(
      "about 20% below your average of the last 4 weeks",
    );
    expect(describeChange(140)).toBe("about 140% above your previous week");
  });

  it("calls small changes 'about the same'", () => {
    expect(describeChange(3)).toBe("about the same as your previous week");
    expect(describeChange(-4.9, "average of the last 4 weeks")).toBe(
      "about the same as your average of the last 4 weeks",
    );
    expect(describeChange(0)).toBe("about the same as your previous week");
  });

  it("returns null when there is nothing to compare against", () => {
    expect(describeChange(null)).toBeNull();
    expect(describeChange(undefined)).toBeNull();
    expect(describeChange(Number.NaN)).toBeNull();
  });

  it("has a sentence form", () => {
    expect(describeChangeSentence(38.2)).toBe("About 40% above your previous week.");
    expect(describeChangeSentence(-18.4, "average of the last 4 weeks")).toBe(
      "About 20% below your average of the last 4 weeks.",
    );
    expect(describeChangeSentence(null)).toBeNull();
  });

  it("never uses ratio or alarm wording", () => {
    for (const pct of [-80, -10, 0, 10, 55, 200]) {
      const text = describeChange(pct) ?? "";
      expect(text).not.toMatch(/risk|injur|danger|ratio|acute|chronic/i);
    }
  });
});

describe("labels", () => {
  // Phase 7b (AC7b.13): no "Estimated" on load labels; the info control says it is an estimate.
  it("shows load labels without the word Estimated", () => {
    expect(loadLabel("Weekly total")).toBe("Weekly total");
    expect(loadLabel("Strain")).toBe("Strain");
    expect(loadLabel("Weekly total")).not.toMatch(/estimated/i);
  });

  it("turns confidence into a word, with a fallback for null", () => {
    expect(confidenceWord(0.9)).toBe("high confidence");
    expect(confidenceWord(0.6)).toBe("medium confidence");
    expect(confidenceWord(0.1)).toBe("low confidence");
    expect(confidenceWord(null)).toBe(CONFIDENCE_NOT_AVAILABLE);
  });

  it("describes an estimate for assistive tech", () => {
    expect(describeEstimate("Quadriceps", 320, 0.62)).toBe(
      "Quadriceps: 320 AU, medium confidence",
    );
    expect(describeEstimate("Chest", null, null)).toBe(
      "Chest: no estimate yet, Confidence not available",
    );
  });

  it("counts days and sessions", () => {
    expect(formatDaysLogged(3)).toBe("3 of 7 days logged");
    expect(formatSessionCount(1)).toBe("1 session");
    expect(formatSessionCount(3)).toBe("3 sessions");
  });

  it("explains unmapped reasons in plain words, switched on the stable reason code", () => {
    expect(describeUnmappedReason("no_match", "anything")).toBe("We couldn't match this to an activity we know.");
    expect(describeUnmappedReason("unknown_id", "anything")).toBe(
      "The matched activity is not in the current knowledge base.",
    );
    expect(describeUnmappedReason("missing_quantity", "anything")).toBe(
      "We need a duration, a count or sets and reps to estimate this.",
    );
    // A code from a newer backend shows the engine's text, then the code itself.
    const newCode = "new_code" as UnmappedReason;
    expect(describeUnmappedReason(newCode, "something new")).toBe("something new");
    expect(describeUnmappedReason(newCode)).toBe("new_code");
  });

  it("formats numbers for an explicit locale, else the pinned test locale", () => {
    expect(formatAu(1365, "de-DE")).toBe("1.365 AU");
    expect(formatAuNumber(1365, "de-DE")).toBe("1.365");
    expect(formatRatio(0.815, "de-DE")).toBe("0,8");
    expect(formatPct(72.5, "de-DE")).toBe("73%");
    expect(describeChange(38.2, "previous week", "de-DE")).toBe("about 40% above your previous week");
    expect(formatFactor(1234.5678, "de-DE")).toBe("1.234,57");
    expect(formatAu(1365)).toBe("1,365 AU");
  });
});

describe("vs last week deltas (docs/DESIGN.md section 1.3)", () => {
  it("rounds to the nearest 5 and treats anything under 5% as no change", () => {
    expect(roundedChangePct(38.2)).toBe(40);
    expect(roundedChangePct(-6)).toBe(-5);
    expect(roundedChangePct(-7.5)).toBe(-10);
    expect(roundedChangePct(3)).toBe(0);
    expect(roundedChangePct(-4.9)).toBe(0);
    expect(roundedChangePct(null)).toBeNull();
    expect(roundedChangePct(Number.NaN)).toBeNull();
  });

  it("formats signed percentages with a plus or a typographic minus", () => {
    expect(formatSignedPct(38.2)).toBe("+40%");
    expect(formatSignedPct(-6)).toBe("\u22125%");
    expect(formatSignedPct(2)).toBe("0%");
    expect(formatSignedPct(1234)).toBe("+1,235%");
    expect(formatSignedPct(undefined)).toBeNull();
  });

  it("writes the row delta", () => {
    expect(formatDeltaVsLastWeek(38)).toBe("+40% vs last week");
    expect(formatDeltaVsLastWeek(-6)).toBe("\u22125% vs last week");
    expect(formatDeltaVsLastWeek(3)).toBe("about the same as last week");
    expect(formatDeltaVsLastWeek(null)).toBeNull();
  });

  it("writes the overall pill", () => {
    expect(describeOverallChange(12)).toBe("Above last week · +10%");
    expect(describeOverallChange(-8)).toBe("Below last week · \u221210%");
    expect(describeOverallChange(2)).toBe("About the same as last week");
    expect(describeOverallChange(null)).toBeNull();
  });

  it("computes a change from two totals, null without a baseline", () => {
    expect(changePct(412, 300)).toBeCloseTo(37.33, 1);
    expect(changePct(0, 300)).toBe(-100);
    expect(changePct(412, 0)).toBeNull();
    expect(changePct(412, null)).toBeNull();
  });
});

describe("the athlete's usual week, from the two numbers the API returns (2026-12-03)", () => {
  it("recovers the 4-week average from the total and its change against that average", () => {
    // change = (total - average) / average x 100, so 1,130 at -19.2857...% is an average of 1,400.
    expect(fourWeekAverageAu(1130, ((1130 - 1400) / 1400) * 100)).toBeCloseTo(1400, 6);
    expect(fourWeekAverageAu(1500, 25)).toBeCloseTo(1200, 6);
    expect(fourWeekAverageAu(1130, null)).toBeNull();
    // A total of 0 is -100% against any average: nothing can be recovered.
    expect(fourWeekAverageAu(0, -100)).toBeNull();
    expect(fourWeekAverageAu(null, 10)).toBeNull();
  });

  it("states it as context, rounded to the nearest 10 AU, with the number of weeks behind it", () => {
    const pct = ((1130 - 1404) / 1404) * 100;
    expect(usualWeekLine(1130, pct, 4, "en-GB")).toBe("4-week average · about 1,400 AU");
    expect(usualWeekLine(1130, pct, 2, "en-GB")).toBe("Average of 2 logged weeks · about 1,400 AU");
    expect(usualWeekLine(1130, pct, null, "en-GB")).toBe("4-week average · about 1,400 AU");
  });

  it("says nothing without a baseline, or when the baseline is one week (that week is already shown as last week)", () => {
    expect(usualWeekLine(1130, null, 0)).toBeNull();
    expect(usualWeekLine(1130, 10, 1)).toBeNull();
    expect(usualWeekLine(0, -100, 4)).toBeNull();
  });
});
