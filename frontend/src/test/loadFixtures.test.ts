import { describe, expect, it } from "vitest";
import { isBodyRegionId } from "@/lib/load/regions";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  KB_ACTIVITIES_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
  redateWeek,
} from "./loadFixtures";

const PHASE_1_KB_IDS = [
  "tennis_serve_practice",
  "tennis_side_to_side_drill",
  "tennis_groundstroke_rally",
  "tennis_volley_drill",
  "tennis_return_drill",
  "tennis_point_play",
  "tennis_match",
  "tennis_footwork_drill",
  "back_squat",
  "trap_bar_deadlift",
  "romanian_deadlift",
  "bulgarian_split_squat",
  "bench_press",
  "overhead_press",
  "pull_up",
  "pallof_press",
  "nordic_curl",
  "copenhagen_plank",
  "shoulder_band_routine",
  "general_mobility",
  "easy_run",
  "interval_run",
  "hill_sprints",
  "flat_sprints",
  "jump_rope",
  "easy_bike",
];

describe("weekly fixture", () => {
  it("is internally consistent with the fixed interface", () => {
    const week = WEEKLY_LOAD_FIXTURE;
    expect(week.days).toHaveLength(7);
    expect(week.days.map((d) => d.date)).toEqual([
      "2026-10-05",
      "2026-10-06",
      "2026-10-07",
      "2026-10-08",
      "2026-10-09",
      "2026-10-10",
      "2026-10-11",
    ]);
    const dailySum = week.days.reduce((sum, d) => sum + d.session_rpe_load, 0);
    expect(dailySum).toBe(week.total_session_rpe_load);
    expect(week.days.filter((d) => d.logged)).toHaveLength(week.days_logged);
    expect(week.completeness).toBeCloseTo(week.days_logged / 7, 6);
    expect(week.days.reduce((n, d) => n + d.sessions, 0)).toBe(3);
    expect(week.unit).toBe("AU");
    expect(week.label).toBe("Estimated");
    expect(week.stale_estimates).toBe(0);
    expect(week.sport_mix.reduce((sum, s) => sum + s.pct, 0)).toBeCloseTo(100, 1);
    expect(week.sport_mix.reduce((sum, s) => sum + s.session_rpe_load, 0)).toBe(week.total_session_rpe_load);
  });

  it("has 10 regions whose contributors sum to 100% and to the region total", () => {
    expect(WEEKLY_LOAD_FIXTURE.regions).toHaveLength(10);
    for (const region of WEEKLY_LOAD_FIXTURE.regions) {
      expect(isBodyRegionId(region.region_id), region.region_id).toBe(true);
      const pct = region.top_contributors.reduce((sum, c) => sum + c.pct, 0);
      expect(Math.abs(pct - 100), region.region_id).toBeLessThanOrEqual(0.1);
      const value = region.top_contributors.reduce((sum, c) => sum + c.value, 0);
      expect(value, region.region_id).toBeCloseTo(region.total, 6);
      const byType = Object.values(region.by_load_type).reduce((sum, v) => sum + v, 0);
      expect(byType, region.region_id).toBeCloseTo(region.total, 6);
      expect(region.sessions).toBeGreaterThanOrEqual(1);
      expect(region.confidence).not.toBeNull();
      // Engine 0.2.3: seven days aligned with the week, adding up to the total.
      expect(region.by_day.map((day) => day.date)).toEqual(WEEKLY_LOAD_FIXTURE.days.map((day) => day.date));
      expect(region.by_day.reduce((sum, day) => sum + day.total, 0), region.region_id).toBeCloseTo(region.total, 6);
      for (const day of region.by_day) {
        const logged = WEEKLY_LOAD_FIXTURE.days.find((d) => d.date === day.date)?.logged;
        if (!logged) expect(day.total, `${region.region_id} ${day.date}`).toBe(0);
      }
    }
    const redated = redateWeek(WEEKLY_LOAD_FIXTURE, "2026-11-02");
    expect(redated.regions[0]?.by_day.map((day) => day.date)).toEqual(redated.days.map((day) => day.date));
  });

  it("gives every knowledge-base activity its movement patterns and region weights, sorted by weight", () => {
    for (const item of KB_ACTIVITIES_FIXTURE.items) {
      expect(item.movement_patterns.length, item.id).toBeGreaterThan(0);
      expect(item.regions.length, item.id).toBeGreaterThan(0);
      expect(item.regions.some((region) => region.region_id === "whole_body"), item.id).toBe(true);
      const weights = item.regions.map((region) => region.weight);
      expect(weights, item.id).toEqual([...weights].sort((a, b) => b - a));
      for (const region of item.regions) {
        expect(region.weight).toBeGreaterThan(0);
        expect(region.weight).toBeLessThanOrEqual(1);
        expect(isBodyRegionId(region.region_id), region.region_id).toBe(true);
        expect(region.name.length).toBeGreaterThan(0);
      }
    }
  });

  it("lists one unmapped activity with a stable reason code", () => {
    expect(WEEKLY_LOAD_FIXTURE.unmapped).toEqual([
      expect.objectContaining({ name_raw: "red-ball footwork", activity_position: 2, reason_code: "no_match" }),
    ]);
  });

  it("lists the week's sessions consistently with the days and the unmapped items", () => {
    const week = WEEKLY_LOAD_FIXTURE;
    expect(week.sessions).toHaveLength(3);
    expect(week.sessions.map((s) => s.session_date)).toEqual(["2026-10-05", "2026-10-07", "2026-10-10"]);
    for (const session of week.sessions) {
      const day = week.days.find((d) => d.date === session.session_date)!;
      expect(day.logged).toBe(true);
      expect(day.session_rpe_load).toBe(session.session_rpe_load);
      const unmapped = week.unmapped.filter((u) => u.session_id === session.session_id).length;
      expect(session.unmapped).toBe(unmapped);
    }
    expect(week.sessions.reduce((sum, s) => sum + (s.session_rpe_load ?? 0), 0)).toBe(week.total_session_rpe_load);
    expect(STALE_WEEKLY_LOAD_FIXTURE.sessions.filter((s) => s.stale)).toHaveLength(STALE_WEEKLY_LOAD_FIXTURE.stale_estimates);
    expect(week.engine_version).toBe("0.2.3");
  });

  it("carries a source on the week and on every session, the week's being the least certain one", () => {
    const week = WEEKLY_LOAD_FIXTURE;
    for (const session of week.sessions) expect(session.source).toBe("reported");
    expect(week.source).toBe("reported");
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.source).toBeNull();
  });

  it("has stale and empty variants", () => {
    expect(STALE_WEEKLY_LOAD_FIXTURE.stale_estimates).toBeGreaterThan(0);
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.days).toHaveLength(7);
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.days.map((d) => d.date)).toEqual([
      "2026-09-28",
      "2026-09-29",
      "2026-09-30",
      "2026-10-01",
      "2026-10-02",
      "2026-10-03",
      "2026-10-04",
    ]);
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.monotony).toBeNull();
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.days_logged).toBe(0);
  });

  it("can be re-dated to another week", () => {
    const moved = redateWeek(WEEKLY_LOAD_FIXTURE, "2026-10-12");
    expect(moved.start).toBe("2026-10-12");
    expect(moved.end).toBe("2026-10-18");
    expect(moved.days[2]?.date).toBe("2026-10-14");
    expect(moved.unmapped[0]?.session_date).toBe("2026-10-14");
    expect(moved.sessions.map((s) => s.session_date)).toEqual(["2026-10-12", "2026-10-14", "2026-10-17"]);
  });
});

describe("session explanation fixture", () => {
  it("matches the estimate's unmapped list, factors and region totals", () => {
    const { estimate, activities } = SESSION_LOAD_EXPLANATION_FIXTURE;
    expect(activities).toHaveLength(3);
    expect(activities.filter((a) => a.factors === null)).toHaveLength(estimate.regional.unmapped.length);
    expect(estimate.regional.activity_factors).toHaveLength(2);
    expect(estimate.session_rpe_load).toBe(630);
    expect(estimate.source).toBe("reported");
    expect(estimate.regional.unmapped[0]?.reason_code).toBe("no_match");
    const fromExposures: Record<string, number> = {};
    for (const row of estimate.regional.exposures) {
      fromExposures[row.region_id] = (fromExposures[row.region_id] ?? 0) + row.value;
    }
    for (const [regionId, total] of Object.entries(estimate.regional.region_totals)) {
      expect(fromExposures[regionId], regionId).toBeCloseTo(total, 1);
    }
    for (const row of estimate.regional.exposures) {
      expect(row.confidence).toBeGreaterThan(0);
      expect(row.confidence).toBeLessThanOrEqual(1);
      expect(row.contributions.reduce((sum, c) => sum + c.value, 0)).toBeCloseTo(row.value, 1);
    }
  });
});

describe("knowledge base fixture", () => {
  it("contains exactly the 26 Phase 1 activity ids", () => {
    expect(KB_ACTIVITIES_FIXTURE.items.map((item) => item.id).sort()).toEqual([...PHASE_1_KB_IDS].sort());
    for (const item of KB_ACTIVITIES_FIXTURE.items) {
      expect(item.name.length).toBeGreaterThan(0);
      expect(["minutes", "reps", "count"]).toContain(item.base_unit);
    }
  });
});
