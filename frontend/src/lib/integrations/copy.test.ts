import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as askCopy from "@/lib/ask/copy";
import * as insightsCopy from "@/lib/insights/copy";
import * as recoveryCopy from "@/lib/recovery/copy";
import * as copy from "./copy";
import { minutesText, timeRange, weekdayOf, workoutTypeLabel } from "./format";
import { metricValueText, rangeText, sleepText } from "@/lib/recovery/format";

const SAMPLE_ARGS: unknown[] = [0, 1, 2, 7, 20, 60, 3600, undefined, null, "90 min", "Tuesday", "Tennis", "week", "day", "apple_health"];

/** Every string a module exports, including what its functions return for sample arguments. */
function allStrings(module: Record<string, unknown>): string[] {
  return Object.values(module).flatMap((value): string[] => {
    if (typeof value === "string") return [value];
    if (typeof value === "function") {
      const fn = value as (...args: unknown[]) => unknown;
      return SAMPLE_ARGS.flatMap((arg) =>
        [[arg], [arg, arg], [arg, "week"], [arg, 8, "week"], [arg, 20, "day"]].map((args) => {
          try {
            const out = fn(...args);
            return typeof out === "string" ? out : JSON.stringify(out ?? "");
          } catch {
            return "";
          }
        }),
      );
    }
    if (Array.isArray(value)) return value.map((item) => (typeof item === "string" ? item : JSON.stringify(item)));
    if (value && typeof value === "object") return Object.values(value).map((item) => String(item));
    return [];
  });
}

describe("Phase 6 copy", () => {
  it.each([
    ["integrations", copy],
    ["recovery", recoveryCopy],
    ["insights", insightsCopy],
    ["ask", askCopy],
  ] as const)("%s copy has no banned wording (docs/SAFETY_AND_LANGUAGE.md)", (_name, module) => {
    const strings = allStrings(module as Record<string, unknown>);
    expect(strings.length).toBeGreaterThan(10);
    for (const text of strings) expect(text).not.toMatch(BANNED_WORDING);
    // Energy is never shown (calorie wording is banned, and minors use the app).
    for (const text of strings) expect(text).not.toMatch(/kcal|energy/i);
  });

  it("has the required lines verbatim", () => {
    expect(copy.PRIVACY_LINES).toEqual([
      "Kept: workouts, resting heart rate, heart rate variability and sleep, last 180 days.",
      "The file is deleted after reading.",
    ]);
    expect(copy.HEALTH_CONNECT_NOTE).toBe("Not available yet.");
    expect(copy.HOW_TO_STEPS).toHaveLength(3);
    expect(copy.NOT_COUNTED_LINE).toBe("Imported workouts don't count until you confirm them.");
    expect(copy.HOW_TO_STEPS.join(" ")).toMatch(/Health app.*profile picture.*Export All Health Data.*zip/);
    // The disclosure, tightened (trim of 2026-12-03): everything sent and everything never sent is still named.
    expect(askCopy.OPT_IN_TEXT).toBe(
      "Zamor sends your question and summaries of your data to our AI provider: training numbers, dates, activity names, check-in and soreness ratings, and imported heart rate and sleep. Never your notes or your name. Questions and answers are not stored. Turn it off any time.",
    );
    expect(askCopy.OPT_IN_MINOR_LINE).toBe("If you're under 18, check with a parent or guardian before turning this on.");
    expect(copy.watchDurationLabel("90 min", "80 min")).toBe("Use the watch's duration (90 min) instead of yours (80 min)");
    expect(copy.suggestionHeading("Tuesday", "Tennis")).toBe("Looks like your Tuesday tennis session");
  });

  it("describes import counts in plain words, skipping zero lines", () => {
    expect(copy.importResultLines({ workouts_new: 4, workouts_existing: 1, recovery_days: 6, recovery_existing: 0, skipped: 2 })).toEqual([
      "4 new workouts to review.",
      "1 workout was already here.",
      "6 new heart rate and sleep values (one measure on one day each).",
      "2 items were skipped: older than 180 days, in the future, or not readable.",
    ]);
    expect(copy.importResultLines({ workouts_new: 0, workouts_existing: 0, recovery_days: 0, recovery_existing: 3, skipped: 0 })).toEqual([
      "No new workouts.",
      "No new heart rate or sleep values.",
      "3 values were already here and stayed the same.",
    ]);
    expect(copy.importResultLines({ workouts_new: 1, workouts_existing: 0, recovery_days: 1, recovery_existing: 0, skipped: 1 })).toEqual([
      "1 new workout to review.",
      "1 new heart rate or sleep value (one measure on one day each).",
      "1 item was skipped: older than 180 days, in the future, or not readable.",
    ]);
    expect(copy.importRateLimited(1800)).toBe("You've imported several files in the last hour. You can try again in about 30 minutes.");
    expect(copy.importRateLimited(undefined)).toMatch(/Please try again later\.$/);
    expect(copy.uploadingStatus(42)).toBe("Uploading… 42%");
    expect(copy.uploadingStatus(null)).toBe("Uploading…");
  });

  it("formats workout details without energy", () => {
    expect(copy.heartRateLine(142, 178)).toBe("Heart rate: average 142 bpm, highest 178 bpm");
    expect(copy.heartRateLine(null, null)).toBeNull();
    expect(copy.distanceLine(7200)).toBe("Distance: 7.2 km");
    expect(copy.distanceLine(800)).toBe("Distance: 800 m");
    expect(copy.distanceLine(null)).toBeNull();
    expect(workoutTypeLabel("tennis")).toBe("Tennis");
    expect(workoutTypeLabel("traditional_strength_training")).toBe("Strength training");
    expect(workoutTypeLabel("table_tennis")).toBe("Table tennis");
    expect(workoutTypeLabel("other")).toBe("Other workout");
    expect(workoutTypeLabel("")).toBe("Other workout");
    expect(minutesText(89.6)).toBe("90 min");
    expect(minutesText(null)).toBe("duration not set");
    expect(weekdayOf("2026-10-06")).toBe("Tuesday");
    expect(timeRange("2026-10-05T15:00:00Z", "2026-10-05T16:30:00Z")).toMatch(/^\d{2}:\d{2} to \d{2}:\d{2}$/);
    expect(timeRange("nope", "2026-10-05T16:30:00Z")).toBe("");
  });

  it("formats recovery values (half up; sleep in hours and minutes, to the nearest 15 minutes)", () => {
    expect(metricValueText("resting_hr", 51.5)).toBe("52 bpm");
    expect(metricValueText("hrv_sdnn", 48.4)).toBe("48 ms");
    expect(metricValueText("sleep_min", 440)).toBe("7 h 15 min");
    expect(metricValueText("sleep_min", null)).toBe("no value");
    expect(sleepText(45)).toBe("45 min");
    expect(sleepText(480)).toBe("8 h");
    // Quarter hours, half up: 7.5 rounds up, anything less rounds down; never a stray minute.
    expect(sleepText(442)).toBe("7 h 15 min");
    expect(sleepText(442.5)).toBe("7 h 30 min");
    expect(sleepText(472)).toBe("7 h 45 min");
    expect(sleepText(473)).toBe("8 h");
    expect(sleepText(7)).toBe("0 min");
    expect(sleepText(8)).toBe("15 min");
    for (let minutes = 0; minutes <= 720; minutes += 1) {
      const match = /^(?:(\d+) h)? ?(?:(\d+) min)?$/.exec(sleepText(minutes));
      expect(match).not.toBeNull();
      expect(Number(match?.[2] ?? 0) % 15).toBe(0);
    }
    expect(rangeText("resting_hr", 50.25, 52.75)).toBe("50 to 53 bpm");
    expect(rangeText("sleep_min", 410, 450)).toBe("6 h 45 min to 7 h 30 min");
    expect(rangeText("hrv_sdnn", null, 60)).toBeNull();
    expect(recoveryCopy.sourceLine("apple_health", [])).toBe("From Apple Health");
    expect(recoveryCopy.sourceLine("apple_health", ["health_connect"])).toBe("From Apple Health · also from Health Connect");
    expect(recoveryCopy.sourceLine(null, [])).toBeNull();
    // The band is the 10th to 90th percentile since 2026-12-04 (impl spec E6), so it is no longer "the middle half".
    expect(recoveryCopy.rangeLine("50 to 53 bpm")).toBe("The range most of your last 28 days fell in: 50 to 53 bpm");
    expect(recoveryCopy.rangeLine("50 to 53 bpm", "the range most of your last 28 days fell in")).toBe("The range most of your last 28 days fell in: 50 to 53 bpm");
    expect(recoveryCopy.fromNightsLine(14)).toBe("From 14 nights");
    expect(recoveryCopy.fromNightsLine(1, "nights")).toBe("From 1 night");
    expect(recoveryCopy.fromNightsLine(3, "days")).toBe("From 3 days");
    expect(recoveryCopy.fromNightsLine(1, "days")).toBe("From 1 day");
    expect(recoveryCopy.weekAverageLine(6, "nights")).toBe("7-day average · from 6 nights");
    expect(recoveryCopy.weekAverageLine(1, "days")).toBe("7-day average · from 1 day");
    expect(recoveryCopy.notEnoughNightsLine(2, 3, "nights")).toBe("Not enough nights this week (2 of 3)");
    expect(recoveryCopy.notEnoughNightsLine(0, 3, "days")).toBe("Not enough days this week (0 of 3)");
    expect(recoveryCopy.latestLine("52 bpm")).toBe("Latest: 52 bpm");
  });

  it("names n and the minimum for analyses", () => {
    // 2026-12-04 (review 4.7): the wording is "Not enough to tell yet"; the minimums are the API's (now 12 weeks / 30 days).
    expect(insightsCopy.notEnoughDataLine(3, 30, "day")).toBe("Not enough to tell yet (3 of 30 days)");
    expect(insightsCopy.notEnoughDataLine(9, 12, "week")).toBe("Not enough to tell yet (9 of 12 weeks)");
    expect(insightsCopy.notEnoughDataLine(1, 1, "week")).toBe("Not enough to tell yet (1 of 1 week)");
    expect(insightsCopy.comparesLine("estimated weekly session-RPE load (AU)", "mean overall soreness rating (1-7) of the following week")).toBe(
      "Compares estimated weekly session-RPE load (AU) with mean overall soreness rating (1-7) of the following week.",
    );
    expect(insightsCopy.comparesLine("", " ")).toBeNull();
  });

  it("counts Ask Zamor questions and labels citations", () => {
    expect(askCopy.counterText(12)).toBe("12/300");
    expect(askCopy.remainingText(19)).toBe("19 left today");
    expect(askCopy.remainingText(1)).toBe("1 left today");
    expect(askCopy.remainingText(0)).toMatch(/No questions left today/);
    expect(askCopy.remainingText(19, 20)).toBe("19 of 20 left today");
    expect(askCopy.remainingText(1, 20)).toBe("1 of 20 left today");
    expect(askCopy.remainingText(0, 20)).toMatch(/No questions left today/);
    expect(askCopy.remainingText(19, null)).toBe("19 left today");
    // The scope paragraph is gone from the screen (it lives on /science); one short hint remains.
    expect("askScopeText" in askCopy).toBe(false);
    expect(askCopy.QUESTION_HINT).toBe("About your own log. No training or medical advice.");
    expect(askCopy.limitError(20, 3600)).toBe("You can ask Zamor 20 questions a day. You can ask again in about an hour.");
    expect(askCopy.limitError(null, undefined)).toMatch(/today's limit.*Please try again tomorrow\./);
    const day = (iso: string) => `[${iso}]`;
    expect(askCopy.citationText({ kind: "week_summary", label: "Weekly estimated load", date: null, week_start: "2026-10-05", ref: "2026-10-05" }, day)).toBe(
      "Weekly estimated load · week of [2026-10-05]",
    );
    expect(askCopy.citationText({ kind: "session", label: "Tennis session", date: "2026-10-08", week_start: null, ref: "x" }, day)).toBe("Tennis session · [2026-10-08]");
    expect(askCopy.citationText({ kind: "profile", label: "Primary sport", date: null, week_start: null, ref: null }, day)).toBe("Primary sport");
  });
});
