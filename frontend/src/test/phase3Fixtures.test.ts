/**
 * Consistency of the Phase 3 fixtures and the stateful behaviour of the fixture endpoints
 * (`fixtureEndpoints.ts`): what the screens are tested against must behave like the API.
 */
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/client";
import {
  createSoreness,
  createVocabulary,
  deleteSoreness,
  deleteVocabulary,
  deleteWellness,
  getSoreness,
  getWeeklyLoad,
  getWeeklyReport,
  getWellness,
  listVocabulary,
  putWellness,
  regenerateWeeklyReport,
  resetFixtureState,
} from "./fixtureEndpoints";
import { FIXTURE_SESSION_IDS, FIXTURE_WEEK_START, WEEKLY_LOAD_FIXTURE, WEEKLY_SESSIONS_FIXTURE } from "./loadFixtures";
import {
  FIXTURE_FALLBACK_REPORT_START,
  FIXTURE_TODAY,
  FIXTURE_UNAVAILABLE_REPORT_START,
  GUIDANCE_MESSAGE_FIXTURE,
  REGENERATE_DAILY_LIMIT,
  SAFE_FALLBACK_FIXTURE,
  SORENESS_RANGE_FIXTURE,
  VOCABULARY_FIXTURE,
  WEEKLY_REPORT_FALLBACK_FIXTURE,
  WEEKLY_REPORT_FIXTURE,
  WEEKLY_REPORT_UNAVAILABLE_FIXTURE,
  WELLNESS_RANGE_FIXTURE,
  baselinesAsOf,
  describeVsUsualValue,
  guidanceAsOf,
  normalizePhrase,
  seededWellness,
} from "./phase3Fixtures";

describe("Phase 3 fixtures", () => {
  it("has three saved phrases, sorted by phrase like the API, mapped to knowledge-base activities by name", () => {
    expect(VOCABULARY_FIXTURE.items).toHaveLength(3);
    const phrases = VOCABULARY_FIXTURE.items.map((item) => item.phrase_normalized);
    expect(phrases).toEqual([...phrases].sort());
    expect(VOCABULARY_FIXTURE.items[1]).toMatchObject({ phrase_normalized: "red ball footwork", activity_name: "Tennis footwork drill" });
  });

  it("normalises phrases like the backend: lower case, letters and digits, single spaces", () => {
    expect(normalizePhrase("Red-Ball  Footwork!")).toBe("red ball footwork");
    expect(normalizePhrase("  S2S ")).toBe("s2s");
    expect(normalizePhrase("!!!")).toBe("");
  });

  it("seeds ten check-ins in the 14 days before today, compared with the days before each", () => {
    expect(WELLNESS_RANGE_FIXTURE.items).toHaveLength(10);
    expect(WELLNESS_RANGE_FIXTURE.items.every((item) => item.date >= WELLNESS_RANGE_FIXTURE.start && item.date < FIXTURE_TODAY)).toBe(true);
    // The first logged days have no baseline yet (fewer than three earlier days).
    expect(WELLNESS_RANGE_FIXTURE.items[0]?.vs_usual.sleep_quality).toBeNull();
    expect(WELLNESS_RANGE_FIXTURE.items[2]?.vs_usual.sleep_quality).toBeNull();
    expect(WELLNESS_RANGE_FIXTURE.items[3]?.vs_usual.sleep_quality).toBe("above your usual");
    // The 28-day means as of today: 10 logged days.
    expect(WELLNESS_RANGE_FIXTURE.baselines).toEqual([
      { metric: "sleep_quality", mean_28d: 4.9, days_logged: 10 },
      { metric: "fatigue", mean_28d: 3.4, days_logged: 10 },
      { metric: "stress", mean_28d: 2.8, days_logged: 10 },
      { metric: "soreness", mean_28d: 3.2, days_logged: 10 },
    ]);
  });

  it("baselines exclude the reference day and need three logged days; descriptors use a 0.5 tolerance", () => {
    const entries = seededWellness();
    expect(baselinesAsOf(entries, "2026-09-30").every((b) => b.mean_28d === null && b.days_logged === 2)).toBe(true);
    expect(baselinesAsOf(entries, "2026-10-01")[0]).toEqual({ metric: "sleep_quality", mean_28d: 4.67, days_logged: 3 });
    expect(describeVsUsualValue(5, 4.9)).toBe("about your usual");
    expect(describeVsUsualValue(5, 4.5)).toBe("about your usual");
    expect(describeVsUsualValue(5, 4.4)).toBe("above your usual");
    expect(describeVsUsualValue(2, 2.8)).toBe("below your usual");
    expect(describeVsUsualValue(5, null)).toBeNull();
  });

  it("marks severe pain and three consecutive pain days, never soreness, with the backend's message", () => {
    const { items, guidance_by_region } = SORENESS_RANGE_FIXTURE;
    expect(items).toHaveLength(7);
    const shoulder = items.find((entry) => entry.region_id === "shoulder")!;
    expect(shoulder.guidance).toEqual({ show: true, reasons: ["severe"], message: GUIDANCE_MESSAGE_FIXTURE });
    const kneeDays = items.filter((entry) => entry.region_id === "knee");
    expect(kneeDays.map((entry) => entry.guidance.show)).toEqual([false, false, true]);
    expect(kneeDays[2]?.guidance.reasons).toEqual(["persistent"]);
    expect(items.find((entry) => entry.region_id === "quadriceps")?.guidance).toEqual({ show: false, reasons: [], message: null });
    expect(guidance_by_region.shoulder?.show).toBe(true);
    expect(guidance_by_region.knee?.reasons).toEqual(["persistent"]);
    expect(guidance_by_region.quadriceps?.show).toBe(false);
    // Soreness rated 9 is still not pain.
    expect(guidanceAsOf([{ date: FIXTURE_TODAY, region_id: "calves", severity: 9, kind: "soreness" }], "calves", FIXTURE_TODAY).show).toBe(false);
    // The window is seven days: an old severe entry no longer counts.
    expect(guidanceAsOf([{ date: "2026-10-01", region_id: "elbow", severity: 9, kind: "pain" }], "elbow", FIXTURE_TODAY).show).toBe(false);
  });

  it("writes a narrative whose every paragraph cites a session of the week; the fallback carries SAFE_FALLBACK", () => {
    const ids = new Set(WEEKLY_SESSIONS_FIXTURE.map((session) => session.session_id));
    for (const paragraph of WEEKLY_REPORT_FIXTURE.paragraphs) {
      expect(paragraph.session_ids.length).toBeGreaterThan(0);
      for (const id of paragraph.session_ids) expect(ids.has(id)).toBe(true);
    }
    expect(WEEKLY_REPORT_FIXTURE.paragraphs[0]?.session_ids).toEqual([FIXTURE_SESSION_IDS.monday]);
    expect(WEEKLY_REPORT_FALLBACK_FIXTURE.status).toBe("fallback");
    expect(WEEKLY_REPORT_FALLBACK_FIXTURE.paragraphs.map((p) => p.text)).toEqual([SAFE_FALLBACK_FIXTURE]);
    expect(WEEKLY_REPORT_UNAVAILABLE_FIXTURE).toMatchObject({ status: "unavailable", paragraphs: [], generated_at: null });
  });

  it("carries the engine 0.2.4 per-region baselines on the fixture week", () => {
    const quads = WEEKLY_LOAD_FIXTURE.regions.find((region) => region.region_id === "quadriceps")!;
    expect(quads).toMatchObject({ change_vs_4_week_average_pct: 22.4, change_vs_previous_week_pct: null });
    expect(WEEKLY_LOAD_FIXTURE.regions.find((region) => region.region_id === "ankle_foot")).toMatchObject({ change_vs_4_week_average_pct: null });
  });
});

describe("fixture endpoints (Phase 3 state)", () => {
  beforeEach(() => {
    resetFixtureState();
  });

  it("serves per-region previous-week deltas like the API: null after the empty week, 0 after a repeat", async () => {
    const afterEmpty = await getWeeklyLoad(FIXTURE_WEEK_START);
    expect(afterEmpty.regions.every((region) => region.change_vs_previous_week_pct === null)).toBe(true);
    const afterRepeat = await getWeeklyLoad("2026-10-12");
    const quads = afterRepeat.regions.find((region) => region.region_id === "quadriceps")!;
    expect(quads).toMatchObject({ change_vs_previous_week_pct: 0, change_vs_4_week_average_pct: 22.4 });
  });

  it("upserts vocabulary by normalised phrase, lists sorted by phrase and deletes", async () => {
    const created = await createVocabulary({ phrase: "Red-Ball Footwork", canonical_id: "tennis_side_to_side_drill" });
    expect(created).toMatchObject({ id: VOCABULARY_FIXTURE.items[1]!.id, phrase_normalized: "red ball footwork", activity_name: "Side-to-side groundstroke drill" });
    let list = await listVocabulary();
    expect(list.items).toHaveLength(3);
    expect(list.items.find((item) => item.id === created.id)?.canonical_id).toBe("tennis_side_to_side_drill");

    const added = await createVocabulary({ phrase: "Kick serves", canonical_id: "tennis_serve_practice" });
    list = await listVocabulary();
    expect(list.items.map((item) => item.phrase_normalized)).toEqual(["kick serves", "nordics", "red ball footwork", "s2s"]);
    await deleteVocabulary(added.id);
    expect((await listVocabulary()).items).toHaveLength(3);
    await expect(deleteVocabulary("nope")).rejects.toMatchObject({ status: 404 });
    await expect(createVocabulary({ phrase: "serves", canonical_id: "unknown_drill" })).rejects.toMatchObject({ status: 422 });
    await expect(createVocabulary({ phrase: "!!!", canonical_id: "tennis_serve_practice" })).rejects.toMatchObject({ status: 422 });
    await expect(createVocabulary({ phrase: "The usual!", canonical_id: "tennis_serve_practice" })).rejects.toMatchObject({
      status: 422,
      code: "reserved_phrase",
    });
  });

  it("stores a check-in, compares it with the days before, lists it in range and deletes it", async () => {
    const saved = await putWellness(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 2, soreness: 4, note: "" });
    expect(saved.note).toBeNull();
    expect(saved.vs_usual).toEqual({
      sleep_quality: "about your usual",
      fatigue: "about your usual",
      stress: "below your usual",
      soreness: "above your usual",
    });
    const range = await getWellness(FIXTURE_TODAY, FIXTURE_TODAY);
    expect(range.items).toHaveLength(1);
    expect(range.items[0]?.date).toBe(FIXTURE_TODAY);
    expect(range.baselines[0]).toEqual({ metric: "sleep_quality", mean_28d: 4.9, days_logged: 10 });
    await deleteWellness(FIXTURE_TODAY);
    expect((await getWellness(FIXTURE_TODAY, FIXTURE_TODAY)).items).toHaveLength(0);
    await expect(deleteWellness("1999-01-01")).rejects.toMatchObject({ status: 404 });
  });

  it("stores a soreness entry with the guidance as of its date, lists it and deletes it", async () => {
    const entry = await createSoreness({ date: FIXTURE_TODAY, region_id: "quadriceps", severity: 8, kind: "pain", note: null });
    expect(entry.region_name).toBe("Quadriceps");
    expect(entry.guidance).toEqual({ show: true, reasons: ["severe"], message: GUIDANCE_MESSAGE_FIXTURE });
    const range = await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY);
    expect(range.items).toHaveLength(8);
    expect(range.guidance_by_region.quadriceps?.show).toBe(true);
    await deleteSoreness(entry.id);
    expect((await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY)).guidance_by_region.quadriceps?.show).toBe(false);
    await expect(deleteSoreness("nope")).rejects.toMatchObject({ status: 404 });
  });

  it("answers ok, fallback and unavailable reports and limits regeneration to three a day", async () => {
    expect((await getWeeklyReport(FIXTURE_WEEK_START)).status).toBe("ok");
    expect((await getWeeklyReport("2026-10-12")).week_start).toBe("2026-10-12");
    expect((await getWeeklyReport(FIXTURE_FALLBACK_REPORT_START)).status).toBe("fallback");
    expect((await getWeeklyReport(FIXTURE_UNAVAILABLE_REPORT_START)).status).toBe("unavailable");
    for (let i = 0; i < REGENERATE_DAILY_LIMIT; i += 1) {
      expect((await regenerateWeeklyReport(FIXTURE_WEEK_START)).status).toBe("ok");
    }
    await expect(regenerateWeeklyReport(FIXTURE_WEEK_START)).rejects.toBeInstanceOf(ApiError);
    await expect(regenerateWeeklyReport(FIXTURE_WEEK_START)).rejects.toMatchObject({ status: 429, code: "regenerate_limit" });
    // Another week has its own budget; a reset restores this one.
    expect((await regenerateWeeklyReport("2026-10-12")).status).toBe("ok");
    resetFixtureState();
    expect((await regenerateWeeklyReport(FIXTURE_WEEK_START)).status).toBe("ok");
  });
});
