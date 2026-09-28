import { describe, expect, it } from "vitest";
import { UNDER_13_MESSAGE, ageOn, under13Error, validateSignup } from "./validation";

const TODAY = "2026-09-28";

function input(overrides: Partial<Record<string, string>> = {}) {
  return {
    email: "ana@example.com",
    password: "correct horse battery",
    display_name: "Ana",
    date_of_birth: "1995-05-05",
    primary_sport: "tennis",
    handedness: "",
    timezone: "UTC",
    units: "metric",
    ...overrides,
  };
}

describe("ageOn", () => {
  it("counts the birthday itself as a full year", () => {
    expect(ageOn("2013-09-28", TODAY)).toBe(13);
    expect(ageOn("2013-09-29", TODAY)).toBe(12);
    expect(ageOn("2013-10-01", TODAY)).toBe(12);
    expect(ageOn("2013-08-31", TODAY)).toBe(13);
    expect(ageOn("2026-09-28", TODAY)).toBe(0);
  });

  it("is null when a date cannot be read", () => {
    expect(ageOn("", TODAY)).toBeNull();
    expect(ageOn("2013-9-28", TODAY)).toBeNull();
    expect(ageOn("2013-09-28", "today")).toBeNull();
  });
});

describe("under13Error", () => {
  it("returns the signup_under_13 error with the shared copy below 13", () => {
    expect(under13Error("2013-09-29", TODAY)).toEqual({ code: "signup_under_13", message: UNDER_13_MESSAGE });
    expect(under13Error("2013-09-28", TODAY)).toBeUndefined();
    expect(under13Error("1995-05-05", TODAY)).toBeUndefined();
  });
});

describe("validateSignup age pre-check", () => {
  it("returns a form-level error, not ok, for an athlete under 13", () => {
    const result = validateSignup(input({ date_of_birth: "2014-09-28" }), TODAY);
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.errors).toEqual({});
    expect(result.formError).toEqual({ code: "signup_under_13", message: UNDER_13_MESSAGE });
  });

  it("is ok on the 13th birthday", () => {
    const result = validateSignup(input({ date_of_birth: "2013-09-28" }), TODAY);
    expect(result.ok).toBe(true);
  });

  it("does not add the form error when the date itself is invalid", () => {
    const future = validateSignup(input({ date_of_birth: "2027-01-01" }), TODAY);
    expect(future.ok).toBe(false);
    if (future.ok) return;
    expect(future.errors.date_of_birth).toBe("Date of birth can't be in the future.");
    expect(future.formError).toBeUndefined();
  });

  it("reports field errors and the under-13 block together", () => {
    const result = validateSignup(input({ email: "", date_of_birth: "2020-01-01" }), TODAY);
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.errors.email).toBe("Enter your email address.");
    expect(result.formError?.code).toBe("signup_under_13");
  });
});
