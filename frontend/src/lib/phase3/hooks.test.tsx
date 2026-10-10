import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { FIXTURE_FALLBACK_REPORT_START, FIXTURE_RANGE_START, FIXTURE_TODAY } from "@/test/phase3Fixtures";
import type { WellnessCheckin } from "./types";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { getWellness, putWellness } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import {
  CHECKIN_SAVE_ERROR,
  REGENERATE_LIMIT_MESSAGE,
  lastDaysRange,
  rememberPhrases,
  useRegenerateReport,
  useSaveCheckin,
  useSoreness,
  useVocabulary,
  useWeeklyReport,
  useWellness,
} from "./hooks";

const wellnessGet = vi.mocked(getWellness);
const wellnessPut = vi.mocked(putWellness);

describe("Phase 3 hooks", () => {
  beforeEach(() => {
    resetNavigation();
    setPathname("/today");
    resetFixtureState();
  });

  it("lastDaysRange covers 14 days ending on the given day", () => {
    expect(lastDaysRange(FIXTURE_TODAY)).toEqual({ start: FIXTURE_RANGE_START, end: FIXTURE_TODAY });
    expect(lastDaysRange("2026-10-10", 7)).toEqual({ start: "2026-10-04", end: "2026-10-10" });
  });

  it("useVocabulary resolves the saved phrases newest first", async () => {
    const { result } = renderHook(() => useVocabulary());
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data?.items.map((item) => item.phrase_normalized)).toEqual(["red ball footwork", "s2s", "nordics"]);
  });

  it("useWellness and useSoreness fetch nothing until the range is known", async () => {
    const { result, rerender } = renderHook(({ range }: { range: { start: string; end: string } | null }) => useWellness(range), {
      initialProps: { range: null as { start: string; end: string } | null },
    });
    expect(result.current.loading).toBe(false);
    expect(wellnessGet).not.toHaveBeenCalled();
    rerender({ range: lastDaysRange(FIXTURE_TODAY) });
    await waitFor(() => expect(result.current.data?.items).toHaveLength(10));
    expect(wellnessGet).toHaveBeenCalledWith(FIXTURE_RANGE_START, FIXTURE_TODAY);

    const soreness = renderHook(() => useSoreness(lastDaysRange(FIXTURE_TODAY)));
    await waitFor(() => expect(soreness.result.current.data?.guidance_by_region.shoulder?.show).toBe(true));
  });

  it("useWeeklyReport resolves the report for the week, including the fallback state", async () => {
    const { result } = renderHook(() => useWeeklyReport(FIXTURE_FALLBACK_REPORT_START));
    await waitFor(() => expect(result.current.data?.status).toBe("fallback"));
  });

  it("useSaveCheckin resolves the saved check-in and reports failures with athlete-facing copy", async () => {
    const { result } = renderHook(() => useSaveCheckin());
    const saved: { value: WellnessCheckin | null } = { value: null };
    await act(async () => {
      saved.value = await result.current.saveCheckin(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: null });
    });
    expect(saved.value?.vs_usual.stress).toBe("below your usual");
    expect(result.current.error).toBeNull();

    wellnessPut.mockRejectedValueOnce(new TypeError("offline"));
    await act(async () => {
      saved.value = await result.current.saveCheckin(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: null });
    });
    expect(saved.value).toBeNull();
    expect(result.current.error).toBe(CHECKIN_SAVE_ERROR);
    expect(result.current.saving).toBe(false);

    wellnessPut.mockRejectedValueOnce(new ApiError({ status: 422, code: "validation_error", message: "note is too long" }));
    await act(async () => {
      await result.current.saveCheckin(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: "x" });
    });
    expect(result.current.error).toBe("note is too long");
    act(() => result.current.clearError());
    expect(result.current.error).toBeNull();
  });

  it("redirects to /login on a 401 instead of showing an error", async () => {
    wellnessPut.mockRejectedValueOnce(new ApiError({ status: 401, code: "not_authenticated", message: "Please log in." }));
    const { result } = renderHook(() => useSaveCheckin());
    await act(async () => {
      await result.current.saveCheckin(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: null });
    });
    expect(result.current.error).toBeNull();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?next=%2Ftoday"));
  });

  it("useRegenerateReport turns the daily limit (429) into 'You can regenerate again tomorrow.'", async () => {
    const { result } = renderHook(() => useRegenerateReport());
    for (let i = 0; i < 3; i += 1) {
      await act(async () => {
        await result.current.regenerateReport("2026-10-05");
      });
      expect(result.current.error).toBeNull();
    }
    await act(async () => {
      await result.current.regenerateReport("2026-10-05");
    });
    expect(result.current.error).toBe(REGENERATE_LIMIT_MESSAGE);
    expect(result.current.limitReached).toBe(true);
  });

  it("rememberPhrases runs every phrase and resolves to the ones that failed", async () => {
    const remember = vi.fn(async (phrase: string) =>
      phrase === "bad" ? null : { id: "v", phrase_normalized: phrase, canonical_id: "x", activity_name: "X", confirmed_at: "" },
    );
    const failed = await rememberPhrases(remember, [
      { phrase: "good", canonicalId: "x" },
      { phrase: "bad", canonicalId: "x" },
    ]);
    expect(failed).toEqual(["bad"]);
    expect(remember).toHaveBeenCalledTimes(2);
    expect(await rememberPhrases(remember, [])).toEqual([]);
  });
});
