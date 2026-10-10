import { describe, expect, it } from "vitest";
import { loadLevel } from "@/lib/load/levels";
import { MAPPED_REGION_IDS, WHOLE_BODY_ID, isBodyRegionId } from "@/lib/load/regions";
import { rankRegions } from "@/lib/load/regionValues";
import {
  EXAMPLE_DECODED_ACTIVITIES,
  EXAMPLE_FEATURED_REGION,
  chipTier,
  describeExampleOverall,
  exampleDeltaPct,
  exampleRegion,
  exampleWeek,
  formatExampleAu,
  formatExampleDelta,
  formatExampleSignedPct,
  previousWeek,
  splitByWeights,
} from "./index";

/** docs/DESIGN.md section 9: region totals and the "vs last week" figure. */
const DESIGN_TABLE: Array<[regionId: string, total: number, deltaPct: number]> = [
  ["shoulder", 1240, 38],
  ["forearm_wrist", 990, 12],
  ["quadriceps", 960, 5],
  ["calves", 950, 9],
  ["trunk_obliques", 930, 15],
  ["hip_adductors", 880, 22],
  ["hip_glutes", 860, 3],
  ["hamstrings", 650, -4],
  ["achilles", 640, 6],
  ["lumbar", 640, 2],
  ["hip_flexors", 610, 0],
  ["upper_back", 600, 7],
  ["chest", 590, 10],
  ["knee", 560, 4],
  ["ankle_foot", 510, 1],
  ["elbow", 300, -6],
];

function regionTotals(week: typeof exampleWeek): Map<string, number> {
  return new Map(week.regions.map((region) => [region.region_id, region.total]));
}

describe("example week dataset", () => {
  it("covers the 16 knowledge-base regions exactly once, plus the whole-body stat", () => {
    const ids = exampleWeek.regions.map((region) => region.region_id);
    expect(ids.filter((id) => id !== WHOLE_BODY_ID).sort()).toEqual([...MAPPED_REGION_IDS].sort());
    expect(ids.filter((id) => id === WHOLE_BODY_ID)).toHaveLength(1);
    expect(new Set(ids).size).toBe(17);
    for (const id of ids) expect(isBodyRegionId(id), id).toBe(true);
  });

  it("uses the section 9 totals and labels every number as an estimate in AU with confidence and source", () => {
    const totals = regionTotals(exampleWeek);
    for (const [regionId, total] of DESIGN_TABLE) {
      expect(totals.get(regionId), regionId).toBe(total);
    }
    expect(exampleWeek.label).toBe("Estimated");
    expect(exampleWeek.unit).toBe("AU");
    expect(exampleWeek.confidence).toBe(0.7);
    expect(exampleWeek.source).toBe("reported");
    expect(typeof exampleWeek.kb_version).toBe("string");
    expect(typeof exampleWeek.engine_version).toBe("string");
    for (const region of exampleWeek.regions) {
      expect(region.confidence, region.region_id).toBe(0.7);
    }
    for (const session of exampleWeek.sessions) {
      expect(session.source).toBe("reported");
      expect(session.confidence).toBe(0.7);
    }
  });

  it("computes every section 9 delta from this week's and last week's totals", () => {
    const current = regionTotals(exampleWeek);
    const previous = regionTotals(previousWeek);
    for (const [regionId, , expected] of DESIGN_TABLE) {
      const pct = exampleDeltaPct(current.get(regionId)!, previous.get(regionId));
      expect(pct, regionId).not.toBeNull();
      expect(Math.round(pct!), regionId).toBe(expected);
    }
    // The hero figure is arithmetic, not a literal, and goes through the app's formatter (nearest 5%).
    const shoulder = exampleDeltaPct(1240, previous.get("shoulder"));
    expect(Math.round(shoulder ?? NaN)).toBe(38);
    expect(formatExampleDelta(shoulder)).toBe("+40% vs last week");
    expect(formatExampleAu(exampleRegion(EXAMPLE_FEATURED_REGION).total)).toBe("1,240 AU");
    // The shared ranking helper agrees with the dataset.
    const ranked = rankRegions(exampleWeek.regions, { previous: previousWeek.regions });
    expect(ranked[0]?.id).toBe("shoulder");
    expect(ranked[0]?.level).toBe("very_high");
    expect(Math.round(ranked[0]?.deltaPct ?? NaN)).toBe(38);
    expect(ranked).toHaveLength(16);
  });

  it("has region splits that add up: load types and contributors sum to the total, shares to 100%", () => {
    for (const region of exampleWeek.regions) {
      const byType = Object.values(region.by_load_type).reduce((sum, value) => sum + value, 0);
      expect(byType, region.region_id).toBe(region.total);
      const byContributor = region.top_contributors.reduce((sum, c) => sum + c.value, 0);
      expect(byContributor, region.region_id).toBe(region.total);
      const pct = region.top_contributors.reduce((sum, c) => sum + c.pct, 0);
      expect(Math.abs(pct - 100), region.region_id).toBeLessThanOrEqual(0.1);
      for (const contributor of region.top_contributors) expect(contributor.value).toBeGreaterThanOrEqual(0);
      // Descending, as the API sorts them.
      const values = region.top_contributors.map((c) => c.value);
      expect(values, region.region_id).toEqual([...values].sort((a, b) => b - a));
      expect(region.sessions).toBeGreaterThanOrEqual(1);
    }
  });

  it("names the shoulder's contributors and load types as the design does", () => {
    const shoulder = exampleRegion("shoulder");
    expect(shoulder.top_contributors.map((c) => [c.name, Math.round(c.pct)])).toEqual([
      ["Serve practice", 52],
      ["Overhead press", 21],
      ["Point play", 14],
      ["Shoulder band routine", 13],
    ]);
    const types = Object.entries(shoulder.by_load_type).sort(([, a], [, b]) => b - a).map(([type]) => type);
    expect(types).toEqual(["repetition", "rotational", "joint", "tendon", "muscular"]);
  });

  it("keeps the week's totals consistent with its days, sessions and sport mix", () => {
    for (const week of [exampleWeek, previousWeek]) {
      expect(week.days).toHaveLength(7);
      expect(week.days[0]?.date).toBe(week.start);
      expect(week.days[6]?.date).toBe(week.end);
      const dailySum = week.days.reduce((sum, day) => sum + day.session_rpe_load, 0);
      expect(dailySum).toBe(week.total_session_rpe_load);
      expect(week.days.filter((day) => day.logged)).toHaveLength(week.days_logged);
      expect(week.completeness).toBeCloseTo(week.days_logged / 7, 6);
      expect(week.sessions.reduce((sum, s) => sum + (s.session_rpe_load ?? 0), 0)).toBe(week.total_session_rpe_load);
      expect(week.sport_mix.reduce((sum, s) => sum + s.pct, 0)).toBeCloseTo(100, 1);
      expect(week.sport_mix.reduce((sum, s) => sum + s.session_rpe_load, 0)).toBe(week.total_session_rpe_load);
      expect(week.monotony).not.toBeNull();
      expect(week.strain).toBeCloseTo(week.total_session_rpe_load * (week.monotony ?? 0), 6);
      expect(week.unmapped).toEqual([]);
      expect(week.stale_estimates).toBe(0);
      for (const session of week.sessions) {
        const day = week.days.find((d) => d.date === session.session_date);
        expect(day?.logged, session.session_date).toBe(true);
      }
    }
    expect(exampleWeek.total_session_rpe_load).toBe(3120);
    expect(previousWeek.start).toBe("2026-09-28");
    expect(previousWeek.end).toBe("2026-10-04");
    expect(exampleWeek.start).toBe("2026-10-05");
    expect(previousWeek.change_vs_previous_week_pct).toBeNull();
    const overall = exampleDeltaPct(exampleWeek.total_session_rpe_load, previousWeek.total_session_rpe_load);
    expect(exampleWeek.change_vs_previous_week_pct).toBeCloseTo(overall ?? NaN, 6);
    expect(Math.round(overall ?? NaN)).toBe(18);
    expect(describeExampleOverall(overall)).toBe("Above last week · +20%");
  });

  it("spreads every region over the seven days (by_day) so the heatmap rows sum to the totals", () => {
    for (const week of [exampleWeek, previousWeek]) {
      for (const region of week.regions) {
        expect(region.by_day, region.region_id).toHaveLength(7);
        expect(region.by_day.map((day) => day.date)).toEqual(week.days.map((day) => day.date));
        expect(region.by_day.reduce((sum, day) => sum + day.total, 0), region.region_id).toBe(region.total);
        expect(region.by_day[3]?.total, `${region.region_id} rests on Thursday`).toBe(0);
        for (const day of region.by_day) expect(day.total).toBeGreaterThanOrEqual(0);
      }
    }
    const ranked = rankRegions(exampleWeek.regions);
    const max = Math.max(0, ...ranked.flatMap((row) => row.region.by_day.map((day) => day.total)));
    expect(max).toBeGreaterThan(0);
    expect(loadLevel(max, max)).toBe("very_high");
    expect(exampleWeek.engine_version).toBe("0.2.3");
  });

  it("splits totals into integers that sum exactly", () => {
    expect(splitByWeights(1240, [52, 21, 14, 13])).toEqual([645, 260, 174, 161]);
    expect(splitByWeights(100, [1, 1, 1])).toEqual([33, 33, 34]);
    expect(splitByWeights(10, [])).toEqual([]);
    expect(splitByWeights(10, [0, 0])).toEqual([0, 0]);
  });
});

describe("landing delta wording", () => {
  it("uses the app's formatter: nearest 5%, typographic minus, about the same under 5%, English figures", () => {
    expect(formatExampleSignedPct(37.9)).toBe("+40%");
    expect(formatExampleSignedPct(-5.96)).toBe("−5%");
    expect(formatExampleSignedPct(0)).toBe("0%");
    expect(formatExampleSignedPct(null)).toBeNull();
    expect(formatExampleDelta(-5.96)).toBe("−5% vs last week");
    expect(formatExampleDelta(4.9)).toBe("about the same as last week");
    expect(formatExampleDelta(0)).toBe("about the same as last week");
    expect(formatExampleDelta(null)).toBeNull();
    expect(describeExampleOverall(-8)).toBe("Below last week · −10%");
    expect(describeExampleOverall(2)).toBe("About the same as last week");
    expect(describeExampleOverall(null)).toBeNull();
    expect(formatExampleAu(1234567)).toBe("1,234,567 AU");
  });
});

describe("example decode", () => {
  it("tints body-part chips in two tiers by the knowledge-base weight (primary from 0.7), never by level words", () => {
    expect(chipTier(1)).toBe("primary");
    expect(chipTier(0.7)).toBe("primary");
    expect(chipTier(0.69)).toBe("secondary");
    expect(chipTier(0.4)).toBe("secondary");
    for (const activity of EXAMPLE_DECODED_ACTIVITIES) {
      expect(activity.movements.length).toBeGreaterThan(0);
      for (const part of activity.bodyParts) {
        expect(isBodyRegionId(part.regionId)).toBe(true);
        expect(part.tier).toBe(chipTier(part.weight));
      }
    }
  });
});
