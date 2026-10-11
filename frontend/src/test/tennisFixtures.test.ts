import { describe, expect, it } from "vitest";
import { isValidScore } from "@/lib/tennis/matchForm";
import { SERVES_FIXTURE, SHOULDER_SIDE_SPLIT_FIXTURE, WEEKLY_LOAD_FIXTURE } from "./loadFixtures";
import { OCTOBER_BRIEF, SEPTEMBER_DETAIL, seededEquipment } from "./tennisFixtures";

/** The Phase 4 fixtures keep the invariants of docs/LOAD_MODEL.md sections 8-9 and docs/API.md. */
describe("Phase 4 fixtures", () => {
  it("serves: by_day sums to the total, seven days aligned with the week", () => {
    expect(SERVES_FIXTURE.by_day.reduce((sum, day) => sum + day.total, 0)).toBe(SERVES_FIXTURE.total);
    expect(SERVES_FIXTURE.by_day.map((day) => day.date)).toEqual(WEEKLY_LOAD_FIXTURE.days.map((day) => day.date));
    expect(SERVES_FIXTURE.unit).toBe("serves");
  });

  it("side split: dominant + non-dominant + unsplit = the region total, pct from the split part", () => {
    const shoulder = WEEKLY_LOAD_FIXTURE.regions.find((region) => region.region_id === "shoulder");
    const split = SHOULDER_SIDE_SPLIT_FIXTURE;
    expect(shoulder?.side_split).toEqual(split);
    expect(split.dominant + split.non_dominant + split.unsplit).toBeCloseTo(shoulder?.total ?? -1);
    expect((split.dominant / (split.dominant + split.non_dominant)) * 100).toBeCloseTo(split.dominant_pct);
    expect(WEEKLY_LOAD_FIXTURE.regions.filter((region) => region.side_split).map((region) => region.region_id)).toEqual(["shoulder"]);
  });

  it("matches have valid scores (or none), w/o only with walkover", () => {
    for (const match of SEPTEMBER_DETAIL.matches) {
      if (match.score !== null) {
        expect(isValidScore(match.score), match.score).toBe(true);
        expect(match.score === "w/o").toBe(match.result === "walkover");
      }
    }
    const counts = SEPTEMBER_DETAIL.matches.reduce<Record<string, number>>((acc, match) => ({ ...acc, [match.result]: (acc[match.result] ?? 0) + 1 }), {});
    expect(OCTOBER_BRIEF.previous_tournament?.result_summary).toMatchObject(counts);
    expect(OCTOBER_BRIEF.previous_tournament?.matches).toBe(SEPTEMBER_DETAIL.matches.length);
  });

  it("equipment: inactive items and items without a reset event have no usage count", () => {
    for (const item of seededEquipment()) {
      const hasReset = item.events.some((event) => event.kind !== "retired");
      expect(item.usage_minutes_since_last_event === null).toBe(!item.active || !hasReset);
    }
  });
});
