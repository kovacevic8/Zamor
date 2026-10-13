import { describe, expect, it } from "vitest";
import type { ConnectionErrorCode, ConnectionStatus } from "@/lib/api/types";
import { BANNED_WORDING } from "@/test/wording";
import { callbackNotice, hasCallbackQuery } from "./callback";
import * as copy from "./copy";
import { SOURCE_APP_LABELS } from "./format";
import { HRV_TWO_CARDS_NOTE, METRIC_TITLES, sourceLine } from "@/lib/recovery/copy";

const CALLBACK_CODES = ["invalid_state", "access_denied", "not_signed_in", "provider_disabled", "exchange_failed", "provider_unavailable", "account_in_use", "something_new"];
const STATUSES: ConnectionStatus[] = ["not_connected", "active", "error", "revoked"];
const ERROR_CODES: Array<ConnectionErrorCode | null> = [null, "provider_unavailable", "auth_failed", "reauthorize", "token_unreadable", "invalid_response", "permissions_missing"];

/** Every string the connection copy can produce, for both providers and every code. */
function connectionStrings(): string[] {
  const out: string[] = [];
  for (const name of ["WHOOP", "Garmin", "the app"]) {
    for (const code of CALLBACK_CODES) out.push(copy.callbackError(code, name));
    for (const status of STATUSES) {
      for (const code of ERROR_CODES) {
        out.push(copy.connectionProblem(name, status, code) ?? "", copy.connectionProblem(name, status, code, "garmin") ?? "", copy.connectionProblem(name, status, code, "whoop") ?? "");
      }
    }
    for (const [status, code] of [
      [409, "provider_disabled"],
      [409, "not_connected"],
      [409, "reconnect_required"],
      [429, "rate_limited"],
      [503, "provider_unavailable"],
      [500, "http_error"],
    ] as const) {
      out.push(copy.syncError(name, status, code, 1800), copy.syncError(name, status, code, undefined), copy.startError(name, status, code, 1800));
    }
    out.push(
      copy.consentHeading(name),
      copy.continueTo(name),
      copy.redirectingTo(name),
      copy.disconnectHeading(name),
      copy.disconnectText(name),
      copy.deleteDataOption(name),
      copy.disconnected(name, true),
      copy.disconnected(name, false),
      copy.disconnectError(name),
      copy.syncingStatus(name),
      copy.syncDone(name, { workouts_new: 0, recovery_days: 0 }),
      copy.syncDone(name, { workouts_new: 1, recovery_days: 1 }),
      copy.syncDone(name, { workouts_new: 3, recovery_days: 9 }),
      copy.syncDone(name, { workouts_new: 0, recovery_days: 0 }, "garmin"),
      copy.syncDone(name, { workouts_new: 1, recovery_days: 0 }, "whoop", false),
      copy.sourceDeletedNote(name),
      copy.deleteValuesAction(name),
      copy.deleteValuesHeading(name),
      copy.deleteValuesText(name),
      copy.deleteValuesDone(name),
      copy.deleteValuesError(name),
    );
  }
  out.push(...Object.values(copy.PROVIDER_READS), ...Object.values(copy.STATUS_LABELS));
  out.push(copy.connectedMessage("whoop"), copy.connectedMessage("garmin"), copy.connectedMessage("whoop", 1), copy.consentLastDays(), copy.consentLastDays(14));
  out.push(copy.DELETE_VALUES_CONFIRM, HRV_TWO_CARDS_NOTE);
  return out;
}

describe("connected apps copy (integrations)", () => {
  it("has the required lines verbatim", () => {
    expect(copy.PROVIDER_READS.whoop).toBe(
      "Zamor keeps your workouts, resting heart rate, heart rate variability and sleep time. WHOOP also sends its Recovery and Strain scores; Zamor doesn't keep or show them.",
    );
    expect(copy.PROVIDER_READS.garmin).toBe(
      "Zamor keeps your workouts, resting heart rate, heart rate variability and sleep time. Garmin also sends Body Battery, stress and readiness; Zamor doesn't keep or show them.",
    );
    expect(copy.CONSENT_NOT_COUNTED).toBe("Workouts don't count toward your load until you confirm them.");
    expect(copy.CONSENT_MINOR_LINE).toBe("If you're under 18, check with a parent or guardian first.");
    expect(copy.connectedMessage("whoop")).toBe("WHOOP is connected. Your last 30 days are being added.");
    expect(copy.connectedMessage("garmin")).toBe("Garmin is connected. Garmin will send your last 30 days shortly.");
    // The API's backfill window (`backfill_days`) sets the number.
    expect(copy.connectedMessage("whoop", 14)).toBe("WHOOP is connected. Your last 14 days are being added.");
    expect(copy.connectedMessage("garmin", 60)).toBe("Garmin is connected. Garmin will send your last 60 days shortly.");
    expect(copy.consentLastDays()).toBe("Zamor adds your last 30 days, then keeps up to date. You can disconnect any time.");
    expect(copy.consentLastDays(14)).toBe("Zamor adds your last 14 days, then keeps up to date. You can disconnect any time.");
    expect(copy.KEEP_DATA_OPTION).toBe("Keep the data already added");
    expect(copy.deleteDataOption("WHOOP")).toBe("Also delete WHOOP heart rate and sleep values, and workouts you haven't linked or added");
    expect(copy.deleteDataOption("Garmin")).toBe("Also delete Garmin heart rate and sleep values, and workouts you haven't linked or added");
    expect(copy.disconnected("WHOOP", true)).toBe("WHOOP is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.");
    expect(copy.disconnected("Garmin", true)).toBe("Garmin is disconnected. Its heart rate and sleep values and unreviewed workouts were deleted.");
    expect(copy.deleteValuesAction("WHOOP")).toBe("Delete WHOOP heart rate and sleep values");
    expect(copy.deleteValuesAction("Garmin")).toBe("Delete Garmin heart rate and sleep values");
    expect(HRV_TWO_CARDS_NOTE).toBe(
      "Apple Health and your connected apps measure heart rate variability in different ways, so each has its own card. Don't compare the numbers.",
    );
    expect(copy.sourceDeletedNote("WHOOP")).toBe("WHOOP no longer has this workout. Your session is unchanged.");
    expect(copy.NOT_AVAILABLE).toBe("Not available yet");
  });

  it("names sources and both HRV measures apart", () => {
    expect(SOURCE_APP_LABELS).toEqual({
      apple_health: "From Apple Health",
      health_connect: "From Health Connect",
      whoop: "From WHOOP",
      garmin: "From Garmin",
    });
    expect(METRIC_TITLES.hrv_rmssd).toBe("Heart rate variability (RMSSD)");
    expect(METRIC_TITLES.hrv_sdnn).toBe("Heart rate variability (SDNN)");
    expect(sourceLine("garmin", [])).toBe("From Garmin");
    expect(sourceLine("whoop", ["apple_health"])).toBe("From WHOOP · also from Apple Health");
    // Fixed order, each name once, never the selected source again.
    expect(sourceLine("apple_health", ["health_connect", "garmin", "garmin", "apple_health"])).toBe(
      "From Apple Health · also from Garmin and Health Connect",
    );
    // Three or more: a comma list ending in "and".
    expect(sourceLine("whoop", ["health_connect", "apple_health", "garmin"])).toBe("From WHOOP · also from Garmin, Apple Health and Health Connect");
    expect(sourceLine(null, ["whoop"])).toBeNull();
    expect(sourceLine(undefined, undefined)).toBeNull();
  });

  it("has no banned, energy or verdict wording, and never an empty message", () => {
    const strings = connectionStrings();
    for (const text of strings) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/kcal|energy|calorie/i);
      // Zamor shows no readiness verdicts: "ready"/"recovered" never describe the athlete.
      expect(text).not.toMatch(/\b(?:you(?:'re| are) (?:ready|recovered)|well recovered)\b/i);
    }
    for (const code of CALLBACK_CODES) expect(copy.callbackError(code, "WHOOP").length).toBeGreaterThan(10);
  });

  it("explains each connection problem in plain words, and nothing when all is well", () => {
    expect(copy.connectionProblem("WHOOP", "active", null)).toBeNull();
    expect(copy.connectionProblem("WHOOP", "not_connected", null)).toBeNull();
    expect(copy.connectionProblem("WHOOP", "error", "reauthorize")).toBe("WHOOP needs you to connect again before new data can come in.");
    expect(copy.connectionProblem("WHOOP", "error", "token_unreadable")).toBe("WHOOP needs you to connect again before new data can come in.");
    expect(copy.connectionProblem("WHOOP", "revoked", null)).toMatch(/ended Zamor's access/);
    expect(copy.connectionProblem("WHOOP", "active", "provider_unavailable")).toMatch(/couldn't be reached/);
    expect(copy.syncError("WHOOP", 429, "rate_limited", 1800)).toBe("You've synced several times in the last hour. You can try again in about 30 minutes.");
    expect(copy.syncError("WHOOP", 503, "provider_unavailable", undefined)).toBe("WHOOP isn't answering right now. Please try again later.");
    expect(copy.connectionProblem("Garmin", "revoked", null, "garmin")).toBe("Garmin access ended. Connect again to keep getting data.");
    expect(copy.connectionProblem("Garmin", "error", "permissions_missing", "garmin")).toBe(
      "Zamor needs permission to read activities and health data. Allow both in Garmin Connect, or connect again.",
    );
    // Repeated sign-in failures are not a permissions problem: the general reconnect line.
    expect(copy.connectionProblem("Garmin", "error", "reauthorize", "garmin")).toBe("Garmin needs you to connect again before new data can come in.");
    expect(copy.connectionProblem("WHOOP", "revoked", null, "whoop")).toMatch(/ended Zamor's access/);
    expect(copy.connectionProblem("Garmin", "active", null, "garmin")).toBeNull();
    expect(copy.syncDone("Garmin", { workouts_new: 0, recovery_days: 0 }, "garmin")).toBe("Garmin will send your data shortly. Check back in a few minutes.");
    expect(copy.syncDone("WHOOP", { workouts_new: 0, recovery_days: 0 }, "whoop")).toBe("WHOOP is up to date: no new workouts, no new heart rate or sleep values.");
    expect(copy.syncDone("WHOOP", { workouts_new: 2, recovery_days: 3 })).toBe("WHOOP is up to date: 2 new workouts to review, 3 new heart rate and sleep values.");
    // The time budget ran out mid-window (`complete: false`): never "up to date".
    expect(copy.syncDone("WHOOP", { workouts_new: 2, recovery_days: 3 }, "whoop", false)).toBe(
      "Fetched part of your WHOOP data: 2 new workouts to review, 3 new heart rate and sleep values. The rest comes in with the next update.",
    );
  });
});

describe("callbackNotice", () => {
  it("turns the callback's return query into a message", () => {
    expect(callbackNotice("?connected=whoop")).toEqual({ kind: "success", text: "WHOOP is connected. Your last 30 days are being added." });
    expect(callbackNotice("?connected=garmin")).toEqual({ kind: "success", text: "Garmin is connected. Garmin will send your last 30 days shortly." });
    expect(callbackNotice("?connected=whoop", 45)).toEqual({ kind: "success", text: "WHOOP is connected. Your last 45 days are being added." });
    expect(callbackNotice("?error=access_denied&provider=whoop")).toEqual({
      kind: "error",
      text: "WHOOP wasn't connected because access wasn't allowed. You can try again any time.",
    });
    expect(callbackNotice("?error=account_in_use&provider=garmin")?.text).toBe(
      "This Garmin account is already connected to another Zamor account. Disconnect it there first.",
    );
    expect(callbackNotice("?error=invalid_state")?.text).toMatch(/expired or was already used/);
    expect(callbackNotice("?error=weird&provider=evil.example")?.text).toBe("Couldn't connect the app. Please try again.");
    expect(callbackNotice("?connected=evil")).toBeNull();
    expect(callbackNotice("")).toBeNull();
  });

  it("knows when there is a callback query to clean", () => {
    expect(hasCallbackQuery("?connected=whoop")).toBe(true);
    expect(hasCallbackQuery("?error=x&provider=whoop")).toBe(true);
    expect(hasCallbackQuery("?start=2026-10-05")).toBe(false);
  });
});
