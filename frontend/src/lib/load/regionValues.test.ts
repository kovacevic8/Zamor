import { describe, expect, it } from "vitest";
import { WEEKLY_LOAD_FIXTURE, regionsVsFixturePreviousWeek, regionsWithLoadTypeDeltas } from "@/test/loadFixtures";
import {
  emptyRegion,
  hasPreviousWeek,
  rankRegions,
  regionValueOf,
  weekStartOf,
  wholeBodyOf,
} from "./regionValues";

/** The engine's deltas vs a week with quadriceps 300, hamstrings 200, calves 0, the rest unchanged. */
const WITH_DELTAS = regionsVsFixturePreviousWeek();

describe("rankRegions", () => {
  it("returns all 21 mapped regions largest first with levels relative to the largest", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(ranked).toHaveLength(21);
    expect(ranked.map((row) => row.id)).not.toContain("whole_body");
    expect(ranked[0]).toMatchObject({ id: "quadriceps", value: 412, level: "very_high" });
    expect(ranked[1]).toMatchObject({ id: "hip_glutes", value: 358, level: "very_high" });
    expect(ranked.find((row) => row.id === "shoulder")).toMatchObject({ value: 300, level: "high" });
    expect(ranked.find((row) => row.id === "hamstrings")).toMatchObject({ value: 160, level: "moderate" });
    expect(ranked.find((row) => row.id === "chest")).toMatchObject({ value: 0, level: "rest", name: "Chest" });
    // Zero rows are sorted by id after the valued ones.
    expect(ranked.slice(9).map((row) => row.id)).toEqual([
      "achilles",
      "chest",
      "elbow",
      "foot",
      "forearm_wrist",
      "hand",
      "hip_flexors",
      "lumbar",
      "neck",
      "shin",
      "upper_arm",
      "upper_back",
    ]);
  });

  it("carries no change vs last week: no screen prints a region's percentage change (review 4.2)", () => {
    const ranked = rankRegions(WITH_DELTAS);
    for (const row of ranked) {
      expect(Object.keys(row).sort()).toEqual(["id", "level", "loadType", "name", "referenceWeeks", "region", "share", "value"]);
    }
    expect(rankRegions(regionsWithLoadTypeDeltas(), { loadType: "deceleration" })[0]).toMatchObject({ id: "quadriceps", value: 146, loadType: "deceleration" });
    expect(rankRegions(regionsWithLoadTypeDeltas())[0]?.loadType).toBeNull();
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
    expect(ranked).toHaveLength(21);
    expect(new Set(ranked.map((row) => row.level))).toEqual(new Set(["rest"]));
    expect(wholeBodyOf([])).toEqual(emptyRegion("whole_body"));
    expect(weekStartOf([])).toBeUndefined();
    expect(emptyRegion("chest").by_day).toEqual([]);
    expect(emptyRegion("chest", "2026-10-05").by_day).toHaveLength(7);
    expect(emptyRegion("chest", "2026-10-05").by_day[6]).toEqual({ date: "2026-10-11", total: 0 });
    expect(wholeBodyOf(WEEKLY_LOAD_FIXTURE.regions).total).toBe(540);
  });
});
