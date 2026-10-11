import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api/endpoints", () => ({ listSessions: vi.fn(), listWorkouts: vi.fn() }));

import { listSessions, listWorkouts } from "@/lib/api/endpoints";
import type { SessionSummary, WorkoutOut } from "@/lib/api/types";
import { candidateWindow, linkedSessionIds, loadLinkCandidates, pickCandidates } from "./candidates";

function session(id: string, session_date: string, created_at = `${session_date}T10:00:00Z`): SessionSummary {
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
  };
}

function workout(linked: string | null, created: string | null): WorkoutOut {
  return { linked_session_id: linked, created_session_id: created } as WorkoutOut;
}

describe("link candidates", () => {
  beforeEach(() => {
    vi.mocked(listSessions).mockReset();
    vi.mocked(listWorkouts).mockReset();
  });

  it("uses the day before to the day after, across month ends", () => {
    expect(candidateWindow("2026-10-01")).toEqual({ from: "2026-09-30", to: "2026-10-02" });
  });

  it("collects linked and created session ids", () => {
    expect([...linkedSessionIds([workout("a", null), workout(null, "b"), workout(null, null)])].sort()).toEqual(["a", "b"]);
  });

  it("keeps the window, drops linked sessions and orders by closeness, then newest logged first", () => {
    const sessions = [
      session("after", "2026-10-08"),
      session("same-old", "2026-10-07", "2026-10-07T08:00:00Z"),
      session("same-new", "2026-10-07", "2026-10-07T19:00:00Z"),
      session("linked", "2026-10-07"),
      session("before", "2026-10-06"),
      session("far", "2026-10-04"),
      session("later", "2026-10-09"),
    ];
    expect(pickCandidates(sessions, new Set(["linked"]), "2026-10-07").map((s) => s.id)).toEqual(["same-new", "same-old", "before", "after"]);
  });

  it("pages through sessions until it passes the window, and through every workout", async () => {
    const page1 = Array.from({ length: 100 }, (_, i) => session(`n${String(i)}`, "2026-10-20"));
    const page2 = [session("hit", "2026-10-07"), session("old", "2026-09-01")];
    vi.mocked(listSessions)
      .mockResolvedValueOnce({ items: page1, total: 500, limit: 100, offset: 0 })
      .mockResolvedValueOnce({ items: page2, total: 500, limit: 100, offset: 100 });
    vi.mocked(listWorkouts)
      .mockResolvedValueOnce({ items: [{ workout: workout("x", null), suggestion: null }], total: 2, limit: 200, offset: 0, engine_version: "0" })
      .mockResolvedValueOnce({ items: [{ workout: workout(null, "y"), suggestion: null }], total: 2, limit: 200, offset: 200, engine_version: "0" });
    expect((await loadLinkCandidates("2026-10-07")).map((s) => s.id)).toEqual(["hit"]);
    expect(listSessions).toHaveBeenCalledTimes(2);
    expect(listSessions).toHaveBeenLastCalledWith(100, 100);
    expect(listWorkouts).toHaveBeenCalledWith("all", 200, 0);
    expect(listWorkouts).toHaveBeenCalledWith("all", 200, 200);
  });
});
