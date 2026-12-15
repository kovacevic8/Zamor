import { describe, expect, it } from "vitest";
import type { SiteFact, WeeklySummary } from "@/lib/api/types";
import { WEEKLY_LOAD_FIXTURE } from "@/test/loadFixtures";
import { withoutFields } from "@/test/muscleGroups";
import { BANNED_WORDING } from "@/test/wording";
import {
  LAST_WEEK_NOT_LOGGED,
  SITES_CAPTION,
  SITES_EMPTY,
  SITES_HEADING,
  SITE_BASIS_WORDS,
  describeSiteFact,
  formatSiteLastWeek,
  formatSiteNumber,
  formatSiteValue,
  weekSites,
} from "./sites";

const LOCALE = "en-GB";

function fact(overrides: Partial<SiteFact> = {}): SiteFact {
  return { key: "serves_counted", label: "Serves counted", value: 190, unit: "serves", basis: "stated", previous_week_value: 150, ...overrides };
}

describe("weekSites", () => {
  it("returns the week's sites as the API sent them", () => {
    const sites = weekSites(WEEKLY_LOAD_FIXTURE);
    expect(sites.map((site) => site.id)).toEqual(["shoulder_elbow", "wrist", "knee"]);
    expect(sites).toEqual(WEEKLY_LOAD_FIXTURE.sites);
  });

  it("is empty for a shared view, an older backend or no week, and leaves out a site with no facts", () => {
    const older = withoutFields(WEEKLY_LOAD_FIXTURE, "sites");
    expect(weekSites({ sites: [] })).toEqual([]);
    expect(weekSites(older)).toEqual([]);
    expect(weekSites({ sites: null } as unknown as WeeklySummary)).toEqual([]);
    expect(weekSites(null)).toEqual([]);
    expect(weekSites(undefined)).toEqual([]);
    const some = weekSites({ sites: [{ id: "ankle", name: "Ankle", facts: [] }, ...(WEEKLY_LOAD_FIXTURE.sites ?? []).slice(0, 1)] });
    expect(some.map((site) => site.id)).toEqual(["shoulder_elbow"]);
  });
});

describe("formatSiteNumber", () => {
  it("prints a count with its unit, whole numbers only", () => {
    expect(formatSiteNumber(190, "serves", LOCALE)).toBe("190 serves");
    expect(formatSiteNumber(1250, "serves", LOCALE)).toBe("1,250 serves");
    expect(formatSiteNumber(45, "min", LOCALE)).toBe("45 min");
    expect(formatSiteNumber(44.6, "min", LOCALE)).toBe("45 min");
    expect(formatSiteNumber(4, "sets", LOCALE)).toBe("4 sets");
    expect(formatSiteNumber(0, "sets", LOCALE)).toBe("0 sets");
  });

  it("uses the singular for one set and one serve", () => {
    expect(formatSiteNumber(1, "sets", LOCALE)).toBe("1 set");
    expect(formatSiteNumber(1, "serves", LOCALE)).toBe("1 serve");
    expect(formatSiteNumber(2, "serves", LOCALE)).toBe("2 serves");
  });

  it("prints metres under a kilometre and kilometres from there, to one decimal", () => {
    expect(formatSiteNumber(800, "m", LOCALE)).toBe("800 m");
    expect(formatSiteNumber(999, "m", LOCALE)).toBe("999 m");
    expect(formatSiteNumber(1000, "m", LOCALE)).toBe("1 km");
    expect(formatSiteNumber(5200, "m", LOCALE)).toBe("5.2 km");
    expect(formatSiteNumber(12_340, "m", LOCALE)).toBe("12.3 km");
  });

  it("prints the number alone without a unit", () => {
    expect(formatSiteNumber(3, null, LOCALE)).toBe("3");
    expect(formatSiteNumber(3, undefined, LOCALE)).toBe("3");
    expect(formatSiteNumber(3, "", LOCALE)).toBe("3");
  });
});

describe("formatSiteValue and formatSiteLastWeek", () => {
  it("says 'about' before an estimated count, this week and last week, and never before a stated or logged one", () => {
    const estimated = fact({ key: "match_serves_estimated", value: 120, basis: "estimated", previous_week_value: 90 });
    expect(formatSiteValue(estimated, LOCALE)).toBe("about 120 serves");
    expect(formatSiteLastWeek(estimated, LOCALE)).toBe("last week about 90 serves");
    expect(formatSiteValue(fact(), LOCALE)).toBe("190 serves");
    expect(formatSiteLastWeek(fact(), LOCALE)).toBe("last week 150 serves");
    const logged = fact({ value: 150, unit: "min", basis: "logged", previous_week_value: 120 });
    expect(formatSiteValue(logged, LOCALE)).toBe("150 min");
    expect(formatSiteLastWeek(logged, LOCALE)).toBe("last week 120 min");
  });

  it("tells a last week of zero from a last week that was not logged", () => {
    expect(formatSiteLastWeek(fact({ unit: "min", previous_week_value: 0 }), LOCALE)).toBe("last week 0 min");
    expect(formatSiteLastWeek(fact({ previous_week_value: null }), LOCALE)).toBe(LAST_WEEK_NOT_LOGGED);
    expect(formatSiteLastWeek(fact({ previous_week_value: undefined }), LOCALE)).toBe("last week not logged");
  });

  it("prints a profile answer in words, with no last week", () => {
    expect(formatSiteValue(fact({ value: "two_handed", unit: null }), LOCALE)).toBe("Two-handed");
    expect(formatSiteValue(fact({ value: "one_handed", unit: null }), LOCALE)).toBe("One-handed");
    expect(formatSiteValue(fact({ value: "right", unit: null }), LOCALE)).toBe("Right");
    expect(formatSiteValue(fact({ value: "left", unit: null }), LOCALE)).toBe("Left");
    // An id this build does not know: readable, never the raw id with underscores.
    expect(formatSiteValue(fact({ value: "semi_western_grip", unit: null }), LOCALE)).toBe("semi western grip");
    expect(formatSiteLastWeek(fact({ value: "two_handed", unit: null, previous_week_value: null }), LOCALE)).toBeNull();
    // Never "about" on an answer, even if the basis says estimated.
    expect(formatSiteValue(fact({ value: "right", unit: null, basis: "estimated" }), LOCALE)).toBe("Right");
  });
});

describe("describeSiteFact", () => {
  it("reads label, value, where it comes from, then last week", () => {
    expect(describeSiteFact(fact(), LOCALE)).toBe("Serves counted: 190 serves (you stated) · last week 150 serves");
    expect(describeSiteFact(fact({ label: "Match serves estimated from sets", value: 120, basis: "estimated", previous_week_value: 90 }), LOCALE)).toBe(
      "Match serves estimated from sets: about 120 serves (estimated) · last week about 90 serves",
    );
    expect(describeSiteFact(fact({ label: "Running distance", value: 5200, unit: "m", basis: "logged", previous_week_value: null }), LOCALE)).toBe(
      "Running distance: 5.2 km (from your log) · last week not logged",
    );
    expect(describeSiteFact(fact({ label: "Backhand", value: "two_handed", unit: null, previous_week_value: null }), LOCALE)).toBe("Backhand: Two-handed (you stated)");
  });

  it("never carries a level, a share or a comparison word for any fixture fact", () => {
    for (const site of weekSites(WEEKLY_LOAD_FIXTURE)) {
      for (const item of site.facts) {
        const text = describeSiteFact(item, LOCALE);
        expect(text).not.toMatch(/%/);
        expect(text).not.toMatch(/\b(low|moderate|high|very high|more|less|above|below|up|down)\b/i);
        expect(text).not.toMatch(/\bAU\b/);
        expect(text).not.toMatch(BANNED_WORDING);
        expect(text).toContain(`(${SITE_BASIS_WORDS[item.basis]})`);
      }
    }
  });
});

describe("sites copy", () => {
  it("names the layer and says it is counts, not an estimate", () => {
    expect(SITES_HEADING).toBe("Joints, tendons and bone");
    expect(SITES_CAPTION).toBe("What you logged, as counts. Not an estimate, and no level.");
    expect(SITE_BASIS_WORDS).toEqual({ stated: "you stated", estimated: "estimated", logged: "from your log" });
    for (const text of [SITES_HEADING, SITES_CAPTION, SITES_EMPTY, LAST_WEEK_NOT_LOGGED, ...Object.values(SITE_BASIS_WORDS)]) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/%/);
    }
  });
});
