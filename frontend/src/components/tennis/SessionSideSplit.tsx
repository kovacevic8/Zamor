import type { Handedness, SessionLoadExplanation } from "@/lib/api/types";
import { regionName } from "@/lib/load/regions";
import { SESSION_SIDE_SPLIT_LABEL, SIDE_SPLIT_HEADING } from "@/lib/tennis/copy";
import { sessionSideSplitState } from "@/lib/tennis/side";
import { SetHandednessLink, SideSplitDetails } from "./SideSplitCard";

type SessionSideSplitProps = {
  explanation: Pick<SessionLoadExplanation, "side_split" | "activities">;
  /** The athlete's dominant hand; `undefined` while unknown. */
  handedness: Handedness | null | undefined;
};

/**
 * The session's dominant/non-dominant split per upper-limb region (engine 0.3.0,
 * docs/LOAD_MODEL.md section 8.4) inside the session load card: each region's relative
 * descriptor, confidence, expert-estimate badge and unsplit line; nothing without a split, or
 * the link to /you when the dominant hand is not set. Never a judgement.
 */
export function SessionSideSplit({ explanation, handedness }: SessionSideSplitProps) {
  const state = sessionSideSplitState(explanation, handedness);
  if (state.kind === "none") return null;
  return (
    <section aria-labelledby="session-side-split-heading" className="flex flex-col gap-2" data-testid="session-side-split">
      <h3 id="session-side-split-heading" className="text-sm font-semibold">
        {SIDE_SPLIT_HEADING}
      </h3>
      {state.kind === "splits" ? (
        <ul className="flex flex-col gap-2" aria-label={SESSION_SIDE_SPLIT_LABEL}>
          {state.entries.map(([regionId, split]) => (
            <li key={regionId} className="flex flex-col gap-1 rounded-lg border border-border px-3 py-2" data-region-id={regionId}>
              <span className="text-sm font-semibold">{regionName(regionId)}</span>
              <SideSplitDetails split={split} />
            </li>
          ))}
        </ul>
      ) : (
        <SetHandednessLink />
      )}
    </section>
  );
}
