import { describe, expect, it } from "vitest";
import {
  CONFIDENCE_NOT_AVAILABLE,
  NOT_AVAILABLE,
  confidenceWord,
  describeChange,
  describeChangeSentence,
  describeEstimate,
  describeUnmappedReason,
  formatAu,
  formatAuNumber,
  formatDaysLogged,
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

describe("describeChange", () => {
  it("uses relative wording rounded to the nearest 5%", () => {
    expect(describeChange(38.2)).toBe("about 40% above your previous week");
    expect(describeChange(-24)).toBe("about 25% below your previous week");
    expect(describeChange(-18.4, "4-week average")).toBe("about 20% below your 4-week average");
    expect(describeChange(140)).toBe("about 140% above your previous week");
  });

  it("calls small changes 'about the same'", () => {
    expect(describeChange(3)).toBe("about the same as your previous week");
    expect(describeChange(-4.9, "4-week average")).toBe("about the same as your 4-week average");
    expect(describeChange(0)).toBe("about the same as your previous week");
  });

  it("returns null when there is nothing to compare against", () => {
    expect(describeChange(null)).toBeNull();
    expect(describeChange(undefined)).toBeNull();
    expect(describeChange(Number.NaN)).toBeNull();
  });

  it("has a sentence form", () => {
    expect(describeChangeSentence(38.2)).toBe("About 40% above your previous week.");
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
    // Older estimates only carry the engine's text.
    expect(describeUnmappedReason("no confident knowledge-base match")).toBe(
      "We couldn't match this to an activity we know.",
    );
    expect(describeUnmappedReason("unknown canonical_id 'x'")).toBe(
      "The matched activity is not in the current knowledge base.",
    );
    expect(describeUnmappedReason("missing quantity for base unit 'minutes'")).toBe(
      "We need a duration, a count or sets and reps to estimate this.",
    );
    // An unknown code shows the engine's text, then the code itself.
    expect(describeUnmappedReason("new_code", "something new")).toBe("something new");
    expect(describeUnmappedReason("something new")).toBe("something new");
  });

  it("formats numbers for an explicit locale, else the pinned test locale", () => {
    expect(formatAu(1365, "de-DE")).toBe("1.365 AU");
    expect(formatAuNumber(1365, "de-DE")).toBe("1.365");
    expect(formatRatio(0.815, "de-DE")).toBe("0,8");
    expect(formatPct(72.5, "de-DE")).toBe("73%");
    expect(describeChange(38.2, "previous week", "de-DE")).toBe("about 40% above your previous week");
    expect(formatAu(1365)).toBe("1,365 AU");
  });
});
