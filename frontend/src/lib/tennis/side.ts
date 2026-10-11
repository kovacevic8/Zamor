/**
 * The dominant/non-dominant split of an upper-limb region (docs/LOAD_MODEL.md section 8): a
 * relative descriptor of where the estimated tennis exposure falls, from expert-estimate shares.
 * Never "imbalance", never risk, never good or bad (section 8.5).
 */
import type { Handedness, SessionLoadExplanation, SideSplit } from "@/lib/api/types";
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

/** What the session load card shows for `SessionLoadExplanation.side_split` (section 8.4). */
export type SessionSideSplitState =
  | { kind: "splits"; entries: Array<[regionId: string, split: SideSplit]> }
  | { kind: "set_handedness" }
  | { kind: "none" };

/**
 * - `splits`: the upper-limb regions the API split, in shoulder, elbow, forearm order;
 * - `set_handedness`: no split because the dominant hand is not set, while the session has an
 *   activity with a dominant-side share that reached an upper-limb region (so a split would exist);
 * - `none`: otherwise (no tennis stroke in the session, or the profile is still loading).
 */
export function sessionSideSplitState(
  explanation: Pick<SessionLoadExplanation, "side_split" | "activities">,
  handedness: Handedness | null | undefined,
): SessionSideSplitState {
  const order = [...SIDE_SPLIT_REGION_IDS];
  const entries = Object.entries(explanation.side_split ?? {})
    .filter(([regionId]) => SIDE_SPLIT_REGION_IDS.has(regionId))
    .sort(([a], [b]) => order.indexOf(a) - order.indexOf(b));
  if (entries.length > 0) return { kind: "splits", entries };
  if (handedness !== null) return { kind: "none" };
  const couldSplit = explanation.activities.some(
    (activity) =>
      activity.factors?.dominant_side_share !== null &&
      activity.factors?.dominant_side_share !== undefined &&
      activity.exposures.some((row) => SIDE_SPLIT_REGION_IDS.has(row.region_id) && row.value > 0),
  );
  return couldSplit ? { kind: "set_handedness" } : { kind: "none" };
}
