import { describe, expect, it } from "vitest";
import { dayMonthShort, weekdayLong } from "./week";

describe("heatmap date labels", () => {
  it("gives the long weekday and the short day-month for the device locale (en-GB in tests)", () => {
    expect(weekdayLong("2026-10-06")).toBe("Tuesday");
    expect(weekdayLong("2026-10-06", "de-DE")).toBe("Dienstag");
    expect(dayMonthShort("2026-10-05")).toBe("5 Oct");
    expect(dayMonthShort("2026-10-05", "en-US")).toBe("Oct 5");
    expect(weekdayLong("nope")).toBe("nope");
    expect(dayMonthShort("nope")).toBe("nope");
  });
});
