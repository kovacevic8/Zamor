import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { navigationMock, resetNavigation, router, setPathname } from "@/test/navigation";
import { addDays } from "@/lib/load/week";
import { BODY_AREAS_FIXTURE, FIXTURE_FALLBACK_REPORT_START, FIXTURE_RANGE_START, FIXTURE_TODAY, SAFETY_NOTES_FIXTURE } from "@/test/phase3Fixtures";
import type { WellnessCheckin } from "./types";

vi.mock("next/navigation", () => navigationMock);
vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));

import { createVocabulary, getSafetyInfo, getSorenessAreas, getWellness, putWellness } from "@/lib/api/endpoints";
import { resetFixtureState } from "@/test/fixtureEndpoints";
import {
  BODY_AREAS_FETCH_ERROR,
  CHECKIN_SAVE_ERROR,
  REGENERATE_LIMIT_MESSAGE,
  lastDaysRange,
  rememberPhrases,
  RESERVED_PHRASE_CODE,
  PHRASE_SAVE_ERROR,
  describePhrasesNotSaved,
  useRememberPhrase,
  type RememberOutcome,
  useBodyAreas,
  useRegenerateReport,
  useSafetyNotes,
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

  it("useVocabulary resolves the saved phrases sorted by phrase", async () => {
    const { result } = renderHook(() => useVocabulary());
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.data?.items.map((item) => item.phrase_normalized)).toEqual(["nordics", "red ball footwork", "s2s"]);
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
    await waitFor(() => expect(soreness.result.current.data?.guidance_by_area?.find((row) => row.area === "shoulder")?.show).toBe(true));
    // The reasons arrive as the API's own sentences.
    expect(soreness.result.current.data?.guidance_by_area?.find((row) => row.area === "shoulder")?.reason_details).toEqual([
      { code: "rated_high", text: "You rated it 7 or more." },
    ]);
  });

  it("useBodyAreas resolves the pain log's fixed lists, fetches nothing while disabled, and reports a failure", async () => {
    const areasGet = vi.mocked(getSorenessAreas);
    const { result, rerender } = renderHook(({ enabled }: { enabled: boolean }) => useBodyAreas(enabled), { initialProps: { enabled: false } });
    expect(result.current.loading).toBe(false);
    expect(areasGet).not.toHaveBeenCalled();
    rerender({ enabled: true });
    await waitFor(() => expect(result.current.data).toBe(BODY_AREAS_FIXTURE));
    expect(result.current.data?.areas).toHaveLength(18);
    expect(result.current.error).toBeNull();

    areasGet.mockRejectedValueOnce(new TypeError("offline"));
    const failed = renderHook(() => useBodyAreas());
    await waitFor(() => expect(failed.result.current.error).toBe(BODY_AREAS_FETCH_ERROR));
    expect(failed.result.current.data).toBeNull();
    // Retry fetches again.
    act(() => failed.result.current.reload());
    await waitFor(() => expect(failed.result.current.data).toBe(BODY_AREAS_FIXTURE));
    expect(failed.result.current.error).toBeNull();
  });

  it("useSafetyNotes resolves the two static notes; a failure leaves no notes and no blocking message", async () => {
    const infoGet = vi.mocked(getSafetyInfo);
    const { result } = renderHook(() => useSafetyNotes());
    await waitFor(() => expect(result.current.data).toBe(SAFETY_NOTES_FIXTURE));
    expect(result.current.data?.items.map((item) => item.shown_when)).toEqual(["area_head", "always"]);

    infoGet.mockClear();
    const disabled = renderHook(() => useSafetyNotes(false));
    expect(disabled.result.current.loading).toBe(false);
    expect(infoGet).not.toHaveBeenCalled();

    infoGet.mockRejectedValueOnce(new TypeError("offline"));
    const failed = renderHook(() => useSafetyNotes());
    await waitFor(() => expect(failed.result.current.loading).toBe(false));
    expect(failed.result.current.data).toBeNull();
    expect(failed.result.current.error ?? "").toBe("");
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
    // Ten seeded days: the API says there are not enough days to compare yet.
    expect(saved.value?.comparison?.stress).toMatchObject({ status: "not_enough_days", days_used: 10 });
    expect(saved.value?.vs_usual.stress).toBeNull();
    expect(result.current.error).toBeNull();
    // With 14 or more earlier days the saved check-in carries the API's comparison words.
    for (let back = 28; back > 12; back -= 1) {
      await putWellness(addDays(FIXTURE_TODAY, -back), { sleep_quality: 5, fatigue: 3, stress: 3, soreness: 3, note: null });
    }
    await act(async () => {
      saved.value = await result.current.saveCheckin(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 1, soreness: 3, sleep_hours: 7.5, note: null });
    });
    expect(saved.value?.comparison?.stress).toMatchObject({ status: "below", label: "below your usual" });
    expect(saved.value?.vs_usual.stress).toBe("below your usual");
    expect(saved.value?.sleep_hours).toBe(7.5);
    expect(wellnessPut).toHaveBeenLastCalledWith(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 1, soreness: 3, sleep_hours: 7.5, note: null });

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
    const remember = vi.fn(
      async (phrase: string): Promise<RememberOutcome> =>
        phrase === "bad"
          ? { ok: false, phrase, message: null }
          : { ok: true, item: { id: "v", phrase_normalized: phrase, canonical_id: "x", activity_name: "X", confirmed_at: "" } },
    );
    const failed = await rememberPhrases(remember, [
      { phrase: "good", canonicalId: "x" },
      { phrase: "bad", canonicalId: "x" },
    ]);
    expect(failed).toEqual([{ phrase: "bad", message: null }]);
    expect(remember).toHaveBeenCalledTimes(2);
    expect(await rememberPhrases(remember, [])).toEqual([]);
  });

  it("useRememberPhrase: a reserved_phrase 422 resolves with the API's message; other failures with null", async () => {
    const reserved = "That phrase is used for repeating a session, so it can't be saved.";
    vi.mocked(createVocabulary)
      .mockRejectedValueOnce(new ApiError({ status: 422, code: RESERVED_PHRASE_CODE, message: reserved }))
      .mockRejectedValueOnce(new ApiError({ status: 422, code: "unknown_activity", message: "Unknown activity." }));
    const { result } = renderHook(() => useRememberPhrase());

    let outcome: RememberOutcome | undefined;
    await act(async () => {
      outcome = await result.current.rememberPhrase("the usual", "tennis_serve_practice");
    });
    expect(outcome).toEqual({ ok: false, phrase: "the usual", message: reserved });
    expect(result.current.error).toBe(reserved);

    await act(async () => {
      outcome = await result.current.rememberPhrase("x", "nope");
    });
    expect(outcome).toEqual({ ok: false, phrase: "x", message: null });
    expect(result.current.error).toBe(PHRASE_SAVE_ERROR);

    await act(async () => {
      outcome = await result.current.rememberPhrase("Kick serves", "tennis_serve_practice");
    });
    expect(outcome).toMatchObject({ ok: true, item: { phrase_normalized: "kick serves" } });
    expect(result.current.error).toBeNull();
  });

  it("describePhrasesNotSaved: the API message for a reserved phrase, the generic sentence for the rest", () => {
    const generic = (phrases: readonly string[]) => `Generic: ${phrases.join(", ")}.`;
    const reserved = "That phrase is used for repeating a session, so it can't be saved.";
    expect(describePhrasesNotSaved([{ phrase: "the usual", message: reserved }], generic)).toBe(`“the usual”: ${reserved}`);
    expect(
      describePhrasesNotSaved(
        [
          { phrase: "a", message: null },
          { phrase: "same as last time", message: reserved },
        ],
        generic,
      ),
    ).toBe(`Generic: a. “same as last time”: ${reserved}`);
    expect(describePhrasesNotSaved([], generic)).toBe("");
  });
});
