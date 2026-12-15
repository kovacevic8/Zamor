import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { navigationMock, resetNavigation } from "@/test/navigation";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { recomputeLoad } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import { RECOMPUTE_FIXTURE } from "@/test/loadFixtures";
import { useRecompute } from "./hooks";

const recomputeEndpoint = vi.mocked(recomputeLoad);

describe("useRecompute: the note about AI estimates (ADR 0003)", () => {
  beforeEach(() => {
    resetNavigation();
    resetFixtureState();
  });

  it("has no note when the policy is off (nothing scheduled or deferred)", async () => {
    const onDone = vi.fn();
    const { result } = renderHook(() => useRecompute(onDone));
    expect(result.current.note).toBeNull();
    act(() => result.current.recompute());
    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
    expect(result.current.note).toBeNull();
  });

  it("says how many estimates were requested, and that the rest wait for tomorrow", async () => {
    recomputeEndpoint.mockResolvedValueOnce({ ...RECOMPUTE_FIXTURE, ai_estimates_scheduled: 2, ai_estimates_deferred: 0 });
    const onDone = vi.fn();
    const { result } = renderHook(() => useRecompute(onDone));
    act(() => result.current.recompute());
    await waitFor(() => expect(result.current.note).toBe("2 AI estimates were requested. They will appear after you refresh this page."));
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(result.current.recomputing).toBe(false);

    recomputeEndpoint.mockResolvedValueOnce({ ...RECOMPUTE_FIXTURE, ai_estimates_scheduled: 0, ai_estimates_deferred: 3 });
    act(() => result.current.recompute());
    // The old note is cleared while the new request runs.
    expect(result.current.note).toBeNull();
    await waitFor(() => expect(result.current.note).toBe("3 AI estimates wait for tomorrow's limit."));
  });

  it("drops the note when the next recompute fails", async () => {
    recomputeEndpoint.mockResolvedValueOnce({ ...RECOMPUTE_FIXTURE, ai_estimates_scheduled: 1, ai_estimates_deferred: 0 });
    const { result } = renderHook(() => useRecompute(vi.fn()));
    act(() => result.current.recompute());
    await waitFor(() => expect(result.current.note).toBe("1 AI estimate was requested. It will appear after you refresh this page."));
    recomputeEndpoint.mockRejectedValueOnce(new Error("nope"));
    act(() => result.current.recompute());
    await waitFor(() => expect(result.current.error).toBe("Couldn't refresh the estimates. Please try again."));
    expect(result.current.note).toBeNull();
  });
});
