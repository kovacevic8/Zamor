import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { WAITLIST_COPY, describeWaitlistError, joinWaitlist, waitlistSourceFromSearch } from "./joinWaitlist";
import { validateWaitlist } from "./validate";

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

describe("joinWaitlist", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts the documented body to /api/v1/waitlist on the same origin and resolves on 202", async () => {
    fetchMock.mockResolvedValue(jsonResponse(202, { status: "accepted" }));

    const result = await joinWaitlist({ email: "ana@example.com", ageConfirmed: true });

    expect(result).toEqual({ status: "accepted" });
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/waitlist");
    expect(init?.method).toBe("POST");
    expect(init?.credentials).toBe("same-origin");
    expect(JSON.parse(init?.body as string)).toEqual({
      email: "ana@example.com",
      age_confirmed: true,
      source: "landing",
    });
  });

  it("sends the instagram source when asked, and only sources on the allowlist", async () => {
    fetchMock.mockResolvedValue(jsonResponse(202, { status: "accepted" }));
    await joinWaitlist({ email: "ana@example.com", ageConfirmed: true, source: "instagram" });
    expect(JSON.parse(fetchMock.mock.calls[0]![1]?.body as string)).toMatchObject({ source: "instagram" });

    expect(waitlistSourceFromSearch("?src=instagram")).toBe("instagram");
    expect(waitlistSourceFromSearch("?utm=x&src=Instagram")).toBe("instagram");
    expect(waitlistSourceFromSearch("?src=INSTAGRAM ")).toBe("instagram");
    expect(waitlistSourceFromSearch("?src=tiktok")).toBe("landing");
    expect(waitlistSourceFromSearch("?src=")).toBe("landing");
    expect(waitlistSourceFromSearch("")).toBe("landing");
  });

  it("rejects with an ApiError carrying the business code on 422", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(422, { detail: { code: "age_confirmation_required", message: "Confirm you are 13 or older." } }),
    );

    const error = await joinWaitlist({ email: "ana@example.com", ageConfirmed: false }).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "age_confirmation_required" });
  });

  it("carries Retry-After on 429", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(429, { detail: { code: "rate_limited", message: "Slow down." } }, { "Retry-After": "120" }),
    );

    const error = await joinWaitlist({ email: "ana@example.com", ageConfirmed: true }).catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 429, retryAfter: 120 });
  });
});

describe("WAITLIST_COPY", () => {
  it("says try again later for the hourly rate limit", () => {
    expect(WAITLIST_COPY.rateLimited).toBe("Too many tries. Please try again later.");
  });
});

describe("describeWaitlistError", () => {
  it("maps age_confirmation_required to the age message under the checkbox", () => {
    const error = new ApiError({ status: 422, code: "age_confirmation_required", message: "server text" });
    expect(describeWaitlistError(error)).toEqual({ field: "ageConfirmed", message: WAITLIST_COPY.ageRequired });
  });

  it("maps a FastAPI validation error on the email to the email message", () => {
    const error = new ApiError({
      status: 422,
      code: "validation_error",
      message: "value is not a valid email address",
      details: [{ loc: ["body", "email"], msg: "value is not a valid email address", type: "value_error" }],
    });
    expect(describeWaitlistError(error)).toEqual({ field: "email", message: WAITLIST_COPY.invalidEmail });
  });

  it("maps a FastAPI validation error on age_confirmed to the age message", () => {
    const error = new ApiError({
      status: 422,
      code: "validation_error",
      message: "Input should be a valid boolean",
      details: [{ loc: ["body", "age_confirmed"], msg: "Input should be a valid boolean", type: "bool_parsing" }],
    });
    expect(describeWaitlistError(error)).toEqual({ field: "ageConfirmed", message: WAITLIST_COPY.ageRequired });
  });

  it("maps 429 to the rate-limit message and keeps Retry-After", () => {
    const error = new ApiError({ status: 429, code: "rate_limited", message: "server text", retryAfter: 90 });
    expect(describeWaitlistError(error)).toEqual({ field: null, message: WAITLIST_COPY.rateLimited, retryAfter: 90 });
  });

  it("maps everything else, including non-API errors, to the generic retry message", () => {
    expect(describeWaitlistError(new ApiError({ status: 500, code: "http_error", message: "boom" }))).toEqual({
      field: null,
      message: WAITLIST_COPY.failed,
    });
    expect(describeWaitlistError(new ApiError({ status: 0, code: "network_error", message: "offline" }))).toEqual({
      field: null,
      message: WAITLIST_COPY.failed,
    });
    expect(describeWaitlistError(new TypeError("unexpected"))).toEqual({ field: null, message: WAITLIST_COPY.failed });
  });

  it("never shows the server's message text", () => {
    const error = new ApiError({ status: 422, code: "age_confirmation_required", message: "SERVER WORDING" });
    expect(describeWaitlistError(error).message).not.toContain("SERVER WORDING");
  });
});

describe("validateWaitlist", () => {
  it("requires a well-formed email and the age box", () => {
    expect(validateWaitlist({ email: "", ageConfirmed: false })).toEqual({
      ok: false,
      errors: { email: WAITLIST_COPY.invalidEmail, ageConfirmed: WAITLIST_COPY.ageRequired },
    });
    expect(validateWaitlist({ email: "not-an-email", ageConfirmed: true })).toEqual({
      ok: false,
      errors: { email: WAITLIST_COPY.invalidEmail },
    });
    expect(validateWaitlist({ email: "ana@example.com", ageConfirmed: false })).toEqual({
      ok: false,
      errors: { ageConfirmed: WAITLIST_COPY.ageRequired },
    });
  });

  it("trims and lowercases the email", () => {
    expect(validateWaitlist({ email: "  Ana.K@Example.com ", ageConfirmed: true })).toEqual({
      ok: true,
      values: { email: "ana.k@example.com", ageConfirmed: true },
    });
  });
});
