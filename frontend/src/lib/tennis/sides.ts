/**
 * Left and right in words (docs/DESIGN.md 16.20; medical-biomechanics review 3.5 and 4.2): when
 * the athlete's playing hand and backhand are both known, one sentence says which side tennis
 * strokes are on. Direction only: no percentage, no split, and never a judgement about the two
 * sides. Tennis only (the caller checks the `asymmetry` capability).
 */
export type PlayingHand = "left" | "right";
export type BackhandType = "one_handed" | "two_handed";

const OTHER: Record<PlayingHand, PlayingHand> = { left: "right", right: "left" };

/**
 * "Serving and forehands are on your right arm. Your two-handed backhand also uses your left
 * wrist. Serving works the left side of your abdomen more than the right." Null unless both the
 * hand (left or right) and the backhand are known.
 */
export function describeSides(handedness: string | null | undefined, backhand: string | null | undefined): string | null {
  if (handedness !== "left" && handedness !== "right") return null;
  if (backhand !== "one_handed" && backhand !== "two_handed") return null;
  const other = OTHER[handedness];
  const strokes =
    backhand === "two_handed"
      ? `Serving and forehands are on your ${handedness} arm. Your two-handed backhand also uses your ${other} wrist.`
      : `Serving, forehands and your one-handed backhand are on your ${handedness} arm.`;
  return `${strokes} Serving works the ${other} side of your abdomen more than the ${handedness}.`;
}
