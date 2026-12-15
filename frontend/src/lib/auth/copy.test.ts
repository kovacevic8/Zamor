import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import * as copy from "./copy";

function allStrings(): string[] {
  return Object.values(copy).flatMap((value) => {
    if (typeof value === "string") return [value];
    if (typeof value === "function") {
      const fn = value as (arg: unknown) => unknown;
      return ["ana@example.com", null].map((arg) => String(fn(arg)));
    }
    return [];
  });
}

describe("account email copy", () => {
  it("has the required lines verbatim", () => {
    expect(copy.VERIFY_BANNER_TEXT).toBe("Confirm your email to share or connect apps.");
    expect(`${copy.LEGAL_AGREE_PREFIX} ${copy.LEGAL_TERMS_LINK} ${copy.LEGAL_AND} ${copy.LEGAL_PRIVACY_LINK}`).toBe(
      "I agree to the Terms and the Privacy notice",
    );
    // One short line (owner 2026-12-03: no explanatory sentences on the screens).
    expect(copy.VERIFY_BANNER_TEXT.split(" ").length).toBeLessThanOrEqual(12);
    expect(copy.DISPLAY_NAME_NOT_ALLOWED).toBe("Names can't include contact details like phone numbers, emails or social handles.");
    expect(copy.LINK_INVALID_TEXT).toBe("This link is invalid or has expired. Please ask for a new one.");
  });

  it("never says whether an account exists after a reset request", () => {
    expect(copy.FORGOT_SENT_TEXT).toMatch(/^If an account uses that email/);
  });

  it("contains no banned wording and no 'load' (the /you and auth screens' e2e rule)", () => {
    for (const text of allStrings()) {
      expect(text).not.toMatch(BANNED_WORDING);
      expect(text).not.toMatch(/load/i);
      expect(text).not.toMatch(/\bAU\b/);
    }
  });
});
