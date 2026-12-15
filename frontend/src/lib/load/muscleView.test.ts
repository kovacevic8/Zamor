import { describe, expect, it } from "vitest";
import { SESSION_LOAD_EXPLANATION_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { muscleViewWith, withoutFields } from "@/test/muscleGroups";
import { BANNED_WORDING } from "@/test/wording";
import { MUSCLES_HEADING, MUSCLE_ESTIMATE_CAPTION, MUSCLE_ESTIMATE_EYEBROW, MUSCLE_LOAD_TYPE, NO_MUSCLE_VIEW_MESSAGE, muscleWeek, sessionMuscles } from "./muscleView";
import { rankRegions } from "./regionValues";

describe("muscleWeek", () => {
  const muscles = muscleWeek(WEEKLY_LOAD_FIXTURE);
  const view = WEEKLY_LOAD_FIXTURE.muscle_view!;

  it("presents the muscle view as region summaries: the muscular value as the total, nothing from the other load types", () => {
    expect(muscles.available).toBe(true);
    expect(muscles.regions.map((region) => region.region_id)).toEqual(["quadriceps", "hip_glutes", "hamstrings", "hip_adductors", "shoulder", "calves", "trunk_obliques"]);
    for (const region of muscles.regions) {
      const row = view.regions.find((item) => item.region_id === region.region_id)!;
      const allTypes = WEEKLY_LOAD_FIXTURE.regions.find((item) => item.region_id === region.region_id)!;
      expect(region.total).toBe(row.value);
      expect(region.total).toBe(allTypes.by_load_type.muscular);
      expect(region.by_load_type).toEqual({ [MUSCLE_LOAD_TYPE]: row.value });
      // Confidence is carried per group (CLAUDE.md rule 3), with the view's own days and sessions.
      expect(region.confidence).toBe(row.confidence);
      expect(region.sessions).toBe(row.sessions);
      expect(region.by_day).toEqual(row.by_day);
      // "What built it": the region's activities, as the API lists them.
      expect(region.top_contributors).toEqual(allTypes.top_contributors);
      // Not carried: no screen shows them on the muscle estimate.
      expect(region.change_vs_previous_week_pct).toBeNull();
      expect(region.change_vs_4_week_average_pct).toBeNull();
      expect(region.surface_adjusted).toBe(false);
      expect(region.side_split ?? null).toBeNull();
    }
    // The quadriceps: 236 muscular of 412 in all; the knee (240, no muscular part) and the whole body are not there.
    expect(muscles.regions[0]?.total).toBe(236);
    expect(muscles.regions.map((region) => region.region_id)).not.toContain("knee");
    expect(muscles.regions.map((region) => region.region_id)).not.toContain("whole_body");
  });

  it("carries the view's own reference, confidence and source", () => {
    expect(muscles.reference).toEqual({
      weeks: 0,
      region: 236,
      region_day: view.reference!.region_day,
      whole_body: 0,
      by_load_type: { [MUSCLE_LOAD_TYPE]: 236 },
      whole_body_by_load_type: {},
    });
    expect(muscles.confidence).toBe(view.confidence);
    expect(muscles.source).toBe("reported");
    const earlier = muscleWeek({ regions: [], muscle_view: muscleViewWith({ quadriceps: 50 }, { reference: 200, weeks: 3 }) });
    expect(earlier.reference).toMatchObject({ weeks: 3, region: 200, region_day: 200 });
    expect(earlier.source).toBe("ai_estimated");
    expect(earlier.confidence).toBe(0.3);
  });

  it("ranks on the muscle reference, not the all-types one", () => {
    const ranked = rankRegions(muscles.regions, { start: WEEKLY_LOAD_FIXTURE.start, reference: muscles.reference });
    expect(ranked).toHaveLength(21);
    const by = (id: string) => ranked.find((row) => row.id === id)!;
    expect(by("quadriceps")).toMatchObject({ value: 236, share: 1, level: "very_high", referenceWeeks: 0 });
    expect(by("shoulder").share).toBeCloseTo(96 / 236);
    expect(by("shoulder").level).toBe("moderate");
    expect(by("trunk_obliques").level).toBe("moderate"); // 60 of 236: just over 25%
    expect(by("knee")).toMatchObject({ value: 0, share: 0, level: "rest" });
    // With earlier weeks behind the reference, the same value reads lower.
    const earlier = muscleWeek({ regions: [], muscle_view: muscleViewWith({ quadriceps: 50 }, { reference: 200, weeks: 3 }) });
    expect(rankRegions(earlier.regions, { reference: earlier.reference })[0]).toMatchObject({ id: "quadriceps", share: 0.25, level: "moderate", referenceWeeks: 3 });
  });

  it("names a group from the app's region names, falling back to the API's name for an id it does not know", () => {
    const named = muscleWeek({
      regions: [],
      muscle_view: { ...muscleViewWith({ quadriceps: 10 }), regions: [{ region_id: "new_group", name: "New group", value: 5, confidence: 0.5, sessions: 1, by_day: [] }] },
    });
    expect(named.regions[0]?.name).toBe("New group");
    expect(muscles.regions[0]?.name).toBe("Quadriceps");
  });

  it("has no contributors for a group the all-types regions do not list", () => {
    const orphan = muscleWeek({ regions: [], muscle_view: muscleViewWith({ quadriceps: 10 }) });
    expect(orphan.regions[0]?.top_contributors).toEqual([]);
  });

  it("paints nothing without a muscle view (an older backend): the all-types totals are never used in its place", () => {
    const older = withoutFields(WEEKLY_LOAD_FIXTURE, "muscle_view");
    expect(older).not.toHaveProperty("muscle_view");
    for (const week of [older, { ...WEEKLY_LOAD_FIXTURE, muscle_view: null }, null, undefined]) {
      expect(muscleWeek(week)).toEqual({ regions: [], reference: null, available: false, confidence: null, source: null });
    }
  });

  it("an empty view is available and empty; a view without a reference has none", () => {
    const empty = muscleWeek({ regions: [], muscle_view: muscleViewWith({}) });
    expect(empty).toMatchObject({ regions: [], available: true, confidence: null, source: null });
    const unreferenced = muscleWeek({ regions: [], muscle_view: muscleViewWith({ calves: 10 }, { reference: null }) });
    expect(unreferenced.reference).toBeNull();
    expect(unreferenced.available).toBe(true);
    // Ranking then falls back to the week's own largest group.
    expect(rankRegions(unreferenced.regions, { reference: unreferenced.reference })[0]).toMatchObject({ id: "calves", share: 1, referenceWeeks: null });
  });
});

describe("sessionMuscles", () => {
  it("lists the session's muscle groups largest first (ties by id) with shares and levels on its week's reference", () => {
    const muscles = sessionMuscles(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(muscles.available).toBe(true);
    expect(muscles.weeks).toBe(0);
    expect(muscles.rows.map((row) => row.regionId)).toEqual(["hip_adductors", "hip_glutes", "quadriceps", "calves", "shoulder", "hamstrings"]);
    expect(muscles.rows.map((row) => row.level)).toEqual(["very_high", "very_high", "very_high", "very_high", "high", "low"]);
    expect(muscles.rows[0]).toMatchObject({ name: "Adductors and groin", value: 65.65, share: 1, confidence: 0.66 });
    expect(muscles.rows[3]?.share).toBeCloseTo(58.89 / 65.65);
    expect(muscles.rows[5]?.share).toBeCloseTo(13.52 / 65.65);
    // Muscular only: the knee is in the session's all-types estimate and not here.
    expect(SESSION_LOAD_EXPLANATION_FIXTURE.estimate.regional.exposures.some((row) => row.region_id === "knee")).toBe(true);
    expect(muscles.rows.map((row) => row.regionId)).not.toContain("knee");
    expect(muscles.rows.map((row) => row.regionId)).not.toContain("whole_body");
    for (const row of muscles.rows) {
      expect(row.share).toBeGreaterThan(0);
      expect(row.share).toBeLessThanOrEqual(1);
    }
  });

  it("uses the week's reference when it is above the session's own largest group, and never lets a share pass 100%", () => {
    const view = SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view!;
    const higher = sessionMuscles({ muscle_view: { ...view, reference: { weeks: 4, region: 131.3, region_day: 131.3 } } });
    expect(higher.weeks).toBe(4);
    expect(higher.rows[0]?.share).toBeCloseTo(0.5);
    expect(higher.rows[0]?.level).toBe("high");
    const lower = sessionMuscles({ muscle_view: { ...view, reference: { weeks: 4, region: 10, region_day: 10 } } });
    expect(Math.max(...lower.rows.map((row) => row.share))).toBe(1);
  });

  it("falls back to the session's own largest group without a reference, and sorts whatever order the API sent", () => {
    const view = SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view!;
    const shuffled = sessionMuscles({ muscle_view: { ...view, reference: null, regions: [...view.regions].reverse() } });
    expect(shuffled.weeks).toBeNull();
    expect(shuffled.rows.map((row) => row.regionId)).toEqual(["hip_adductors", "hip_glutes", "quadriceps", "calves", "shoulder", "hamstrings"]);
    expect(shuffled.rows[0]?.share).toBe(1);
  });

  it("is empty and unavailable without a muscle view; empty and available with an empty one", () => {
    for (const explanation of [null, undefined, {}, { muscle_view: null }]) {
      expect(sessionMuscles(explanation)).toEqual({ rows: [], weeks: null, available: false });
    }
    const view = SESSION_LOAD_EXPLANATION_FIXTURE.muscle_view!;
    expect(sessionMuscles({ muscle_view: { ...view, regions: [] } })).toEqual({ rows: [], weeks: 0, available: true });
  });
});

describe("muscle view copy", () => {
  it("says what the picture is, as an estimate, inside the language rules", () => {
    expect(MUSCLE_ESTIMATE_CAPTION).toBe("Which muscle groups your logged activities involved, estimated from expert-set weights. Not a measurement.");
    expect(MUSCLES_HEADING).toBe("Muscles");
    expect(MUSCLE_ESTIMATE_EYEBROW).toBe("Muscle groups, estimated");
    expect(NO_MUSCLE_VIEW_MESSAGE).toBe("No muscle estimate for this week yet.");
    for (const text of [MUSCLE_ESTIMATE_CAPTION, MUSCLES_HEADING, MUSCLE_ESTIMATE_EYEBROW, NO_MUSCLE_VIEW_MESSAGE]) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/tendon|joint|bone/i);
    }
  });
});
