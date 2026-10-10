import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getSessionLoad, getWeeklyLoad, recomputeLoad } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { useKbActivities, useLoadRequest, usePreviousWeek, useRecompute, useRegionHistory, useSessionLoad, useWeeklyLoad } from "./hooks";

/** A promise the test settles by hand. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

const weekly = vi.mocked(getWeeklyLoad);
const sessionLoad = vi.mocked(getSessionLoad);
const recomputeEndpoint = vi.mocked(recomputeLoad);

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
    expect(result.current.data?.source).toBe("reported");
    expect(result.current.error).toBeNull();
  });

  it("does nothing while the start is unresolved, then fetches when it arrives", async () => {
    const { result, rerender } = renderHook(({ start }: { start: string | null }) => useWeeklyLoad(start), {
      initialProps: { start: null as string | null },
    });
    expect(result.current.loading).toBe(false);
    expect(weekly).not.toHaveBeenCalled();

    rerender({ start: "2026-10-12" });
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.data?.start).toBe("2026-10-12"));
    expect(weekly).toHaveBeenCalledWith("2026-10-12");
  });

  it("usePreviousWeek fetches the week before the shown one, and nothing until it is known", async () => {
    const { result, rerender } = renderHook(({ start }: { start: string | null }) => usePreviousWeek(start), {
      initialProps: { start: null as string | null },
    });
    expect(result.current.loading).toBe(false);
    expect(weekly).not.toHaveBeenCalled();

    rerender({ start: "2026-10-05" });
    await waitFor(() => expect(result.current.data?.start).toBe("2026-09-28"));
    expect(weekly).toHaveBeenCalledWith("2026-09-28");
  });

  it("useRegionHistory fetches only the two older weeks, reuses the known ones, and retries failures", async () => {
    const { result, rerender } = renderHook(
      ({ start }: { start: string | null }) => {
        const current = useWeeklyLoad("2026-10-05");
        const previous = usePreviousWeek("2026-10-05");
        return useRegionHistory(start, { current, previous });
      },
      { initialProps: { start: null as string | null } },
    );
    // Nothing is asked for the history until a start is given; the screen's own two requests run.
    await waitFor(() => expect(weekly).toHaveBeenCalledTimes(2));
    expect(result.current.weeks).toEqual([]);
    expect(result.current.loading).toBe(false);

    rerender({ start: "2026-10-05" });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(weekly).toHaveBeenCalledTimes(4);
    expect(weekly).toHaveBeenCalledWith("2026-09-14");
    expect(weekly).toHaveBeenCalledWith("2026-09-21");
    expect(result.current.weeks.map((week) => week.start)).toEqual(["2026-09-14", "2026-09-21", "2026-09-28", "2026-10-05"]);
    expect(result.current.weeks.map((week) => week.data?.total_session_rpe_load)).toEqual([1365, 1365, 0, 1365]);
    expect(result.current.failed).toBe(0);

    // A failed week is reported, the others stay; retry asks for it again.
    weekly.mockRejectedValueOnce(new TypeError("offline"));
    const failing = renderHook(() => {
      const current = useWeeklyLoad("2026-10-12");
      const previous = usePreviousWeek("2026-10-12");
      return useRegionHistory("2026-10-12", { current, previous });
    });
    await waitFor(() => expect(failing.result.current.loading).toBe(false));
    expect(failing.result.current.failed).toBe(1);
    expect(failing.result.current.weeks.filter((week) => week.data).length).toBe(3);
    const before = weekly.mock.calls.length;
    act(() => failing.result.current.retry());
    await waitFor(() => expect(failing.result.current.failed).toBe(0));
    expect(weekly.mock.calls.length).toBe(before + 1);
  });

  it("useLoadRequest drops a late response once the key has changed", async () => {
    const older = deferred<string>();
    const newer = deferred<string>();
    const pending: Record<string, Promise<string>> = { a: older.promise, b: newer.promise };
    const fetcher = vi.fn((key: string) => pending[key]!);

    const { result, rerender } = renderHook(({ key }: { key: string }) => useLoadRequest(key, fetcher), {
      initialProps: { key: "a" },
    });
    rerender({ key: "b" });
    expect(fetcher).toHaveBeenCalledTimes(2);

    // The newer request settles first, then the older one arrives late: it must be ignored.
    await act(async () => {
      newer.resolve("data for b");
      await newer.promise;
    });
    expect(result.current.data).toBe("data for b");
    expect(result.current.loading).toBe(false);

    await act(async () => {
      older.resolve("data for a");
      await older.promise;
    });
    expect(result.current.data).toBe("data for b");
    expect(result.current.error).toBeNull();
    expect(result.current.loading).toBe(false);
  });

  it("reload fetches again", async () => {
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.reload());
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(weekly).toHaveBeenCalledTimes(2);
  });

  it("surfaces API error messages and a generic fallback for other failures", async () => {
    weekly.mockRejectedValueOnce(
      new ApiError({ status: 0, code: "network_error", message: "Couldn't reach AthleteOS." }),
    );
    const { result } = renderHook(() => useWeeklyLoad("2026-10-05"));
    await waitFor(() => expect(result.current.error).toBe("Couldn't reach AthleteOS."));
    expect(result.current.data).toBeNull();

    sessionLoad.mockRejectedValueOnce(new TypeError("boom"));
    const session = renderHook(() => useSessionLoad("abc"));
    await waitFor(() =>
      expect(session.result.current.error).toBe("Couldn't fetch the estimate for this session."),
    );
  });

  it("redirects to /login on 401 instead of showing an error", async () => {
    setPathname("/body");
    weekly.mockRejectedValueOnce(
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
    expect(sessionLoad).toHaveBeenCalledWith("session-1");

    const kb = renderHook(() => useKbActivities());
    await waitFor(() => expect(kb.result.current.data?.items).toHaveLength(26));
  });

  it("useRecompute posts to the recompute endpoint (stale only), then onDone; errors are reported", async () => {
    const onDone = vi.fn();
    const { result } = renderHook(() => useRecompute(onDone));
    act(() => result.current.recompute());
    expect(result.current.recomputing).toBe(true);
    await waitFor(() => expect(result.current.recomputing).toBe(false));
    expect(recomputeEndpoint).toHaveBeenCalledWith(false);
    expect(onDone).toHaveBeenCalledTimes(1);

    recomputeEndpoint.mockRejectedValueOnce(new Error("nope"));
    act(() => result.current.recompute());
    await waitFor(() => expect(result.current.error).toBe("Couldn't refresh the estimates. Please try again."));
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("redirects to /login when recompute returns 401", async () => {
    setPathname("/week");
    const onDone = vi.fn();
    recomputeEndpoint.mockRejectedValueOnce(
      new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }),
    );
    const { result } = renderHook(() => useRecompute(onDone));
    act(() => result.current.recompute());
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Fweek"));
    expect(result.current.error).toBeNull();
    expect(onDone).not.toHaveBeenCalled();
  });
});
