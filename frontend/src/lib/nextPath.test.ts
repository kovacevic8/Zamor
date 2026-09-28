import { describe, expect, it } from "vitest";
import { safeNextPath } from "./nextPath";

describe("safeNextPath", () => {
  it("keeps same-origin paths", () => {
    expect(safeNextPath("/history")).toBe("/history");
    expect(safeNextPath("/sessions/abc?tab=1")).toBe("/sessions/abc?tab=1");
  });

  it("falls back to /today for anything that could leave the origin or loop", () => {
    expect(safeNextPath(null)).toBe("/today");
    expect(safeNextPath("")).toBe("/today");
    expect(safeNextPath("https://evil.example")).toBe("/today");
    expect(safeNextPath("//evil.example")).toBe("/today");
    expect(safeNextPath("/\\evil.example")).toBe("/today");
    expect(safeNextPath("/login")).toBe("/today");
    expect(safeNextPath("/signup?x=1")).toBe("/today");
  });
});
