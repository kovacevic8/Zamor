import { describe, expect, it } from "vitest";
import { formatCount, formatTodayLabel } from "./format";

describe("formatTodayLabel", () => {
  it("formats the Today eyebrow for the device locale (pinned to en-GB in tests)", () => {
    expect(formatTodayLabel(new Date(2026, 9, 9))).toBe("Friday 9 Oct");
    expect(formatTodayLabel(new Date(2026, 9, 9), "en-US")).toBe("Friday, Oct 9");
  });
});

describe("formatCount", () => {
  it("reads the API's generic unit as (count), keeps real units and drops an empty one", () => {
    expect(formatCount(40, "count")).toBe("40 (count)");
    expect(formatCount(40, "Count ")).toBe("40 (count)");
    expect(formatCount(40, "serves")).toBe("40 serves");
    expect(formatCount(40, null)).toBe("40");
    expect(formatCount(40, "  ")).toBe("40");
  });
});
