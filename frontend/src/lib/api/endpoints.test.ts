import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  changeEmail,
  confirmEmailChange,
  confirmPasswordReset,
  getLegalVersions,
  requestPasswordReset,
  resendVerification,
  verifyEmail,
  createSession,
  deleteSession,
  getSession,
  getSessionLoad,
  getWeeklyLoad,
  listKbActivities,
  listSessions,
  login,
  logout,
  me,
  parseSession,
  patchActivity,
  patchSession,
  recomputeLoad,
  signup,
} from "./endpoints";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
  });
}

describe("endpoints", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    // A fresh Response per call: a body can only be read once.
    fetchMock.mockImplementation(() => Promise.resolve(jsonResponse(200, {})));
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function lastCall(): { url: string; method: string | undefined; body: unknown } {
    const [url, init] = fetchMock.mock.calls.at(-1)!;
    return {
      url: String(url),
      method: init?.method,
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
    };
  }

  it("signup posts the SignupRequest body", async () => {
    const body = {
      email: "ana@example.com",
      password: "correct horse battery",
      display_name: "Ana",
      date_of_birth: "1995-05-05",
      primary_sport: "tennis" as const,
      handedness: null,
      timezone: "UTC",
      units: "metric" as const,
      primary_use: "athlete" as const,
      accepted_terms_version: "3f9c1a0b7d2e",
      accepted_privacy_version: "8b41c0de92aa",
    };
    await signup(body);
    expect(lastCall()).toEqual({ url: "/api/v1/auth/signup", method: "POST", body });
  });

  it("the launch-final account calls hit the documented paths", async () => {
    await getLegalVersions();
    expect(lastCall()).toMatchObject({ url: "/api/v1/legal", method: undefined });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(verifyEmail({ token: "t1" })).resolves.toBeUndefined();
    expect(lastCall()).toEqual({ url: "/api/v1/auth/verify-email", method: "POST", body: { token: "t1" } });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await resendVerification();
    expect(lastCall()).toMatchObject({ url: "/api/v1/auth/resend-verification", method: "POST" });

    await requestPasswordReset({ email: "ana@example.com" });
    expect(lastCall()).toEqual({ url: "/api/v1/auth/password-reset/request", method: "POST", body: { email: "ana@example.com" } });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await confirmPasswordReset({ token: "t2", new_password: "a new password" });
    expect(lastCall()).toEqual({
      url: "/api/v1/auth/password-reset/confirm",
      method: "POST",
      body: { token: "t2", new_password: "a new password" },
    });

    await changeEmail({ new_email: "new@example.com", password: "pw" });
    expect(lastCall()).toEqual({ url: "/api/v1/auth/change-email", method: "POST", body: { new_email: "new@example.com", password: "pw" } });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await confirmEmailChange({ token: "t3" });
    expect(lastCall()).toEqual({ url: "/api/v1/auth/confirm-email-change", method: "POST", body: { token: "t3" } });
  });

  it("login, logout and me hit the documented auth paths", async () => {
    await login({ email: "ana@example.com", password: "pw" });
    expect(lastCall()).toMatchObject({ url: "/api/v1/auth/login", method: "POST" });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(logout()).resolves.toBeUndefined();
    expect(lastCall()).toMatchObject({ url: "/api/v1/auth/logout", method: "POST" });

    await me();
    expect(lastCall()).toMatchObject({ url: "/api/v1/auth/me", method: undefined });
  });

  it("parseSession posts text and session_date", async () => {
    await parseSession({ text: "45 min rallying", session_date: "2026-09-28" });
    expect(lastCall()).toEqual({
      url: "/api/v1/sessions/parse",
      method: "POST",
      body: { text: "45 min rallying", session_date: "2026-09-28" },
    });
  });

  it("createSession posts the SessionCreateRequest", async () => {
    const request = {
      session: {
        sport: "tennis" as const,
        session_date: "2026-09-28",
        activities: [{ name_raw: "rallying", kind: "sport_drill" as const, confidence: 0.4, source: "reported" as const }],
        overall_confidence: 0.4,
      },
      original_text: "45 min rallying",
      parse_run_id: "run-1",
    };
    await createSession(request);
    expect(lastCall()).toEqual({ url: "/api/v1/sessions", method: "POST", body: request });
  });

  it("listSessions encodes limit and offset, with defaults", async () => {
    await listSessions();
    expect(lastCall().url).toBe("/api/v1/sessions?limit=20&offset=0");
    await listSessions(5, 40);
    expect(lastCall().url).toBe("/api/v1/sessions?limit=5&offset=40");
    await listSessions(100, 0, { from: "2026-10-06", to: "2026-10-08" });
    expect(lastCall().url).toBe("/api/v1/sessions?limit=100&offset=0&from=2026-10-06&to=2026-10-08");
    await listSessions(10, 0, { from: "2026-10-06" });
    expect(lastCall().url).toBe("/api/v1/sessions?limit=10&offset=0&from=2026-10-06");
  });

  it("getSession, patchActivity and deleteSession use the id and position in the path", async () => {
    await getSession("abc-123");
    expect(lastCall()).toMatchObject({ url: "/api/v1/sessions/abc-123", method: undefined });

    await patchActivity("abc-123", 2, { rpe: 6, sets: null });
    expect(lastCall()).toEqual({
      url: "/api/v1/sessions/abc-123/activities/2",
      method: "PATCH",
      body: { rpe: 6, sets: null },
    });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteSession("abc-123")).resolves.toBeUndefined();
    expect(lastCall()).toMatchObject({ url: "/api/v1/sessions/abc-123", method: "DELETE" });
  });

  it("patchSession PATCHes the session path with only the given fields, nulls included", async () => {
    await patchSession("abc-123", { session_rpe: 7, notes: null });
    expect(lastCall()).toEqual({
      url: "/api/v1/sessions/abc-123",
      method: "PATCH",
      body: { session_rpe: 7, notes: null },
    });
  });

  it("load endpoints use the documented paths and query parameters", async () => {
    await getWeeklyLoad("2026-10-05");
    expect(lastCall()).toMatchObject({ url: "/api/v1/load/weekly?start=2026-10-05", method: undefined });

    await getSessionLoad("abc-123");
    expect(lastCall()).toMatchObject({ url: "/api/v1/load/sessions/abc-123", method: undefined });

    await recomputeLoad();
    expect(lastCall()).toMatchObject({ url: "/api/v1/load/recompute?force=false", method: "POST", body: undefined });
    await recomputeLoad(true);
    expect(lastCall().url).toBe("/api/v1/load/recompute?force=true");

    await listKbActivities();
    expect(lastCall()).toMatchObject({ url: "/api/v1/kb/activities", method: undefined });
  });
});
