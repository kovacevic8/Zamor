import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { loadLevel } from "./levels";
import { rankRegions } from "./regionValues";
import { formatCoarsePct, formatShare, formatShareNumber, hasEarlierWeeks, levelLegend, referencePhrase, scaleOf, shareLegend, shareOf } from "./reference";

const reference = (overrides: Partial<{ weeks: number; region: number; region_day: number; whole_body: number }> = {}) => ({
  weeks: 4,
  region: 824,
  region_day: 560,
  whole_body: 1080,
  by_load_type: { rotational: 380 },
  whole_body_by_load_type: {},
  ...overrides,
});

describe("scaleOf: what a region is compared with (docs/DESIGN.md 16.9)", () => {
  it("uses the API's reference: the athlete's highest region of recent weeks", () => {
    expect(scaleOf(WEEKLY_LOAD_FIXTURE.regions, reference())).toEqual({ region: 824, regionDay: 560, wholeBody: 1080, weeks: 4 });
    // Under a load-type filter, that load type's reference.
    expect(scaleOf(WEEKLY_LOAD_FIXTURE.regions, reference(), "rotational").region).toBe(380);
  });

  it("is never below the shown week's own largest values, so a share cannot pass 100%", () => {
    const scale = scaleOf(WEEKLY_LOAD_FIXTURE.regions, reference({ region: 10, region_day: 1, whole_body: 1 }));
    expect(scale.region).toBe(412);
    expect(scale.regionDay).toBe(280);
    expect(scale.wholeBody).toBe(540);
  });

  it("falls back to the week's own largest region when the API sends none (weeks null)", () => {
    expect(scaleOf(WEEKLY_LOAD_FIXTURE.regions, null)).toEqual({ region: 412, regionDay: 280, wholeBody: 540, weeks: null });
    expect(scaleOf([], undefined).region).toBe(0);
  });
});

describe("levels against the reference: the same cut-offs, a different denominator", () => {
  it("a light week no longer reaches the top band", () => {
    const own = rankRegions(WEEKLY_LOAD_FIXTURE.regions);
    expect(own[0]).toMatchObject({ id: "quadriceps", level: "very_high", share: 1, referenceWeeks: null });
    const scaled = rankRegions(WEEKLY_LOAD_FIXTURE.regions, { reference: reference() });
    expect(scaled[0]).toMatchObject({ id: "quadriceps", level: "high", share: 0.5, referenceWeeks: 4 });
    expect(scaled.some((row) => row.level === "very_high")).toBe(false);
    // The order and the values are unchanged.
    expect(scaled.map((row) => [row.id, row.value])).toEqual(own.map((row) => [row.id, row.value]));
    // The band cut-offs themselves are the ones of `loadLevel`.
    for (const row of scaled) expect(row.level).toBe(loadLevel(row.value, 824));
  });
});

describe("shares are coarse and never an AU figure", () => {
  it("rounds to the nearest 5%", () => {
    expect(formatShare(0.62)).toBe("about 60%");
    expect(formatShare(0.625)).toBe("about 65%");
    expect(formatShare(1)).toBe("about 100%");
    expect(formatShare(0.03)).toBe("about 5%");
    expect(formatShare(0.02)).toBe("under 5%");
    expect(formatShare(0)).toBe("0%");
    expect(formatShare(Number.NaN)).toBe("0%");
    expect(formatShareNumber(0.62)).toBe("60%");
    expect(formatShareNumber(0.01)).toBe("<5%");
    expect(formatShareNumber(0)).toBe("0%");
    expect(formatCoarsePct(57.3)).toBe("about 55%");
    expect(formatCoarsePct(null)).toBe("–");
    expect(shareOf(206, 412)).toBe(0.5);
    expect(shareOf(206, 0)).toBe(0);
    expect(shareOf(null, 412)).toBe(0);
  });
});

describe("the legend states the reference plainly", () => {
  it("names how many weeks stand behind it", () => {
    expect(levelLegend(4)).toBe("compared with your highest region in this week or the last 4 weeks");
    expect(levelLegend(2)).toBe("compared with your highest region in this week or the 2 logged weeks of the last 4");
    expect(levelLegend(1)).toBe("compared with your highest region in this week or the 1 logged week of the last 4");
    expect(referencePhrase(4, "single day for any region")).toBe("your highest single day for any region in this week or the last 4 weeks");
    expect(shareLegend(4)).toBe("Each percentage is a share of your highest region in this week or the last 4 weeks, rounded to the nearest 5.");
  });

  it("falls back to within-week wording without an earlier week", () => {
    expect(levelLegend(0)).toBe("relative to your other regions this week");
    expect(levelLegend(null)).toBe("relative to your other regions this week");
    expect(shareLegend(0)).toBe("Each percentage is a share of this week's highest region, rounded to the nearest 5.");
    expect(hasEarlierWeeks(0)).toBe(false);
    expect(hasEarlierWeeks(3)).toBe(true);
  });

  it("stays descriptive: no targets, limits or advice", () => {
    for (const text of [levelLegend(4), levelLegend(1), shareLegend(4), shareLegend(0)]) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/too much|limit|target|threshold|should|safe|maximum/i);
    }
  });
});
