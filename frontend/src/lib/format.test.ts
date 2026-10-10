import { describe, expect, it } from "vitest";
import { formatTodayLabel } from "./format";

describe("formatTodayLabel", () => {
  it("formats the Today eyebrow for the device locale (pinned to en-GB in tests)", () => {
    expect(formatTodayLabel(new Date(2026, 9, 9))).toBe("Friday 9 Oct");
    expect(formatTodayLabel(new Date(2026, 9, 9), "en-US")).toBe("Friday, Oct 9");
  });
});
