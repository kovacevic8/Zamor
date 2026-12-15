/**
 * The AI load estimator's states in the copy and explanation builders (ADR 0003). The policy
 * ships off: the first block pins that the off-policy fixtures read exactly as before.
 */
import { describe, expect, it } from "vitest";
import {
  AI_CONTRIBUTOR_NAME,
  AI_ESTIMATED_SESSION_FIXTURE,
  AI_HIDDEN_VALUES,
  AI_PENDING_SESSION_FIXTURE,
  AI_PROFILE_REF,
  AI_REASON_CODES,
  AI_REGION_FIXTURE,
  AI_WEEKLY_LOAD_FIXTURE,
  aiNotEstimatedSession,
  aiUnmappedItems,
} from "@/test/aiLoadFixtures";
import { RECOMPUTE_FIXTURE, SESSION_LOAD_EXPLANATION_FIXTURE, WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { BANNED_WORDING } from "@/test/wording";
import { describeRegionBasis, describeSessionBasis, sessionBasisLines, weekActivityCounts, weekAiEstimated } from "./basis";
import { explainRegion, explainSession, explainWeekStat, weekFacts } from "./explain";
import {
  AI_ESTIMATED_NOTE,
  AI_ESTIMATED_SHORT,
  AI_PENDING_SHORT,
  AI_PENDING_TEXT,
  canRequestAiEstimate,
  describeAiSamples,
  describeRecomputeNote,
  describeUnmappedReason,
  describeUnmappedState,
  formatAiEstimatedCount,
} from "./format";
import { isAiRef } from "./kb";

const NOT_ESTIMATED_TEXT: Record<(typeof AI_REASON_CODES)[number], string> = {
  missing_quantity: "Add minutes, sets and reps, or a count so this can be estimated.",
  cannot_estimate: "This could not be placed on the body map from its description.",
  check_failed: "This could not be estimated this time. Recompute tries again later.",
  provider_failed: "This could not be estimated this time. Recompute tries again later.",
  daily_cap: "Today's limit of AI estimates is reached. Recompute tomorrow to request one.",
  not_requested: "No AI estimate has been requested yet. Recompute to request one.",
};

describe("policy off: the fixtures carry the defaults and read as before", () => {
  it("has no AI state anywhere in the off-policy fixtures", () => {
    expect(WEEKLY_LOAD_FIXTURE.unmapped.every((item) => item.ai_state == null && item.ai_reason_code == null)).toBe(true);
    expect(WEEKLY_LOAD_FIXTURE.sessions.every((item) => item.ai_estimated_activities === 0)).toBe(true);
    expect(WEEKLY_LOAD_FIXTURE.regions.flatMap((region) => region.top_contributors).every((item) => item.provenance === "table")).toBe(true);
    expect(SESSION_LOAD_EXPLANATION_FIXTURE.activities.map((item) => item.estimate_state)).toEqual(["table", "table", "not_estimated"]);
    expect(SESSION_LOAD_EXPLANATION_FIXTURE.activities.every((item) => item.ai == null)).toBe(true);
    expect(RECOMPUTE_FIXTURE.ai_estimates_scheduled).toBe(0);
    expect(RECOMPUTE_FIXTURE.ai_estimates_deferred).toBe(0);
  });

  it("keeps today's wording, word for word, when ai_state is null", () => {
    for (const code of ["no_match", "unknown_id", "missing_quantity"] as const) {
      expect(describeUnmappedState({ reason_code: code, reason: "engine text" })).toBe(describeUnmappedReason(code, "engine text"));
      expect(describeUnmappedState({ reason_code: code, reason: "engine text", ai_state: null, ai_reason_code: null })).toBe(describeUnmappedReason(code, "engine text"));
    }
    const content = explainSession(SESSION_LOAD_EXPLANATION_FIXTURE);
    expect(content.activities.every((activity) => !activity.ai && !activity.aiStateText)).toBe(true);
    expect(content.unmapped.every((item) => item.text === undefined)).toBe(true);
    expect(explainWeekStat(WEEKLY_LOAD_FIXTURE, "total").unmapped.every((item) => item.text === undefined)).toBe(true);
    expect(weekFacts(WEEKLY_LOAD_FIXTURE).join(" ")).not.toMatch(/AI/);
    expect(describeRecomputeNote(RECOMPUTE_FIXTURE)).toBeNull();
    expect(weekAiEstimated(WEEKLY_LOAD_FIXTURE.sessions)).toBe(0);
  });
});

describe("describeUnmappedState", () => {
  it("says an estimate is on its way when pending", () => {
    expect(describeUnmappedState({ reason_code: "no_match", ai_state: "pending" })).toBe(AI_PENDING_TEXT);
    expect(AI_PENDING_TEXT).toBe("An AI estimate is on its way. It will appear after you refresh this page.");
  });

  it.each(AI_REASON_CODES)("has one plain sentence for not_estimated / %s", (code) => {
    expect(describeUnmappedState({ reason_code: "no_match", reason: "engine text", ai_state: "not_estimated", ai_reason_code: code })).toBe(NOT_ESTIMATED_TEXT[code]);
  });

  it("falls back to the table reason for a code this build does not know, or none", () => {
    expect(describeUnmappedState({ reason_code: "no_match", ai_state: "not_estimated", ai_reason_code: "something_new" })).toBe(describeUnmappedReason("no_match"));
    expect(describeUnmappedState({ reason_code: "unknown_id", ai_state: "not_estimated", ai_reason_code: null })).toBe(describeUnmappedReason("unknown_id"));
  });

  it("offers Recompute only for the states it can do something about", () => {
    expect(AI_REASON_CODES.filter((code) => canRequestAiEstimate("not_estimated", code))).toEqual(["check_failed", "provider_failed", "daily_cap", "not_requested"]);
    expect(canRequestAiEstimate("pending", null)).toBe(false);
    expect(canRequestAiEstimate(null, null)).toBe(false);
    expect(canRequestAiEstimate(undefined, "not_requested")).toBe(false);
  });
});

describe("describeRecomputeNote", () => {
  it("says how many estimates were requested and how many wait for tomorrow", () => {
    expect(describeRecomputeNote({ ai_estimates_scheduled: 1, ai_estimates_deferred: 0 })).toBe("1 AI estimate was requested. It will appear after you refresh this page.");
    expect(describeRecomputeNote({ ai_estimates_scheduled: 3, ai_estimates_deferred: 0 })).toBe("3 AI estimates were requested. They will appear after you refresh this page.");
    expect(describeRecomputeNote({ ai_estimates_scheduled: 2, ai_estimates_deferred: 1 })).toBe(
      "2 AI estimates were requested. They will appear after you refresh this page. 1 more waits for tomorrow's limit.",
    );
    expect(describeRecomputeNote({ ai_estimates_scheduled: 1, ai_estimates_deferred: 4 })).toBe(
      "1 AI estimate was requested. It will appear after you refresh this page. 4 more wait for tomorrow's limit.",
    );
    expect(describeRecomputeNote({ ai_estimates_scheduled: 0, ai_estimates_deferred: 1 })).toBe("1 AI estimate waits for tomorrow's limit.");
    expect(describeRecomputeNote({ ai_estimates_scheduled: 0, ai_estimates_deferred: 2 })).toBe("2 AI estimates wait for tomorrow's limit.");
  });

  it("is null when nothing was requested, and for an older API without the fields", () => {
    expect(describeRecomputeNote({ ai_estimates_scheduled: 0, ai_estimates_deferred: 0 })).toBeNull();
    expect(describeRecomputeNote({})).toBeNull();
  });
});

describe("explainSession with the AI policy on", () => {
  it("shows an AI-estimated activity with its factors, levels, values, confidence and sample count", () => {
    const content = explainSession(AI_ESTIMATED_SESSION_FIXTURE);
    const footwork = content.activities[2];
    expect(footwork?.nameRaw).toBe("red-ball footwork");
    expect(footwork?.mappedName).toBeNull();
    expect(footwork?.unmappedReason).toBeNull();
    expect(footwork?.aiStateText).toBeNull();
    expect(footwork?.factorLines).toEqual([
      "Amount: 15 minutes",
      "Intensity: Moderate (assumed), x1",
      "Unit scale for this activity: x1",
      "Scaled units: 15",
      "Confidence: 43% (low confidence)",
    ]);
    expect(footwork?.ai).toEqual({
      source: "ai_estimated",
      note: "Estimated by an AI model under written rules and checked by the program.",
      samples: "3 AI answers were compared.",
      levelLines: [
        "Calves, muscular: level 4 of 5, 12 region units, low confidence (45%)",
        "Ankle, impact: level 3 of 5, 9 region units, low confidence (40%)",
      ],
    });
    // The levels replace the plain region totals, so nothing is listed twice.
    expect(footwork?.regionLines).toEqual([]);
    expect(content.unmapped).toEqual([]);
    expect(content.facts).toContain("1 estimated by AI: 1 of 3 activities");
    // The backend's formula text, with its sentence about AI-estimated activities, is passed through.
    expect(content.formulaRaw).toBe(AI_ESTIMATED_SESSION_FIXTURE.formula);
    // The table rows are untouched.
    expect(content.activities[0]).toEqual({ ...explainSession(SESSION_LOAD_EXPLANATION_FIXTURE).activities[0] });
  });

  it("never carries the model id, versions or profile reference into the content", () => {
    const text = JSON.stringify(explainSession(AI_ESTIMATED_SESSION_FIXTURE));
    // The formula is the backend's own text; everything else is built here.
    for (const hidden of AI_HIDDEN_VALUES) expect(text).not.toContain(hidden);
    expect(text).not.toMatch(/anchor|agreement|analogy/);
  });

  it("says a pending estimate is on its way, in the activity and in the not-included list", () => {
    const content = explainSession(AI_PENDING_SESSION_FIXTURE);
    expect(content.activities[2]?.aiStateText).toBe(AI_PENDING_TEXT);
    expect(content.activities[2]?.ai).toBeNull();
    expect(content.activities[2]?.factorLines).toEqual([]);
    expect(content.unmapped).toEqual([
      { name: "red-ball footwork", reason: "no confident knowledge-base match", reasonCode: "no_match", text: AI_PENDING_TEXT },
    ]);
  });

  it.each(AI_REASON_CODES)("gives the plain reason for not_estimated / %s", (code) => {
    const content = explainSession(aiNotEstimatedSession(code));
    expect(content.activities[2]?.aiStateText).toBe(NOT_ESTIMATED_TEXT[code]);
    expect(content.unmapped[0]?.text).toBe(NOT_ESTIMATED_TEXT[code]);
  });

  it("reads the estimator's own reason from the row when the unmapped entry is missing", () => {
    const session = aiNotEstimatedSession("daily_cap");
    const content = explainSession({ ...session, estimate: { ...session.estimate, regional: { ...session.estimate.regional, unmapped: [] } } });
    expect(content.activities[2]?.aiStateText).toBe(NOT_ESTIMATED_TEXT.daily_cap);
  });

  it("singular sample count", () => {
    expect(describeAiSamples(1)).toBe("1 AI answer was checked.");
    expect(describeAiSamples(5)).toBe("5 AI answers were compared.");
  });
});

describe("weekly explanation and AI contributors", () => {
  it("uses the same wording by ai_state / ai_reason_code in the week's not-included list", () => {
    const pending = explainWeekStat({ ...WEEKLY_LOAD_FIXTURE, unmapped: aiUnmappedItems("pending") }, "total");
    expect(pending.unmapped[0]?.text).toBe(AI_PENDING_TEXT);
    for (const code of AI_REASON_CODES) {
      const content = explainWeekStat({ ...WEEKLY_LOAD_FIXTURE, unmapped: aiUnmappedItems("not_estimated", code) }, "total");
      expect(content.unmapped[0]?.text).toBe(NOT_ESTIMATED_TEXT[code]);
    }
  });

  it("counts AI-estimated activities in the week's facts and per session", () => {
    expect(weekFacts(AI_WEEKLY_LOAD_FIXTURE)).toContain("1 activity estimated by AI");
    expect(weekFacts(AI_WEEKLY_LOAD_FIXTURE).join(" ")).not.toMatch(/not matched/);
    const sessions = explainWeekStat(AI_WEEKLY_LOAD_FIXTURE, "total").sessions;
    expect(sessions.map((item) => item.aiEstimated)).toEqual([0, 1, 0]);
    expect(sessions.map((item) => item.source)).toEqual(["Reported by you", "Reported by you", "Reported by you"]);
  });

  it("shows an AI contributor under the backend's name and never resolves its id", () => {
    const content = explainRegion(AI_WEEKLY_LOAD_FIXTURE, AI_REGION_FIXTURE);
    const ai = content.activities[0];
    expect(ai?.nameRaw).toBe(AI_CONTRIBUTOR_NAME);
    expect(ai?.mappedName).toBe(AI_CONTRIBUTOR_NAME);
    expect(ai?.factorLines[0]).toBe(AI_ESTIMATED_NOTE);
    expect(ai?.factorLines.join(" ")).not.toContain("0123456789abcdef");
    // A table contributor has no such line.
    expect(content.activities[1]?.factorLines.join(" ")).not.toMatch(/AI/);
  });

  it("isAiRef recognises only the opaque prefix", () => {
    expect(isAiRef(AI_PROFILE_REF)).toBe(true);
    expect(isAiRef("tennis_serve_practice")).toBe(false);
    expect(isAiRef("air_squat")).toBe(false);
    expect(isAiRef(null)).toBe(false);
    expect(isAiRef(undefined)).toBe(false);
  });
});

describe("counts with AI-estimated activities keep the arithmetic honest", () => {
  it("names the three groups, and they add up to the total", () => {
    expect(describeRegionBasis(2, 4, 1)).toBe("From expert-set weights and AI estimates · 2 of 4 activities matched from the table, 1 estimated by AI, 1 not estimated");
    expect(describeRegionBasis(2, 3, 1)).toBe("From expert-set weights and AI estimates · 2 of 3 activities matched from the table, 1 estimated by AI");
    expect(describeRegionBasis(0, 1, 1)).toBe("From expert-set weights and AI estimates · 0 of 1 activity matched from the table, 1 estimated by AI");
    expect(describeRegionBasis(null, null, 2)).toBe("From expert-set weights and AI estimates");
    // No AI estimates: exactly as before.
    expect(describeRegionBasis(3, 4, 0)).toBe(describeRegionBasis(3, 4));
    expect(describeRegionBasis(3, 4, null)).toBe("From expert-set weights · 3 of 4 activities matched");
  });

  it("adds the week's AI-estimated activities to the total, never to matched", () => {
    const sessions = [
      { matched_activities: 2, unmapped: 1, ai_estimated_activities: 1 },
      { matched_activities: 1, unmapped: 0, ai_estimated_activities: 2 },
    ];
    expect(weekActivityCounts(sessions)).toEqual({ matched: 3, total: 7 });
    expect(weekAiEstimated(sessions)).toBe(3);
    expect(weekActivityCounts(AI_WEEKLY_LOAD_FIXTURE.sessions)).toEqual({ matched: 9, total: 10 });
    expect(weekAiEstimated(AI_WEEKLY_LOAD_FIXTURE.sessions)).toBe(1);
  });

  it("does not call an AI-estimated activity 'not recognised' in the session basis", () => {
    const activities = [
      { canonical_id: "tennis_serve_practice", assumptions: [] },
      { canonical_id: null, assumptions: [] },
      { canonical_id: null, assumptions: [] },
    ];
    const input = { duration_min: 90, session_rpe: 7, source: "reported" as const, activities };
    const one = describeSessionBasis({ ...input, aiEstimated: 1 });
    expect(one.estimatedByAi).toBe("Estimated by AI: 1 of 3 activities.");
    expect(one.unrecognised).toBe("Not recognised: 1 of 3 activities.");
    expect(sessionBasisLines(one)).toEqual(["Stated: duration, effort rating.", "Estimated by AI: 1 of 3 activities.", "Not recognised: 1 of 3 activities."]);
    const both = describeSessionBasis({ ...input, aiEstimated: 2 });
    expect(both.unrecognised).toBeNull();
    expect(both.estimatedByAi).toBe("Estimated by AI: 2 of 3 activities.");
    // Never more than the activities without a match, and nothing with 0.
    expect(describeSessionBasis({ ...input, aiEstimated: 9 }).estimatedByAi).toBe("Estimated by AI: 2 of 3 activities.");
    expect(describeSessionBasis({ ...input, aiEstimated: 0 })).toEqual(describeSessionBasis(input));
    expect("estimatedByAi" in describeSessionBasis(input)).toBe(false);
  });
});

describe("AI copy", () => {
  const strings = [
    AI_ESTIMATED_NOTE,
    AI_ESTIMATED_SHORT,
    AI_PENDING_TEXT,
    AI_PENDING_SHORT,
    formatAiEstimatedCount(2),
    describeAiSamples(1),
    describeAiSamples(3),
    describeRegionBasis(2, 4, 1),
    ...Object.values(NOT_ESTIMATED_TEXT),
    describeRecomputeNote({ ai_estimates_scheduled: 2, ai_estimates_deferred: 3 }) ?? "",
    describeRecomputeNote({ ai_estimates_scheduled: 0, ai_estimates_deferred: 1 }) ?? "",
    ...(explainSession(AI_ESTIMATED_SESSION_FIXTURE).activities[2]?.ai?.levelLines ?? []),
  ];

  it("uses plain words: no banned wording, no forecast, no dashes as punctuation", () => {
    expect(strings.length).toBeGreaterThan(15);
    for (const text of strings) {
      expect(text.length, text).toBeGreaterThan(0);
      expect(text, text).not.toMatch(BANNED_WORDING);
      expect(text, text).not.toMatch(/predict|forecast|accurate|precise/i);
      expect(text, text).not.toMatch(/[–—]/);
    }
  });

  it("says 'estimated', never a measurement", () => {
    expect(AI_ESTIMATED_NOTE).toMatch(/^Estimated by an AI model/);
    expect(AI_ESTIMATED_NOTE).not.toMatch(/measured|exact/i);
  });
});
