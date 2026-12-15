import { Button, ErrorMessage } from "@/components/ui";

type StaleNoticeProps = {
  /** Number of estimates computed with an older KB or engine version. */
  count: number;
  onRecompute: () => void;
  recomputing?: boolean;
  error?: string | null;
  /** No longer shown (2026-12-03: the notice is one line); kept so callers need not change. */
  detail?: string;
};

export const STALE_MESSAGE = "Estimates use an older rule set.";
export const RECOMPUTE_LABEL = "Recompute";

/**
 * Shown when `stale_estimates > 0`; the athlete decides when to refresh. One short line and the
 * action: what a rule set is and what Recompute does is on the Science page.
 */
export function StaleNotice({ count, onRecompute, recomputing = false, error }: StaleNoticeProps) {
  if (count <= 0) return null;
  return (
    <div role="status" className="flex flex-col gap-1 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <p>{STALE_MESSAGE}</p>
        <Button variant="secondary" onClick={onRecompute} loading={recomputing}>
          {RECOMPUTE_LABEL}
        </Button>
      </div>
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
    </div>
  );
}

/**
 * What the last Recompute did about AI estimates (`describeRecomputeNote`, from `useRecompute`).
 * Plain text, no spinner: the estimates run after the response and show on a later load.
 * Renders nothing when there is no note (always, with the AI policy off).
 */
export function RecomputeNote({ note }: { note: string | null | undefined }) {
  if (!note) return null;
  return (
    <p role="status" className="text-sm text-muted" data-testid="recompute-note">
      {note}
    </p>
  );
}
