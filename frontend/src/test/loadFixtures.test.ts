import { describe, expect, it } from "vitest";
import { isBodyRegionId } from "@/lib/load/regions";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  KB_ACTIVITIES_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
  muscleViewOf,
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
    expect(week.engine_version).toBe("0.2.4");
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
      // Engine 0.8.0 (knowledge base): strength entries moved from reps to sets, so "sets" is a base unit too.
      expect(["minutes", "reps", "count", "sets"]).toContain(item.base_unit);
    }
  });
});

describe("muscle view fixture (engine 0.8.0, LOAD_MODEL.md 6.17)", () => {
  const view = muscleViewOf(WEEKLY_LOAD_FIXTURE.regions);

  it("lists only the regions with a muscular value, at that value, and never the whole body", () => {
    const expected = WEEKLY_LOAD_FIXTURE.regions.filter((region) => region.region_id !== "whole_body" && (region.by_load_type.muscular ?? 0) > 0);
    expect(view.load_type).toBe("muscular");
    expect(view.regions.map((row) => row.region_id).sort()).toEqual(expected.map((region) => region.region_id).sort());
    expect(view.regions.map((row) => row.region_id)).not.toContain("whole_body");
    // Knee and ankle carry joint, tendon and impact exposure in the all-types totals and no muscular part.
    expect(WEEKLY_LOAD_FIXTURE.regions.find((region) => region.region_id === "knee")?.total).toBeGreaterThan(0);
    expect(view.regions.map((row) => row.region_id)).not.toContain("knee");
    expect(view.regions.map((row) => row.region_id)).not.toContain("ankle_foot");
    for (const row of view.regions) {
      const region = expected.find((item) => item.region_id === row.region_id)!;
      // The muscular part only: never the all-types total (unless muscular is all there is).
      expect(row.value, row.region_id).toBe(region.by_load_type.muscular);
      expect(row.value, row.region_id).toBeLessThanOrEqual(region.total);
      expect(row.value).toBeGreaterThan(0);
      expect(row.name).toBe(region.name);
      // Confidence is never dropped (CLAUDE.md rule 3).
      expect(row.confidence).toBe(region.confidence);
      expect(row.sessions).toBeGreaterThanOrEqual(1);
      // Seven days, scaled like the value: they add up to it.
      expect(row.by_day.map((day) => day.date)).toEqual(region.by_day.map((day) => day.date));
      expect(row.by_day.reduce((sum, day) => sum + day.total, 0), row.region_id).toBeCloseTo(row.value, 1);
    }
    expect(view.regions.find((row) => row.region_id === "shoulder")?.value).toBe(96);
    expect(view.regions.find((row) => row.region_id === "trunk_obliques")?.value).toBe(60);
  });

  it("is sorted by value, largest first, ties by id", () => {
    expect(view.regions.map((row) => row.region_id)).toEqual(["quadriceps", "hip_glutes", "hamstrings", "hip_adductors", "shoulder", "calves", "trunk_obliques"]);
    const tied = muscleViewOf(
      ["hamstrings", "calves", "quadriceps"].map((region_id) => ({ ...WEEKLY_LOAD_FIXTURE.regions[1]!, region_id, total: 50, by_load_type: { muscular: region_id === "quadriceps" ? 40 : 20 } })),
    );
    expect(tied.regions.map((row) => row.region_id)).toEqual(["quadriceps", "calves", "hamstrings"]);
  });

  it("carries its own reference: the largest group and the largest group day, with the weeks behind it", () => {
    expect(view.reference).toEqual({
      weeks: 0,
      region: Math.max(...view.regions.map((row) => row.value)),
      region_day: Math.max(...view.regions.flatMap((row) => row.by_day.map((day) => day.total))),
    });
    expect(view.reference?.region).toBe(236);
    // Not the all-types reference (the quadriceps total, 412).
    expect(view.reference?.region).toBeLessThan(Math.max(...WEEKLY_LOAD_FIXTURE.regions.filter((region) => region.region_id !== "whole_body").map((region) => region.total)));
    expect(muscleViewOf(WEEKLY_LOAD_FIXTURE.regions, 3).reference?.weeks).toBe(3);
    expect(view.confidence).toBeGreaterThan(0);
    expect(view.confidence).toBeLessThanOrEqual(1);
    expect(view.source).toBe("reported");
    expect(view.unit).toBe("AU");
    expect(view.label).toBe("Estimated");
  });

  it("is empty, with a zero reference and no confidence or source, when nothing is muscular", () => {
    for (const regions of [[], WEEKLY_LOAD_FIXTURE.regions.filter((region) => region.region_id === "whole_body" || region.region_id === "knee")]) {
      const empty = muscleViewOf(regions);
      expect(empty.regions).toEqual([]);
      expect(empty.reference).toEqual({ weeks: 0, region: 0, region_day: 0 });
      expect(empty.confidence).toBeNull();
      expect(empty.source).toBeNull();
    }
  });

  it("is what the fixture weeks and the session explanation carry", () => {
    expect(WEEKLY_LOAD_FIXTURE.muscle_view).toEqual(view);
    expect(EMPTY_WEEKLY_LOAD_FIXTURE.muscle_view?.regions).toEqual([]);
    const moved = redateWeek(WEEKLY_LOAD_FIXTURE, "2026-10-12");
    expect(moved.muscle_view?.regions[0]?.by_day.map((day) => day.date)).toEqual(["2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16", "2026-10-17", "2026-10-18"]);
    expect(moved.muscle_view?.regions.map((row) => row.value)).toEqual(view.regions.map((row) => row.value));
    // The session's view: muscular only, value desc then id, on a reference at least its largest group.
    const session = SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view!;
    expect(session.load_type).toBe("muscular");
    expect(session.regions.map((row) => row.region_id)).not.toContain("whole_body");
    const sorted = [...session.regions].sort((a, b) => b.value - a.value || a.region_id.localeCompare(b.region_id));
    expect(session.regions.map((row) => row.region_id)).toEqual(sorted.map((row) => row.region_id));
    expect(session.reference?.region).toBeGreaterThanOrEqual(Math.max(...session.regions.map((row) => row.value)));
  });
});

describe("the week's plain counts in the fixture (engine 0.8.0, LOAD_MODEL.md 6.18 and 15)", () => {
  it("splits the weekly total by session type, the five types in the API's order", () => {
    const types = WEEKLY_LOAD_FIXTURE.by_session_type ?? [];
    expect(types.map((row) => row.type)).toEqual(["court", "match", "gym", "conditioning", "other"]);
    expect(types.reduce((sum, row) => sum + row.session_rpe_load, 0)).toBe(WEEKLY_LOAD_FIXTURE.total_session_rpe_load);
    expect(typeof WEEKLY_LOAD_FIXTURE.hard_days).toBe("number");
    expect(typeof WEEKLY_LOAD_FIXTURE.rest_days).toBe("number");
  });

  it("totals the strength block from its lifts", () => {
    const strength = WEEKLY_LOAD_FIXTURE.strength!;
    expect(strength.lifts.reduce((sum, lift) => sum + lift.sets, 0)).toBe(strength.sets);
    expect(strength.lifts.reduce((sum, lift) => sum + lift.volume_load_kg, 0)).toBe(strength.volume_load_kg);
    expect(strength.lifts.reduce((sum, lift) => sum + lift.hard_sets, 0)).toBe(strength.hard_sets);
  });

  it("gives every site a name and facts with a basis, and no level, share or estimate", () => {
    const sites = WEEKLY_LOAD_FIXTURE.sites ?? [];
    expect(sites.length).toBeGreaterThan(0);
    for (const site of sites) {
      expect(site.name.length).toBeGreaterThan(0);
      expect(site.facts.length).toBeGreaterThan(0);
      for (const fact of site.facts) {
        expect(["stated", "estimated", "logged"]).toContain(fact.basis);
        expect(Object.keys(fact).sort()).toEqual(["basis", "key", "label", "previous_week_value", "unit", "value"]);
      }
    }
    expect(WEEKLY_LOAD_FIXTURE.ewma_settling_days).toBe(42);
    expect(WEEKLY_LOAD_FIXTURE.ewma_days_fed).toBe(60);
  });
});
