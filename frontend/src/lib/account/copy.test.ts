import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./copy";

function allStrings(): string[] {
  return Object.values(copy).flatMap((value) => {
    if (typeof value === "string") return [value];
    if (typeof value === "function") {
      const fn = value as (arg: unknown) => unknown;
      return [60, 3600, 7200, undefined, "json", "csv", "pdf", "zamor-export-2026-10-11.json"].map((arg) => {
        try {
          const out = fn(arg);
          return typeof out === "string" ? out : JSON.stringify(out);
        } catch {
          return "";
        }
      });
    }
    if (Array.isArray(value)) return value.map((item) => (typeof item === "string" ? item : JSON.stringify(item)));
    return [];
  });
}

describe("account copy", () => {
  it("has the required lines verbatim", () => {
    expect(copy.EXPORT_PRIVACY_LINE).toBe("Your export includes everything you've logged. Keep the file somewhere safe.");
    expect(copy.MINOR_LINE).toBe("If you're under 18, you might want to talk to a parent or guardian first.");
    expect(copy.ACCOUNT_DELETED_MESSAGE).toBe("Your account has been deleted.");
    expect(copy.PASSWORD_INCORRECT).toBe("Password is incorrect.");
    expect(copy.CONFIRM_WORD).toBe("DELETE");
    expect(copy.ACCOUNT_DELETED_PATH).toBe("/?account=deleted");
    expect(copy.EXPORT_OPTIONS.map((o) => [o.format, o.title, o.description])).toEqual([
      ["json", "JSON", "Everything, for other apps"],
      ["csv", "CSV", "Spreadsheets"],
      ["pdf", "PDF", "A readable summary"],
    ]);
  });

  it("says what deletion removes: logged data, sharing, guardian links, plans sent, and that it can't be undone", () => {
    const text = copy.DELETE_WHAT_GOES.join(" ");
    expect(text).toMatch(/Everything you've logged/);
    expect(text).toMatch(/sharing/i);
    expect(text).toMatch(/Guardian links/);
    expect(text).toMatch(/Plans you sent/);
    expect(text).toMatch(/loses access/);
    expect(copy.DELETE_INTRO).toMatch(/straight away and can't be undone/);
  });

  it("says backup copies are removed within 14 days wherever deletion timing is explained", () => {
    expect(copy.DELETE_BACKUPS_LINE).toBe("Backup copies are removed within 14 days.");
    expect(copy.DELETE_SECTION_TEXT).toMatch(/straight away\. It can't be undone\. Backup copies are removed within 14 days\.$/);
    expect(copy.FINAL_TEXT).toMatch(/You can't get it back\. Backup copies are removed within 14 days\.$/);
  });

  it("export and deletion lists name the Apple Health data and the Ask Zamor setting", () => {
    const appleHealth = "Data you imported from Apple Health: workouts, heart rate, heart rate variability and sleep.";
    expect(copy.IMPORTED_DATA_LINE).toBe(appleHealth);
    expect(copy.EXPORT_INCLUDES).toContain(appleHealth);
    expect(copy.DELETE_WHAT_GOES).toContain(appleHealth);
    expect(copy.EXPORT_INCLUDES.join(" ")).toMatch(/Ask Zamor setting/);
    expect(copy.EXPORT_INCLUDES.join(" ")).toMatch(/Never your questions or answers/);
    expect(copy.DELETE_WHAT_GOES.join(" ")).toMatch(/Ask Zamor setting/);
  });

  it("describes waits in plain words", () => {
    expect(copy.waitText(5)).toBe("less than a minute");
    expect(copy.waitText(60)).toBe("about a minute");
    expect(copy.waitText(61)).toBe("about 2 minutes");
    expect(copy.waitText(2700)).toBe("about 45 minutes");
    expect(copy.waitText(3600)).toBe("about an hour");
    expect(copy.waitText(3 * 3600)).toBe("about 3 hours");
    expect(copy.exportRateLimited(2700)).toBe("You've downloaded several copies in the last hour. You can download again in about 45 minutes.");
    expect(copy.exportRateLimited(undefined)).toMatch(/Please try again later\.$/);
    expect(copy.deleteRateLimited(900)).toBe("Too many password tries. Nothing was deleted. You can try again in about 15 minutes.");
  });

  it("names matches, tournaments and equipment only for an athlete whose sports have them (Phase 7)", () => {
    const every = { matches: true, tournaments: true, equipment: true };
    const none = { matches: false, tournaments: false, equipment: false };
    expect(copy.loggedDataLine(every)).toBe(copy.EXPORT_INCLUDES[0]);
    expect(copy.loggedDataLine(every)).toBe(copy.DELETE_WHAT_GOES[0]);
    expect(copy.loggedDataLine(none)).toBe(
      "Everything you've logged: sessions, check-ins, soreness and pain entries and saved phrases.",
    );
    expect(copy.loggedDataLine({ ...none, equipment: true })).toMatch(/entries, equipment and saved phrases\.$/);
    expect(copy.exportIncludes(none)).toEqual([copy.loggedDataLine(none), ...copy.EXPORT_INCLUDES.slice(1)]);
    // Deletion always names every record type: a former tennis athlete still has those rows.
    expect(copy.deleteWhatGoes(none)).toEqual(copy.DELETE_WHAT_GOES);
    for (const text of [copy.loggedDataLine(none), copy.loggedDataLine(every)]) expect(text).not.toMatch(BANNED_WORDING);
  });

  it("has no banned wording anywhere (docs/SAFETY_AND_LANGUAGE.md)", () => {
    const strings = allStrings();
    expect(strings.length).toBeGreaterThan(40);
    for (const text of strings) expect(text).not.toMatch(BANNED_WORDING);
  });
});
