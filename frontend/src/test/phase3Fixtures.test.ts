/**
 * Consistency of the Phase 3 fixtures and the stateful behaviour of the fixture endpoints
 * (`fixtureEndpoints.ts`): what the screens are tested against must behave like the API.
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { addDays } from "@/lib/load/week";
import type { SorenessEntry } from "@/lib/phase3/types";
import { ApiError } from "@/lib/api/client";
import {
  createSoreness,
  createVocabulary,
  deleteSoreness,
  deleteVocabulary,
  deleteWellness,
  getSafetyInfo,
  getSoreness,
  getSorenessAreas,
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
  BODY_AREAS_FIXTURE,
  COMPARISON_MIN_DAYS,
  FIXTURE_RATED_HIGH_AREA,
  FIXTURE_SEVERAL_DAYS_AREA,
  REASON_TEXT_FIXTURE,
  SAFETY_NOTES_FIXTURE,
  baselinesAsOf,
  checkinWithUsual,
  comparisonOf,
  guidanceAsOf,
  guidanceByArea,
  guidanceFor,
  normalizePhrase,
  reasonCodes,
  seededWellness,
  sleepSummaryAsOf,
  sorenessRow,
} from "./phase3Fixtures";

const BACKEND = join(__dirname, "..", "..", "..", "backend");

function backendSource(...path: string[]): string {
  return readFileSync(join(BACKEND, ...path), "utf8");
}

/** `NAME = ( "..." "..." )` in a Python source, joined like Python joins adjacent literals. */
function pyParenString(source: string, name: string): string {
  const block = new RegExp(`^${name} = \\(\\n([\\s\\S]*?)\\n\\)`, "m").exec(source)?.[1];
  if (!block) throw new Error(`${name} not found`);
  return [...block.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((match) => match[1]).join("");
}

/** `NAME: dict[...] = { "key": "value", ... }` in a Python source, as ordered `[key, value]` pairs. */
function pyStringDict(source: string, name: string): Array<[string, string]> {
  const block = new RegExp(`^${name}: [^\\n]*= \\{\\n([\\s\\S]*?)\\n\\}`, "m").exec(source)?.[1];
  if (!block) throw new Error(`${name} not found`);
  const lines = block.split("\n").filter((line) => line.trim().length > 0);
  return lines.map((line) => {
    const match = /^\s*"([^"]+)": "((?:[^"\\]|\\.)*)",$/.exec(line);
    if (!match) throw new Error(`${name}: cannot read the line ${line}`);
    return [match[1]!, match[2]!];
  });
}

/** `NAME = Literal[ "a", "b", ... ]` (multi-line) in a Python source, in order. */
function pyLiteral(source: string, name: string): string[] {
  const block = new RegExp(`^${name} = Literal\\[\\n?([\\s\\S]*?)\\n?\\]`, "m").exec(source)?.[1];
  if (!block) throw new Error(`${name} not found`);
  return [...block.matchAll(/"([^"]+)"/g)].map((match) => match[1]!);
}

/** A check-in row for the rule helpers. */
function day(date: string, sleep_quality: number, fatigue: number, stress: number, soreness: number, sleep_hours: number | null = null) {
  return { date, sleep_quality, fatigue, stress, soreness, sleep_hours, note: null };
}

/** `count` days ending the day before `before`, all with the same values. */
function steadyDays(before: string, count: number, sleep_hours: number | null = null) {
  return Array.from({ length: count }, (_, index) => day(addDays(before, -(count - index)), 5, 3, 3, 3, sleep_hours));
}

type RuleEntry = Pick<SorenessEntry, "date" | "severity" | "kind" | "participation" | "flags" | "area" | "side">;

function pain(date: string, severity: number, extra: Partial<RuleEntry> = {}): RuleEntry {
  return { date, severity, kind: "pain", participation: null, flags: [], area: "knee", side: null, ...extra };
}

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

  it("seeds ten check-ins in the 14 days before today, none with enough earlier days to compare", () => {
    expect(WELLNESS_RANGE_FIXTURE.items).toHaveLength(10);
    expect(WELLNESS_RANGE_FIXTURE.items.every((item) => item.date >= WELLNESS_RANGE_FIXTURE.start && item.date < FIXTURE_TODAY)).toBe(true);
    // Ten days are fewer than the 14 a comparison needs: every item says so, with the days it had.
    WELLNESS_RANGE_FIXTURE.items.forEach((item, index) => {
      for (const metric of ["sleep_quality", "fatigue", "stress", "soreness"] as const) {
        expect(item.comparison?.[metric]).toEqual({ status: "not_enough_days", label: "not enough days yet", days_used: index, mean_28d: null, sd_28d: null });
        expect(item.vs_usual[metric]).toBeNull();
      }
      // No hours slept in the seed: nothing to compare and no summary.
      expect(item.sleep_hours).toBeNull();
      expect(item.comparison?.sleep_hours).toBeNull();
      expect(item.sleep).toMatchObject({ mean_7d: null, days_7d: 0 });
    });
    // The 28-day means as of today: 10 logged days, so a mean but no standard deviation yet.
    expect(WELLNESS_RANGE_FIXTURE.baselines).toEqual([
      { metric: "sleep_quality", mean_28d: 4.9, days_logged: 10, sd_28d: null },
      { metric: "fatigue", mean_28d: 3.4, days_logged: 10, sd_28d: null },
      { metric: "stress", mean_28d: 2.8, days_logged: 10, sd_28d: null },
      { metric: "soreness", mean_28d: 3.2, days_logged: 10, sd_28d: null },
    ]);
    expect(WELLNESS_RANGE_FIXTURE.sleep).toEqual({ mean_7d: null, days_7d: 0, mean_28d: null, sd_28d: null, days_logged: 0 });
  });

  it("baselines exclude the reference day and need three logged days; comparisons need 14 and one standard deviation", () => {
    const entries = seededWellness();
    expect(baselinesAsOf(entries, "2026-09-30").every((b) => b.mean_28d === null && b.days_logged === 2)).toBe(true);
    expect(baselinesAsOf(entries, "2026-10-01")[0]).toEqual({ metric: "sleep_quality", mean_28d: 4.67, days_logged: 3, sd_28d: null });

    expect(COMPARISON_MIN_DAYS).toBe(14);
    // 13 days: never above or below, however far the value is.
    expect(comparisonOf(7, Array.from({ length: 13 }, () => 1))).toEqual({ status: "not_enough_days", label: "not enough days yet", days_used: 13, mean_28d: null, sd_28d: null });
    // 14 days, mean 5, sample standard deviation 1.04: one whole point away is still "about".
    const spread = [4, 4, 4, 4, 4, 4, 4, 6, 6, 6, 6, 6, 6, 6];
    expect(comparisonOf(5, spread)).toEqual({ status: "about", label: "about your usual", days_used: 14, mean_28d: 5, sd_28d: 1.04 });
    expect(comparisonOf(6, spread).status).toBe("about");
    expect(comparisonOf(4, spread).status).toBe("about");
    expect(comparisonOf(7, spread)).toMatchObject({ status: "above", label: "above your usual" });
    expect(comparisonOf(3, spread)).toMatchObject({ status: "below", label: "below your usual" });
    // A standard deviation of 0: any different value is above or below, the same value is "about".
    const flat = Array.from({ length: 14 }, () => 5);
    expect(comparisonOf(5, flat)).toEqual({ status: "about", label: "about your usual", days_used: 14, mean_28d: 5, sd_28d: 0 });
    expect(comparisonOf(5.5, flat).status).toBe("above");
    expect(comparisonOf(4.5, flat).status).toBe("below");
  });

  it("compares a check-in with the 28 days before it only, hours slept included, and summarises the hours", () => {
    const earlier = steadyDays(FIXTURE_TODAY, 14, 7.5);
    const checkin = checkinWithUsual(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 4, stress: 2, soreness: 3, sleep_hours: 6, note: null }, earlier);
    expect(checkin.comparison).toMatchObject({
      sleep_quality: { status: "about", days_used: 14 },
      fatigue: { status: "above", label: "above your usual" },
      stress: { status: "below", label: "below your usual" },
      soreness: { status: "about" },
      sleep_hours: { status: "below", label: "below your usual", days_used: 14, mean_28d: 7.5, sd_28d: 0 },
    });
    // `vs_usual` repeats the labels of the four ratings.
    expect(checkin.vs_usual).toEqual({ sleep_quality: "about your usual", fatigue: "above your usual", stress: "below your usual", soreness: "about your usual" });
    // Six days of 7.5 h and today's 6 h in the 7 days ending today; the 28 days before exclude today.
    expect(checkin.sleep).toEqual({ mean_7d: 7.29, days_7d: 7, mean_28d: 7.5, sd_28d: 0, days_logged: 14 });
    expect(checkin.sleep_hours).toBe(6);

    // No hours on the day: nothing to compare for hours, the ratings are unaffected.
    const withoutHours = checkinWithUsual(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 4, stress: 2, soreness: 3, note: null }, earlier);
    expect(withoutHours.sleep_hours).toBeNull();
    expect(withoutHours.comparison?.sleep_hours).toBeNull();
    expect(withoutHours.comparison?.fatigue?.status).toBe("above");
    // Hours logged on only some earlier days: the hours comparison counts those days alone.
    const fewHours = [...steadyDays(addDays(FIXTURE_TODAY, -5), 9), ...steadyDays(FIXTURE_TODAY, 5, 8)];
    const partial = checkinWithUsual(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 3, soreness: 3, sleep_hours: 4, note: null }, fewHours);
    expect(partial.comparison?.sleep_hours).toMatchObject({ status: "not_enough_days", days_used: 5 });
    expect(partial.comparison?.fatigue).toMatchObject({ status: "about", days_used: 14 });
    // Days older than 28 before the date never count.
    const old = steadyDays(addDays(FIXTURE_TODAY, -28), 14);
    expect(checkinWithUsual(FIXTURE_TODAY, { sleep_quality: 1, fatigue: 7, stress: 7, soreness: 7, note: null }, old).comparison?.fatigue).toMatchObject({ status: "not_enough_days", days_used: 0 });
    expect(sleepSummaryAsOf([day(addDays(FIXTURE_TODAY, -7), 5, 3, 3, 3, 9), day(FIXTURE_TODAY, 5, 3, 3, 3, 7)], FIXTURE_TODAY)).toEqual({ mean_7d: 7, days_7d: 1, mean_28d: null, sd_28d: null, days_logged: 1 });
  });

  it("gives each seeded area its guidance with the reason in the backend's words, never for soreness alone", () => {
    const { items, guidance_by_region } = SORENESS_RANGE_FIXTURE;
    const guidance_by_area = SORENESS_RANGE_FIXTURE.guidance_by_area ?? [];
    expect(items).toHaveLength(7);
    // Seeded entries are old rows: a load region only; the area is the one the region maps to.
    expect(items.map((entry) => [entry.region_id, entry.area, entry.area_name, entry.side])).toEqual([
      ["calves", "lower_leg", "Lower leg", null],
      ["hamstrings", "thigh", "Thigh", null],
      ["knee", "knee", "Knee", null],
      ["knee", "knee", "Knee", null],
      ["knee", "knee", "Knee", null],
      ["shoulder", "shoulder", "Shoulder", null],
      ["quadriceps", "thigh", "Thigh", null],
    ]);
    const shoulder = items.find((entry) => entry.area === FIXTURE_RATED_HIGH_AREA)!;
    expect(shoulder.guidance).toEqual({
      show: true,
      reasons: ["rated_high"],
      reason_details: [{ code: "rated_high", text: "You rated it 7 or more." }],
      message: GUIDANCE_MESSAGE_FIXTURE,
    });
    const kneeDays = items.filter((entry) => entry.area === FIXTURE_SEVERAL_DAYS_AREA);
    expect(kneeDays.map((entry) => entry.guidance.show)).toEqual([false, false, true]);
    expect(kneeDays[2]?.guidance.reasons).toEqual(["several_days"]);
    expect(kneeDays[2]?.guidance.reason_details).toEqual([{ code: "several_days", text: "Logged on 3 or more days this week." }]);
    expect(items.find((entry) => entry.region_id === "quadriceps")?.guidance).toEqual({ show: false, reasons: [], reason_details: [], message: null });

    // One row per area and side, in the areas' display order; the sentence only with a reason.
    expect(guidance_by_area.map((row) => [row.area, row.area_name, row.side, row.show, row.reasons])).toEqual([
      ["shoulder", "Shoulder", null, true, ["rated_high"]],
      ["thigh", "Thigh", null, false, []],
      ["knee", "Knee", null, true, ["several_days"]],
      ["lower_leg", "Lower leg", null, false, []],
    ]);
    for (const row of guidance_by_area) {
      expect(row.message).toBe(row.show ? GUIDANCE_MESSAGE_FIXTURE : null);
      expect(row.reason_details?.map((detail) => detail.text)).toEqual(row.reasons.map((code) => REASON_TEXT_FIXTURE[code]));
    }
    expect(guidance_by_region.shoulder?.show).toBe(true);
    expect(guidance_by_region.knee?.reasons).toEqual(["several_days"]);
    expect(guidance_by_region.quadriceps?.show).toBe(false);
  });

  it("applies the backend's reason rules: rating, days, span, the training answer and ticks", () => {
    const today = FIXTURE_TODAY;
    const back = (days: number) => addDays(today, -days);
    expect(guidanceFor([])).toEqual({ show: false, reasons: [], reason_details: [], message: null });

    // rated_high: a pain entry rated 7 or more in the 7 days ending on the date; 6 is not, soreness is not.
    expect(reasonCodes([pain(today, 7)], today)).toEqual(["rated_high"]);
    expect(reasonCodes([pain(today, 6)], today)).toEqual([]);
    expect(reasonCodes([pain(back(6), 9)], today)).toEqual(["rated_high"]);
    expect(reasonCodes([pain(back(7), 9)], today)).toEqual([]);
    expect(reasonCodes([pain(today, 9, { kind: "soreness" })], today)).toEqual([]);
    // Entries dated after the reference date never count.
    expect(reasonCodes([pain(today, 9)], back(1))).toEqual([]);

    // several_days: pain on 3 or more days of the 7, not necessarily consecutive; two entries on one day are one day.
    expect(reasonCodes([pain(back(6), 2), pain(back(3), 2), pain(today, 2)], today)).toEqual(["several_days"]);
    expect(reasonCodes([pain(back(3), 2), pain(today, 2), pain(today, 3)], today)).toEqual([]);
    expect(reasonCodes([pain(back(7), 2), pain(back(3), 2), pain(today, 2)], today)).toEqual([]);
    expect(reasonCodes([pain(back(6), 2, { kind: "soreness" }), pain(back(3), 2), pain(today, 2)], today)).toEqual([]);

    // over_three_weeks: 3 or more pain entries, first and last more than 21 days apart, the last within 14 days.
    expect(reasonCodes([pain(back(30), 2), pain(back(15), 2), pain(back(2), 2)], today)).toEqual(["over_three_weeks"]);
    expect(reasonCodes([pain(back(21), 2), pain(back(10), 2), pain(today, 2)], today)).toEqual([]);
    expect(reasonCodes([pain(back(30), 2), pain(today, 2)], today)).toEqual([]);
    expect(reasonCodes([pain(back(41), 2), pain(back(30), 2), pain(back(14), 2)], today)).toEqual([]);
    // Nothing reads further back than 42 days.
    expect(reasonCodes([pain(back(42), 2), pain(back(10), 2), pain(today, 2)], today)).toEqual([]);

    // changed_training: "could not train" once, or "did less" twice, in 14 days; for soreness and pain alike.
    expect(reasonCodes([pain(today, 1, { kind: "soreness", participation: "could_not_train" })], today)).toEqual(["changed_training"]);
    expect(reasonCodes([pain(today, 1, { participation: "reduced" })], today)).toEqual([]);
    expect(reasonCodes([pain(back(13), 1, { participation: "reduced" }), pain(today, 1, { kind: "soreness", participation: "reduced" })], today)).toEqual(["changed_training"]);
    expect(reasonCodes([pain(back(14), 1, { participation: "reduced" }), pain(today, 1, { participation: "reduced" })], today)).toEqual([]);
    expect(reasonCodes([pain(today, 1, { participation: "full_with_symptoms" }), pain(back(1), 1, { participation: "none" })], today)).toEqual([]);

    // Ticks: any tick in 14 days, on soreness too; reasons come out in the backend's order.
    expect(reasonCodes([pain(back(13), 1, { kind: "soreness", flags: ["swelling"] })], today)).toEqual(["flag:swelling"]);
    expect(reasonCodes([pain(back(14), 1, { flags: ["swelling"] })], today)).toEqual([]);
    expect(reasonCodes([pain(today, 8, { flags: ["sudden_onset", "night_pain"], participation: "could_not_train" })], today)).toEqual([
      "changed_training",
      "flag:night_pain",
      "flag:sudden_onset",
      "rated_high",
    ]);

    // One evaluation is about one area and one side: left and right never add up.
    const knees = [pain(back(2), 2, { side: "left" }), pain(back(1), 2, { side: "left" }), pain(today, 2, { side: "right" }), pain(today, 8, { area: "ankle", side: "left" })];
    expect(guidanceAsOf(knees, { area: "knee", side: "left" }, today).show).toBe(false);
    expect(guidanceAsOf(knees, { area: "knee", side: "right" }, today).show).toBe(false);
    expect(guidanceAsOf(knees, { area: "ankle", side: "left" }, today).reasons).toEqual(["rated_high"]);
    expect(guidanceAsOf([...knees, pain(today, 2, { side: "left" })], { area: "knee", side: "left" }, today)).toEqual(guidanceFor(["several_days"]));
  });

  it("lists guidance per area and side in display order: two sides of one area are two rows", () => {
    const rows = [
      sorenessRow({ id: "a", date: FIXTURE_TODAY, area: "knee", side: "right", severity: 8, kind: "pain", note: null }),
      sorenessRow({ id: "b", date: FIXTURE_TODAY, area: "knee", side: "left", severity: 2, kind: "pain", note: null }),
      sorenessRow({ id: "c", date: FIXTURE_TODAY, area: "head", severity: 1, kind: "soreness", note: null, flags: ["night_pain"] }),
      sorenessRow({ id: "d", date: FIXTURE_TODAY, area: "knee", severity: 2, kind: "pain", note: null }),
    ];
    const entries: SorenessEntry[] = rows.map((row) => ({ ...row, guidance: guidanceAsOf(rows, row, row.date) }));
    expect(entries[0]).toMatchObject({ area: "knee", area_name: "Knee", side: "right", region_id: null, region_name: "Knee", participation: null, flags: [] });
    expect(guidanceByArea(entries, FIXTURE_TODAY, FIXTURE_TODAY).map((row) => [row.area, row.area_name, row.side, row.reasons])).toEqual([
      ["head", "Head", null, ["flag:night_pain"]],
      ["knee", "Knee", "left", []],
      ["knee", "Knee", "right", ["rated_high"]],
      ["knee", "Knee", null, []],
    ]);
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
    expect(saved.sleep_hours).toBeNull();
    // Ten seeded days: nothing to compare with yet.
    expect(saved.vs_usual).toEqual({ sleep_quality: null, fatigue: null, stress: null, soreness: null });
    expect(saved.comparison?.fatigue).toEqual({ status: "not_enough_days", label: "not enough days yet", days_used: 10, mean_28d: null, sd_28d: null });
    expect(saved.comparison?.sleep_hours).toBeNull();
    const range = await getWellness(FIXTURE_TODAY, FIXTURE_TODAY);
    expect(range.items).toHaveLength(1);
    expect(range.items[0]?.date).toBe(FIXTURE_TODAY);
    expect(range.baselines[0]).toEqual({ metric: "sleep_quality", mean_28d: 4.9, days_logged: 10, sd_28d: null });
    await deleteWellness(FIXTURE_TODAY);
    expect((await getWellness(FIXTURE_TODAY, FIXTURE_TODAY)).items).toHaveLength(0);
    await expect(deleteWellness("1999-01-01")).rejects.toMatchObject({ status: 404 });
  });

  it("compares a check-in once 14 earlier days are stored, and keeps hours slept", async () => {
    // 16 more days before the seeded ten, all inside the 28 days before today.
    for (let back = 28; back > 12; back -= 1) {
      await putWellness(addDays(FIXTURE_TODAY, -back), { sleep_quality: 5, fatigue: 3, stress: 3, soreness: 3, sleep_hours: 7.5, note: null });
    }
    const saved = await putWellness(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 5, stress: 1, soreness: 3, sleep_hours: 6, note: null });
    expect(saved.comparison).toMatchObject({
      sleep_quality: { status: "about", label: "about your usual", days_used: 26 },
      fatigue: { status: "above", label: "above your usual", days_used: 26 },
      stress: { status: "below", label: "below your usual", days_used: 26 },
      soreness: { status: "about", label: "about your usual", days_used: 26 },
      sleep_hours: { status: "below", label: "below your usual", days_used: 16, mean_28d: 7.5, sd_28d: 0 },
    });
    expect(saved.vs_usual).toEqual({ sleep_quality: "about your usual", fatigue: "above your usual", stress: "below your usual", soreness: "about your usual" });
    expect(saved.sleep_hours).toBe(6);
    expect(saved.sleep).toEqual({ mean_7d: 6, days_7d: 1, mean_28d: 7.5, sd_28d: 0, days_logged: 16 });
    const range = await getWellness(FIXTURE_TODAY, FIXTURE_TODAY);
    expect(range.sleep).toEqual(saved.sleep);
    expect(range.baselines[0]).toMatchObject({ metric: "sleep_quality", days_logged: 26 });
    expect(range.baselines[0]?.sd_28d).not.toBeNull();
    // Saving the day again replaces it; it is never compared with itself.
    const again = await putWellness(FIXTURE_TODAY, { sleep_quality: 5, fatigue: 3, stress: 3, soreness: 3, note: null });
    expect(again.comparison?.fatigue).toMatchObject({ status: "about", days_used: 26 });
    expect(again.sleep_hours).toBeNull();
    expect(again.sleep).toMatchObject({ mean_7d: null, days_7d: 0 });
  });

  it("stores a soreness entry by area and side with the guidance as of its date, lists it and deletes it", async () => {
    const entry = await createSoreness({ date: FIXTURE_TODAY, area: "thigh", side: "left", severity: 8, kind: "pain", participation: "reduced", flags: ["swelling"], note: "" });
    expect(entry).toMatchObject({ area: "thigh", area_name: "Thigh", side: "left", region_id: null, participation: "reduced", flags: ["swelling"], note: null });
    const expected = {
      show: true,
      reasons: ["flag:swelling", "rated_high"],
      reason_details: [
        { code: "flag:swelling", text: "You ticked: swollen." },
        { code: "rated_high", text: "You rated it 7 or more." },
      ],
      message: GUIDANCE_MESSAGE_FIXTURE,
    };
    expect(entry.guidance).toEqual(expected);
    expect(entry.guidance_today).toEqual(expected);
    const range = await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY);
    expect(range.items).toHaveLength(8);
    // The seeded thigh rows have no side: the left thigh is its own row.
    const thigh = (range.guidance_by_area ?? []).filter((row) => row.area === "thigh");
    expect(thigh.map((row) => [row.side, row.show])).toEqual([["left", true], [null, false]]);
    await deleteSoreness(entry.id);
    const after = await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY);
    expect((after.guidance_by_area ?? []).filter((row) => row.area === "thigh").map((row) => [row.side, row.show])).toEqual([[null, false]]);
    await expect(deleteSoreness("nope")).rejects.toMatchObject({ status: 404 });
  });

  it("still stores an entry sent with a load region only, under the area the region maps to", async () => {
    const entry = await createSoreness({ date: FIXTURE_TODAY, region_id: "quadriceps", severity: 8, kind: "pain", note: null });
    expect(entry).toMatchObject({ region_id: "quadriceps", region_name: "Quadriceps", area: "thigh", area_name: "Thigh", side: null, participation: null, flags: [] });
    expect(entry.guidance.reasons).toEqual(["rated_high"]);
    const range = await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY);
    expect(range.guidance_by_region.quadriceps?.show).toBe(true);
    expect(range.guidance_by_area?.find((row) => row.area === "thigh")).toMatchObject({ side: null, show: true });
    await deleteSoreness(entry.id);
    expect((await getSoreness(SORENESS_RANGE_FIXTURE.start, FIXTURE_TODAY)).guidance_by_region.quadriceps?.show).toBe(false);
  });

  it("answers a back-filled entry with the guidance as of its date and as of today", async () => {
    const entry = await createSoreness({ date: "2026-10-05", area: "knee", side: null, severity: 2, kind: "pain", participation: null, flags: [], note: null });
    // Up to 5 Oct the knee had one pain day; by today the week has three (6, 7 and 8 Oct).
    expect(entry.guidance).toEqual({ show: false, reasons: [], reason_details: [], message: null });
    expect(entry.guidance_today?.reasons).toEqual(["several_days"]);
    expect(entry.guidance_today?.message).toBe(GUIDANCE_MESSAGE_FIXTURE);
  });

  it("serves the pain log's fixed lists and the two static notes", async () => {
    expect(await getSorenessAreas()).toBe(BODY_AREAS_FIXTURE);
    expect(await getSafetyInfo()).toBe(SAFETY_NOTES_FIXTURE);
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

/**
 * The fixed texts and lists the fixtures copy from the backend, read from its source so an edit
 * there fails here (the pattern of `wording.test.ts`). The UI renders the API's strings verbatim;
 * these checks keep the strings the screens are tested with the real ones.
 */
describe("Phase 3 fixtures match the backend source", () => {
  const sorenessService = backendSource("app", "services", "soreness.py");
  const sorenessSchema = backendSource("app", "schemas", "soreness.py");
  const notes = backendSource("app", "safety", "notes.py");
  const wellnessSchema = backendSource("app", "schemas", "wellness.py");
  const wellnessService = backendSource("app", "services", "wellness.py");
  const areasYaml = backendSource("knowledge_base", "body_areas.yaml");

  it("GUIDANCE_MESSAGE_FIXTURE is exactly the backend's GUIDANCE_MESSAGE", () => {
    expect(GUIDANCE_MESSAGE_FIXTURE).toBe(pyParenString(sorenessService, "GUIDANCE_MESSAGE"));
  });

  it("REASON_TEXT_FIXTURE has the backend's REASON_TEXT, keyed and ordered like REASON_ORDER", () => {
    const backend = pyStringDict(sorenessService, "REASON_TEXT");
    expect(backend).toHaveLength(10);
    expect(REASON_TEXT_FIXTURE).toEqual(Object.fromEntries(backend));
    const flags = pyLiteral(sorenessSchema, "SorenessFlag");
    expect(flags).toHaveLength(6);
    // REASON_ORDER: the training answer, the ticks in stored order, then days, span and rating.
    expect(sorenessService).toMatch(/REASON_ORDER: tuple\[str, \.\.\.\] = \(\n\s+"changed_training",\n\s+\*\(f"flag:\{flag\}" for flag in SORENESS_FLAGS\),\n\s+"several_days",\n\s+"over_three_weeks",\n\s+"rated_high",\n\)/);
    expect(Object.keys(REASON_TEXT_FIXTURE)).toEqual(["changed_training", ...flags.map((flag) => `flag:${flag}`), "several_days", "over_three_weeks", "rated_high"]);
  });

  it("SAFETY_NOTES_FIXTURE has the two notes with the backend's titles, texts and conditions", () => {
    const texts: Record<string, string> = {
      head_knock: pyParenString(notes, "HEAD_KNOCK_NOTE"),
      exertion_symptoms: pyParenString(notes, "EXERTION_SYMPTOMS_NOTE"),
    };
    expect(notes).toMatch(/SAFETY_NOTES: dict\[SafetyNoteId, str\] = \{\n\s+"head_knock": HEAD_KNOCK_NOTE,\n\s+"exertion_symptoms": EXERTION_SYMPTOMS_NOTE,\n\}/);
    const titles = pyStringDict(notes, "SAFETY_NOTE_TITLES");
    const shownWhen = Object.fromEntries(pyStringDict(notes, "SAFETY_NOTE_SHOWN_WHEN"));
    expect(SAFETY_NOTES_FIXTURE.items).toEqual(titles.map(([id, title]) => ({ id, title, text: texts[id], shown_when: shownWhen[id] })));
    expect(SAFETY_NOTES_FIXTURE.items.map((item) => [item.id, item.shown_when])).toEqual([
      ["head_knock", "area_head"],
      ["exertion_symptoms", "always"],
    ]);
  });

  it("BODY_AREAS_FIXTURE has the 18 areas and the region mapping of body_areas.yaml, and the schema's option labels", () => {
    const [areasBlock, mappingBlock] = areasYaml.split(/^region_to_area:$/m);
    const areas = [...areasBlock!.matchAll(/^\s+- \{id: (\w+), name: ([^}]+)\}$/gm)].map((match) => ({ id: match[1], name: match[2] }));
    expect(areas).toHaveLength(18);
    expect(BODY_AREAS_FIXTURE.areas).toEqual(areas);
    const mapping = Object.fromEntries([...mappingBlock!.matchAll(/^ {2}(\w+): (\w+)$/gm)].map((match) => [match[1]!, match[2]!]));
    expect(Object.keys(mapping)).toHaveLength(21);
    expect(BODY_AREAS_FIXTURE.region_to_area).toEqual(mapping);

    const options = (name: string) => pyStringDict(sorenessSchema, name).map(([id, label]) => ({ id, label }));
    expect(BODY_AREAS_FIXTURE.sides).toEqual(options("SIDE_LABELS"));
    expect(BODY_AREAS_FIXTURE.participation).toEqual(options("PARTICIPATION_LABELS"));
    expect(BODY_AREAS_FIXTURE.flags).toEqual(options("FLAG_LABELS"));
    expect(BODY_AREAS_FIXTURE.flags.map((flag) => flag.id)).toEqual(pyLiteral(sorenessSchema, "SorenessFlag"));
  });

  it("the comparison labels and the day thresholds are the backend's", () => {
    const labels = Object.fromEntries(pyStringDict(wellnessSchema, "COMPARISON_LABELS"));
    const flat = Array.from({ length: 14 }, () => 5);
    expect(comparisonOf(6, flat).label).toBe(labels.above);
    expect(comparisonOf(4, flat).label).toBe(labels.below);
    expect(comparisonOf(5, flat).label).toBe(labels.about);
    expect(comparisonOf(5, []).label).toBe(labels.not_enough_days);
    expect(wellnessService).toMatch(new RegExp(`^MIN_COMPARISON_DAYS = ${String(COMPARISON_MIN_DAYS)}$`, "m"));
    expect(wellnessService).toMatch(/^MIN_BASELINE_DAYS = 3$/m);
  });
});
