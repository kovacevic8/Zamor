import { GUIDANCE_REASONS_LABEL } from "@/lib/phase3/copy";
import type { SorenessGuidance } from "@/lib/phase3/types";

type GuidanceBoxProps = {
  guidance: SorenessGuidance;
  /** Names what the guidance is about: the body area and side ("Knee, left"). */
  regionName?: string;
  className?: string;
  /**
   * `role="status"` (a live region) for the box that appears right after a save; false for the
   * persistent copies in the Body and /you sections, so a screen reader does not announce the
   * same sentence twice when the list reloads.
   */
  live?: boolean;
};

/**
 * The "may be worth having checked" sentence with its reasons (docs/SAFETY_AND_LANGUAGE.md,
 * "When the sentence is shown"). The sentence is the API's `guidance.message` and every reason
 * is the API's `reason_details[].text`, all rendered verbatim: this component never writes its
 * own wording, names no condition and adds no severity. The sentence is never shown without a
 * reason the API sent. An info tint (primary-soft), never red.
 */
export function GuidanceBox({ guidance, regionName, className, live = true }: GuidanceBoxProps) {
  if (!guidance.show || !guidance.message) return null;
  const reasons = guidance.reason_details ?? [];
  return (
    <div role={live ? "status" : undefined} className={`flex flex-col gap-1 rounded-card bg-primary-soft px-4 py-3 text-sm ${className ?? ""}`} data-testid="guidance-box">
      {regionName ? <p className="text-xs font-semibold tracking-wide text-muted uppercase">{regionName}</p> : null}
      <p data-testid="guidance-message">{guidance.message}</p>
      {reasons.length > 0 ? (
        <div className="text-xs text-muted" data-testid="guidance-reasons">
          <p>{GUIDANCE_REASONS_LABEL}:</p>
          <ul className="list-none">
            {reasons.map((reason) => (
              <li key={reason.code} data-reason-code={reason.code}>
                {reason.text}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
