import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  NETWORK_ERROR_MESSAGE,
  VALIDATION_ERROR_MESSAGE,
  apiFetch,
  isApiError,
  parseRetryAfter,
  toApiError,
} from "./client";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
  });
}

describe("apiFetch", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("calls /api/v1 on the same origin with the cookie and JSON headers", async () => {
    fetchMock.mockResolvedValue(jsonResponse(200, { user: { id: "u1" } }));

    const result = await apiFetch<{ user: { id: string } }>("/auth/me");

    expect(result).toEqual({ user: { id: "u1" } });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/auth/me");
    expect(init?.credentials).toBe("same-origin");
    const headers = new Headers(init?.headers);
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.has("Content-Type")).toBe(false);
    expect(init?.body).toBeUndefined();
  });

  it("serialises the body as JSON and sets Content-Type", async () => {
    fetchMock.mockResolvedValue(jsonResponse(201, { ok: true }));

    await apiFetch("/auth/login", {
      method: "POST",
      body: { email: "ana@example.com", password: "correct horse" },
    });

    const [, init] = fetchMock.mock.calls[0]!;
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
    expect(init?.body).toBe(JSON.stringify({ email: "ana@example.com", password: "correct horse" }));
  });

  it("resolves to undefined for 204 responses", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(apiFetch<void>("/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });

  it("throws ApiError with the documented code and message for business errors", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(401, {
        detail: { code: "invalid_credentials", message: "Email or password is incorrect." },
      }),
    );

    const error = await apiFetch("/auth/login", { method: "POST", body: {} }).catch((e) => e);

    expect(isApiError(error)).toBe(true);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 401,
      code: "invalid_credentials",
      message: "Email or password is incorrect.",
    });
  });

  it("maps FastAPI 422 validation lists to validation_error", async () => {
    const detail = [
      { loc: ["body", "password"], msg: "String should have at least 8 characters", type: "string_too_short" },
    ];
    fetchMock.mockResolvedValue(jsonResponse(422, { detail }));

    const error = await apiFetch("/auth/signup", { method: "POST", body: {} }).catch((e) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "validation_error",
      // Plain wording from src/lib/api/validation.ts; the Pydantic text is never the message.
      message: "Password needs at least 8 characters.",
      fieldErrors: { password: "Password needs at least 8 characters." },
    });
    expect((error as ApiError).details).toEqual(detail);
  });

  it("maps fetch failures to network_error", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));

    const error = await apiFetch("/sessions").catch((e) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 0, code: "network_error", message: NETWORK_ERROR_MESSAGE });
  });

  it("exposes Retry-After as retryAfter seconds on 429 rate_limited", async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: { code: "rate_limited", message: "Too many login attempts. Please try again in a few minutes." },
        }),
        { status: 429, headers: { "Content-Type": "application/json", "Retry-After": "37" } },
      ),
    );

    const error = await apiFetch("/auth/login", { method: "POST", body: {} }).catch((e) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, code: "rate_limited", retryAfter: 37 });
  });

  it("leaves retryAfter undefined when the header is absent", async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(401, { detail: { code: "invalid_credentials", message: "Email or password is incorrect." } }),
    );

    const error = await apiFetch("/auth/login", { method: "POST", body: {} }).catch((e) => e);

    expect((error as ApiError).retryAfter).toBeUndefined();
  });

  it("falls back to http_error when the body is not the documented shape", async () => {
    fetchMock.mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 }));

    const error = await apiFetch("/sessions").catch((e) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "http_error" });
    expect((error as ApiError).message).toContain("502");
  });
});

describe("toApiError", () => {
  it("uses a plain string detail as the message", () => {
    const error = toApiError(404, { detail: "Not Found" });
    expect(error).toMatchObject({ status: 404, code: "http_error", message: "Not Found" });
  });

  it("uses a generic message when the validation list has no msg entries", () => {
    const error = toApiError(422, { detail: [{ loc: ["body"] }] });
    expect(error.code).toBe("validation_error");
    expect(error.message).toBe(VALIDATION_ERROR_MESSAGE);
  });
});

describe("parseRetryAfter", () => {
  it("parses whole seconds and rejects garbage", () => {
    expect(parseRetryAfter("60")).toBe(60);
    expect(parseRetryAfter(" 5 ")).toBe(5);
    expect(parseRetryAfter("0")).toBe(0);
    expect(parseRetryAfter("soon")).toBeUndefined();
    expect(parseRetryAfter(null)).toBeUndefined();
    expect(parseRetryAfter(undefined)).toBeUndefined();
  });
});
