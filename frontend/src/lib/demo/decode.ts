/**
 * The example decoded session for the landing page's "AI decode" card (docs/DESIGN.md
 * sections 7 and 8.4): the athlete's sentence, one card per activity with the movement
 * patterns and the body parts the knowledge base lists for it, and the assumption the parser
 * would state. Movement names and region weights follow `backend/knowledge_base`; the chip
 * tiers (primary / secondary) come from the entry's largest weight across load types (section 7).
 */
import { weightTier, type KbTier } from "@/lib/load/kb";
import { BODY_REGION_NAMES, type BodyRegionId } from "@/lib/load/regions";

export const EXAMPLE_DECODE_TEXT = "Two hours of tennis, ~80 serves, then deadlifts.";

/** The parser's stated assumption, verbatim from the design (section 7). */
export const EXAMPLE_DECODE_ASSUMPTION = "I assumed full-court play for the rest of tennis.";

/** The primary action on the Decode screen (section 7). Static on the landing page. */
export const EXAMPLE_DECODE_ACTION = "Add to my body load";

/** Section 7: chips are tinted by the entry's largest region weight in two tiers (the app's `weightTier`). */
export function chipTier(weight: number): KbTier {
  return weightTier(weight);
}

export type DecodedBodyPart = {
  regionId: BodyRegionId;
  name: string;
  /** The largest weight across load types in the knowledge-base entry. */
  weight: number;
  tier: KbTier;
};

export type DecodedActivity = {
  name: string;
  /** "120 min · RPE 8", "~80 serves · hard", "4 × 5 · 100 kg". */
  quantities: string;
  movements: string[];
  bodyParts: DecodedBodyPart[];
};

function bodyPart(regionId: BodyRegionId, weight: number): DecodedBodyPart {
  return { regionId, name: BODY_REGION_NAMES[regionId], weight, tier: chipTier(weight) };
}

export const EXAMPLE_DECODED_ACTIVITIES: DecodedActivity[] = [
  {
    name: "Tennis, point play",
    quantities: "120 min · RPE 8",
    movements: ["Lateral push-off", "Change of direction", "Deceleration / braking", "Trunk rotation", "Striking (racket or bat)"],
    bodyParts: [
      bodyPart("quadriceps", 0.8),
      bodyPart("trunk_obliques", 0.8),
      bodyPart("hip_glutes", 0.6),
      bodyPart("calves", 0.6),
      bodyPart("hip_adductors", 0.6),
    ],
  },
  {
    name: "Serve practice",
    quantities: "~80 serves · hard",
    movements: ["Overhead serve / throw", "Trunk rotation", "Jump", "Landing", "Shoulder internal/external rotation"],
    bodyParts: [
      bodyPart("shoulder", 1.0),
      bodyPart("trunk_obliques", 1.0),
      bodyPart("elbow", 0.8),
      bodyPart("forearm_wrist", 0.6),
      bodyPart("calves", 0.4),
    ],
  },
  {
    name: "Trap-bar deadlift",
    quantities: "4 × 5 · 100 kg",
    movements: ["Hip hinge", "Squat"],
    bodyParts: [
      bodyPart("hip_glutes", 1.0),
      bodyPart("quadriceps", 0.8),
      bodyPart("hamstrings", 0.6),
      bodyPart("lumbar", 0.6),
    ],
  },
];

/** The decoded-example card beside the landing page's body map (docs/DESIGN.md section 8). */
export const EXAMPLE_DECODED_CARD = {
  eyebrow: "AI decoded",
  quote: "~80 serves, hard",
  regions: "Shoulder, Trunk and obliques, Calves",
} as const;
