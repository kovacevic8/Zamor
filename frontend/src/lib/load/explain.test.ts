import { describe, expect, it } from "vitest";
import type { ActivityFactors } from "@/lib/api/types";
import { SESSION_LOAD_EXPLANATION_FIXTURE, STALE_WEEKLY_LOAD_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import {
  WEEK_CONFIDENCE_LABEL,
  WEEK_STAT_SUBJECTS,
  describeFactors,
  explainRegion,
  explainSession,
  explainSessions,
  explainWeekStat,
  regionTotals,
  weekFacts,
} from "./explain";

describe("explainSession", () => {
  it("lists every activity with plain-words factors, assumptions and versions", () => {
    const content = explainSession(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(content.kbVersion).toBe("0.1.0");
    expect(content.engineVersion).toBe("0.2.4");
    expect(content.confidence).toBe(0.66);
    // One short rule line; the method in full is on the Science page.
    expect(content.rule).toBe("Session load = minutes × session RPE (0–10).");
    expect(content.scienceAnchor).toBe("session-load");
    // A session with a load and a current estimate has nothing to add.
    expect(content.facts).toEqual([]);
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
    expect(sideToSide?.regionLines[0]).toBe("Quadriceps: 61 region units");
    expect(sideToSide?.regionLines).toContain("Whole body (systemic): 54 region units");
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
    expect(content.facts).toEqual(["No session load: duration or effort rating missing", "Worked out with an older rule set"]);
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
    // Engine 0.8.0: strength entries are counted in sets.
    expect(
      describeFactors({
        activity_index: 1,
        canonical_id: "back_squat",
        base_unit: "sets",
        base_units: 4,
        intensity: "high",
        intensity_defaulted: false,
        intensity_multiplier: 1.3,
        unit_scale: 1,
        mapping_confidence: "high",
        mapping_factor: 0.9,
        scaled_units: 5.2,
        confidence: 0.81,
      })[0],
    ).toBe("Amount: 4 sets");
  });
});

describe("explainWeekStat", () => {
  it("names the stat, gives the rule in one line and the week's facts", () => {
    const total = explainWeekStat(WEEKLY_LOAD_FIXTURE, "total");
    expect(total.subject).toBe("Weekly total");
    expect(total.rule).toBe("Weekly total = every session load in the week, added up.");
    expect(total.scienceAnchor).toBe("session-load");
    expect(total.facts[0]).toBe("3 of 7 days logged");
    expect(total.facts.some((line) => line.startsWith("By sport: Tennis: 990 AU (73%)"))).toBe(true);
    expect(total.facts).toContain("1 activity not matched");
    // Facts are short lines of counts: no sentence about the method (that is on the Science page).
    for (const line of total.facts) expect(line).not.toMatch(/count as 0|expert estimates|\.$/);
    expect(total.kbVersion).toBe("0.1.0");
    expect(total.engineVersion).toBe("0.2.4");
    expect(total.formulaRaw).toBeNull();
    expect(total.unmapped[0]?.reasonCode).toBe("no_match");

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
    ).toBe("Filled in by AI");

    // Monotony and strain are no longer explained on screens (2026-12-02); the weekly sheet
    // says what its confidence describes.
    expect(Object.keys(WEEK_STAT_SUBJECTS)).toEqual(["total", "ewma_7", "ewma_28"]);
    expect(total.confidenceLabel).toBe(WEEK_CONFIDENCE_LABEL);

    const ewma7 = explainWeekStat(WEEKLY_LOAD_FIXTURE, "ewma_7");
    expect(ewma7.subject).toBe("Rolling daily average (7 days)");
    expect(ewma7.summary).toBe("Your average daily load over about the last 7 days.");
    expect(ewma7.scienceAnchor).toBe("trends");
    const ewma = explainWeekStat(WEEKLY_LOAD_FIXTURE, "ewma_28");
    expect(ewma.subject).toBe("Rolling daily average (28 days)");
    expect(ewma.summary).toBe("Your average daily load over about the last 28 days.");
    expect(ewma.rule).toBe("A running daily average; recent days count more.");
  });

  it("mentions stale estimates when there are any", () => {
    expect(weekFacts(STALE_WEEKLY_LOAD_FIXTURE)).toContain("2 sessions on an older rule set");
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
    expect(content.activities[0]?.factorLines[0]).toBe("Contributed 190 region units (46% of this region)");
    // No load-type split since the medical-biomechanics review (4.2, 2026-12-04): the week's facts only.
    expect(content.facts).toEqual(weekFacts(WEEKLY_LOAD_FIXTURE));
    expect(content.facts.join(" ")).not.toMatch(/load type|Muscular|Deceleration/);
    expect(content.scienceAnchor).toBe("body-regions");
    expect(content.confidence).toBe(0.62);
  });
});
