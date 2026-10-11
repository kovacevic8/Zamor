/**
 * The surface factor of a tennis activity in the explain sheet (docs/LOAD_MODEL.md section 7):
 * "Clay: impact x0.9, expert estimate, not yet reviewed". Built only from the multipliers stored
 * with the estimate (`ActivityFactors.surface_multipliers`), never from a local table, so the
 * label cannot drift from the engine's values (engine 0.3.2 set clay/grass deceleration and
 * carpet impact to 1.0).
 */
import type { ActivityFactors } from "@/lib/api/types";
import { SURFACE_LABELS } from "@/lib/labels";
import { formatFactor, formatPct } from "@/lib/load/format";
import { loadTypeLabel } from "@/lib/load/regions";
import { EXPERT_ESTIMATE_NOTE } from "./copy";

/** Ground interaction first (the only load types section 7.3 modifies), the rest alphabetically. */
const FIRST = ["impact", "deceleration"];

function orderOf(loadType: string): number {
  const index = FIRST.indexOf(loadType);
  return index === -1 ? FIRST.length : index;
}

/** Null when the modifier did not apply (no surface, or not a tennis activity). */
export function describeSurfaceFactor(factors: Pick<ActivityFactors, "surface" | "surface_multipliers">): string | null {
  const surface = factors.surface ?? null;
  const multipliers = factors.surface_multipliers ?? null;
  if (!surface || !multipliers) return null;
  const changed = Object.entries(multipliers)
    .filter(([, value]) => value !== 1)
    .sort(([a], [b]) => orderOf(a) - orderOf(b) || a.localeCompare(b))
    .map(([type, value]) => `${loadTypeLabel(type).toLowerCase()} x${formatFactor(value)}`);
  const body = changed.length > 0 ? changed.join(", ") : "x1 for every load type";
  return `${SURFACE_LABELS[surface]}: ${body}, ${EXPERT_ESTIMATE_NOTE}`;
}

/** "Dominant-side share: 60%, expert estimate, not yet reviewed"; null when the activity has none. */
export function describeSideShare(factors: Pick<ActivityFactors, "dominant_side_share">): string | null {
  const share = factors.dominant_side_share;
  if (share === null || share === undefined) return null;
  return `Dominant-side share: ${formatPct(share * 100)}, ${EXPERT_ESTIMATE_NOTE}`;
}
