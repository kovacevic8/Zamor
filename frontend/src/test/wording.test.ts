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

/** One positive per backend checker rule (`backend/app/safety/language.py`), plus the deliberate negatives. */
describe("BANNED_WORDING covers the backend checker rules", () => {
  it.each([
    ["diagnosis", "We can diagnose this from your log."],
    ["diagnosis", "You probably have a sprain."],
    ["diagnosis", "you have a strain in that shoulder"],
    ["injury_prediction", "Your injury-risk went up."],
    ["injury_prediction", "You are likely to get injured."],
    ["prevention_promise", "This plan prevents shoulder injuries."],
    ["treatment_advice", "Take ibuprofen after the match."],
    ["treatment_advice", "a dose of painkillers"],
    ["danger_zone", "You are in the danger zone."],
    ["danger_zone", "That is a red zone week."],
    ["overtraining", "Signs of overtraining."],
    ["overtraining", "You look overtrained."],
    ["risk_framing", "Your knee is at risk."],
    ["risk_framing", "Elevated risk this week."],
    ["condition_name", "Could be tendinitis."],
    ["condition_name", "Could be tendonitis."],
    ["condition_name", "Signs of tendinopathy."],
    ["condition_name", "Watch for stress fractures."],
    ["condition_name", "A shoulder impingement."],
    ["condition_name", "It feels like a tear."],
    ["condition_name", "the muscle tear is healing"],
    ["condition_name", "a ligament tear"],
    ["alarm", "That is dangerous."],
    ["advice", "You should rest tomorrow."],
    ["phase4", "A left-right imbalance in the shoulder."],
    ["phase4", "Shoulder overload this week."],
    ["phase4", "Signs of overuse."],
    ["phase4", "Strings wear out after 20 hours."],
    ["phase4", "Your shoes are worn out."],
    ["phase4", "The grip is wearing out."],
    ["phase5", "You must share your load with your coach."],
    ["phase5", "Athletes are required to share wellness."],
    ["phase5", "You have to share this."],
    ["phase5", "You need to share soreness with your physio."],
  ])("%s: %s", (_rule, text) => {
    expect(text).toMatch(BANNED_WORDING);
  });

  it.each([
    "You tore through the set.",
    "Tear up the court.",
    "Tears after the final.",
    "Estimated weekly strain 1,240 AU.",
    "An old ankle sprain, noted in your history.",
    "Over three days of training.",
    "Your shoulder carried the most estimated exposure.",
    "event.preventDefault()",
    "From a wearable",
    "Restrung 12 hours of tennis ago",
    "Sharing is always your choice. A coach can never require it.",
    "Share with someone",
    "Shared with 2 people",
  ])("does not flag: %s", (text) => {
    expect(text).not.toMatch(BANNED_WORDING);
  });
});
