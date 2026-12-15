/**
 * Body regions and load types as defined in the knowledge base
 * (backend/knowledge_base/body_regions.yaml, load_types.yaml). The ids are the API contract;
 * the names here are the athlete-facing labels used when the API does not send one.
 */

export const WHOLE_BODY_ID = "whole_body";

export const BODY_REGION_NAMES = {
  neck: "Neck",
  shoulder: "Shoulder",
  upper_arm: "Upper arm (biceps and triceps)",
  elbow: "Elbow",
  forearm_wrist: "Forearm and wrist",
  hand: "Hand and fingers",
  upper_back: "Upper back and scapular muscles",
  chest: "Chest",
  trunk_obliques: "Trunk and obliques",
  lumbar: "Lower back",
  hip_glutes: "Glutes and hip abductors",
  hip_adductors: "Adductors and groin",
  hip_flexors: "Hip flexors",
  quadriceps: "Quadriceps",
  hamstrings: "Hamstrings",
  knee: "Knee (incl. patellar tendon)",
  shin: "Shin (tibialis anterior and tibia)",
  calves: "Calves",
  achilles: "Achilles tendon",
  ankle_foot: "Ankle",
  foot: "Foot (incl. plantar fascia)",
  whole_body: "Whole body (systemic)",
} as const;

export type BodyRegionId = keyof typeof BODY_REGION_NAMES;

/** Short names for tight grids (the heatmap's sticky column); the full name stays in a title. */
export const BODY_REGION_SHORT_NAMES: Record<BodyRegionId, string> = {
  neck: "Neck",
  shoulder: "Shoulder",
  upper_arm: "Upper arm",
  elbow: "Elbow",
  forearm_wrist: "Forearm",
  hand: "Hand",
  upper_back: "Upper back",
  chest: "Chest",
  trunk_obliques: "Trunk",
  lumbar: "Lower back",
  hip_glutes: "Glutes",
  hip_adductors: "Adductors",
  hip_flexors: "Hip flexors",
  quadriceps: "Quads",
  hamstrings: "Hamstrings",
  knee: "Knee",
  shin: "Shin",
  calves: "Calves",
  achilles: "Achilles",
  ankle_foot: "Ankle",
  foot: "Foot",
  whole_body: "Whole body",
};

/** Short name for a region id; unknown ids fall back to the full (humanized) name. */
export function regionShortName(id: string): string {
  return isBodyRegionId(id) ? BODY_REGION_SHORT_NAMES[id] : regionName(id);
}

/** The regions drawn on the body map (21 since KB 0.5.0: neck, upper arm, hand, shin and foot were added); `whole_body` is a separate stat, never a shape. */
export const MAPPED_REGION_IDS = (Object.keys(BODY_REGION_NAMES) as BodyRegionId[]).filter(
  (id) => id !== WHOLE_BODY_ID,
);

export function isBodyRegionId(id: string): id is BodyRegionId {
  return Object.prototype.hasOwnProperty.call(BODY_REGION_NAMES, id);
}

/** Name for a region id; unknown ids (a newer KB) are humanized rather than dropped. */
export function regionName(id: string, fallback?: string | null): string {
  if (fallback) return fallback;
  if (isBodyRegionId(id)) return BODY_REGION_NAMES[id];
  return humanizeId(id);
}

export const LOAD_TYPE_LABELS: Record<string, string> = {
  muscular: "Muscular",
  joint: "Joint",
  tendon: "Tendon",
  rotational: "Rotational",
  deceleration: "Deceleration",
  impact: "Impact",
  neuromuscular: "Neuromuscular",
  metabolic: "Metabolic",
  repetition: "Repetition",
};

/** Plain-words meaning of each load type, from the knowledge base. */
export const LOAD_TYPE_DESCRIPTIONS: Record<string, string> = {
  muscular: "Approximate demand on major muscle groups.",
  joint: "Repeated or high-force exposure at major joints.",
  tendon: "Repetitive elastic or high-rate loading.",
  rotational: "Trunk and hip rotation demand.",
  deceleration: "Braking and change-of-direction demand.",
  impact: "Landing, foot-strike and ground contact.",
  neuromuscular: "High-intensity strength, speed and explosive work.",
  metabolic: "Cardiovascular and energetic demand.",
  repetition: "Volume of repeated sport actions (serves, throws, jumps).",
};

export function loadTypeLabel(id: string): string {
  return LOAD_TYPE_LABELS[id] ?? humanizeId(id);
}

function humanizeId(id: string): string {
  const words = id.replace(/[_-]+/g, " ").trim();
  if (words.length === 0) return id;
  return words.charAt(0).toUpperCase() + words.slice(1);
}
