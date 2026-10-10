import { GUIDANCE_REASONS_PREFIX, describeGuidanceReasons } from "@/lib/phase3/copy";
import type { SorenessGuidance } from "@/lib/phase3/types";

type GuidanceBoxProps = {
  guidance: SorenessGuidance;
  /** Names the region the guidance is about ("Shoulder"). */
  regionName?: string;
  className?: string;
};

/**
 * The professional-help guidance (AC3.4). The sentence is the API's `guidance.message`,
 * rendered verbatim: this component never writes its own wording, names no condition and
 * adds no medical framing. An info tint (primary-soft) and `role="status"`, never red.
 */
export function GuidanceBox({ guidance, regionName, className }: GuidanceBoxProps) {
  if (!guidance.show || !guidance.message) return null;
  const reasons = describeGuidanceReasons(guidance.reasons);
  return (
    <div role="status" className={`flex flex-col gap-1 rounded-card bg-primary-soft px-4 py-3 text-sm ${className ?? ""}`} data-testid="guidance-box">
      {regionName ? <p className="text-xs font-semibold tracking-wide text-muted uppercase">{regionName}</p> : null}
      <p data-testid="guidance-message">{guidance.message}</p>
      {reasons.length > 0 ? (
        <p className="text-xs text-muted" data-testid="guidance-reasons">
          {GUIDANCE_REASONS_PREFIX} {reasons}.
        </p>
      ) : null}
    </div>
  );
}
