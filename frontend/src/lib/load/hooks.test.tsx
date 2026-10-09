import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { loadClient } from "./client";
import { resetFixtureState } from "./fixtureClient";
import { useKbActivities, useRecompute, useSessionLoad, useWeeklyLoad } from "./hooks";

describe("load hooks", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("useWeeklyLoad resolves the fixture week for the requested start", async () => {
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    expect(result.current.loading).toBe(true);
    expect(result.current.data).toBeNull();

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data?.start).toBe("2026-10-05");
    expect(result.current.data?.total_session_rpe_load).toBe(1365);
    expect(result.current.error).toBeNull();
  });

  it("does nothing while the start is unresolved, then fetches when it arrives", async () => {
    const spy = vi.spyOn(loadClient, "getWeeklyLoad");
    const { result, rerender } = renderHook(({ start }: { start: string | null }) => useWeeklyLoad(start), {
      initialProps: { start: null as string | null },
    });
    expect(result.current.loading).toBe(false);
    expect(spy).not.toHaveBeenCalled();

    rerender({ start: "2026-10-12" });
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.data?.start).toBe("2026-10-12"));
    expect(spy).toHaveBeenCalledWith("2026-10-12");
  });

  it("reload fetches again", async () => {
    const spy = vi.spyOn(loadClient, "getWeeklyLoad");
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.reload());
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("surfaces API error messages and a generic fallback for other failures", async () => {
    vi.spyOn(loadClient, "getWeeklyLoad").mockRejectedValueOnce(
      new ApiError({ status: 0, code: "network_error", message: "Couldn't reach AthleteOS." }),
    );
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    await waitFor(() => expect(result.current.error).toBe("Couldn't reach AthleteOS."));
    expect(result.current.data).toBeNull();

    vi.spyOn(loadClient, "getSessionLoad").mockRejectedValueOnce(new TypeError("boom"));
    const session = renderHook(() => useSessionLoad("abc"));
    await waitFor(() =>
      expect(session.result.current.error).toBe("Couldn't fetch the estimate for this session."),
    );
  });

  it("redirects to /login on 401 instead of showing an error", async () => {
    setPathname("/body");
    vi.spyOn(loadClient, "getWeeklyLoad").mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }),
    );
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fbody"));
    expect(result.current.error).toBeNull();
  });

  it("useSessionLoad and useKbActivities resolve their fixtures", async () => {
    const session = renderHook(() => useSessionLoad("session-1"));
    await waitFor(() => expect(session.result.current.data?.estimate.session_id).toBe("session-1"));
    expect(session.result.current.data?.activities).toHaveLength(3);

    const kb = renderHook(() => useKbActivities());
    await waitFor(() => expect(kb.result.current.data?.items).toHaveLength(26));
  });

  it("useRecompute calls the client, then onDone; errors are reported", async () => {
    const onDone = vi.fn();
    const { result } = renderHook(() => useRecompute(onDone));
    act(() => result.current.recompute());
    expect(result.current.recomputing).toBe(true);
    await waitFor(() => expect(result.current.recomputing).toBe(false));
    expect(onDone).toHaveBeenCalledTimes(1);

    vi.spyOn(loadClient, "recompute").mockRejectedValueOnce(new Error("nope"));
    act(() => result.current.recompute());
    await waitFor(() => expect(result.current.error).toBe("Couldn't refresh the estimates. Please try again."));
    expect(onDone).toHaveBeenCalledTimes(1);
  });
});
