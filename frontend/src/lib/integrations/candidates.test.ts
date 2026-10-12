import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/endpoints", () => ({ listSessions: vi.fn(), listWorkouts: vi.fn() }));

import { listSessions, listWorkouts } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { candidateWindow, loadLinkCandidates, pickCandidates } from "./candidates";

function session(id: string, session_date: string, created_at = `${session_date}T10:00:00Z`, wearable_linked = false): SessionSummary {
  return {
    id,
    session_date,
    sport: "tennis",
    duration_min: 60,
    session_rpe: 6,
    surface: null,
    activity_count: 1,
    match_count: 0,
    overall_confidence: 0.8,
    source: "reported",
    created_at,
    wearable_linked,
  };
}

describe("link candidates", () => {
  beforeEach(() => {
    vi.mocked(listSessions).mockReset();
    vi.mocked(listWorkouts).mockReset();
  });

  it("uses the day before to the day after, across month and year ends", () => {
    expect(candidateWindow("2026-10-01")).toEqual({ from: "2026-09-30", to: "2026-10-02" });
    expect(candidateWindow("2026-12-31")).toEqual({ from: "2026-12-30", to: "2027-01-01" });
  });

  it("keeps the window, drops wearable-linked sessions and orders by closeness, then newest logged first", () => {
    const sessions = [
      session("after", "2026-10-08"),
      session("same-old", "2026-10-07", "2026-10-07T08:00:00Z"),
      session("same-new", "2026-10-07", "2026-10-07T19:00:00Z"),
      session("linked", "2026-10-07", "2026-10-07T20:00:00Z", true),
      session("before", "2026-10-06"),
      session("far", "2026-10-04"),
      session("later", "2026-10-09"),
    ];
    expect(pickCandidates(sessions, "2026-10-07").map((s) => s.id)).toEqual(["same-new", "same-old", "before", "after"]);
  });

  it("asks for the window in one request and never pages through workouts", async () => {
    vi.mocked(listSessions).mockResolvedValueOnce({
      items: [session("hit", "2026-10-07"), session("from-watch", "2026-10-07", undefined, true), session("eve", "2026-10-06")],
      total: 3,
      limit: 100,
      offset: 0,
    });
    expect((await loadLinkCandidates("2026-10-07")).map((s) => s.id)).toEqual(["hit", "eve"]);
    expect(listSessions).toHaveBeenCalledTimes(1);
    expect(listSessions).toHaveBeenCalledWith(100, 0, { from: "2026-10-06", to: "2026-10-08" });
    expect(listWorkouts).not.toHaveBeenCalled();
  });

  it("returns nothing when every session in the window is already linked", async () => {
    vi.mocked(listSessions).mockResolvedValueOnce({ items: [session("a", "2026-10-07", undefined, true)], total: 1, limit: 100, offset: 0 });
    expect(await loadLinkCandidates("2026-10-07")).toEqual([]);
  });
});
