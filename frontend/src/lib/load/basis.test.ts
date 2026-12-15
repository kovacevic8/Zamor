import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import { EXPERT_WEIGHTS_BASIS, describeRegionBasis, describeSessionBasis, sessionBasisLines, weekActivityCounts } from "./basis";

const matched = { canonical_id: "tennis_groundstroke_rally", assumptions: [] };

describe("describeSessionBasis: what was stated versus assumed (docs/DESIGN.md 16.10)", () => {
  it("names the inputs of the session load that are there and those that are not", () => {
    const full = describeSessionBasis({ duration_min: 60, session_rpe: 6, source: "reported", activities: [matched] });
    expect(sessionBasisLines(full)).toEqual(["Stated: duration, effort rating."]);
    const noRpe = describeSessionBasis({ duration_min: 60, session_rpe: null, source: "reported", activities: [matched] });
    expect(sessionBasisLines(noRpe)).toEqual(["Stated: duration.", "Not given: effort rating."]);
    const neither = describeSessionBasis({ duration_min: null, session_rpe: undefined, source: "reported", activities: [matched] });
    expect(sessionBasisLines(neither)).toEqual(["Not given: duration, effort rating."]);
  });

  it("counts the parser's own assumptions and the activities that are not recognised", () => {
    const basis = describeSessionBasis({
      duration_min: 90,
      session_rpe: 7,
      source: "reported",
      activities: [
        { canonical_id: "tennis_serve_practice", assumptions: ["Assumed moderate intensity.", "Split the time evenly."] },
        { canonical_id: null, assumptions: [] },
        { canonical_id: "back_squat", assumptions: null },
      ],
    });
    expect(basis.assumed).toBe("Assumed: 2 details, listed with the activities.");
    expect(basis.unrecognised).toBe("Not recognised: 1 of 3 activities.");
    const one = describeSessionBasis({ duration_min: 45, session_rpe: 5, source: "reported", activities: [{ canonical_id: null, assumptions: ["x"] }] });
    expect(one.assumed).toBe("Assumed: 1 detail, listed with the activity.");
    expect(one.unrecognised).toBe("Not recognised: 1 of 1 activity.");
  });

  it("says 'Stated' only of what the athlete reported", () => {
    const wearable = describeSessionBasis({ duration_min: 45, session_rpe: 6, source: "wearable", activities: [matched] });
    expect(wearable.stated).toBe("Logged: duration, effort rating.");
  });

  it("invents nothing: no line without data behind it", () => {
    expect(describeSessionBasis({ duration_min: 60, session_rpe: 6, source: "reported", activities: [matched] })).toEqual({
      stated: "Stated: duration, effort rating.",
      missing: null,
      assumed: null,
      unrecognised: null,
    });
  });
});

describe("describeRegionBasis and weekActivityCounts", () => {
  it("says how many activities stand behind the region estimates", () => {
    expect(describeRegionBasis(3, 4)).toBe("From expert-set weights · 3 of 4 activities matched");
    expect(describeRegionBasis(1, 1)).toBe("From expert-set weights · 1 of 1 activity matched");
    expect(describeRegionBasis(0, 2)).toBe("From expert-set weights · 0 of 2 activities matched");
  });

  it("leaves the count out when it is not known, rather than guessing", () => {
    expect(describeRegionBasis(null, null)).toBe(EXPERT_WEIGHTS_BASIS);
    expect(describeRegionBasis(undefined, 3)).toBe(EXPERT_WEIGHTS_BASIS);
    expect(describeRegionBasis(0, 0)).toBe(EXPERT_WEIGHTS_BASIS);
  });

  it("adds a week's sessions up, and is null when any session cannot say", () => {
    expect(weekActivityCounts([{ matched_activities: 2, unmapped: 1 }, { matched_activities: 1, unmapped: 0 }])).toEqual({ matched: 3, total: 4 });
    expect(weekActivityCounts([])).toEqual({ matched: 0, total: 0 });
    expect(weekActivityCounts([{ matched_activities: 2, unmapped: 1 }, { matched_activities: null, unmapped: 0 }])).toBeNull();
    expect(weekActivityCounts([{ unmapped: 0 }])).toBeNull();
  });
});

describe("basis copy", () => {
  it("carries no banned wording and no confidence word", () => {
    for (const text of [EXPERT_WEIGHTS_BASIS, describeRegionBasis(3, 4)]) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/confidence|accurate|precise/i);
    }
  });
});
