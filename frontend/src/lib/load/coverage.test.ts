import { describe, expect, it } from "vitest";
import type { DailyLoad } from "@/lib/api/types";
import {
  DAY_STATE_LABEL,
  DAY_STATE_LEGEND_ITEMS,
  MARK_REST_DAY,
  REMOVE_REST_DAY,
  coverageParts,
  dayStateOf,
  dayStateWords,
  daysWithoutSession,
  fourWeekNotLoggedNote,
  previousWeekNotLoggedNote,
  trendNotLoggedNote,
  previousWeekDaysNotLogged,
  weekTotalBasisLabel,
  type WeekCoverage,
} from "./coverage";

const COVERAGE: WeekCoverage = {
  today: "2026-10-08",
  days_elapsed: 4,
  days_logged: 2,
  rest_days: 1,
  days_not_logged: 1,
  days_upcoming: 3,
  completeness: 0.75,
  previous_week_days_not_logged: 3,
  four_week_days_not_logged: 9,
  ewma_7_days_not_logged: 2,
  ewma_28_days_not_logged: 9,
};

function day(date: string, state: DailyLoad["state"], logged = state === "logged"): DailyLoad {
  return { date, session_rpe_load: logged ? 300 : 0, sessions: logged ? 1 : 0, logged, state };
}

describe("day states", () => {
  it("reads the API's state, and falls back to logged or unknown without one", () => {
    expect(dayStateOf(day("2026-10-06", "rest"))).toBe("rest");
    expect(dayStateOf(day("2026-10-06", undefined, true))).toBe("logged");
    expect(dayStateOf(day("2026-10-06", null, false))).toBeNull();
  });

  it("names each state in words, and says only 'nothing logged' when the API does not say which", () => {
    expect(dayStateWords(day("2026-10-06", "rest"))).toBe("rest day");
    expect(dayStateWords(day("2026-10-06", "not_logged"))).toBe("not logged");
    expect(dayStateWords(day("2026-10-06", "upcoming"))).toBe("still to come");
    expect(dayStateWords(day("2026-10-06", null))).toBe("nothing logged");
  });

  it("lists only the elapsed days without a session", () => {
    const days = [day("2026-10-05", "logged"), day("2026-10-06", "rest"), day("2026-10-07", "not_logged"), day("2026-10-08", "upcoming")];
    expect(daysWithoutSession({ days }).map((entry) => entry.date)).toEqual(["2026-10-06", "2026-10-07"]);
    // a view without states (shared) offers nothing to mark
    expect(daysWithoutSession({ days: [day("2026-10-06", null)] })).toEqual([]);
  });
});

describe("coverage wording", () => {
  it("names the parts that are not zero, singular and plural", () => {
    expect(coverageParts(COVERAGE)).toEqual(["1 rest day", "1 day not logged", "3 days still to come"]);
    expect(coverageParts({ ...COVERAGE, rest_days: 2, days_not_logged: 2, days_upcoming: 1 })).toEqual([
      "2 rest days",
      "2 days not logged",
      "1 day still to come",
    ]);
    expect(coverageParts({ ...COVERAGE, rest_days: 0, days_not_logged: 0, days_upcoming: 0 })).toEqual([]);
  });

  it("discloses the days not logged behind each comparison and the rolling averages, as short labels", () => {
    expect(previousWeekNotLoggedNote(COVERAGE)).toBe("Last week: 3 days not logged");
    expect(previousWeekNotLoggedNote({ ...COVERAGE, previous_week_days_not_logged: 1 })).toBe("Last week: 1 day not logged");
    expect(previousWeekNotLoggedNote({ ...COVERAGE, previous_week_days_not_logged: null })).toBeNull();
    expect(previousWeekDaysNotLogged(COVERAGE)).toBe(3);
    expect(previousWeekDaysNotLogged(null)).toBe(0);
    expect(fourWeekNotLoggedNote(COVERAGE)).toBe("4 weeks before: 9 days not logged");
    expect(fourWeekNotLoggedNote({ ...COVERAGE, four_week_days_not_logged: 0 })).toBeNull();
    expect(trendNotLoggedNote(COVERAGE)).toBe("Not logged: 2 of last 7 days · 9 of last 28");
    expect(trendNotLoggedNote({ ...COVERAGE, ewma_7_days_not_logged: 0, ewma_28_days_not_logged: 0 })).toBeNull();
    expect(trendNotLoggedNote(undefined)).toBeNull();
  });

  it("keys only the marks that need one, as legend items and not a sentence", () => {
    expect(DAY_STATE_LEGEND_ITEMS).toEqual([
      { mark: "–", label: "Not logged" },
      { mark: "·", label: "Still to come" },
    ]);
  });

  it("stays neutral: no streaks, no missed days, no advice, no banned words", () => {
    const strings = [
      ...Object.values(DAY_STATE_LABEL),
      ...DAY_STATE_LEGEND_ITEMS.map((item) => item.label),
      MARK_REST_DAY,
      REMOVE_REST_DAY,
      ...coverageParts(COVERAGE),
      previousWeekNotLoggedNote(COVERAGE) ?? "",
      fourWeekNotLoggedNote(COVERAGE) ?? "",
      trendNotLoggedNote(COVERAGE) ?? "",
    ];
    for (const text of strings) {
      expect(text).not.toMatch(/streak|missed|forgot|remember|you should|don't forget|keep it up|risk|injur|danger|overtrain|overload|overuse|imbalance/i);
    }
  });
});

describe("weekTotalBasisLabel: what the weekly total is built from, as one short label (2026-12-03)", () => {
  const session = (load: number | null) => ({ session_rpe_load: load }) as never;

  it("names the sessions and every other day's state", () => {
    expect(weekTotalBasisLabel({ sessions: [session(300), session(200), session(630)], coverage: COVERAGE, sessions_without_load: 0 }, true)).toBe(
      "3 sessions · 1 rest day · 1 day not logged · 3 days still to come",
    );
    expect(weekTotalBasisLabel({ sessions: [session(300)], coverage: { ...COVERAGE, rest_days: 0, days_not_logged: 0, days_upcoming: 0 }, sessions_without_load: 0 }, false)).toBe("1 session");
  });

  it("says how many sessions are counted when some have no load", () => {
    const week = { sessions: [session(300), session(null), session(200), session(630)], coverage: { ...COVERAGE, rest_days: 0, days_not_logged: 3 } };
    expect(weekTotalBasisLabel({ ...week, sessions_without_load: 1 }, true)).toBe("3 of 4 sessions · 3 days not logged · 3 days still to come");
    // An older API sends no count: the sessions themselves say which have no load.
    expect(weekTotalBasisLabel({ ...week, sessions_without_load: null }, true)).toBe("3 of 4 sessions · 3 days not logged · 3 days still to come");
  });

  it("says so when the week has no session, without calling the days anything they are not", () => {
    const empty = { sessions: [], sessions_without_load: 0 };
    expect(weekTotalBasisLabel({ ...empty, coverage: { ...COVERAGE, days_logged: 0, rest_days: 0, days_not_logged: 4 } }, true)).toBe(
      "No sessions yet · 4 days not logged · 3 days still to come",
    );
    expect(weekTotalBasisLabel({ ...empty, coverage: null }, false)).toBe("No sessions");
  });

  it("names the sessions alone where the API does not say what the other days were (a shared view)", () => {
    expect(weekTotalBasisLabel({ sessions: [session(300), session(200)], coverage: null, sessions_without_load: 0 }, false)).toBe("2 sessions");
  });

  it("is a label, never a sentence", () => {
    expect(weekTotalBasisLabel({ sessions: [session(300)], coverage: COVERAGE, sessions_without_load: 0 }, true)).not.toMatch(/\./);
  });
});
