import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./copy";
import {
  CHECKIN_SCALE_NOTE,
  COMPARISON_MIN_DAYS,
  GUIDANCE_REASONS_LABEL,
  NO_BASELINE_YET,
  SEVERITY_HINT,
  SIDE_WORDS,
  SLEEP_HOURS_HINT,
  SLEEP_HOURS_INVALID,
  SLEEP_HOURS_LABEL,
  WELLNESS_METRICS,
  areaWithSide,
  describeCheckinValues,
  describeComparison,
  describeNotEnoughDays,
  describeRating,
  describeSleepSummary,
  describeVsUsual,
  formatCheckinValues,
  formatSleepHours,
  parseSleepHours,
  scaleHint,
} from "./copy";
import type { WellnessComparison } from "./types";

const LABELS = { above: "above your usual", below: "below your usual", about: "about your usual", not_enough_days: "not enough days yet" } as const;

function compared(status: WellnessComparison["status"], days_used = 20): WellnessComparison {
  const enough = status !== "not_enough_days";
  return { status, label: LABELS[status], days_used, mean_28d: enough ? 4 : null, sd_28d: enough ? 1 : null };
}

describe("Phase 3 copy helpers", () => {
  it("describes each metric against the athlete's usual, leaving out metrics without a baseline", () => {
    expect(
      describeVsUsual({ sleep_quality: "about your usual", fatigue: "above your usual", stress: "about your usual", soreness: "below your usual" }),
    ).toBe("Sleep: about your usual · Fatigue: above your usual · Stress: about your usual · Soreness: below your usual");
    expect(describeVsUsual({ sleep_quality: null, fatigue: "above your usual", stress: null, soreness: null })).toBe("Fatigue: above your usual");
    expect(describeVsUsual({ sleep_quality: null, fatigue: null, stress: null, soreness: null })).toBeNull();
    expect(NO_BASELINE_YET).toBe("Not enough days yet to compare with your usual");
  });

  it("puts the API's comparison labels on the collapsed line, leaving out items it could not compare", () => {
    expect(
      describeComparison({
        sleep_quality: compared("about"),
        fatigue: compared("above"),
        stress: compared("below"),
        soreness: compared("about"),
        sleep_hours: compared("below"),
      }),
    ).toBe("Sleep: about your usual · Fatigue: above your usual · Stress: below your usual · Soreness: about your usual · Hours slept: below your usual");
    // The label is the API's, word for word: a label this client has never seen is shown as sent.
    expect(describeComparison({ fatigue: { ...compared("above"), label: "well above your usual" as never } })).toBe("Fatigue: well above your usual");
    // Hours without enough days, or not entered (null), are left out; the ratings still show.
    expect(describeComparison({ sleep_quality: compared("about"), fatigue: compared("above"), sleep_hours: compared("not_enough_days", 3) })).toBe(
      "Sleep: about your usual · Fatigue: above your usual",
    );
    expect(describeComparison({ stress: compared("below"), sleep_hours: null })).toBe("Stress: below your usual");
  });

  it("says how many days are logged when nothing can be compared yet, and nothing for a response without comparisons", () => {
    expect(COMPARISON_MIN_DAYS).toBe(14);
    expect(describeNotEnoughDays(10)).toBe("Not enough days yet to compare with your usual (10 of 14 days logged)");
    expect(describeNotEnoughDays(0)).toBe("Not enough days yet to compare with your usual (0 of 14 days logged)");
    const none = compared("not_enough_days", 10);
    expect(describeComparison({ sleep_quality: none, fatigue: none, stress: none, soreness: none, sleep_hours: null })).toBe(describeNotEnoughDays(10));
    // The ratings' count, not the smaller count of days with hours.
    expect(describeComparison({ sleep_quality: none, fatigue: none, stress: none, soreness: none, sleep_hours: compared("not_enough_days", 2) })).toBe(describeNotEnoughDays(10));
    expect(describeComparison(null)).toBeNull();
    expect(describeComparison(undefined)).toBeNull();
    expect(describeComparison({})).toBeNull();
    expect(describeComparison({ sleep_hours: null })).toBeNull();
  });

  it("formats and reads hours slept: 0 to 16 in half hours, empty is no answer", () => {
    expect(formatSleepHours(8)).toBe("8 h");
    expect(formatSleepHours(7.5)).toBe("7.5 h");
    expect(formatSleepHours(0)).toBe("0 h");
    // Means arrive with two decimals and are shown with one.
    expect(formatSleepHours(7.29)).toBe("7.3 h");
    expect(formatSleepHours(7.96)).toBe("8 h");

    expect(parseSleepHours("")).toBeNull();
    expect(parseSleepHours("   ")).toBeNull();
    expect(parseSleepHours("0")).toBe(0);
    expect(parseSleepHours("7.5")).toBe(7.5);
    expect(parseSleepHours(" 8 ")).toBe(8);
    expect(parseSleepHours("7,5")).toBe(7.5);
    expect(parseSleepHours("16")).toBe(16);
    for (const invalid of ["16.5", "17", "-1", "-0.5", "7.3", "7.25", "eight", "7h", "1e400"]) expect(parseSleepHours(invalid)).toBeUndefined();
    expect(SLEEP_HOURS_LABEL).toBe("Hours slept");
    expect(SLEEP_HOURS_HINT).toBe("Optional. To the nearest half hour.");
    expect(SLEEP_HOURS_INVALID).toBe("Enter hours from 0 to 16, in half hours.");
  });

  it("summarises hours slept from the athlete's own numbers, with no target", () => {
    expect(describeSleepSummary({ mean_7d: 7.5, days_7d: 5, mean_28d: 7.21, sd_28d: 0.6, days_logged: 20 })).toBe(
      "Hours slept, 7-day average: 7.5 h (from 5 days) · your last 28 days: 7.2 h",
    );
    expect(describeSleepSummary({ mean_7d: 6, days_7d: 1, mean_28d: null, sd_28d: null, days_logged: 0 })).toBe("Hours slept, 7-day average: 6 h (from 1 day)");
    expect(describeSleepSummary({ mean_7d: null, days_7d: 0, mean_28d: 7.5, sd_28d: 0.5, days_logged: 20 })).toBeNull();
    expect(describeSleepSummary(null)).toBeNull();
    expect(describeSleepSummary(undefined)).toBeNull();
  });

  it("formats the collapsed check-in line and its accessible version", () => {
    const checkin = { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4 };
    expect(formatCheckinValues(checkin)).toBe("Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4");
    expect(describeCheckinValues(checkin)).toBe("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7");
    expect(describeRating(8, 10)).toBe("8 of 10");
    // Hours slept join both lines only when the athlete entered them (0 is an answer, null is not).
    expect(formatCheckinValues({ ...checkin, sleep_hours: 7.5 })).toBe("Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4 · Slept 7.5 h");
    expect(describeCheckinValues({ ...checkin, sleep_hours: 8 })).toBe("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7, Hours slept 8 h");
    expect(formatCheckinValues({ ...checkin, sleep_hours: 0 })).toBe("Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4 · Slept 0 h");
    expect(formatCheckinValues({ ...checkin, sleep_hours: null })).toBe("Sleep 5 · Fatigue 3 · Stress 2 · Soreness 4");
    expect(describeCheckinValues({ ...checkin, sleep_hours: null })).toBe("Sleep quality 5 of 7, Fatigue 3 of 7, Stress 2 of 7, Soreness 4 of 7");
  });

  it("labels the ends of each 1-7 item in the stored direction: sleep good at 7, the others extreme at 7", () => {
    const hints = Object.fromEntries(WELLNESS_METRICS.map((metric) => [metric.key, scaleHint(metric)]));
    expect(hints).toEqual({
      sleep_quality: "1 very poor · 7 very good",
      fatigue: "1 none · 7 extreme",
      stress: "1 none · 7 extreme",
      soreness: "1 none · 7 extreme",
    });
    expect(CHECKIN_SCALE_NOTE).toBe("Sleep: 1 very poor to 7 very good. Fatigue, stress and soreness: 1 none to 7 extreme.");
    // The old single hint, the same words for four items of opposite direction, is gone.
    expect(Object.values(hints).join(" ")).not.toMatch(/very low|very high/);
  });

  it("no longer words the guidance reasons itself: only a label above the API's own sentences", () => {
    expect(GUIDANCE_REASONS_LABEL).toBe("Shown because");
    // The client's own reason wording is gone; the reasons are `reason_details[].text` from the API.
    for (const removed of ["GUIDANCE_REASON_LABELS", "describeGuidanceReasons", "GUIDANCE_REASONS_PREFIX"]) expect(copy).not.toHaveProperty(removed);
    expect(SEVERITY_HINT).toBe("0 = none · 10 = worst imaginable");
  });

  it("names an entry's place by area and side", () => {
    expect(areaWithSide("Knee", "left")).toBe("Knee, left");
    expect(areaWithSide("Knee", "right")).toBe("Knee, right");
    expect(areaWithSide("Knee", "both")).toBe("Knee, both sides");
    expect(areaWithSide("Lower back", "centre")).toBe("Lower back, centre");
    expect(areaWithSide("Lower back", null)).toBe("Lower back");
    expect(areaWithSide("Lower back", undefined)).toBe("Lower back");
    expect(Object.keys(SIDE_WORDS)).toEqual(["left", "right", "both", "centre"]);
  });

  it("holds every string of the module to the wording rules", () => {
    const strings: string[] = [];
    const collect = (value: unknown) => {
      if (typeof value === "string") strings.push(value);
      else if (Array.isArray(value)) value.forEach(collect);
      else if (value && typeof value === "object") Object.values(value).forEach(collect);
    };
    collect({ ...copy });
    strings.push(describeNotEnoughDays(3), describeSleepSummary({ mean_7d: 7, days_7d: 3, mean_28d: 7, sd_28d: 1, days_logged: 14 }) ?? "");
    expect(strings.length).toBeGreaterThan(20);
    for (const text of strings) expect(text).not.toMatch(BANNED_WORDING);
  });
});
