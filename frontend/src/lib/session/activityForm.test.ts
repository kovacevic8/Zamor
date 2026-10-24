import { describe, expect, it } from "vitest";
import type { ParsedActivity } from "@/lib/api/types";
import {
  activityDiff,
  activityToForm,
  buildParsedSession,
  formToActivity,
  sessionToForm,
  validateActivityForm,
  validateSessionForm,
  sessionDiff,
  fieldForAssumption,
  summarizeActivityForm,
} from "./activityForm";

const drill: ParsedActivity = {
  name_raw: "45 min rallying, felt good",
  canonical_id: null,
  kind: "sport_drill",
  duration_min: 45,
  sets: null,
  reps: null,
  load_kg: null,
  count: null,
  count_unit: null,
  intensity: null,
  rpe: null,
  side: null,
  confidence: 0.4,
  source: "reported",
  assumptions: ["Stub parser used: no language model configured. Please check every field."],
};

describe("activityToForm / formToActivity", () => {
  it("round-trips an activity, turning nulls into empty inputs and back", () => {
    const form = activityToForm(drill);
    expect(form).toMatchObject({ duration_min: "45", sets: "", intensity: "", side: "", count_unit: "" });
    expect(formToActivity(form)).toEqual(drill);
  });

  it("parses decimal commas and trims text", () => {
    const form = { ...activityToForm(drill), name_raw: "  Rallying ", duration_min: "42,5", rpe: "6" };
    expect(formToActivity(form)).toMatchObject({ name_raw: "Rallying", duration_min: 42.5, rpe: 6 });
  });
});

describe("validateActivityForm", () => {
  it("accepts the parser's draft as-is", () => {
    expect(validateActivityForm(activityToForm(drill))).toEqual({});
  });

  it("requires reps when sets are given (and the other way round)", () => {
    expect(validateActivityForm({ ...activityToForm(drill), sets: "3" })).toEqual({
      reps: "Add reps to go with the sets.",
    });
    expect(validateActivityForm({ ...activityToForm(drill), reps: "8" })).toEqual({
      sets: "Add sets to go with the reps.",
    });
  });

  it("requires sets and reps for a weight, and a unit for a count", () => {
    expect(validateActivityForm({ ...activityToForm(drill), load_kg: "60" })).toEqual({
      load_kg: "Weight needs sets and reps.",
    });
    expect(validateActivityForm({ ...activityToForm(drill), count: "100" })).toEqual({
      count_unit: "Say what was counted, e.g. serves, throws or jumps.",
    });
    expect(validateActivityForm({ ...activityToForm(drill), count_unit: "serves" })).toEqual({
      count: "Enter how many.",
    });
  });

  it("flags ranges and non-numbers without medical wording", () => {
    const errors = validateActivityForm({
      ...activityToForm(drill),
      name_raw: " ",
      duration_min: "900",
      rpe: "eleven",
      sets: "0",
      reps: "8",
    });
    expect(errors.name_raw).toBe("Give this activity a name.");
    expect(errors.duration_min).toBe("Enter a duration between 1 and 600 minutes.");
    expect(errors.rpe).toBe("Enter RPE as a number.");
    expect(errors.sets).toBe("Sets go from 1 to 50.");
    for (const message of Object.values(errors)) {
      expect(message).not.toMatch(/risk|injur|load/i);
    }
  });

  it("asks strength activities for sets+reps or a duration", () => {
    const errors = validateActivityForm({ ...activityToForm(drill), kind: "strength", duration_min: "" });
    expect(errors.sets).toBe("Strength activities need sets and reps, or a duration.");
    expect(validateActivityForm({ ...activityToForm(drill), kind: "strength", duration_min: "20" })).toEqual({});
  });
});

describe("session form", () => {
  it("validates the header and rebuilds a ParsedSession with clarification cleared", () => {
    const form = sessionToForm({
      sport: "tennis",
      session_date: "2026-09-28",
      duration_min: 45,
      session_rpe: null,
      surface: null,
      notes: null,
    });
    expect(validateSessionForm(form)).toEqual({});
    expect(validateSessionForm({ ...form, session_date: "", session_rpe: "12" })).toEqual({
      session_date: "Enter the date of the session.",
      session_rpe: "RPE goes from 0 (rest) to 10 (all out).",
    });
    expect(buildParsedSession({ ...form, session_rpe: "6.5", surface: "clay" }, [drill], 0.4)).toEqual({
      sport: "tennis",
      session_date: "2026-09-28",
      duration_min: 45,
      session_rpe: 6.5,
      surface: "clay",
      activities: [drill],
      clarification: null,
      overall_confidence: 0.4,
      notes: null,
    });
  });
});

describe("activityDiff", () => {
  it("returns only the changed editable fields, with explicit nulls for cleared values", () => {
    const edited: ParsedActivity = { ...drill, duration_min: 50, rpe: 6, canonical_id: null };
    expect(activityDiff(drill, edited)).toEqual({ duration_min: 50, rpe: 6 });
    expect(activityDiff({ ...drill, rpe: 7 }, { ...drill, rpe: null })).toEqual({ rpe: null });
    expect(activityDiff(drill, { ...drill })).toEqual({});
  });

  it("treats undefined and null as the same and ignores parser-owned fields", () => {
    const stored = { ...drill, sets: undefined, confidence: 0.4 };
    expect(activityDiff(stored, { ...drill, sets: null, confidence: 0.9 })).toEqual({});
  });
});

describe("sessionDiff", () => {
  const stored = { session_rpe: 7, duration_min: 90, surface: "hard" as const, notes: null };
  const form = { sport: "tennis" as const, session_date: "2026-10-07", duration_min: "90", session_rpe: "7", surface: "hard" as const, notes: "" };

  it("is empty when nothing changed, including whitespace-only notes", () => {
    expect(sessionDiff(stored, form)).toEqual({});
    expect(sessionDiff(stored, { ...form, notes: "   " })).toEqual({});
  });

  it("sends only the changed fields, with an explicit null when a value was cleared", () => {
    expect(sessionDiff(stored, { ...form, session_rpe: "8" })).toEqual({ session_rpe: 8 });
    expect(sessionDiff(stored, { ...form, duration_min: "", surface: "" })).toEqual({ duration_min: null, surface: null });
    expect(sessionDiff(stored, { ...form, notes: " Felt good " })).toEqual({ notes: "Felt good" });
    expect(sessionDiff({ ...stored, notes: "Felt good" }, { ...form, notes: "" })).toEqual({ notes: null });
    expect(sessionDiff(stored, { ...form, session_rpe: "7,5" })).toEqual({ session_rpe: 7.5 });
  });

  it("never includes sport or date", () => {
    const patch = sessionDiff(stored, { ...form, sport: "running", session_date: "2026-01-01", session_rpe: "6" });
    expect(Object.keys(patch)).toEqual(["session_rpe"]);
  });
});

describe("summarizeActivityForm (the Decode card header)", () => {
  const base = activityToForm({
    name_raw: "x",
    canonical_id: null,
    kind: "sport_drill",
    duration_min: null,
    sets: null,
    reps: null,
    load_kg: null,
    count: null,
    count_unit: null,
    intensity: null,
    rpe: null,
    side: null,
    confidence: 0.9,
    source: "reported",
    assumptions: [],
  });

  it("joins the quantities with middle dots", () => {
    expect(summarizeActivityForm({ ...base, duration_min: "120", rpe: "8", count: "80", count_unit: "serves" })).toBe(
      "120 min · RPE 8 · 80 serves",
    );
    expect(summarizeActivityForm({ ...base, sets: "4", reps: "5", load_kg: "100" })).toBe("4 \u00d7 5 · 100 kg");
    expect(summarizeActivityForm({ ...base, sets: "3" })).toBe("3 sets");
    expect(summarizeActivityForm({ ...base, count: "20" })).toBe("20");
    expect(summarizeActivityForm({ ...base, duration_min: "45" }, "Hard")).toBe("45 min · Hard");
    expect(summarizeActivityForm(base)).toBe("");
  });
});

describe("fieldForAssumption", () => {
  it("maps the parser's wording to the field it is about", () => {
    expect(fieldForAssumption("Took 'hard' as the intensity for this drill.")).toBe("intensity");
    expect(fieldForAssumption("Used the session RPE (7) as the intensity.")).toBe("intensity");
    expect(fieldForAssumption("Read '45' as 45 minutes.")).toBe("duration_min");
    expect(fieldForAssumption("Assumed 3 sets of 8.")).toBe("sets");
    expect(fieldForAssumption("Assumed 60 kg.")).toBe("load_kg");
    expect(fieldForAssumption("Counted about 80 serves.")).toBe("count");
    expect(fieldForAssumption("Stub parser used: no language model configured.")).toBe("name_raw");
  });
});
