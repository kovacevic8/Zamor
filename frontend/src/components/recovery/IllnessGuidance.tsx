import type { IllnessGuidance as IllnessGuidanceValue } from "@/lib/api/types";

type IllnessGuidanceProps = {
  guidance: IllnessGuidanceValue;
  /** `role="status"` for the note that was just saved, so the sentence is announced once. */
  live?: boolean;
};

/**
 * The server's guidance for one illness note: `guidance.message` and each
 * `reason_details[].text`, rendered as sent. This component writes no wording of its own.
 * Plain text in neutral colours; the row it sits in draws the hairline.
 */
export function IllnessGuidance({ guidance, live = false }: IllnessGuidanceProps) {
  if (!guidance.show || !guidance.message) return null;
  return (
    <div role={live ? "status" : undefined} className="flex flex-col gap-1 text-sm" data-testid="illness-guidance">
      <p data-testid="illness-guidance-message">{guidance.message}</p>
      {(guidance.reason_details ?? []).map((reason) => (
        <p key={reason.code} className="text-xs text-muted" data-testid="illness-guidance-reason">
          {reason.text}
        </p>
      ))}
    </div>
  );
}
