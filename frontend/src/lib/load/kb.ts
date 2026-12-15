/**
 * Knowledge-base region weights on the Decode screen (docs/DESIGN.md section 7). A weight is
 * the entry's relative demand on a region (0..1), not a load level: the chips use two tiers,
 * never the Low / Moderate / High / Very high words, which describe this week's estimates.
 */

export type KbTier = "primary" | "secondary";

/** Primary from a weight of 0.7 up; everything else is secondary. */
export const KB_PRIMARY_WEIGHT = 0.7;

export function weightTier(weight: number): KbTier {
  return weight >= KB_PRIMARY_WEIGHT ? "primary" : "secondary";
}

export const KB_TIER_LABELS: Record<KbTier, string> = { primary: "Primary", secondary: "Secondary" };

/** A strong tint for primary body parts, a soft one for secondary; the tier word is always present too. */
export const KB_TIER_CLASSES: Record<KbTier, string> = {
  primary: "bg-primary text-primary-foreground",
  secondary: "bg-primary-soft text-foreground",
};

/** The line under the chips, so nobody reads them as this session's estimate. */
export const KB_CHIPS_NOTE =
  "Body parts come from the knowledge-base entry; the load estimate is computed after you save.";

/** Prefix of a contribution id that points at a stored AI profile (ADR 0003), not a knowledge-base entry. */
export const AI_REF_PREFIX = "ai:";

/**
 * True for an opaque AI profile reference (`ai:...`). Such an id is never looked up in the
 * knowledge base, never linked to a knowledge-base page and never shown as text.
 */
export function isAiRef(canonicalId: string | null | undefined): boolean {
  return typeof canonicalId === "string" && canonicalId.startsWith(AI_REF_PREFIX);
}
