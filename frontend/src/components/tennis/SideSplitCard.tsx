import Link from "next/link";
import { Card } from "@/components/ui";
import { ConfidenceOrUnknown } from "@/components/load/LoadStat";
import type { Handedness, SideSplit } from "@/lib/api/types";
import { EXPERT_ESTIMATE_NOTE, SET_HANDEDNESS_MESSAGE, SIDE_SPLIT_HEADING } from "@/lib/tennis/copy";
import { describeSideSplit, describeUnsplit, sideSplitState } from "@/lib/tennis/side";

type SideSplitCardProps = {
  regionId: string;
  split: SideSplit | null | undefined;
  /** The athlete's dominant hand; `undefined` while unknown (nothing is shown then). */
  handedness: Handedness | null | undefined;
};

/** "Expert estimate, not yet reviewed", the badge next to every split. */
const EXPERT_ESTIMATE_BADGE = `${EXPERT_ESTIMATE_NOTE.charAt(0).toUpperCase()}${EXPERT_ESTIMATE_NOTE.slice(1)}`;

/**
 * One split (docs/LOAD_MODEL.md section 8.5): the relative descriptor, its confidence, the
 * expert-estimate badge and, when some of the region has no side estimate, the unsplit line.
 * Shared by the region detail and the session load card.
 */
export function SideSplitDetails({ split }: { split: SideSplit }) {
  const unsplit = describeUnsplit(split);
  return (
    <>
      <p className="text-sm font-medium" data-testid="side-split-text">
        {describeSideSplit(split)}
      </p>
      <div className="flex flex-wrap items-center gap-1.5">
        <ConfidenceOrUnknown value={split.confidence} />
        <span className="inline-flex items-center rounded-full border border-dashed border-border px-2 py-0.5 text-xs text-muted">
          {EXPERT_ESTIMATE_BADGE}
        </span>
      </div>
      {unsplit ? (
        <p className="text-xs text-muted" data-testid="side-split-unsplit">
          {unsplit}
        </p>
      ) : null}
    </>
  );
}

/** The link to /you that replaces a split while the dominant hand is not set. */
export function SetHandednessLink() {
  return (
    <Link href="/you" className="inline-flex min-h-11 items-center text-sm font-semibold text-primary underline-offset-2 hover:underline">
      {SET_HANDEDNESS_MESSAGE}
    </Link>
  );
}

/**
 * Shoulder, elbow and forearm detail (docs/LOAD_MODEL.md section 8.5): "About 75% of this
 * estimated tennis load was on your dominant (right) side", with its confidence and the
 * expert-estimate flag; without a dominant hand, a link to set it on /you. A relative
 * descriptor only, never a judgement.
 */
export function SideSplitCard({ regionId, split, handedness }: SideSplitCardProps) {
  const state = sideSplitState(regionId, split, handedness);
  if (state === "none") return null;
  return (
    <Card as="section" aria-labelledby="side-split-heading" className="flex flex-col gap-2" data-testid="side-split">
      <h2 id="side-split-heading" className="text-lg font-bold">
        {SIDE_SPLIT_HEADING}
      </h2>
      {state === "split" && split ? <SideSplitDetails split={split} /> : <SetHandednessLink />}
    </Card>
  );
}
