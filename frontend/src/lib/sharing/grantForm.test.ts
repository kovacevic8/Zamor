import { describe, expect, it } from "vitest";
import type { GrantOut } from "@/lib/api/types";
import { CATEGORY_ERROR, EMAIL_ERROR, END_DATE_ERROR, PURPOSE_ERROR } from "./copy";
import {
  MAX_GRANT_DAYS,
  addMonths,
  editEndDateBounds,
  editWidens,
  emptyGrantForm,
  endDateBounds,
  endsAtFor,
  grantEditPatch,
  grantToEditForm,
  orderedCategories,
  roleOptions,
  toGrantCreate,
  toggleCategory,
  validateGrantEdit,
  validateGrantForm,
} from "./grantForm";

const TODAY = "2026-10-10";

const GRANT: GrantOut = {
  id: "g1",
  role: "coach",
  categories: ["training", "load"],
  purpose: "Autumn block",
  grantee_display_name: "Coach Kim",
  grantee_email_hint: "k***@example.com",
  starts_at: "2026-10-01T09:00:00Z",
  ends_at: "2027-01-09T12:00:00Z",
  status: "active",
  digest: false,
  needs_review: false,
  guardian_approved_at: null,
  revoked_at: null,
  revoked_by: null,
  accepted_at: "2026-10-01T10:00:00Z",
  declined_at: null,
  created_at: "2026-10-01T09:00:00Z",
  updated_at: "2026-10-01T09:00:00Z",
};

describe("grant form", () => {
  it("starts with nothing shared, the coach role and an end date 3 months out", () => {
    expect(emptyGrantForm(TODAY)).toEqual({ email: "", role: "coach", categories: [], purpose: "", endDate: "2027-01-10", digest: false });
  });

  it("adds calendar months, clamping to the last day of the month", () => {
    expect(addMonths("2026-11-30", 3)).toBe("2027-02-28");
    expect(addMonths("2026-10-31", 1)).toBe("2026-11-30");
    expect(addMonths("2026-10-10", 12)).toBe("2027-10-10");
  });

  it("offers end dates from tomorrow up to 365 days", () => {
    expect(endDateBounds(TODAY)).toEqual({ min: "2026-10-11", max: "2027-10-10" });
    expect(MAX_GRANT_DAYS).toBe(365);
  });

  it("offers the guardian role only to an athlete under 18", () => {
    // Phase 7b: the adults-only grant roles join the adult list; under 18 nothing changes.
    expect(roleOptions(false)).toEqual(["coach", "s_and_c", "physio", "athletic_trainer", "clinician", "nutritionist", "sport_psychologist", "family"]);
    expect(roleOptions(true)).toEqual(["coach", "s_and_c", "physio", "guardian"]);
  });

  it("toggles each category on its own and keeps a fixed order", () => {
    expect(toggleCategory([], "soreness")).toEqual(["soreness"]);
    expect(toggleCategory(["soreness"], "training")).toEqual(["training", "soreness"]);
    expect(toggleCategory(["training", "soreness"], "training")).toEqual(["soreness"]);
    expect(orderedCategories(["wellness", "journal", "load"])).toEqual(["load", "wellness"]);
  });

  it("validates every field", () => {
    expect(validateGrantForm(emptyGrantForm(TODAY), TODAY)).toEqual({ email: EMAIL_ERROR, categories: CATEGORY_ERROR, purpose: PURPOSE_ERROR });
    const ok = { ...emptyGrantForm(TODAY), email: "kim@example.com", categories: ["load" as const], purpose: "Block" };
    expect(validateGrantForm(ok, TODAY)).toEqual({});
    expect(validateGrantForm({ ...ok, purpose: "x".repeat(121) }, TODAY)).toEqual({ purpose: PURPOSE_ERROR });
    expect(validateGrantForm({ ...ok, purpose: "   " }, TODAY)).toEqual({ purpose: PURPOSE_ERROR });
    expect(validateGrantForm({ ...ok, endDate: TODAY }, TODAY)).toEqual({ endDate: END_DATE_ERROR });
    expect(validateGrantForm({ ...ok, endDate: "2027-10-11" }, TODAY)).toEqual({ endDate: END_DATE_ERROR });
    expect(validateGrantForm({ ...ok, endDate: "2027-10-10" }, TODAY)).toEqual({});
  });

  it("ends a grant at the end of the chosen local day, capped at 365 days from now", () => {
    const now = new Date(2026, 9, 10, 12, 0, 0);
    expect(new Date(endsAtFor("2027-01-10", now)).getTime()).toBe(new Date(2027, 0, 10, 23, 59, 0).getTime());
    const capped = new Date(endsAtFor("2027-10-10", now)).getTime();
    expect(capped).toBeLessThanOrEqual(now.getTime() + 365 * 24 * 3600 * 1000);
    expect(capped).toBeGreaterThan(now.getTime() + 364 * 24 * 3600 * 1000);
  });

  it("builds the GrantCreate body with trimmed text and digest off", () => {
    const body = toGrantCreate(
      { email: " kim@example.com ", role: "physio", categories: ["soreness", "load"], purpose: " Rehab ", endDate: "2027-01-10", digest: false },
      new Date(2026, 9, 10, 12),
    );
    expect(body).toMatchObject({ grantee_email: "kim@example.com", role: "physio", categories: ["load", "soreness"], purpose: "Rehab", digest: false });
  });

  it("sends the weekly overview only for coach, S&C and physio roles", () => {
    const base = { email: "kim@example.com", categories: ["load"] as const, purpose: "Block", endDate: "2027-01-10", digest: true };
    const now = new Date(2026, 9, 10, 12);
    expect(toGrantCreate({ ...base, categories: ["load"], role: "coach" }, now).digest).toBe(true);
    expect(toGrantCreate({ ...base, categories: ["load"], role: "s_and_c" }, now).digest).toBe(true);
    expect(toGrantCreate({ ...base, categories: ["load"], role: "physio" }, now).digest).toBe(true);
    expect(toGrantCreate({ ...base, categories: ["load"], role: "family" }, now).digest).toBe(false);
    expect(toGrantCreate({ ...base, categories: ["load"], role: "guardian" }, now).digest).toBe(false);
  });
});

describe("editing a grant", () => {
  it("sends only what changed, and {} when nothing did (records the review)", () => {
    const form = grantToEditForm(GRANT);
    expect(form.categories).toEqual(["training", "load"]);
    expect(grantEditPatch(GRANT, form, new Date())).toEqual({});
    expect(grantEditPatch(GRANT, { ...form, categories: ["load"] }, new Date())).toEqual({ categories: ["load"] });
    expect(grantEditPatch(GRANT, { ...form, purpose: "Winter" }, new Date())).toEqual({ purpose: "Winter" });
    expect(Object.keys(grantEditPatch(GRANT, { ...form, endDate: "2026-12-01" }, new Date()))).toEqual(["ends_at"]);
  });

  it("knows when an edit widens the grant (a new category or a later end)", () => {
    const form = grantToEditForm(GRANT);
    expect(editWidens(GRANT, { ...form, categories: ["load"] })).toBe(false);
    expect(editWidens(GRANT, { ...form, categories: ["training", "load", "wellness"] })).toBe(true);
    expect(editWidens(GRANT, { ...form, endDate: "2027-02-01" })).toBe(true);
    expect(editWidens(GRANT, { ...form, endDate: "2026-12-01" })).toBe(false);
    expect(editWidens(GRANT, { ...form, digest: true })).toBe(true);
    expect(editWidens({ ...GRANT, digest: true }, { ...form, digest: false })).toBe(false);
  });

  it("patches the weekly overview only when it changed", () => {
    const form = grantToEditForm(GRANT);
    expect(grantEditPatch(GRANT, { ...form, digest: true }, new Date())).toEqual({ digest: true });
    expect(grantEditPatch({ ...GRANT, role: "family" }, { ...form, digest: true }, new Date())).toEqual({});
  });

  it("keeps the end within 365 days of the start", () => {
    expect(editEndDateBounds(GRANT, TODAY)).toEqual({ min: "2026-10-11", max: "2027-10-01" });
    const form = grantToEditForm(GRANT);
    expect(validateGrantEdit({ ...form, endDate: "2027-10-02" }, GRANT, TODAY)).toEqual({ endDate: END_DATE_ERROR });
    expect(validateGrantEdit({ ...form, categories: [] }, GRANT, TODAY)).toEqual({ categories: CATEGORY_ERROR });
  });
});
