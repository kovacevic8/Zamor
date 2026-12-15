import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./illnessCopy";
import { deleteIllnessLabel, editIllnessLabel, illnessDaysLine } from "./illnessCopy";

describe("illness note copy", () => {
  it("names the marked days in words: one day, a few days, then first and last", () => {
    expect(illnessDaysLine([])).toBeNull();
    expect(illnessDaysLine(["2026-12-03"])).toBe("Illness note on 1 day: 3 Dec");
    expect(illnessDaysLine(["2026-12-03", "2026-12-04"])).toBe("Illness note on 2 days: 3 Dec, 4 Dec");
    expect(illnessDaysLine(["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04", "2026-10-05"])).toBe("Illness note on 5 days: 1 Oct, 2 Oct, 3 Oct, 4 Oct, 5 Oct");
    expect(illnessDaysLine(["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04", "2026-10-05", "2026-10-11"])).toBe("Illness note on 6 days between 1 Oct and 11 Oct");
  });

  it("names a row's buttons with the note's day", () => {
    expect(editIllnessLabel("2026-10-05")).toBe("Edit illness note for Mon 5 Oct");
    expect(deleteIllnessLabel("2026-10-05")).toBe("Delete illness note for Mon 5 Oct");
  });

  it("has no banned wording, names no cause and gives no instruction about health", () => {
    const strings = Object.values(copy).flatMap((value) => (typeof value === "string" ? [value] : []));
    strings.push(illnessDaysLine(["2026-10-05", "2026-10-06"]) ?? "", editIllnessLabel("2026-10-05"), deleteIllnessLabel("2026-10-05"));
    expect(strings.length).toBeGreaterThan(20);
    for (const text of strings) {
      expect(text, text).not.toMatch(BANNED_WORDING);
      // Symptoms are recorded, never explained: no cause, condition or advice wording of our own.
      expect(text, text).not.toMatch(/\b(?:virus|viral|infection|flu|cold|covid|caused?|because|rest|doctor|medic|sick|contagious|recover(?:ed|y)?)\b/i);
    }
  });
});
