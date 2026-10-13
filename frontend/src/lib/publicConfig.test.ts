import { describe, expect, it } from "vitest";
import { instagramHandle, instagramUrl, publicEmail } from "./publicConfig";

describe("publicConfig", () => {
  it("accepts a plain email and rejects empty, placeholder or malformed values", () => {
    expect(publicEmail(" privacy@zamor.app ")).toBe("privacy@zamor.app");
    for (const value of [undefined, null, "", "   ", "PRIVACY_CONTACT_EMAIL", "a@b", "x y@z.io", "<a@b.io>", "javascript:alert(1)@x.io"]) {
      expect(publicEmail(value)).toBeNull();
    }
  });

  it("accepts an Instagram username with or without @ and rejects anything else", () => {
    expect(instagramHandle("@zamor.app")).toBe("zamor.app");
    expect(instagramHandle("zamor_tennis")).toBe("zamor_tennis");
    for (const value of [undefined, null, "", "@", "two words", "https://instagram.com/x", "a".repeat(31), "<x>"]) {
      expect(instagramHandle(value)).toBeNull();
    }
    expect(instagramUrl("zamor.app")).toBe("https://www.instagram.com/zamor.app/");
  });
});
