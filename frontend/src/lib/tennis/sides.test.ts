import { describe, expect, it } from "vitest";
import { BANNED_WORDING } from "@/test/wording";
import { describeSides } from "./sides";

const HANDS = ["left", "right"] as const;
const BACKHANDS = ["one_handed", "two_handed"] as const;

describe("describeSides", () => {
  it("right hand, two-handed backhand: the racket arm, the other wrist, the other side of the abdomen", () => {
    expect(describeSides("right", "two_handed")).toBe(
      "Serving and forehands are on your right arm. Your two-handed backhand also uses your left wrist. Serving works the left side of your abdomen more than the right.",
    );
  });

  it("left hand, two-handed backhand: mirrored", () => {
    expect(describeSides("left", "two_handed")).toBe(
      "Serving and forehands are on your left arm. Your two-handed backhand also uses your right wrist. Serving works the right side of your abdomen more than the left.",
    );
  });

  it("a one-handed backhand stays on the racket arm: the other wrist is not named", () => {
    expect(describeSides("right", "one_handed")).toBe("Serving, forehands and your one-handed backhand are on your right arm. Serving works the left side of your abdomen more than the right.");
    expect(describeSides("left", "one_handed")).toBe("Serving, forehands and your one-handed backhand are on your left arm. Serving works the right side of your abdomen more than the left.");
    for (const hand of HANDS) expect(describeSides(hand, "one_handed")).not.toMatch(/wrist/);
  });

  it("is null unless both the hand and the backhand are known", () => {
    for (const backhand of BACKHANDS) {
      expect(describeSides(null, backhand)).toBeNull();
      expect(describeSides(undefined, backhand)).toBeNull();
      expect(describeSides("", backhand)).toBeNull();
      // No sentence for an answer the wording was not written for.
      expect(describeSides("ambidextrous", backhand)).toBeNull();
      expect(describeSides("Right", backhand)).toBeNull();
    }
    for (const hand of HANDS) {
      expect(describeSides(hand, null)).toBeNull();
      expect(describeSides(hand, undefined)).toBeNull();
      expect(describeSides(hand, "")).toBeNull();
      expect(describeSides(hand, "both")).toBeNull();
    }
    expect(describeSides(null, null)).toBeNull();
    expect(describeSides(undefined, undefined)).toBeNull();
  });

  it("is direction in words only: no digit, no percentage, no split and no judgement about the two sides", () => {
    for (const hand of HANDS) {
      for (const backhand of BACKHANDS) {
        const sentence = describeSides(hand, backhand)!;
        expect(sentence).not.toMatch(/\d/);
        expect(sentence).not.toMatch(/%|percent|share|ratio|times|twice|double/i);
        expect(sentence).not.toMatch(/imbalance|asymmetr|uneven|weak|overload|should|too much/i);
        expect(sentence).not.toMatch(BANNED_WORDING);
        // Each hand is named, the racket arm first.
        const other = hand === "left" ? "right" : "left";
        expect(sentence).toContain(`on your ${hand} arm`);
        expect(sentence).toContain(`the ${other} side of your abdomen more than the ${hand}`);
        expect(sentence.endsWith(".")).toBe(true);
      }
    }
  });
});
