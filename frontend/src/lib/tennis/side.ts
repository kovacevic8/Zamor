/**
 * The dominant/non-dominant split of an upper-limb region (docs/LOAD_MODEL.md section 8): a
 * relative descriptor of where the estimated tennis exposure falls, from expert-estimate shares.
 * Never "imbalance", never risk, never good or bad (section 8.5).
 */
import type { Handedness, SideSplit } from "@/lib/api/types";
import { formatAu } from "@/lib/load/format";

/** The regions that can carry a split (`UPPER_LIMB_REGIONS`). */
export const SIDE_SPLIT_REGION_IDS: ReadonlySet<string> = new Set(["shoulder", "elbow", "forearm_wrist"]);

const SIDE_WORD: Record<Handedness, string> = { right: "right", left: "left" };

/** `dominant_pct` rounded to the nearest 5 at the presentation layer (the shares are coarse). */
export function roundToFive(pct: number): number {
  return Math.min(100, Math.max(0, Math.round(pct / 5) * 5));
}

/** "About 75% of this estimated tennis load was on your dominant (right) side" (section 8.5). */
export function describeSideSplit(split: Pick<SideSplit, "dominant_pct" | "dominant_side">): string {
  return `About ${String(roundToFive(split.dominant_pct))}% of this estimated tennis load was on your dominant (${SIDE_WORD[split.dominant_side]}) side`;
}

/** The part of the region total no share applies to (strength work, two-sided drills); null when none. */
export function describeUnsplit(split: Pick<SideSplit, "unsplit">): string | null {
  if (!(split.unsplit > 0)) return null;
  return `Estimated ${formatAu(split.unsplit)} of this region came from activities without a side estimate and is not split.`;
}

/**
 * What the region detail shows:
 * - `split` when the API sent one;
 * - `set_handedness` when the athlete's dominant hand is not set (the API sends null then);
 * - `none` otherwise (no tennis stroke with a share in this region, or the profile is still loading).
 */
export function sideSplitState(
  regionId: string,
  split: SideSplit | null | undefined,
  handedness: Handedness | null | undefined,
): "split" | "set_handedness" | "none" {
  if (!SIDE_SPLIT_REGION_IDS.has(regionId)) return "none";
  if (split) return "split";
  if (handedness === null) return "set_handedness";
  return "none";
}
