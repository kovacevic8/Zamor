import { describe, expect, it } from "vitest";
import { LEVEL_LEGEND_TEXT, LOAD_LEVELS, LOAD_LEVEL_FILL, LOAD_LEVEL_LABELS, loadLevel } from "./levels";

describe("loadLevel", () => {
  it("is relative to the largest value: very high >= 75%, high >= 50%, moderate >= 25%, low > 0, rest = 0", () => {
    expect(loadLevel(1000, 1000)).toBe("very_high");
    expect(loadLevel(750, 1000)).toBe("very_high");
    expect(loadLevel(749, 1000)).toBe("high");
    expect(loadLevel(500, 1000)).toBe("high");
    expect(loadLevel(499, 1000)).toBe("moderate");
    expect(loadLevel(250, 1000)).toBe("moderate");
    expect(loadLevel(249, 1000)).toBe("low");
    expect(loadLevel(1, 1000)).toBe("low");
    expect(loadLevel(0, 1000)).toBe("rest");
  });

  it("treats missing values and an empty period as rest", () => {
    expect(loadLevel(null, 1000)).toBe("rest");
    expect(loadLevel(undefined, 1000)).toBe("rest");
    expect(loadLevel(Number.NaN, 1000)).toBe("rest");
    expect(loadLevel(10, 0)).toBe("rest");
  });

  it("has a word, a token and a legend for every level, in ordinal order", () => {
    expect(LOAD_LEVELS).toEqual(["rest", "low", "moderate", "high", "very_high"]);
    expect(LOAD_LEVELS.map((level) => LOAD_LEVEL_LABELS[level])).toEqual(["Rest", "Low", "Moderate", "High", "Very high"]);
    expect(LOAD_LEVELS.map((level) => LOAD_LEVEL_FILL[level])).toEqual([
      "var(--load-rest)",
      "var(--load-low)",
      "var(--load-moderate)",
      "var(--load-high)",
      "var(--load-very-high)",
    ]);
    expect(LEVEL_LEGEND_TEXT).toBe("relative to your other regions this week");
  });
});
