import { afterEach, describe, expect, it } from "vitest";
import { takeLinkToken, tokenFromHash } from "./linkToken";

describe("tokenFromHash", () => {
  it("reads the token parameter of the fragment", () => {
    expect(tokenFromHash("#token=abc-DEF_123")).toBe("abc-DEF_123");
    expect(tokenFromHash("token=xyz")).toBe("xyz");
    expect(tokenFromHash("#other=1&token=t")).toBe("t");
  });

  it("is null without a usable token", () => {
    expect(tokenFromHash("")).toBeNull();
    expect(tokenFromHash("#")).toBeNull();
    expect(tokenFromHash("#token=")).toBeNull();
    expect(tokenFromHash("#something")).toBeNull();
  });
});

describe("takeLinkToken", () => {
  afterEach(() => {
    window.history.replaceState(null, "", "/");
  });

  it("returns the token and removes the fragment from the address bar", () => {
    window.history.replaceState(null, "", "/verify-email?x=1#token=secret-token");
    expect(takeLinkToken()).toBe("secret-token");
    expect(window.location.hash).toBe("");
    expect(window.location.pathname).toBe("/verify-email");
    expect(window.location.search).toBe("?x=1");
    expect(window.location.href).not.toContain("secret-token");
  });

  it("returns null and leaves the URL alone when there is no fragment", () => {
    window.history.replaceState(null, "", "/reset-password");
    expect(takeLinkToken()).toBeNull();
    expect(window.location.pathname).toBe("/reset-password");
  });
});
