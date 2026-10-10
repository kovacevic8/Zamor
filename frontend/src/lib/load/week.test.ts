import { describe, expect, it } from "vitest";
import {
  addDays,
  dayOfMonth,
  dayShort,
  formatWeekRange,
  isCurrentWeek,
  isIsoDate,
  mondayOf,
  resolveWeekStart,
  toIsoDate,
  weekEnd,
  weekdayShort,
} from "./week";

describe("mondayOf", () => {
  it("returns the Monday of the week containing the date, in local time", () => {
    expect(mondayOf(new Date(2026, 9, 5))).toBe("2026-10-05"); // Monday
    expect(mondayOf(new Date(2026, 9, 8))).toBe("2026-10-05"); // Thursday
    expect(mondayOf(new Date(2026, 9, 11))).toBe("2026-10-05"); // Sunday belongs to the week before
    expect(mondayOf(new Date(2026, 9, 12))).toBe("2026-10-12");
  });

  it("crosses month and year boundaries", () => {
    expect(mondayOf(new Date(2026, 0, 1))).toBe("2025-12-29");
    expect(mondayOf(new Date(2026, 2, 1))).toBe("2026-02-23");
  });
});

describe("addDays and weekEnd", () => {
  it("adds calendar days without timezone drift", () => {
    expect(addDays("2026-10-05", 7)).toBe("2026-10-12");
    expect(addDays("2026-10-05", -7)).toBe("2026-09-28");
    expect(addDays("2026-12-29", 7)).toBe("2027-01-05");
    expect(weekEnd("2026-10-05")).toBe("2026-10-11");
  });

  it("round-trips through toIsoDate", () => {
    expect(toIsoDate(new Date(2026, 0, 9))).toBe("2026-01-09");
  });
});

describe("isIsoDate and resolveWeekStart", () => {
  it("accepts real calendar dates only", () => {
    expect(isIsoDate("2026-10-05")).toBe(true);
    expect(isIsoDate("2026-02-30")).toBe(false);
    expect(isIsoDate("2026-1-5")).toBe(false);
    expect(isIsoDate("")).toBe(false);
    expect(isIsoDate(null)).toBe(false);
  });

  it("falls back to Monday of the current week", () => {
    const now = new Date(2026, 9, 8);
    expect(resolveWeekStart("2026-09-28", now)).toBe("2026-09-28");
    expect(resolveWeekStart("not-a-date", now)).toBe("2026-10-05");
    expect(resolveWeekStart(null, now)).toBe("2026-10-05");
    expect(isCurrentWeek("2026-10-05", now)).toBe(true);
    expect(isCurrentWeek("2026-09-28", now)).toBe(false);
  });
});

describe("formatting", () => {
  it("formats the week range and day labels in the pinned test locale (en-GB)", () => {
    expect(formatWeekRange("2026-10-05")).toBe("Mon 5 Oct – Sun 11 Oct 2026");
    expect(weekdayShort("2026-10-05")).toBe("Mon");
    expect(dayShort("2026-10-07")).toBe("Wed 7 Oct");
    expect(dayOfMonth("2026-10-07")).toBe("7");
  });

  it("follows an explicit locale, as the device locale would", () => {
    expect(formatWeekRange("2026-10-05", "en-US")).toBe("Mon, Oct 5 – Sun, Oct 11 2026");
    expect(dayShort("2026-10-07", "en-US")).toBe("Wed, Oct 7");
    // ICU versions differ on the trailing full stop.
    expect(weekdayShort("2026-10-05", "de-DE")).toMatch(/^Mo\.?$/);
  });
});
