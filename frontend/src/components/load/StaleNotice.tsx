import { Button, ErrorMessage } from "@/components/ui";

type StaleNoticeProps = {
  /** Number of estimates computed with an older KB or engine version. */
  count: number;
  onRecompute: () => void;
  recomputing?: boolean;
  error?: string | null;
  /** What Recompute will touch; defaults to "N sessions will be refreshed." for a week. */
  detail?: string;
};

export const STALE_MESSAGE = "These estimates were computed with an older rule set.";

/** Shown when `stale_estimates > 0`; the athlete decides when to refresh. */
export function StaleNotice({ count, onRecompute, recomputing = false, error, detail }: StaleNoticeProps) {
  if (count <= 0) return null;
  const detailText =
    detail ?? (count === 1 ? "1 session will be refreshed." : `${String(count)} sessions will be refreshed.`);
  return (
    <div
      role="status"
      className="flex flex-col gap-2 rounded-lg border border-border bg-surface-muted px-4 py-3 text-sm"
    >
      <p className="font-semibold">{STALE_MESSAGE}</p>
      <p className="text-muted">{detailText}</p>
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
      <div>
        <Button variant="secondary" onClick={onRecompute} loading={recomputing}>
          Recompute
        </Button>
      </div>
    </div>
  );
}
