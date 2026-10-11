import { describe, expect, it } from "vitest";
import type { EquipmentOut } from "@/lib/api/types";
import { BANNED_WORDING } from "@/test/wording";
import { EMPTY_BRIEF, OCTOBER_BRIEF, seededEquipment } from "@/test/tennisFixtures";
import { CLAY_SIDE_TO_SIDE_FACTORS, SESSION_LOAD_EXPLANATION_FIXTURE, SESSION_SIDE_SPLIT_FIXTURE } from "@/test/loadFixtures";
import {
  describeAsOf,
  describeMatchesOnSurface,
  describePreviousTournament,
  describeSessionsWithLoad,
  describeStaleEstimates,
  describeStart,
  describeSurfaceExposure,
  describeWindow,
} from "./brief";
import {
  EQUIPMENT_NOTE,
  EXPERT_ESTIMATE_NOTE,
  HANDEDNESS_NOTE,
  NOT_IN_USE_LABEL,
  NO_START_DATE_MESSAGE,
  SERVES_NOTE,
  SET_HANDEDNESS_MESSAGE,
  SURFACE_ADJUSTED_NOTE,
} from "./copy";
import { describeDetails, describeUsage, hoursOfTennis } from "./equipment";
import { validateEquipmentForm, emptyEquipmentForm, formToEquipmentIn, validateEventForm } from "./equipmentForm";
import { describeServesVs4Weeks, describeServesVsLastWeek, formatServes } from "./serves";
import { describeSideSplit, describeUnsplit, roundToFive, sessionSideSplitState, sideSplitState } from "./side";
import { describeSideShare, describeSurfaceFactor } from "./surface";
import { emptyTournamentForm, tournamentDiff, validateTournamentForm } from "./tournamentForm";
import { buildExtras, weatherChips, weatherDiff, EMPTY_WEATHER } from "./weather";

describe("serves (a reported count, LOAD_MODEL.md section 9)", () => {
  it("formats the count with its unit", () => {
    expect(formatServes(80, "en-GB")).toBe("80 serves");
    expect(formatServes(1, "en-GB")).toBe("1 serve");
    expect(formatServes(1240, "en-GB")).toBe("1,240 serves");
  });

  it("compares with last week and the 4-week average in neutral words", () => {
    expect(describeServesVsLastWeek(14.29)).toBe("+15% vs last week");
    expect(describeServesVsLastWeek(2)).toBe("About the same as last week");
    expect(describeServesVsLastWeek(null)).toBeNull();
    expect(describeServesVs4Weeks(-22, "en-GB")).toBe("About 20% fewer than your average of the last 4 weeks");
    expect(describeServesVs4Weeks(38, "en-GB")).toBe("About 40% more than your average of the last 4 weeks");
    expect(describeServesVs4Weeks(-3)).toBe("About the same as your average of the last 4 weeks");
    expect(describeServesVs4Weeks(null)).toBeNull();
  });
});

describe("dominant-side split (LOAD_MODEL.md section 8.5)", () => {
  it("rounds to the nearest 5 and names the side", () => {
    expect(roundToFive(76)).toBe(75);
    expect(roundToFive(77.5)).toBe(80);
    expect(roundToFive(50)).toBe(50);
    expect(roundToFive(100)).toBe(100);
    expect(describeSideSplit({ dominant_pct: 76, dominant_side: "right" })).toBe(
      "About 75% of this estimated tennis load was on your dominant (right) side",
    );
    expect(describeSideSplit({ dominant_pct: 63, dominant_side: "left" })).toBe(
      "About 65% of this estimated tennis load was on your dominant (left) side",
    );
  });

  it("mentions the unsplit part only when there is one", () => {
    expect(describeUnsplit({ unsplit: 0 })).toBeNull();
    expect(describeUnsplit({ unsplit: 40.4 })).toBe(
      "Estimated 40 AU of this region came from activities without a side estimate and is not split.",
    );
  });

  it("asks for the dominant hand only when it is known to be unset, and only on upper-limb regions", () => {
    const split = { dominant_side: "right", dominant: 1, non_dominant: 1, unsplit: 0, dominant_pct: 50, confidence: 0.5, unit: "AU", label: "Estimated" } as const;
    expect(sideSplitState("shoulder", split, "right")).toBe("split");
    expect(sideSplitState("elbow", null, null)).toBe("set_handedness");
    expect(sideSplitState("forearm_wrist", null, "left")).toBe("none");
    expect(sideSplitState("shoulder", null, undefined)).toBe("none");
    expect(sideSplitState("quadriceps", null, null)).toBe("none");
    expect(SET_HANDEDNESS_MESSAGE).toBe("Set your dominant hand on You to see the split");
  });
});

describe("session side split (LOAD_MODEL.md section 8.4)", () => {
  const session = SESSION_LOAD_EXPLANATION_FIXTURE;

  it("lists the upper-limb splits in shoulder, elbow, forearm order", () => {
    const state = sessionSideSplitState(session, "right");
    expect(state.kind).toBe("splits");
    if (state.kind !== "splits") return;
    expect(state.entries.map(([regionId]) => regionId)).toEqual(["shoulder", "forearm_wrist"]);
    expect(state.entries[0]?.[1]).toBe(SESSION_SIDE_SPLIT_FIXTURE.shoulder);
    // 62.17 / 28.57 AU -> 68.5% -> "About 70%".
    expect(describeSideSplit(state.entries[0]![1])).toBe("About 70% of this estimated tennis load was on your dominant (right) side");
  });

  it("shows the splits the API sent even before the profile has loaded", () => {
    expect(sessionSideSplitState(session, undefined).kind).toBe("splits");
  });

  it("asks for the dominant hand only when it is unset and the session has a stroke with a share", () => {
    const unsplit = { ...session, side_split: {} };
    expect(sessionSideSplitState(unsplit, null)).toEqual({ kind: "set_handedness" });
    expect(sessionSideSplitState({ ...session, side_split: undefined }, null)).toEqual({ kind: "set_handedness" });
    // Handedness set (or still loading) and no split: nothing to show.
    expect(sessionSideSplitState(unsplit, "left")).toEqual({ kind: "none" });
    expect(sessionSideSplitState(unsplit, undefined)).toEqual({ kind: "none" });
    // No activity with a dominant-side share (strength work only): nothing either.
    const strength = {
      side_split: {},
      activities: session.activities.map((activity) =>
        activity.factors ? { ...activity, factors: { ...activity.factors, dominant_side_share: null } } : activity,
      ),
    };
    expect(sessionSideSplitState(strength, null)).toEqual({ kind: "none" });
  });

  it("ignores keys outside the upper-limb regions", () => {
    const odd = { ...session, side_split: { quadriceps: SESSION_SIDE_SPLIT_FIXTURE.shoulder! } };
    expect(sessionSideSplitState(odd, "right")).toEqual({ kind: "none" });
  });
});

describe("Phase 4 review copy", () => {
  it("flags the surface adjustment as an unreviewed expert estimate", () => {
    expect(SURFACE_ADJUSTED_NOTE).toBe("Includes a surface adjustment (expert estimate, not yet reviewed)");
  });

  it("calls serves a count from the log, not a load estimate", () => {
    expect(SERVES_NOTE).toBe("A count from your log, not a load estimate.");
  });

  it("flags the dominant-hand note on /you as an expert estimate without the word load", () => {
    expect(HANDEDNESS_NOTE).toContain(`(${EXPERT_ESTIMATE_NOTE})`);
    expect(HANDEDNESS_NOTE).not.toMatch(/\bload\b/i);
  });

  it("says equipment hours are all logged tennis since the date, not time with the item", () => {
    expect(EQUIPMENT_NOTE).toMatch(/all the tennis you logged since/);
    expect(EQUIPMENT_NOTE).toMatch(/not time with that particular item/);
  });

  it("has no banned wording", () => {
    for (const text of [SURFACE_ADJUSTED_NOTE, SERVES_NOTE, HANDEDNESS_NOTE, EQUIPMENT_NOTE]) {
      expect(text).not.toMatch(BANNED_WORDING);
    }
  });
});

describe("surface factor (LOAD_MODEL.md section 7.4)", () => {
  it("lists the changed multipliers with the expert-estimate flag", () => {
    expect(describeSurfaceFactor(CLAY_SIDE_TO_SIDE_FACTORS)).toBe("Clay: impact x0.9, expert estimate, not yet reviewed");
    expect(describeSurfaceFactor({ surface: "hard", surface_multipliers: { impact: 1, muscular: 1 } })).toBe(
      "Hard: x1 for every load type, expert estimate, not yet reviewed",
    );
    // Carpet is 1.0 for every load type from engine 0.3.2.
    expect(describeSurfaceFactor({ surface: "carpet", surface_multipliers: { impact: 1, deceleration: 1 } })).toBe(
      "Carpet: x1 for every load type, expert estimate, not yet reviewed",
    );
    // The label is built from the stored multipliers, so an older or newer table is described as stored.
    expect(describeSurfaceFactor({ surface: "grass", surface_multipliers: { impact: 0.9, deceleration: 1.1, muscular: 1 } })).toBe(
      "Grass: impact x0.9, deceleration x1.1, expert estimate, not yet reviewed",
    );
    expect(describeSurfaceFactor({ surface: null, surface_multipliers: null })).toBeNull();
    expect(describeSurfaceFactor({})).toBeNull();
    expect(describeSideShare({ dominant_side_share: 0.6 })).toBe(`Dominant-side share: 60%, ${EXPERT_ESTIMATE_NOTE}`);
    expect(describeSideShare({ dominant_side_share: null })).toBeNull();
  });
});

describe("equipment usage (AC4.4: hours of tennis, never wear)", () => {
  const items: EquipmentOut[] = seededEquipment();
  const [racket, strings, shoes, retired] = items as [EquipmentOut, EquipmentOut, EquipmentOut, EquipmentOut];

  it("rounds to whole hours of tennis", () => {
    expect(hoursOfTennis(720)).toBe("12 hours of tennis");
    expect(hoursOfTennis(750)).toBe("13 hours of tennis");
    expect(hoursOfTennis(60)).toBe("1 hour of tennis");
    expect(hoursOfTennis(20)).toBe("less than an hour of tennis");
  });

  it("describes each state of an item", () => {
    expect(describeUsage(racket)).toBe("Restrung 12 hours of tennis ago");
    expect(describeUsage(shoes)).toBe("Started using it 25 hours of tennis ago");
    expect(describeUsage(strings)).toBe(NO_START_DATE_MESSAGE);
    expect(describeUsage(retired)).toBe(NOT_IN_USE_LABEL);
    expect(describeUsage({ ...racket, usage_minutes_since_last_event: 0 })).toBe("Restrung on Thu 1 Oct, no tennis logged since");
    expect(describeUsage({ ...racket, last_event: { ...racket.last_event!, kind: "replaced" } })).toBe("Replaced 12 hours of tennis ago");
    expect(describeUsage({ ...racket, last_event: { ...racket.last_event!, kind: "retired" } })).toBe(
      "12 hours of tennis since the last restring, replacement or start date",
    );
    expect(describeDetails(racket.details)).toBe("Blade 98 v9 · RPM Blast · 24 kg");
    expect(describeDetails(shoes.details)).toBe("Gel clay · Size 42");
    expect(describeDetails(null)).toBe("");
  });

  it("never uses wear, condition or body wording", () => {
    const lines = seededEquipment().map(describeUsage);
    for (const line of lines) {
      expect(line).not.toMatch(BANNED_WORDING);
      expect(line).not.toMatch(/\bwear|\bworn|condition|replace (it|them)|due\b|injur|body/i);
    }
  });

  it("validates the add form and builds the request", () => {
    const today = "2026-10-10";
    expect(validateEquipmentForm(emptyEquipmentForm(), today)).toEqual({ name: "Enter a name (up to 80 characters)." });
    expect(validateEquipmentForm({ ...emptyEquipmentForm(), name: "A", tension: "95" }, today).tension).toBeDefined();
    expect(validateEquipmentForm({ ...emptyEquipmentForm(), name: "A", started_on: "2026-10-11" }, today).started_on).toBeDefined();
    expect(formToEquipmentIn({ ...emptyEquipmentForm("strings"), name: " Poly ", string_type: "RPM", tension: "23", tension_unit: "kg", model: "ignored" })).toEqual({
      kind: "strings",
      name: "Poly",
      details: { string_type: "RPM", tension: 23, tension_unit: "kg" },
      active: true,
    });
    expect(formToEquipmentIn({ ...emptyEquipmentForm("shoes"), name: "Shoes" }).details).toBeNull();
    expect(validateEventForm({ kind: "restrung", date: "2026-10-11", note: "" }, today).date).toBeDefined();
    expect(validateEventForm({ kind: "restrung", date: "2026-10-10", note: "x".repeat(301) }, today).note).toBeDefined();
  });
});

describe("the pre-tournament brief as plain facts (AC4.3)", () => {
  it("states the windows, surfaces, matches and previous tournament", () => {
    expect(describeStart(5)).toBe("Starts in 5 days");
    expect(describeStart(1)).toBe("Starts tomorrow");
    expect(describeStart(0)).toBe("Starts today");
    expect(describeStart(-1)).toBe("Started yesterday");
    expect(describeStart(-3)).toBe("Started 3 days ago");
    expect(describeWindow("Last 7 days", OCTOBER_BRIEF.last_7_days)).toBe("Last 7 days: 4 sessions, estimated 1,240 AU, 2 matches");
    expect(describeWindow("Last 28 days", OCTOBER_BRIEF.last_28_days)).toBe("Last 28 days: 12 sessions, estimated 4,811 AU, 5 matches");
    expect(describeSessionsWithLoad(OCTOBER_BRIEF.last_7_days)).toBeNull();
    expect(describeSessionsWithLoad(OCTOBER_BRIEF.last_28_days)).toBe("11 of 12 sessions had a duration and a session RPE.");
    expect(describeSurfaceExposure(OCTOBER_BRIEF.surface_exposure_28d)).toEqual(["Last 28 days on hard: 420 min", "Last 28 days on clay: 180 min"]);
    expect(describeMatchesOnSurface(1, "clay")).toBe("Matches on clay in the last 28 days: 1");
    expect(describeMatchesOnSurface(null, null)).toBeNull();
    expect(describePreviousTournament(OCTOBER_BRIEF.previous_tournament!)).toBe("4 matches: 2 won, 1 lost, 1 walkover");
    expect(describeAsOf(OCTOBER_BRIEF)).toBe("Counted up to today, Sat 10 Oct.");
    expect(describeAsOf(EMPTY_BRIEF)).toBe("Counted up to Mon 31 Aug, the day before the first day.");
    expect(describeStaleEstimates(0)).toBeNull();
    expect(describeStaleEstimates(2)).toBe("2 sessions in these windows were estimated with an older rule set.");
  });

  it("contains no advice or alarm wording", () => {
    const text = [
      describeWindow("Last 7 days", OCTOBER_BRIEF.last_7_days),
      ...describeSurfaceExposure(OCTOBER_BRIEF.surface_exposure_28d),
      describePreviousTournament(OCTOBER_BRIEF.previous_tournament!),
    ].join(" ");
    expect(text).not.toMatch(BANNED_WORDING);
    expect(text).not.toMatch(/\b(should|consider|recommend|try to|make sure|too (much|many|little))\b/i);
  });
});

describe("tournament form", () => {
  it("checks the name, the order of the dates and the 31-day limit", () => {
    const base = { ...emptyTournamentForm("2026-10-12"), name: "Open" };
    expect(validateTournamentForm(base)).toEqual({});
    expect(validateTournamentForm({ ...base, name: " " }).name).toBeDefined();
    expect(validateTournamentForm({ ...base, end_date: "2026-10-11" }).end_date).toBe("The last day can't be before the first day.");
    expect(validateTournamentForm({ ...base, end_date: "2026-11-12" })).toEqual({});
    expect(validateTournamentForm({ ...base, end_date: "2026-11-13" }).end_date).toBe("The last day can be at most 31 days after the first day.");
  });

  it("patches only what changed", () => {
    const stored = { id: "t", name: "Open", start_date: "2026-10-12", end_date: "2026-10-18", surface: "clay" as const, location: null, created_at: "", updated_at: "" };
    expect(tournamentDiff(stored, { name: "Open", start_date: "2026-10-12", end_date: "2026-10-18", surface: "clay", location: "" })).toEqual({});
    expect(tournamentDiff(stored, { name: "Open 2", start_date: "2026-10-12", end_date: "2026-10-19", surface: "", location: "Club" })).toEqual({
      name: "Open 2",
      end_date: "2026-10-19",
      surface: null,
      location: "Club",
    });
  });
});

describe("weather context (never a load modifier)", () => {
  it("shows chips, diffs and builds extras only when something was said", () => {
    const weather = { temperature_band: "hot", humidity_band: "high", indoor: false } as const;
    expect(weatherChips(weather)).toEqual(["Hot", "High humidity", "Outdoor"]);
    expect(weatherChips(EMPTY_WEATHER)).toEqual([]);
    expect(weatherDiff(weather, { ...weather, indoor: null })).toEqual({ indoor: null });
    expect(weatherDiff(weather, weather)).toEqual({});
    expect(buildExtras([], EMPTY_WEATHER)).toBeNull();
    expect(buildExtras([], weather)).toEqual({ matches: [], ...weather });
  });
});
