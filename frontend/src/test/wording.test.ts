import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { BANNED_WORDING, SAFE_FALLBACK, withoutSafeFallback } from "./wording";

/** `SAFE_FALLBACK = ( "..." "..." )` in the backend source, joined like Python joins adjacent literals. */
function backendSafeFallback(): string {
  const source = readFileSync(join(__dirname, "..", "..", "..", "backend", "app", "safety", "language.py"), "utf8");
  const block = /^SAFE_FALLBACK = \(\n([\s\S]*?)\n\)/m.exec(source)?.[1];
  if (!block) throw new Error("SAFE_FALLBACK not found in backend/app/safety/language.py");
  return [...block.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((match) => match[1]).join("");
}

describe("SAFE_FALLBACK exemption", () => {
  it("is exactly the backend constant", () => {
    expect(SAFE_FALLBACK).toBe(backendSafeFallback());
  });

  it("removes only that exact string, so the banned-wording rule still catches anything else", () => {
    expect(SAFE_FALLBACK).toMatch(BANNED_WORDING);
    expect(withoutSafeFallback(`Intro. ${SAFE_FALLBACK} The numbers above are still yours.`)).not.toMatch(BANNED_WORDING);
    expect(withoutSafeFallback(`${SAFE_FALLBACK} This could be an injury.`)).toMatch(BANNED_WORDING);
    expect(withoutSafeFallback(SAFE_FALLBACK.replace("injury", "Injury"))).toMatch(BANNED_WORDING);
  });
});
