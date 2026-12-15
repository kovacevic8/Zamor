import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ILLNESS_GUIDANCE_MESSAGE, ILLNESS_OPTIONS_FIXTURE, ILLNESS_REASON_TEXT, illnessGuidance, seededIllnessNotes } from "./illnessFixtures";
import { BANNED_WORDING } from "./wording";

const BACKEND = join(__dirname, "..", "..", "..", "backend", "app");

function source(...path: string[]): string {
  return readFileSync(join(BACKEND, ...path), "utf8");
}

/** The `"key": "value",` pairs of `NAME: ... = { ... }` in a Python source, in order. */
function backendDict(text: string, name: string): Array<[string, string]> {
  const block = new RegExp(`^${name}: [^=]+ = \\{\\n([\\s\\S]*?)\\n\\}`, "m").exec(text)?.[1];
  if (!block) throw new Error(`${name} not found`);
  return [...block.matchAll(/"([^"]+)": "([^"]+)"/g)].map((match) => [match[1] ?? "", match[2] ?? ""]);
}

/** `NAME = ( "..." "..." )`, joined like Python joins adjacent literals. */
function backendString(text: string, name: string): string {
  const block = new RegExp(`^${name} = \\(\\n([\\s\\S]*?)\\n\\)`, "m").exec(text)?.[1];
  if (!block) throw new Error(`${name} not found`);
  return [...block.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((match) => match[1]).join("");
}

describe("illness note fixtures against the backend", () => {
  it("uses the backend's symptom and training labels, in its order", () => {
    const schema = source("schemas", "illness.py");
    expect(ILLNESS_OPTIONS_FIXTURE.symptoms.map((option) => [option.id, option.label])).toEqual(backendDict(schema, "SYMPTOM_LABELS"));
    expect(ILLNESS_OPTIONS_FIXTURE.trained.map((option) => [option.id, option.label])).toEqual(backendDict(schema, "TRAINED_LABELS"));
  });

  it("uses the backend's fixed sentence and reason texts", () => {
    expect(ILLNESS_GUIDANCE_MESSAGE).toBe(backendString(source("services", "soreness.py"), "GUIDANCE_MESSAGE"));
    expect(ILLNESS_REASON_TEXT.map(([symptom, text]) => [symptom, text])).toEqual(backendDict(source("services", "illness.py"), "SYMPTOM_REASON_TEXT"));
  });

  it("shows guidance only for the three ticks, one reason per tick, in the backend's order", () => {
    expect(illnessGuidance(["sore_throat", "cough", "aches"])).toEqual({ show: false, reasons: [], reason_details: [], message: null });
    const both = illnessGuidance(["breathless_at_rest", "fever"]);
    expect(both.show).toBe(true);
    expect(both.reasons).toEqual(["symptom:fever", "symptom:breathless_at_rest"]);
    expect(both.reason_details?.map((reason) => reason.text)).toEqual(["You ticked: fever.", "You ticked: breathless at rest."]);
    expect(both.message).toBe(ILLNESS_GUIDANCE_MESSAGE);
  });

  it("carries no banned wording in any fixture text", () => {
    const texts = [
      ILLNESS_GUIDANCE_MESSAGE,
      ...ILLNESS_REASON_TEXT.map(([, text]) => text),
      ...ILLNESS_OPTIONS_FIXTURE.symptoms.map((option) => option.label),
      ...ILLNESS_OPTIONS_FIXTURE.trained.map((option) => option.label),
      ...seededIllnessNotes().map((note) => note.note ?? ""),
    ];
    for (const text of texts) expect(text, text).not.toMatch(BANNED_WORDING);
  });
});
