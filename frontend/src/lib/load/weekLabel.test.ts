import { describe, expect, it } from "vitest";
import { regionHref, THIS_WEEK_LABEL, weekAsideLabel } from "./weekLabel";
import { trendsPathFor } from "./weekRedirect";

describe("weekAsideLabel", () => {
  it("says This week for the current week and the range otherwise", () => {
    const now = new Date(2026, 9, 9); // Fri 9 Oct 2026
    expect(weekAsideLabel("2026-10-05", now)).toBe(THIS_WEEK_LABEL);
    expect(weekAsideLabel("2026-10-12", now)).toBe("Mon 12 Oct – Sun 18 Oct 2026");
  });
});

describe("regionHref", () => {
  it("links to the region detail for the shown week", () => {
    expect(regionHref("2026-10-05", "shoulder")).toBe("/body?start=2026-10-05&region=shoulder");
    expect(regionHref(null, "shoulder")).toBe("/body?region=shoulder");
  });
});

describe("trendsPathFor (the old /week route)", () => {
  it("keeps a valid ?start= and drops anything else", () => {
    expect(trendsPathFor("2026-10-05")).toBe("/trends?start=2026-10-05");
    expect(trendsPathFor(["2026-10-05", "x"])).toBe("/trends?start=2026-10-05");
    expect(trendsPathFor("not-a-date")).toBe("/trends");
    expect(trendsPathFor(undefined)).toBe("/trends");
  });
});
