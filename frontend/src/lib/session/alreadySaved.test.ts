import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/endpoints", () => ({ listSessions: vi.fn(), getSession: vi.fn() }));

import { ApiError } from "@/lib/api/client";
import { getSession, listSessions } from "@/lib/api/endpoints";
import type { SessionCreateRequest, SessionDetail, SessionSummary } from "@/lib/api/types";
import { findSavedSession, isAlreadySaved } from "./alreadySaved";

function request(parse_run_id: string | null, session_date: string | null = "2026-10-07"): SessionCreateRequest {
  return { session: { session_date } as SessionCreateRequest["session"], original_text: "45 min hitting", parse_run_id };
}

function summary(id: string, created_at: string): SessionSummary {
  return { id, created_at, session_date: "2026-10-07" } as SessionSummary;
}

function page(items: SessionSummary[]) {
  return { items, total: items.length, limit: 20, offset: 0 };
}

describe("already saved", () => {
  beforeEach(() => {
    vi.mocked(listSessions).mockReset();
    vi.mocked(getSession).mockReset();
  });

  it("recognises only parse_run_already_used", () => {
    expect(isAlreadySaved(new ApiError({ status: 409, code: "parse_run_already_used", message: "x" }))).toBe(true);
    expect(isAlreadySaved(new ApiError({ status: 422, code: "parse_run_failed", message: "x" }))).toBe(false);
    expect(isAlreadySaved(new Error("parse_run_already_used"))).toBe(false);
  });

  it("finds the session with the same parse run on the draft's day, newest logged first", async () => {
    vi.mocked(listSessions).mockResolvedValueOnce(page([summary("old", "2026-10-07T08:00:00Z"), summary("new", "2026-10-07T19:00:00Z")]));
    vi.mocked(getSession).mockImplementation((id) => Promise.resolve({ id, parse_run_id: id === "old" ? "run-1" : null } as SessionDetail));
    expect(await findSavedSession(request("run-1"), "2026-10-12")).toBe("old");
    expect(listSessions).toHaveBeenCalledWith(20, 0, { from: "2026-10-07", to: "2026-10-07" });
    expect(vi.mocked(getSession).mock.calls.map((call) => call[0])).toEqual(["new", "old"]);
  });

  it("looks around today when the server picked the date", async () => {
    vi.mocked(listSessions).mockResolvedValueOnce(page([]));
    expect(await findSavedSession(request("run-1", null), "2026-10-12")).toBeNull();
    expect(listSessions).toHaveBeenCalledWith(20, 0, { from: "2026-10-11", to: "2026-10-13" });
  });

  it("opens at most five sessions and gives up without a match", async () => {
    vi.mocked(listSessions).mockResolvedValueOnce(page(Array.from({ length: 8 }, (_, i) => summary(`s${String(i)}`, `2026-10-07T1${String(i)}:00:00Z`))));
    vi.mocked(getSession).mockImplementation((id) => Promise.resolve({ id, parse_run_id: "other" } as SessionDetail));
    expect(await findSavedSession(request("run-1"), "2026-10-12")).toBeNull();
    expect(getSession).toHaveBeenCalledTimes(5);
  });

  it("returns null without a parse run or when a request fails", async () => {
    expect(await findSavedSession(request(null), "2026-10-12")).toBeNull();
    expect(listSessions).not.toHaveBeenCalled();
    vi.mocked(listSessions).mockRejectedValueOnce(new ApiError({ status: 0, code: "network_error", message: "offline" }));
    expect(await findSavedSession(request("run-1"), "2026-10-12")).toBeNull();
  });
});
