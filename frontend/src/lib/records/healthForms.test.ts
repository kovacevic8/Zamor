/**
 * The pure rules behind the two private record types (docs/API.md "Health problems",
 * "Measurements"): bodies carry exactly the API's keys (it rejects unknown ones, and has no
 * cause or condition-name field), the limits match the backend, and nothing is computed from a
 * measurement's two sides.
 */
import { describe, expect, it } from "vitest";
import type { MeasurementKindOut, MeasurementOut } from "@/lib/api/types";
import { MEASUREMENT_KINDS_FIXTURE, fixtureDaysMissedBand } from "@/test/healthRecordsEndpoints";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./healthCopy";
import {
  emptyMeasurementForm,
  emptyProblemForm,
  groupMeasurements,
  measurementFormFrom,
  parseDaysMissed,
  parseMeasuredValue,
  problemFormFrom,
  toHealthProblemIn,
  toMeasurementIn,
  validateMeasurementForm,
  validateProblemForm,
  withKind,
} from "./healthForms";

const TODAY = "2026-10-10";
const KINDS: readonly MeasurementKindOut[] = MEASUREMENT_KINDS_FIXTURE.kinds;

function measurement(overrides: Partial<MeasurementOut>): MeasurementOut {
  return {
    id: "m1",
    date: "2026-10-01",
    measured_by: null,
    kind: "grip_strength_kg",
    kind_label: "Grip strength",
    left_value: 40,
    right_value: 44,
    unit: "kg",
    note: null,
    ...overrides,
  };
}

describe("health problem form", () => {
  it("sends exactly the API's keys, with not-said values as null", () => {
    const body = toHealthProblemIn({ ...emptyProblemForm(TODAY), area: "knee" });
    expect(body).toEqual({ onset_date: TODAY, area: "knee", side: null, sudden_onset: null, days_missed: 0, end_date: null, note: null });
    expect(Object.keys(body).sort()).toEqual(["area", "days_missed", "end_date", "note", "onset_date", "side", "sudden_onset"]);
    expect(toHealthProblemIn({ onsetDate: "2026-10-01", area: "shoulder", side: "both", sudden: "no", daysMissed: " 9 ", endDate: "2026-10-08", note: "  after serving  " })).toEqual({
      onset_date: "2026-10-01",
      area: "shoulder",
      side: "both",
      sudden_onset: false,
      days_missed: 9,
      end_date: "2026-10-08",
      note: "after serving",
    });
  });

  it("round-trips a stored record into the form", () => {
    const form = problemFormFrom({
      id: "p1",
      onset_date: "2026-10-01",
      area: "knee",
      area_name: "Knee",
      side: null,
      sudden_onset: true,
      days_missed: 3,
      days_missed_band: "1-7",
      end_date: null,
      note: null,
    });
    expect(form).toEqual({ onsetDate: "2026-10-01", area: "knee", side: "", sudden: "yes", daysMissed: "3", endDate: "", note: "" });
  });

  it("days missed is a whole number from 0 to 3650; empty counts as 0", () => {
    expect(parseDaysMissed("")).toBe(0);
    expect(parseDaysMissed("0")).toBe(0);
    expect(parseDaysMissed("3650")).toBe(3650);
    for (const bad of ["3651", "-1", "2.5", "five", "1e2"]) expect(parseDaysMissed(bad), bad).toBeNull();
  });

  it("validates dates against today and each other, the area, the days and the note length", () => {
    const base = { ...emptyProblemForm(TODAY), area: "knee" };
    expect(validateProblemForm(base, TODAY)).toEqual({});
    expect(validateProblemForm(emptyProblemForm(TODAY), TODAY)).toEqual({ area: "Choose a body area." });
    expect(validateProblemForm({ ...base, onsetDate: "" }, TODAY)).toEqual({ onsetDate: "Enter a date." });
    expect(validateProblemForm({ ...base, onsetDate: "2026-10-11" }, TODAY)).toEqual({ onsetDate: "The date can't be after today." });
    expect(validateProblemForm({ ...base, endDate: "2026-10-11" }, TODAY)).toEqual({ endDate: "The date can't be after today." });
    expect(validateProblemForm({ ...base, onsetDate: "2026-10-05", endDate: "2026-10-04" }, TODAY)).toEqual({ endDate: "The end date can't be before the start." });
    expect(validateProblemForm({ ...base, onsetDate: "2026-10-05", endDate: "2026-10-05" }, TODAY)).toEqual({});
    expect(validateProblemForm({ ...base, daysMissed: "4000" }, TODAY)).toEqual({ daysMissed: "Enter a whole number from 0 to 3650." });
    expect(validateProblemForm({ ...base, note: "x".repeat(501) }, TODAY)).toEqual({ note: "Keep the note to 500 characters." });
    // Before the device date is known the not-after-today check waits; the API still decides.
    expect(validateProblemForm({ ...base, onsetDate: "2030-01-01" }, "")).toEqual({});
  });
});

describe("health problem copy", () => {
  it("writes the band in words, for every band of the API", () => {
    expect(copy.DAYS_MISSED_BAND_WORDS).toEqual({ none: "none", "1-7": "1 to 7 days", "8-28": "8 to 28 days", "over-28": "more than 28 days" });
    expect(copy.daysMissedLine(0, fixtureDaysMissedBand(0))).toBe("No days missed");
    expect(copy.daysMissedLine(1, fixtureDaysMissedBand(1))).toBe("1 day missed (1 to 7 days)");
    expect(copy.daysMissedLine(7, fixtureDaysMissedBand(7))).toBe("7 days missed (1 to 7 days)");
    expect(copy.daysMissedLine(8, fixtureDaysMissedBand(8))).toBe("8 days missed (8 to 28 days)");
    expect(copy.daysMissedLine(28, fixtureDaysMissedBand(28))).toBe("28 days missed (8 to 28 days)");
    expect(copy.daysMissedLine(29, fixtureDaysMissedBand(29))).toBe("29 days missed (more than 28 days)");
  });

  it("builds the row from what was said, and leaves out what was not", () => {
    const item = { area_name: "Knee", onset_date: "2026-11-02", end_date: null, sudden_onset: null, days_missed: 5, days_missed_band: "1-7" as const };
    expect(copy.problemLine(item, "Left")).toBe("Knee · left · since 2 Nov 2026 · Still going · 5 days missed (1 to 7 days)");
    expect(copy.problemLine(item, null)).toBe("Knee · since 2 Nov 2026 · Still going · 5 days missed (1 to 7 days)");
    expect(copy.problemLine({ ...item, end_date: "2026-11-20", sudden_onset: false, days_missed: 0, days_missed_band: "none" }, "Both sides")).toBe(
      "Knee · both sides · 2 Nov 2026 to 20 Nov 2026 · no specific moment · No days missed",
    );
  });

  it("has no banned wording, and never asks for a cause or a name for it", () => {
    for (const [name, value] of Object.entries(copy)) {
      if (typeof value !== "string") continue;
      expect(value, name).not.toMatch(BANNED_WORDING);
      if (name !== "PROBLEMS_PRIVATE_NOTE") expect(value, name).not.toMatch(/cause|condition/i);
    }
    // The one line that mentions a cause says Zamor does not record it.
    expect(copy.PROBLEMS_PRIVATE_NOTE).toMatch(/not what caused it/);
  });
});

describe("measurement form", () => {
  it("starts on the first kind the server lists, with its usual unit", () => {
    expect(emptyMeasurementForm(TODAY, KINDS)).toEqual({ date: TODAY, measuredBy: "", kind: "shoulder_internal_rotation_deg", left: "", right: "", unit: "deg", note: "" });
    expect(emptyMeasurementForm(TODAY, []).kind).toBe("other");
  });

  it("choosing a kind pre-fills its unit and keeps a unit the athlete typed", () => {
    const form = emptyMeasurementForm(TODAY, KINDS);
    expect(withKind(form, "grip_strength_kg", KINDS).unit).toBe("kg");
    // No usual unit: the previous suggestion is cleared, a typed unit is kept.
    expect(withKind(form, "shoulder_er_strength", KINDS).unit).toBe("");
    expect(withKind({ ...form, unit: "N" }, "shoulder_er_strength", KINDS).unit).toBe("N");
    expect(withKind({ ...form, kind: "other", unit: "cm" }, "hip_internal_rotation_deg", KINDS).unit).toBe("deg");
  });

  it("reads a value as entered: dot or comma decimals, within the API's range", () => {
    expect(parseMeasuredValue("")).toBeNull();
    expect(parseMeasuredValue(" 62 ")).toBe(62);
    expect(parseMeasuredValue("62.5")).toBe(62.5);
    expect(parseMeasuredValue("62,5")).toBe(62.5);
    expect(parseMeasuredValue("-5")).toBe(-5);
    expect(parseMeasuredValue("100000")).toBe(100000);
    for (const bad of ["abc", "1e3", "100001", "-1001", "6 2", "62."]) expect(parseMeasuredValue(bad), bad).toBeNaN();
  });

  it("needs a date, at least one value and a unit of 1 to 16 characters", () => {
    const base = { ...emptyMeasurementForm(TODAY, KINDS), left: "62" };
    expect(validateMeasurementForm(base, TODAY)).toEqual({});
    expect(validateMeasurementForm({ ...base, left: "", right: "48" }, TODAY)).toEqual({});
    expect(validateMeasurementForm({ ...base, left: "" }, TODAY)).toEqual({ left: "Enter a left or a right value." });
    expect(validateMeasurementForm({ ...base, right: "x" }, TODAY)).toEqual({ right: "Enter a number." });
    expect(validateMeasurementForm({ ...base, unit: " " }, TODAY)).toEqual({ unit: "Enter the unit, up to 16 characters." });
    expect(validateMeasurementForm({ ...base, unit: "x".repeat(17) }, TODAY)).toEqual({ unit: "Enter the unit, up to 16 characters." });
    expect(validateMeasurementForm({ ...base, date: "2026-10-11" }, TODAY)).toEqual({ date: "The date can't be after today." });
    expect(validateMeasurementForm({ ...base, measuredBy: "x".repeat(81) }, TODAY)).toEqual({ measuredBy: "Keep this to 80 characters." });
    expect(validateMeasurementForm({ ...base, note: "x".repeat(501) }, TODAY)).toEqual({ note: "Keep the note to 500 characters." });
  });

  it("sends exactly the API's keys and nothing derived from the two sides", () => {
    const body = toMeasurementIn({ date: "2026-10-01", measuredBy: " Club physio ", kind: "shoulder_internal_rotation_deg", left: "62", right: "48", unit: " deg ", note: "" });
    expect(body).toEqual({ date: "2026-10-01", measured_by: "Club physio", kind: "shoulder_internal_rotation_deg", left_value: 62, right_value: 48, unit: "deg", note: null });
    expect(Object.keys(body).sort()).toEqual(["date", "kind", "left_value", "measured_by", "note", "right_value", "unit"]);
  });

  it("round-trips a stored measurement into the form", () => {
    expect(measurementFormFrom(measurement({ left_value: null, right_value: 41.5, measured_by: "Sam", note: "standing" }))).toEqual({
      date: "2026-10-01",
      measuredBy: "Sam",
      kind: "grip_strength_kg",
      left: "",
      right: "41.5",
      unit: "kg",
      note: "standing",
    });
  });
});

describe("measurement display", () => {
  it("groups by kind in the server's kind order and keeps the API's oldest-first order inside a group", () => {
    const items = [
      measurement({ id: "a", date: "2026-07-01", kind: "grip_strength_kg" }),
      measurement({ id: "b", date: "2026-08-01", kind: "shoulder_internal_rotation_deg", kind_label: "Shoulder internal rotation range", unit: "deg" }),
      measurement({ id: "c", date: "2026-09-01", kind: "grip_strength_kg" }),
    ];
    const groups = groupMeasurements(items, KINDS);
    expect(groups.map((group) => [group.label, group.items.map((item) => item.id)])).toEqual([
      ["Shoulder internal rotation range", ["b"]],
      ["Grip strength", ["a", "c"]],
    ]);
    expect(groupMeasurements([], KINDS)).toEqual([]);
    // Without the kind list (not fetched yet) the groups still appear, in first-seen order.
    expect(groupMeasurements(items, []).map((group) => group.kind)).toEqual(["grip_strength_kg", "shoulder_internal_rotation_deg"]);
  });

  it("prints each side with its unit, as entered", () => {
    expect(copy.sidesLine(62, 48, "deg")).toBe("Left 62 deg · Right 48 deg");
    expect(copy.sidesLine(62.5, null, "deg")).toBe("Left 62.5 deg · Right not entered");
    expect(copy.sidesLine(null, 0, "kg")).toBe("Left not entered · Right 0 kg");
    expect(copy.measuredLine("2026-10-01", "Club physio")).toBe("1 Oct 2026 · Club physio");
    expect(copy.measuredLine("2026-10-01", null)).toBe("1 Oct 2026");
  });
});
