import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import { ageOn, isMinorOn } from "./age";
import * as copy from "./copy";

describe("sharing copy", () => {
  it("says how many people, only in words", () => {
    expect(copy.sharedWithLabel(1)).toBe("Shared with 1 person");
    expect(copy.sharedWithLabel(2)).toBe("Shared with 2 people");
  });

  it("names the five statuses, with needs review over a live grant and who revoked", () => {
    const base = { needs_review: false, revoked_by: null } as const;
    expect(copy.grantStatusText({ ...base, status: "active" })).toBe("Active");
    expect(copy.grantStatusText({ ...base, status: "pending_guardian" })).toBe("Waiting for guardian approval");
    expect(copy.grantStatusText({ ...base, status: "active", needs_review: true })).toBe("Needs review");
    expect(copy.grantStatusText({ ...base, status: "expired", needs_review: true })).toBe("Expired");
    expect(copy.grantStatusText({ ...base, status: "revoked" })).toBe("Revoked");
    expect(copy.grantStatusText({ status: "revoked", needs_review: false, revoked_by: "guardian" })).toBe("Revoked by your guardian");
  });

  it("keeps the health-related categories in their own group, never with the everyday ones", () => {
    expect(copy.HEALTH_CATEGORIES).toEqual(["wellness", "soreness"]);
    expect(copy.EVERYDAY_CATEGORIES.some((c) => (copy.HEALTH_CATEGORIES as readonly string[]).includes(c))).toBe(false);
    expect(copy.SHARABLE_CATEGORIES).toHaveLength(5);
  });

  it("has the no-pressure line verbatim and no banned or pressuring wording anywhere", () => {
    expect(copy.NO_PRESSURE_LINE).toBe("Sharing is always your choice. A coach can never require it.");
    const strings = Object.values(copy).flatMap((value) => {
      if (typeof value === "string") return [value];
      if (typeof value === "function") return [String((value as (...args: unknown[]) => unknown)("Kim", "coach"))];
      if (value && typeof value === "object") return Object.values(value).filter((v): v is string => typeof v === "string");
      return [];
    });
    expect(strings.length).toBeGreaterThan(80);
    for (const text of strings) expect(text).not.toMatch(BANNED_WORDING);
  });

  it("describes link endings in plain words", () => {
    expect(copy.linkEndedText("turned_18")).toBe("Ended when you turned 18");
    expect(copy.linkEndedText("cancelled_by_guardian")).toBe("Cancelled by your guardian");
    expect(copy.linkEndedText(null)).toBe("Ended");
  });
});

describe("age", () => {
  it("counts the birthday itself", () => {
    expect(ageOn("2008-10-10", "2026-10-10")).toBe(18);
    expect(ageOn("2008-10-11", "2026-10-10")).toBe(17);
    expect(ageOn("bad", "2026-10-10")).toBeNull();
  });

  it("uses the date of birth when today is known, else the stored flag", () => {
    expect(isMinorOn({ date_of_birth: "2011-03-01", is_minor: false }, "2026-10-10")).toBe(true);
    expect(isMinorOn({ date_of_birth: "2008-10-10", is_minor: true }, "2026-10-10")).toBe(false);
    expect(isMinorOn({ date_of_birth: "2011-03-01", is_minor: true }, null)).toBe(true);
  });
});
