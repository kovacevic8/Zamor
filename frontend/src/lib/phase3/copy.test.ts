import { describe, expect, it } from "vitest";
import {
  NO_BASELINE_YET,
  describeCheckinValues,
  describeGuidanceReasons,
  describeRating,
  describeVsUsual,
  formatCheckinValues,
} from "./copy";

describe("Phase 3 copy helpers", () => {
  it("describes each metric against the athlete's usual, leaving out metrics without a baseline", () => {
    expect(
      describeVsUsual({ sleep_quality: "about your usual", fatigue: "above your usual", stress: "about your usual", soreness: "below your usual" }),
    ).toBe("Sleep: about your usual · Fatigue: above your usual · Stress: about your usual · Soreness: below your usual");
    expect(describeVsUsual({ sleep_quality: null, fatigue: "above your usual", stress: null, soreness: null })).toBe("Fatigue: above your usual");
    expect(describeVsUsual({ sleep_quality: null, fatigue: null, stress: null, soreness: null })).toBeNull();
    expect(NO_BASELINE_YET).toBe("Log a few more days to compare with your usual");
  });

  it("formats the collapsed check-in line and its accessible version", () => {
    const checkin = { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4 };
    expect(formatCheckinValues(checkin)).toBe("5 · 3 · 2 · 4");
    expect(describeCheckinValues(checkin)).toBe("Sleep quality 5, Fatigue 3, Stress 2, Soreness 4");
    expect(describeRating(8, 10)).toBe("8 of 10");
  });

  it("puts the API's guidance reasons into plain words, unknown ones as sent", () => {
    expect(describeGuidanceReasons(["severe"])).toBe("severe pain");
    expect(describeGuidanceReasons(["persistent"])).toBe("pain on 3 or more consecutive days");
    expect(describeGuidanceReasons(["severe", "persistent"])).toBe("severe pain and pain on 3 or more consecutive days");
    expect(describeGuidanceReasons(["new_rule"])).toBe("new_rule");
    expect(describeGuidanceReasons([])).toBe("");
  });
});
