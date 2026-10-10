import { describe, expect, it } from "vitest";
import type { UnmappedReason } from "@/lib/api/types";
import {
  CONFIDENCE_NOT_AVAILABLE,
  NOT_AVAILABLE,
  confidenceWord,
  describeChange,
  describeChangeSentence,
  describeEstimate,
  describeOverallChange,
  describeUnmappedReason,
  changePct,
  formatAu,
  formatDeltaVs4WeekAverage,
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

describe("formatDeltaVs4WeekAverage", () => {
  it("describes a region against the athlete's own average of the last 4 weeks, nearest 5%, null without a baseline", () => {
    expect(formatDeltaVs4WeekAverage(22.4)).toBe("about 20% above your average of the last 4 weeks");
    expect(formatDeltaVs4WeekAverage(-27)).toBe("about 25% below your average of the last 4 weeks");
    expect(formatDeltaVs4WeekAverage(3.1)).toBe("about the same as your average of the last 4 weeks");
    expect(formatDeltaVs4WeekAverage(null)).toBeNull();
    expect(formatDeltaVs4WeekAverage(undefined)).toBeNull();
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
  it("prefixes every load label with Estimated", () => {
    expect(loadLabel("Weekly total")).toBe("Estimated weekly total");
    expect(loadLabel("strain")).toBe("Estimated strain");
  });

  it("turns confidence into a word, with a fallback for null", () => {
    expect(confidenceWord(0.9)).toBe("high confidence");
    expect(confidenceWord(0.6)).toBe("medium confidence");
    expect(confidenceWord(0.1)).toBe("low confidence");
    expect(confidenceWord(null)).toBe(CONFIDENCE_NOT_AVAILABLE);
  });

  it("describes an estimate for assistive tech", () => {
    expect(describeEstimate("Quadriceps", 320, 0.62)).toBe(
      "Quadriceps: 320 AU estimated, medium confidence",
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
