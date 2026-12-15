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

  it("names invitations (launch final L3): waiting, declined, the masked email until they accept", () => {
    const base = { needs_review: false, revoked_by: null } as const;
    expect(copy.grantStatusText({ ...base, status: "pending_acceptance" })).toBe("Waiting for them to accept");
    expect(copy.grantStatusText({ ...base, status: "declined" })).toBe("Declined");
    expect(copy.granteeLabel({ grantee_display_name: null, grantee_email_hint: "b***@example.com" })).toBe("b***@example.com");
    expect(copy.granteeLabel({ grantee_display_name: "Coach Kim", grantee_email_hint: "k***@example.com" })).toBe("Coach Kim");
    expect(copy.granteeLabel({ grantee_display_name: null, grantee_email_hint: null })).toBe("Someone you invited");
    expect(copy.waitingToAcceptLabel(2)).toBe("2 waiting to accept");
    // Guardian screen: a grantee with no display name is never named.
    expect(copy.guardianGrantLine("", "coach")).toBe("Someone they invited, coach");
    expect(copy.INVITATION_SENT_MESSAGE).toBe("Saved. They'll see your invitation when they sign in to Zamor with this email. Nothing is shared until they accept.");
    expect(copy.invitationText("Sam", "coach", ["training", "load"], "Mon, 1 Mar 2027")).toBe(
      "Sam wants to share some of their data with you as their coach: Training, Load. Until Mon, 1 Mar 2027.",
    );
    // The grantee's words never hint that the athlete is under 18.
    for (const text of [copy.INVITATION_ACCEPTED_MESSAGE, copy.INVITATIONS_INTRO, copy.invitationText("Sam", "physio", ["soreness"], "x")]) {
      expect(text).not.toMatch(/guardian|under 18|minor|parent/i);
    }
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

  it("says since when an active grant has been shared, and nothing while it is not", () => {
    const base = { starts_at: "2026-10-01T09:00:00Z", accepted_at: null, guardian_approved_at: null };
    // Accepted, then approved by a guardian later: the approval is when sharing began.
    expect(copy.sharingSince({ ...base, status: "active", accepted_at: "2026-10-03T10:00:00Z", guardian_approved_at: "2026-10-05T08:00:00Z" })).toBe("2026-10-05T08:00:00Z");
    expect(copy.sharingSince({ ...base, status: "active", accepted_at: "2026-10-03T10:00:00Z" })).toBe("2026-10-03T10:00:00Z");
    // A grant from before invitations existed has neither date: its own start.
    expect(copy.sharingSince({ ...base, status: "active" })).toBe("2026-10-01T09:00:00Z");
    for (const status of ["pending_acceptance", "pending_guardian", "declined", "revoked", "expired"] as const) {
      expect(copy.sharingSince({ ...base, status, accepted_at: "2026-10-03T10:00:00Z" })).toBeNull();
    }
    expect(copy.sharingSinceText("Sat, 3 Oct 2026")).toBe("Sharing since Sat, 3 Oct 2026");
  });

  it("each category description names what is shown and what never is", () => {
    expect(copy.CATEGORY_DESCRIPTIONS.load).toBe("Weekly total, days logged and body-region estimates.");
    expect(copy.CATEGORY_DESCRIPTIONS.wellness).toMatch(/sleep, fatigue, stress and soreness\. Never your notes\.$/);
    expect(copy.CATEGORY_DESCRIPTIONS.soreness).toMatch(/Body region, date and 0 to 10 rating\. Never your notes\.$/);
    expect(copy.CATEGORY_DESCRIPTIONS.training).toMatch(/Never your notes\./);
    expect(copy.CATEGORY_DESCRIPTIONS.training).toMatch(/A coach can propose sessions\.$/);
    // A few words each at the point of choice (trim of 2026-12-03).
    for (const text of Object.values(copy.CATEGORY_DESCRIPTIONS)) expect(text.split(/\s+/).length).toBeLessThanOrEqual(14);
  });

  it("tells someone nobody shares with yet how sharing starts, with their own account email when it is known", () => {
    // One short line and at most three steps (trim of 2026-12-03).
    expect(copy.HOW_SHARING_STARTS).toBe("Sharing starts with the athlete.");
    expect(copy.sharingStartSteps("coach@example.com")).toEqual([
      "The athlete opens Sharing in their account.",
      "They enter your email (coach@example.com) and choose what you see.",
      "You accept their invitation here.",
    ]);
    expect(copy.sharingStartSteps(null)[1]).toBe("They enter your account email and choose what you see.");
    for (const step of copy.sharingStartSteps(null)) expect(step).not.toMatch(BANNED_WORDING);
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
