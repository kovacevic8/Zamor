import { describe, expect, it } from "vitest";
import type { ActivityFactors } from "@/lib/api/types";
import { SESSION_LOAD_EXPLANATION_FIXTURE, STALE_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import {
  WEEK_CONFIDENCE_ASSUMPTION,
  describeFactors,
  explainRegion,
  explainSession,
  explainSessions,
  explainWeekStat,
  regionTotals,
  weekAssumptions,
} from "./explain";

describe("explainSession", () => {
  it("lists every activity with plain-words factors, assumptions and versions", () => {
    const content = explainSession(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(content.kbVersion).toBe("0.1.0");
    expect(content.engineVersion).toBe("0.2.2");
    expect(content.confidence).toBe(0.66);
    expect(content.formula.join(" ")).toContain("duration (minutes) x session RPE");
    expect(content.activities).toHaveLength(3);

    const [sideToSide, points, footwork] = content.activities;
    expect(sideToSide?.nameRaw).toBe("side to side 20 min hard");
    expect(sideToSide?.mappedName).toBe("Side-to-side groundstroke drill");
    expect(sideToSide?.factorLines).toEqual([
      "Amount: 20 minutes",
      "Intensity: Hard (from what you logged), x1.3",
      "Unit scale for this activity: x1.3",
      "Scaled units: 33.8",
      "Match to the knowledge base: moderate (x0.75)",
      "Confidence: 64% (medium confidence)",
    ]);
    expect(sideToSide?.regionLines[0]).toBe("Quadriceps: 61 AU");
    expect(sideToSide?.regionLines).toContain("Whole body (systemic): 54 AU");
    expect(points?.assumptions).toContain("Used the session RPE (7) as the intensity.");
    expect(footwork?.unmappedReason).toBe("no confident knowledge-base match");
    expect(footwork?.unmappedReasonCode).toBe("no_match");
    expect(footwork?.factorLines).toEqual([]);
    expect(content.unmapped).toEqual([
      { name: "red-ball footwork", reason: "no confident knowledge-base match", reasonCode: "no_match" },
    ]);
    expect(content.formulaRaw).toBe(SESSION_LOAD_EXPLANATION_FIXTURE.formula);
    expect(content.sessions).toEqual([]);
  });

  it("totals the exposures per region with a value-weighted confidence, largest first", () => {
    const totals = regionTotals(SESSION_LOAD_EXPLANATION_FIXTURE.estimate.regional.exposures);
    expect(totals[0]?.regionId).toBe("quadriceps");
    expect(totals[0]?.value).toBeCloseTo(SESSION_LOAD_EXPLANATION_FIXTURE.estimate.regional.region_totals.quadriceps!, 1);
    for (const row of totals) {
      expect(row.confidence).toBeGreaterThan(0);
      expect(row.confidence).toBeLessThanOrEqual(1);
    }
    expect(regionTotals([])).toEqual([]);
  });

  it("names an activity whose id the current knowledge base no longer knows in readable words", () => {
    const [first] = SESSION_LOAD_EXPLANATION_FIXTURE.activities;
    const content = explainSession({
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      activities: [{ ...first!, name: null, canonical_id: "tennis_shadow_swing_drill" }],
    });
    expect(content.activities[0]?.mappedName).toBe("Tennis shadow swing drill");
  });

  it("flags a stale estimate and a missing session load", () => {
    const content = explainSession({
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, stale: true, session_rpe_load: null },
    });
    expect(content.assumptions).toContain("No session load: the session is missing a duration or a session RPE.");
    expect(content.assumptions.some((line) => line.includes("older rule set"))).toBe(true);
  });
});

describe("describeFactors", () => {
  it("shows the engine's floats to two decimals, without float noise", () => {
    const factors: ActivityFactors = {
      activity_index: 0,
      canonical_id: "tennis_side_to_side_drill",
      base_unit: "minutes",
      base_units: 5,
      intensity: "high",
      intensity_defaulted: false,
      intensity_multiplier: 1.3,
      unit_scale: 1.3,
      mapping_confidence: "moderate",
      mapping_factor: 0.75,
      scaled_units: 8.450000000000001,
      confidence: 0.6,
    };
    expect(describeFactors(factors)).toEqual([
      "Amount: 5 minutes",
      "Intensity: Hard (from what you logged), x1.3",
      "Unit scale for this activity: x1.3",
      "Scaled units: 8.45",
      "Match to the knowledge base: moderate (x0.75)",
      "Confidence: 60% (medium confidence)",
    ]);
    expect(describeFactors({ ...factors, base_units: 10, scaled_units: 16.900000000000002 })).toContain(
      "Scaled units: 16.9",
    );
    expect(
      describeFactors({ ...factors, base_units: 12.333333333, intensity_multiplier: 1.1000000000000001 }),
    ).toEqual(expect.arrayContaining(["Amount: 12.33 minutes", "Intensity: Hard (from what you logged), x1.1"]));
  });

  it("says when the intensity was assumed and names the unit", () => {
    const lines = describeFactors({
      activity_index: 0,
      canonical_id: "tennis_serve_practice",
      base_unit: "count",
      base_units: 80,
      intensity: "moderate",
      intensity_defaulted: true,
      intensity_multiplier: 1,
      unit_scale: 0.15,
      mapping_confidence: "moderate",
      mapping_factor: 0.75,
      scaled_units: 12,
      confidence: 0.54,
    });
    expect(lines[0]).toBe("Amount: 80 (count)");
    expect(lines[1]).toBe("Intensity: Moderate (assumed), x1");
    expect(
      describeFactors({
        activity_index: 1,
        canonical_id: "back_squat",
        base_unit: "reps",
        base_units: 25,
        intensity: "high",
        intensity_defaulted: false,
        intensity_multiplier: 1.3,
        unit_scale: 1,
        mapping_confidence: "high",
        mapping_factor: 0.9,
        scaled_units: 32.5,
        confidence: 0.81,
      })[0],
    ).toBe("Amount: 25 reps (sets x reps)");
  });
});

describe("explainWeekStat", () => {
  it("names the stat, gives the rule and the week's assumptions", () => {
    const total = explainWeekStat(WEEKLY_LOAD_FIXTURE, "total");
    expect(total.subject).toBe("Weekly total");
    expect(total.formula[0]).toContain("Session load = duration (minutes) x session RPE");
    expect(total.assumptions[0]).toBe("3 of 7 days logged. Days with nothing logged count as 0.");
    expect(total.assumptions.some((line) => line.startsWith("By sport: Tennis: 990 AU (73%)"))).toBe(true);
    expect(total.assumptions).toContain(
      "1 activity could not be matched and is not included in the region estimates.",
    );
    expect(total.kbVersion).toBe("0.1.0");
    expect(total.engineVersion).toBe("0.2.2");
    expect(total.formulaRaw).toBeNull();
    expect(total.unmapped[0]?.reasonCode).toBe("no_match");
    // What the week's confidence covers, and what it does not.
    expect(total.assumptions).toContain(WEEK_CONFIDENCE_ASSUMPTION);
    expect(WEEK_CONFIDENCE_ASSUMPTION).toBe(
      "The confidence shown is for the knowledge-base matching of this week's activities. Session loads use the durations and RPEs you logged.",
    );

    // The sessions behind the number, in date order, with a link and a source each.
    expect(total.sessions).toEqual(explainSessions(WEEKLY_LOAD_FIXTURE.sessions));
    expect(total.sessions.map((s) => [s.date, s.sport, s.load, s.source, s.stale, s.unmapped])).toEqual([
      ["2026-10-05", "Tennis", 360, "Reported by you", false, 0],
      ["2026-10-07", "Tennis", 630, "Reported by you", false, 1],
      ["2026-10-10", "Strength", 375, "Reported by you", false, 0],
    ]);
    expect(total.sessions[1]?.href).toBe("/sessions/0f7c1a2e-6b1d-4a7e-9a7b-2c3d4e5f6a02");
    expect(
      explainSessions([{ ...WEEKLY_LOAD_FIXTURE.sessions[0]!, source: "ai_estimated" }])[0]?.source,
    ).toBe("Estimated by AI");

    const monotony = explainWeekStat(WEEKLY_LOAD_FIXTURE, "monotony");
    expect(monotony.formula.join(" ")).toContain("standard deviation");
    expect(monotony.assumptions.some((line) => line.includes("left blank"))).toBe(true);

    const ewma7 = explainWeekStat(WEEKLY_LOAD_FIXTURE, "ewma_7");
    expect(ewma7.subject).toBe("Rolling daily average (7 days)");
    expect(ewma7.summary).toBe(
      "Your estimated average daily total over roughly the last 7 days, measured at the end of this week.",
    );
    const ewma = explainWeekStat(WEEKLY_LOAD_FIXTURE, "ewma_28");
    expect(ewma.subject).toBe("Rolling daily average (28 days)");
    expect(ewma.summary).toBe(
      "Your estimated average daily total over roughly the last 28 days, measured at the end of this week.",
    );
    expect(ewma.formula.join(" ")).toContain("about 28 days");
  });

  it("mentions stale estimates when there are any", () => {
    expect(weekAssumptions(STALE_WEEKLY_LOAD_FIXTURE)).toContain(
      "2 sessions were estimated with an older rule set.",
    );
  });
});

describe("explainRegion", () => {
  it("lists the contributors as activities with their share", () => {
    const quads = WEEKLY_LOAD_FIXTURE.regions.find((r) => r.region_id === "quadriceps")!;
    const content = explainRegion(WEEKLY_LOAD_FIXTURE, quads);
    expect(content.subject).toBe("Quadriceps");
    expect(content.activities.map((a) => a.nameRaw)).toEqual([
      "Side-to-side groundstroke drill",
      "Back squat",
      "Point play / practice sets",
    ]);
    expect(content.activities[0]?.factorLines[0]).toBe("Contributed 190 AU (46% of this region)");
    expect(content.assumptions[0]).toBe("By load type: Muscular: 236 AU; Deceleration: 146 AU; Neuromuscular: 30 AU.");
    expect(content.confidence).toBe(0.62);
  });
});
