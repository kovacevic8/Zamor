import { describe, expect, it } from "vitest";
import type { SessionTypeLoad, WeeklySummary } from "@/lib/api/types";
import { BY_SESSION_TYPE_FIXTURE, EMPTY_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import {
  HARD_DAYS_HINT,
  HARD_DAYS_LABEL,
  HARD_SETS_LABEL,
  LIFTS_LABEL,
  REST_DAYS_HINT,
  REST_DAYS_LABEL,
  SESSION_TYPES_HEADING,
  SESSION_TYPE_LABELS,
  SETS_LABEL,
  STRENGTH_CAPTION,
  STRENGTH_HEADING,
  VOLUME_LOAD_LABEL,
  dayCounts,
  describeLift,
  describeLiftLastWeek,
  describeSessionType,
  formatKg,
  formatMinutes,
  lastWeekText,
  sessionTypeBar,
  sessionTypeRows,
  strengthOf,
} from "./weekBreakdown";

const LOCALE = "en-GB";
/** What a shared view (and an older backend) sends: none of the own-view blocks. */
const SHARED = { by_session_type: [], hard_days: null, rest_days: null, strength: null };

describe("sessionTypeRows", () => {
  it("keeps the types with a session this week, in the API's order, and hides the empty ones", () => {
    expect(BY_SESSION_TYPE_FIXTURE.map((row) => row.type)).toEqual(["court", "match", "gym", "conditioning", "other"]);
    expect(sessionTypeRows(WEEKLY_LOAD_FIXTURE).map((row) => row.type)).toEqual(["court", "match", "gym"]);
    // A session with no load yet (no RPE) still counts as a session of its type.
    const unrated: SessionTypeLoad[] = [{ type: "other", session_rpe_load: 0, minutes: 30, sessions: 1 }, { type: "gym", session_rpe_load: 0, minutes: 0, sessions: 0 }];
    expect(sessionTypeRows({ by_session_type: unrated }).map((row) => row.type)).toEqual(["other"]);
  });

  it("is empty for an empty week, a shared view, an older backend and no week", () => {
    expect(sessionTypeRows(EMPTY_WEEKLY_LOAD_FIXTURE)).toEqual([]);
    expect(sessionTypeRows(SHARED)).toEqual([]);
    expect(sessionTypeRows({})).toEqual([]);
    expect(sessionTypeRows({ by_session_type: null } as unknown as WeeklySummary)).toEqual([]);
    expect(sessionTypeRows(null)).toEqual([]);
    expect(sessionTypeRows(undefined)).toEqual([]);
  });
});

describe("dayCounts", () => {
  it("returns hard days and rest days when the API sent both, zero included", () => {
    expect(dayCounts(WEEKLY_LOAD_FIXTURE)).toEqual({ hard: 1, rest: 0 });
    expect(dayCounts(EMPTY_WEEKLY_LOAD_FIXTURE)).toEqual({ hard: 0, rest: 0 });
    expect(dayCounts({ hard_days: 3, rest_days: 2 })).toEqual({ hard: 3, rest: 2 });
  });

  it("is null unless both are numbers (a shared view sends null)", () => {
    expect(dayCounts(SHARED)).toBeNull();
    expect(dayCounts({ hard_days: 2, rest_days: null })).toBeNull();
    expect(dayCounts({ hard_days: null, rest_days: 1 })).toBeNull();
    expect(dayCounts({})).toBeNull();
    expect(dayCounts(null)).toBeNull();
    expect(dayCounts(undefined)).toBeNull();
  });
});

describe("strengthOf", () => {
  it("returns the block when there is a lift this week or last week", () => {
    expect(strengthOf(WEEKLY_LOAD_FIXTURE)).toBe(WEEKLY_LOAD_FIXTURE.strength);
  });

  it("is null without a block or without lifts", () => {
    expect(strengthOf(EMPTY_WEEKLY_LOAD_FIXTURE)).toBeNull();
    expect(strengthOf(SHARED)).toBeNull();
    expect(strengthOf({ strength: { ...WEEKLY_LOAD_FIXTURE.strength!, lifts: [] } })).toBeNull();
    expect(strengthOf({})).toBeNull();
    expect(strengthOf(null)).toBeNull();
  });
});

describe("formatting", () => {
  it("prints kilograms whole, with one decimal only for a small fractional weight", () => {
    expect(formatKg(3040, LOCALE)).toBe("3,040 kg");
    expect(formatKg(80, LOCALE)).toBe("80 kg");
    expect(formatKg(62.5, LOCALE)).toBe("62.5 kg");
    expect(formatKg(1125.5, LOCALE)).toBe("1,126 kg");
    expect(formatKg(0, LOCALE)).toBe("0 kg");
  });

  it("prints whole minutes", () => {
    expect(formatMinutes(105, LOCALE)).toBe("105 min");
    expect(formatMinutes(44.6, LOCALE)).toBe("45 min");
    expect(formatMinutes(1500, LOCALE)).toBe("1,500 min");
  });

  it("describes a session type with every number in its unit", () => {
    const [court, match] = BY_SESSION_TYPE_FIXTURE;
    expect(describeSessionType(court!, LOCALE)).toBe("675 AU · 105 min · 2 sessions");
    expect(describeSessionType(match!, LOCALE)).toBe("315 AU · 45 min · 1 session");
  });

  it("sizes a type's bar against the week's largest type: a length, never above 1, 0 when nothing has a load", () => {
    const rows = sessionTypeRows(WEEKLY_LOAD_FIXTURE);
    expect(sessionTypeBar(rows[0]!, rows)).toBe(1);
    expect(sessionTypeBar(rows[1]!, rows)).toBeCloseTo(315 / 675);
    expect(sessionTypeBar(rows[2]!, rows)).toBeCloseTo(375 / 675);
    const unrated: SessionTypeLoad[] = [{ type: "other", session_rpe_load: 0, minutes: 30, sessions: 1 }];
    expect(sessionTypeBar(unrated[0]!, unrated)).toBe(0);
    expect(sessionTypeBar(rows[0]!, [])).toBe(0);
  });
});

describe("describeLift", () => {
  const [squat, deadlift, nordic] = WEEKLY_LOAD_FIXTURE.strength!.lifts;

  it("lists sets, reps, the heaviest weight, the volume load and the hard sets", () => {
    expect(describeLift(squat!, LOCALE)).toBe("4 sets · 20 reps · heaviest 80 kg · volume load 1,600 kg · 4 hard sets");
  });

  it("leaves out the parts without a value: no hard sets, no weight", () => {
    expect(describeLift(deadlift!, LOCALE)).toBe("3 sets · 24 reps · heaviest 60 kg · volume load 1,440 kg");
    // Bodyweight: no weight, so no volume load is claimed.
    expect(describeLift(nordic!, LOCALE)).toBe("3 sets · 15 reps · 3 hard sets");
    expect(describeLift({ sets: 1, reps: 0, heaviest_kg: null, volume_load_kg: 0, hard_sets: 1 }, LOCALE)).toBe("1 set · 1 hard set");
  });

  it("puts last week beside it: the same parts, 'none' for a logged week without the lift, nothing when last week was not logged", () => {
    expect(describeLiftLastWeek(squat!, LOCALE)).toBe("last week: 3 sets · 15 reps · heaviest 75 kg · volume load 1,125 kg");
    expect(describeLiftLastWeek(deadlift!, LOCALE)).toBe("last week: none");
    expect(describeLiftLastWeek(nordic!, LOCALE)).toBe("last week: 3 sets · 15 reps");
    expect(describeLiftLastWeek({ previous_week: null }, LOCALE)).toBeNull();
    expect(describeLiftLastWeek({} as Parameters<typeof describeLiftLastWeek>[0], LOCALE)).toBeNull();
  });

  it("puts last week beside a total only when it was logged; a logged zero is a value", () => {
    expect(lastWeekText(1125, (value) => formatKg(value, LOCALE))).toBe("last week 1,125 kg");
    expect(lastWeekText(0, String)).toBe("last week 0");
    expect(lastWeekText(null, String)).toBeNull();
    expect(lastWeekText(undefined, String)).toBeNull();
  });
});

describe("week breakdown copy", () => {
  it("labels counts as counts, with no limit, target or judgement", () => {
    expect(SESSION_TYPES_HEADING).toBe("By session type");
    expect(SESSION_TYPE_LABELS).toEqual({ court: "Court", match: "Match", gym: "Gym", conditioning: "Conditioning", other: "Other" });
    expect(HARD_DAYS_LABEL).toBe("Hard days");
    expect(REST_DAYS_LABEL).toBe("Rest days");
    expect(HARD_DAYS_HINT).toBe("Days with a session rated 7 or more");
    expect(STRENGTH_HEADING).toBe("Strength this week");
    // Volume load is kilograms as logged: it says it is not part of the load in AU.
    expect(STRENGTH_CAPTION).toMatch(/not part of the load in AU/);
    const copy = [SESSION_TYPES_HEADING, HARD_DAYS_LABEL, REST_DAYS_LABEL, HARD_DAYS_HINT, REST_DAYS_HINT, STRENGTH_HEADING, STRENGTH_CAPTION, VOLUME_LOAD_LABEL, SETS_LABEL, HARD_SETS_LABEL, LIFTS_LABEL, ...Object.values(SESSION_TYPE_LABELS)];
    for (const text of copy) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/too (many|few|much)|should|target|limit|recommended|enough/i);
    }
  });
});
