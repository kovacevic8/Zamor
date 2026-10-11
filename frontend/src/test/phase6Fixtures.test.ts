import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { COACH_FIXED_TEXTS } from "./phase6Fixtures";
import { BANNED_WORDING, HEALTH_REDIRECT_TEXT, withoutApprovedApiText } from "./wording";

/** `NAME = ( "..." "..." )` in the backend source, joined like Python joins adjacent literals. */
function backendConstant(name: string): string {
  const source = readFileSync(join(__dirname, "..", "..", "..", "backend", "app", "parser", "coach_qa", "service.py"), "utf8");
  const block = new RegExp(`^${name} = \\(\\n([\\s\\S]*?)\\n\\)`, "m").exec(source)?.[1];
  if (!block) throw new Error(`${name} not found in backend/app/parser/coach_qa/service.py`);
  return [...block.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((match) => match[1]).join("");
}

describe("Ask Zamor fixed texts in the fixtures", () => {
  it.each([
    ["crisis", "CRISIS_TEXT"],
    ["wellbeing", "WELLBEING_TEXT"],
    ["health", "HEALTH_REDIRECT_TEXT"],
    ["injury_prediction", "INJURY_PREDICTION_REDIRECT_TEXT"],
    ["not_in_data", "NOT_IN_DATA_TEXT"],
    ["fallback", "FALLBACK_TEXT"],
  ] as const)("%s equals the backend's %s", (key, name) => {
    expect(COACH_FIXED_TEXTS[key]).toBe(backendConstant(name));
  });

  it("only the health redirect needs the exemption, and the exemption removes only that exact string", () => {
    expect(HEALTH_REDIRECT_TEXT).toBe(backendConstant("HEALTH_REDIRECT_TEXT"));
    expect(HEALTH_REDIRECT_TEXT).toMatch(BANNED_WORDING);
    for (const key of ["crisis", "wellbeing", "injury_prediction", "not_in_data", "fallback"] as const) {
      expect(COACH_FIXED_TEXTS[key]).not.toMatch(BANNED_WORDING);
    }
    expect(withoutApprovedApiText(`Intro. ${HEALTH_REDIRECT_TEXT}`)).not.toMatch(BANNED_WORDING);
    expect(withoutApprovedApiText(`${HEALTH_REDIRECT_TEXT} This could be an injury.`)).toMatch(BANNED_WORDING);
  });
});
