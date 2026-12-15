import { describe, expect, it } from "vitest";
import { valueAxis } from "./axis";

describe("valueAxis", () => {
  it("gives round ticks from 0 to a top at or above the largest value", () => {
    expect(valueAxis(640)).toEqual({ top: 750, ticks: [0, 250, 500, 750] });
    expect(valueAxis(360)).toEqual({ top: 400, ticks: [0, 200, 400] });
    expect(valueAxis(1000)).toEqual({ top: 1000, ticks: [0, 500, 1000] });
    expect(valueAxis(90)).toEqual({ top: 100, ticks: [0, 50, 100] });
  });

  it("keeps every tick a whole number and the top never below the largest value", () => {
    for (const max of [1, 2, 3, 7, 13, 99, 101, 455, 999, 1234, 4321]) {
      const axis = valueAxis(max)!;
      expect(axis.top).toBeGreaterThanOrEqual(max);
      expect(axis.ticks[0]).toBe(0);
      expect(axis.ticks.at(-1)).toBe(axis.top);
      expect(axis.ticks.every(Number.isInteger)).toBe(true);
      expect(new Set(axis.ticks).size).toBe(axis.ticks.length);
      expect(axis.ticks.length).toBeLessThanOrEqual(6);
    }
  });

  it("has nothing to draw for an empty week", () => {
    expect(valueAxis(0)).toBeNull();
    expect(valueAxis(-5)).toBeNull();
    expect(valueAxis(Number.NaN)).toBeNull();
  });
});
