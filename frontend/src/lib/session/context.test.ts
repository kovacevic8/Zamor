import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import {
  DIFFERENTIAL_HEADING,
  DIFFERENTIAL_NOTE,
  DIFFERENTIAL_PARTS,
  DISTANCE_ERRORS,
  START_TIME_ERROR,
  clearDifferentialLabel,
  describeAverageHeartRate,
  describeDifferentialValue,
  describeRatingDelay,
  describeSincePrevious,
  formatDistanceKm,
  heatTag,
  isValidStartTime,
  kmToMetres,
  metresToKmInput,
  startTimeToInput,
} from "./context";

describe("start time", () => {
  it("reads the API's HH:MM:SS and the field's HH:MM as HH:MM", () => {
    expect(startTimeToInput("07:15:00")).toBe("07:15");
    expect(startTimeToInput("23:59")).toBe("23:59");
    expect(startTimeToInput(null)).toBe("");
    expect(startTimeToInput(undefined)).toBe("");
    expect(startTimeToInput("7 am")).toBe("");
  });

  it("accepts an empty field or a time of day, nothing else", () => {
    expect(isValidStartTime("")).toBe(true);
    expect(isValidStartTime("00:00")).toBe(true);
    expect(isValidStartTime("18:30")).toBe(true);
    expect(isValidStartTime("24:00")).toBe(false);
    expect(isValidStartTime("18:60")).toBe(false);
    expect(isValidStartTime("18:30+02:00")).toBe(false);
    expect(isValidStartTime("evening")).toBe(false);
  });
});

describe("the athlete's own three ratings", () => {
  it("names the three parts and says they are in no number", () => {
    expect(DIFFERENTIAL_HEADING).toBe("How hard was it on…");
    expect(DIFFERENTIAL_NOTE).toBe("For your own record; not used in any number.");
    expect(DIFFERENTIAL_PARTS).toEqual([
      { field: "effort_legs", label: "Legs" },
      { field: "effort_upper_body", label: "Upper body" },
      { field: "effort_breathing", label: "Breathing" },
    ]);
    expect(describeDifferentialValue(4.5)).toBe("4.5 of 10");
    expect(clearDifferentialLabel("Upper body")).toBe("Clear upper body rating");
  });
});

describe("derived lines", () => {
  it("says how late the effort was rated only when the API marks it recalled", () => {
    expect(describeRatingDelay({ rating_recalled: true, rating_delay_hours: 30.4 })).toBe("Rated 30 hours after");
    expect(describeRatingDelay({ rating_recalled: true, rating_delay_hours: 49.5 })).toBe("Rated 50 hours after");
    // Recalled without a known end: the API gives no hours, so none is made up.
    expect(describeRatingDelay({ rating_recalled: true, rating_delay_hours: null })).toBe("Rated more than a day after");
    expect(describeRatingDelay({ rating_recalled: false, rating_delay_hours: 0.8 })).toBeNull();
    expect(describeRatingDelay({ rating_recalled: null, rating_delay_hours: null })).toBeNull();
    expect(describeRatingDelay({})).toBeNull();
  });

  it("gives the whole hours since the previous session", () => {
    expect(describeSincePrevious(18.2)).toBe("18 h after your previous session");
    expect(describeSincePrevious(12.5)).toBe("13 h after your previous session");
    expect(describeSincePrevious(0.3)).toBe("Less than 1 h after your previous session");
    expect(describeSincePrevious(0)).toBe("Less than 1 h after your previous session");
    expect(describeSincePrevious(null)).toBeNull();
    expect(describeSincePrevious(undefined)).toBeNull();
  });

  it("describes the average heart rate as a share of the entered maximum, uncapped and without a zone", () => {
    expect(describeAverageHeartRate(78)).toBe("Average heart rate: 78% of your entered maximum");
    expect(describeAverageHeartRate(104)).toBe("Average heart rate: 104% of your entered maximum");
    expect(describeAverageHeartRate(null)).toBeNull();
    expect(describeAverageHeartRate(78)).not.toMatch(/zone|high|low|hard|easy/i);
  });
});

describe("heatTag", () => {
  it("joins the stored bands in plain words", () => {
    expect(heatTag({ temperature_band: "hot", humidity_band: "high", indoor: false })).toBe("Hot · humid · outdoors");
    expect(heatTag({ temperature_band: "cool", humidity_band: "low", indoor: true })).toBe("Cool · low humidity · indoors");
    expect(heatTag({ temperature_band: "warm", humidity_band: "moderate", indoor: null })).toBe("Warm · moderate humidity");
  });

  it("starts with a capital whatever comes first, and is null when nothing was noted", () => {
    expect(heatTag({ temperature_band: null, humidity_band: "high", indoor: true })).toBe("Humid · indoors");
    expect(heatTag({ temperature_band: null, humidity_band: null, indoor: false })).toBe("Outdoors");
    expect(heatTag({ temperature_band: null, humidity_band: null, indoor: null })).toBeNull();
  });

  it("carries no multiplier and no advice", () => {
    const tag = heatTag({ temperature_band: "hot", humidity_band: "high", indoor: false }) ?? "";
    expect(tag).not.toMatch(/\d|×|x\s|drink|careful|avoid/i);
    expect(tag).not.toMatch(BANNED_WORDING);
  });
});

describe("distance entered by hand", () => {
  it("round-trips kilometres and metres without drift", () => {
    expect(metresToKmInput(5200)).toBe("5.2");
    expect(metresToKmInput(8000)).toBe("8");
    expect(metresToKmInput(null)).toBe("");
    expect(kmToMetres(5.2)).toBe(5200);
    expect(kmToMetres(0.1 + 0.2)).toBe(300);
    expect(kmToMetres(Number(metresToKmInput(10234)))).toBe(10234);
  });

  it("formats a stored distance as km", () => {
    expect(formatDistanceKm(5200)).toBe("5.2 km");
    expect(formatDistanceKm(8000)).toBe("8 km");
    expect(formatDistanceKm(400)).toBe("0.4 km");
    expect(formatDistanceKm(10234)).toBe("10.23 km");
  });
});

describe("copy", () => {
  it("has no banned wording", () => {
    const strings = [
      DIFFERENTIAL_HEADING,
      DIFFERENTIAL_NOTE,
      START_TIME_ERROR,
      DISTANCE_ERRORS.invalid,
      DISTANCE_ERRORS.range,
      describeRatingDelay({ rating_recalled: true, rating_delay_hours: 30 }),
      describeSincePrevious(18),
      describeAverageHeartRate(78),
    ];
    for (const text of strings) expect(text).not.toMatch(BANNED_WORDING);
  });
});
