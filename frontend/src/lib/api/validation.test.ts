import { describe, expect, it } from "vitest";
import { toApiError } from "./client";
import { VALIDATION_FALLBACK_MESSAGE, fieldLabel, friendlyValidation, validationField } from "./validation";

const entry = (field: string, type: string, msg: string) => ({ loc: ["body", field], msg, type });

/** Words that only appear in Pydantic / FastAPI messages, never in our copy. */
const PYDANTIC_WORDING = /Input should|String should|Value error|Field required|List should|valid dictionary|ensure this value/i;

describe("friendlyValidation", () => {
  it.each([
    [entry("password", "string_too_short", "String should have at least 8 characters"), "Password needs at least 8 characters."],
    [entry("text", "string_too_long", "String should have at most 4000 characters"), "The description can be at most 4000 characters."],
    [entry("display_name", "string_too_short", "String should have at least 1 character"), "Name can't be empty."],
    [entry("email", "missing", "Field required"), "Email is required."],
    [entry("email", "value_error", "value is not a valid email address: An email address must have an @-sign."), "Enter a valid email address."],
    [entry("session_rpe", "less_than_equal", "Input should be less than or equal to 10"), "Session effort (RPE) must be 10 or less."],
    [entry("duration_min", "greater_than", "Input should be greater than 0"), "Duration must be more than 0."],
    [entry("sets", "int_parsing", "Input should be a valid integer, unable to parse string as an integer"), "Sets must be a number."],
    [entry("date_of_birth", "date_from_datetime_parsing", "Input should be a valid date or datetime, input is too short"), "Date of birth must be a valid date."],
    [entry("primary_sport", "enum", "Input should be 'tennis'"), "Choose one of the options for main sport."],
    [entry("age_confirmed", "bool_parsing", "Input should be a valid boolean"), "Age confirmation must be yes or no."],
    [entry("athlete_ids", "too_short", "List should have at least 1 item after validation, not 0"), "Athlete ids needs at least 1 item."],
  ])("maps %o to plain wording", (raw, expected) => {
    const result = friendlyValidation([raw]);
    expect(result.message).toBe(expected);
    expect(Object.values(result.fieldErrors)).toEqual([expected]);
    expect(result.message).not.toMatch(PYDANTIC_WORDING);
  });

  it("keys field messages by the last field name in loc", () => {
    const result = friendlyValidation([
      { loc: ["body", "activities", 0, "sets"], msg: "Input should be greater than or equal to 1", type: "greater_than_equal" },
    ]);
    expect(result.fieldErrors).toEqual({ sets: "Sets must be 1 or more." });
  });

  it("falls back for several fields but keeps one plain message per field", () => {
    const result = friendlyValidation([
      entry("email", "missing", "Field required"),
      entry("password", "string_too_short", "String should have at least 8 characters"),
      entry("password", "string_too_long", "String should have at most 128 characters"),
    ]);
    expect(result.message).toBe(VALIDATION_FALLBACK_MESSAGE);
    expect(result.fieldErrors).toEqual({
      email: "Email is required.",
      password: "Password needs at least 8 characters.",
    });
  });

  it("never echoes the Pydantic text of an unknown or custom error", () => {
    const result = friendlyValidation([
      entry("score", "value_error", "Value error, score must be 1-5 sets like '6-4 7-6(5)'"),
    ]);
    expect(result.message).toBe(VALIDATION_FALLBACK_MESSAGE);
    expect(result.fieldErrors).toEqual({ score: "Score isn't quite right. Check it and try again." });
    expect(JSON.stringify(result)).not.toMatch(PYDANTIC_WORDING);
    expect(JSON.stringify(result)).not.toContain("6-4");
  });

  it("falls back for an empty, malformed or field-less list", () => {
    for (const details of [[], undefined, "nope", [42], [{ loc: ["body"], msg: "Input should be a valid dictionary", type: "dict_type" }], [{ loc: ["body"], msg: "JSON decode error", type: "json_invalid" }]]) {
      const result = friendlyValidation(details);
      expect(result.message).toBe(VALIDATION_FALLBACK_MESSAGE);
      expect(result.fieldErrors).toEqual({});
    }
  });

  it("names fields plainly", () => {
    expect(validationField(["body", "activities", 2, "reps"])).toBe("reps");
    expect(validationField(["query", "start"])).toBe("start");
    expect(validationField(["body"])).toBeNull();
    expect(fieldLabel("text")).toBe("The description");
    expect(fieldLabel("warmup_minutes")).toBe("Warmup");
    expect(fieldLabel("some_new_field")).toBe("Some new field");
  });
});

describe("toApiError with a validation list", () => {
  it("uses the friendly message and exposes fieldErrors, keeping the raw list in details", () => {
    const detail = [entry("password", "string_too_short", "String should have at least 8 characters")];
    const error = toApiError(422, { detail });
    expect(error.code).toBe("validation_error");
    expect(error.message).toBe("Password needs at least 8 characters.");
    expect(error.fieldErrors).toEqual({ password: "Password needs at least 8 characters." });
    expect(error.details).toEqual(detail);
  });

  it("business errors carry no field errors", () => {
    const error = toApiError(401, { detail: { code: "invalid_credentials", message: "Email or password is incorrect." } });
    expect(error.fieldErrors).toEqual({});
  });
});
