import { describe, expect, it } from "vitest";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { biggestChanges, emptyRegion, pickHighlights, rankRegions, regionValueOf, weekStartOf, wholeBodyOf } from "./regionValues";

const PREVIOUS = WEEKLY_LOAD_FIXTURE.regions.map((region) => {
  if (region.region_id === "quadriceps") return { ...region, total: 300 };
  if (region.region_id === "hamstrings") return { ...region, total: 200 };
  if (region.region_id === "calves") return { ...region, total: 0 };
  return region;
});

describe("rankRegions: 4-week baseline (engine 0.2.4)", () => {
  it("carries each region's change vs its 4-week average on the totals, null under a filter or without one", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(ranked.find((row) => row.id === "quadriceps")?.fourWeekPct).toBe(22.4);
    expect(ranked.find((row) => row.id === "hamstrings")?.fourWeekPct).toBe(-27);
    expect(ranked.find((row) => row.id === "ankle_foot")?.fourWeekPct).toBeNull();
    expect(ranked.find((row) => row.id === "chest")?.fourWeekPct).toBeNull();
    const filtered = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { loadType: "muscular" });
    expect(filtered.every((row) => row.fourWeekPct === null)).toBe(true);
    // Older summaries without the field still rank.
    const stripped = WEEKLY_LOAD_FIXTURE.regions.map((region) => {
      const rest: typeof region & { change_vs_4_week_average_pct?: number | null } = { ...region };
      delete rest.change_vs_4_week_average_pct;
      return rest;
    });
    expect(rankRegions(stripped).every((row) => row.fourWeekPct === null)).toBe(true);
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

  it("adds deltas against the previous week, null without a baseline", () => {
    const ranked = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { previous: PREVIOUS });
    const byId = new Map(ranked.map((row) => [row.id, row]));
    expect(byId.get("quadriceps")?.deltaPct).toBeCloseTo(37.33, 1);
    expect(byId.get("shoulder")?.deltaPct).toBe(0);
    expect(byId.get("hamstrings")?.deltaPct).toBe(-20);
    expect(byId.get("calves")).toMatchObject({ deltaPct: null, hadPrevious: true });
    expect(byId.get("chest")).toMatchObject({ deltaPct: null, hadPrevious: true });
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
  it("returns up to three regions by absolute change, largest first", () => {
    const rows = biggestChanges(rankRegions(WEEKLY_LOAD_FIXTURE.regions, { previous: PREVIOUS }));
    expect(rows.map((row) => row.id)).toEqual(["quadriceps", "hamstrings", "ankle_foot"]);
    expect(biggestChanges(rankRegions(WEEKLY_LOAD_FIXTURE.regions))).toEqual([]);
  });
});
