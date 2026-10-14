import { describe, expect, it } from "vitest";
import { WEEKLY_LOAD_FIXTURE, regionsVsFixturePreviousWeek, regionsWithLoadTypeDeltas } from "@/test/loadFixtures";
import {
  biggestChanges,
  emptyRegion,
  hasPreviousWeek,
  pickHighlights,
  rankRegions,
  regionValueOf,
  weekStartOf,
  wholeBodyOf,
} from "./regionValues";

/** The engine's deltas vs a week with quadriceps 300, hamstrings 200, calves 0, the rest unchanged. */
const WITH_DELTAS = regionsVsFixturePreviousWeek();

describe("rankRegions: 4-week baseline (engine 0.2.4)", () => {
  it("carries each region's change vs its 4-week average on the totals, null under a filter or without one", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(ranked.find((row) => row.id === "quadriceps")?.fourWeekPct).toBe(22.4);
    expect(ranked.find((row) => row.id === "hamstrings")?.fourWeekPct).toBe(-27);
    expect(ranked.find((row) => row.id === "ankle_foot")?.fourWeekPct).toBeNull();
    expect(ranked.find((row) => row.id === "chest")?.fourWeekPct).toBeNull();
    const filtered = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { loadType: "muscular" });
    expect(filtered.every((row) => row.fourWeekPct === null)).toBe(true);
  });
});

describe("rankRegions", () => {
  it("returns all 16 mapped regions largest first with levels relative to the largest", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(ranked).toHaveLength(16);
    expect(ranked.map((row) => row.id)).not.toContain("whole_body");
    expect(ranked[0]).toMatchObject({ id: "quadriceps", value: 412, level: "very_high", deltaPct: null, hadPrevious: false });
    expect(ranked[1]).toMatchObject({ id: "hip_glutes", value: 358, level: "very_high" });
    expect(ranked.find((row) => row.id === "shoulder")).toMatchObject({ value: 300, level: "high" });
    expect(ranked.find((row) => row.id === "hamstrings")).toMatchObject({ value: 160, level: "moderate" });
    expect(ranked.find((row) => row.id === "chest")).toMatchObject({ value: 0, level: "rest", name: "Chest" });
    // Zero rows are sorted by id after the valued ones.
    expect(ranked.slice(9).map((row) => row.id)).toEqual([
      "achilles",
      "chest",
      "elbow",
      "forearm_wrist",
      "hip_flexors",
      "lumbar",
      "upper_back",
    ]);
  });

  it("carries the engine's deltas against the previous week, null without a baseline", () => {
    const ranked = rankRegions(WITH_DELTAS);
    const byId = new Map(ranked.map((row) => [row.id, row]));
    expect(byId.get("quadriceps")?.deltaPct).toBeCloseTo(37.33, 1);
    expect(byId.get("shoulder")?.deltaPct).toBe(0);
    expect(byId.get("hamstrings")?.deltaPct).toBe(-20);
    expect(byId.get("calves")).toMatchObject({ deltaPct: null, hadPrevious: true });
    expect(byId.get("chest")).toMatchObject({ deltaPct: null, hadPrevious: true });
  });

  it("under a load-type filter, carries that load type's change (engine 0.3.2), never the total's", () => {
    // No per-type changes from the API (or none for this type): null, and nothing to explain.
    const withoutTypeDeltas = rankRegions(WITH_DELTAS, { loadType: "muscular", hadPrevious: true });
    expect(withoutTypeDeltas.every((row) => row.deltaPct === null && !row.hadPrevious && row.loadType === "muscular")).toBe(true);

    const byId = new Map(rankRegions(regionsWithLoadTypeDeltas(), { loadType: "deceleration", hadPrevious: true }).map((row) => [row.id, row]));
    expect(byId.get("quadriceps")).toMatchObject({ value: 146, deltaPct: 40, hadPrevious: false });
    expect(byId.get("hip_glutes")?.deltaPct).toBeNull();
    expect(byId.get("knee")).toMatchObject({ value: 0, deltaPct: -100 });
    expect(byId.get("shoulder")?.deltaPct).toBeNull(); // no deceleration either week
    expect(rankRegions(regionsWithLoadTypeDeltas())[0]?.loadType).toBeNull();
  });

  it("takes hadPrevious from the screen, else from whether any region has a delta", () => {
    expect(rankRegions(WEEKLY_LOAD_FIXTURE.regions, { hadPrevious: true })[0]?.hadPrevious).toBe(true);
    expect(rankRegions(WITH_DELTAS, { hadPrevious: false })[0]?.hadPrevious).toBe(false);
    expect(rankRegions(WITH_DELTAS)[0]?.hadPrevious).toBe(true);
  });

  it("hasPreviousWeek: the week-level change or any region's change means last week was logged", () => {
    expect(hasPreviousWeek({ change_vs_previous_week_pct: null, regions: WEEKLY_LOAD_FIXTURE.regions })).toBe(false);
    expect(hasPreviousWeek({ change_vs_previous_week_pct: 12, regions: WEEKLY_LOAD_FIXTURE.regions })).toBe(true);
    expect(hasPreviousWeek({ change_vs_previous_week_pct: null, regions: WITH_DELTAS })).toBe(true);
  });

  it("hasPreviousWeek: previous_week.logged (launch final L4) wins over the deltas when present", () => {
    const previous = {
      start: "2026-09-28",
      end: "2026-10-04",
      logged: true,
      total_session_rpe_load: 0,
      days_logged: 1,
      sessions: 1,
      regions: [],
      confidence: null,
      source: null,
      unit: "AU",
      label: "Estimated",
    };
    // Logged but 0 AU: no delta anywhere, yet last week was logged.
    expect(hasPreviousWeek({ change_vs_previous_week_pct: null, regions: WEEKLY_LOAD_FIXTURE.regions, previous_week: previous })).toBe(true);
    expect(hasPreviousWeek({ change_vs_previous_week_pct: 12, regions: WITH_DELTAS, previous_week: { ...previous, logged: false } })).toBe(false);
    expect(hasPreviousWeek({ change_vs_previous_week_pct: 12, regions: WEEKLY_LOAD_FIXTURE.regions, previous_week: null })).toBe(true);
  });

  it("filters by load type, with levels relative to the filtered maximum", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { loadType: "deceleration" });
    expect(ranked[0]).toMatchObject({ id: "quadriceps", value: 146, level: "very_high" });
    expect(ranked[1]).toMatchObject({ id: "hip_glutes", value: 128, level: "very_high" });
    expect(ranked.find((row) => row.id === "shoulder")).toMatchObject({ value: 0, level: "rest" });
    expect(regionValueOf(WEEKLY_LOAD_FIXTURE.regions[1], "muscular")).toBe(236);
    expect(regionValueOf(undefined, "muscular")).toBe(0);
  });

  it("gives placeholder regions seven zero days aligned with the week (explicit start, or inferred from by_day)", () => {
    const inferred = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    const chest = inferred.find((row) => row.id === "chest")!.region;
    expect(chest.by_day).toHaveLength(7);
    expect(chest.by_day.map((day) => day.date)).toEqual(WEEKLY_LOAD_FIXTURE.days.map((day) => day.date));
    expect(chest.by_day.every((day) => day.total === 0)).toBe(true);
    expect(weekStartOf(WEEKLY_LOAD_FIXTURE.regions)).toBe("2026-10-05");

    const explicit = rankRegions([], { start: "2026-11-02" });
    for (const row of explicit) {
      expect(row.region.by_day).toHaveLength(7);
      expect(row.region.by_day[0]?.date).toBe("2026-11-02");
      expect(row.region.by_day[6]?.date).toBe("2026-11-08");
    }
    expect(wholeBodyOf([], "2026-11-02").by_day).toHaveLength(7);
    expect(wholeBodyOf(WEEKLY_LOAD_FIXTURE.regions.filter((r) => r.region_id !== "whole_body")).by_day[0]?.date).toBe("2026-10-05");
  });

  it("handles an empty week", () => {
    const ranked = rankRegions([]);
    expect(ranked).toHaveLength(16);
    expect(new Set(ranked.map((row) => row.level))).toEqual(new Set(["rest"]));
    expect(wholeBodyOf([])).toEqual(emptyRegion("whole_body"));
    expect(weekStartOf([])).toBeUndefined();
    expect(emptyRegion("chest").by_day).toEqual([]);
    expect(emptyRegion("chest", "2026-10-05").by_day).toHaveLength(7);
    expect(emptyRegion("chest", "2026-10-05").by_day[6]).toEqual({ date: "2026-10-11", total: 0 });
    expect(wholeBodyOf(WEEKLY_LOAD_FIXTURE.regions).total).toBe(540);
  });
});

describe("pickHighlights", () => {
  it("picks the most loaded, the second and the smallest non-zero region", () => {
    const highlights = pickHighlights(rankRegions(WEEKLY_LOAD_FIXTURE.regions));
    expect(highlights.mostLoaded?.id).toBe("quadriceps");
    expect(highlights.nextHighest?.id).toBe("hip_glutes");
    expect(highlights.nextHighest?.level).toBe("very_high");
    expect(highlights.leastLoaded?.id).toBe("ankle_foot");
  });

  it("is empty for an empty week and has no least-loaded region with a single region", () => {
    expect(pickHighlights(rankRegions([]))).toEqual({ mostLoaded: null, nextHighest: null, leastLoaded: null });
    const single = pickHighlights(rankRegions([WEEKLY_LOAD_FIXTURE.regions[1]!]));
    expect(single.mostLoaded?.id).toBe("quadriceps");
    expect(single.nextHighest).toBeNull();
    expect(single.leastLoaded).toBeNull();
  });
});

describe("biggestChanges", () => {
  it("returns up to three regions by absolute change, largest first, meaningful changes only", () => {
    const rows = biggestChanges(rankRegions(WITH_DELTAS));
    // ankle_foot's change rounds to 0% ("about the same"), so it is not a biggest change.
    expect(rows.map((row) => row.id)).toEqual(["quadriceps", "hamstrings"]);
    // A region that dropped to 0 this week is described in the region list, not here.
    const dropped = rankRegions(WITH_DELTAS).map((row) => (row.id === "hamstrings" ? { ...row, value: 0, deltaPct: -100 } : row));
    expect(biggestChanges(dropped).map((row) => row.id)).toEqual(["quadriceps"]);
    expect(biggestChanges(rankRegions(WEEKLY_LOAD_FIXTURE.regions))).toEqual([]);
  });
});
