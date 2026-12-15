import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { SOURCE_LABELS } from "@/lib/labels";

type SourceBadgeProps = {
  /** The generated `Source` enum: a new backend member fails `tsc` in `SOURCE_LABELS`. */
  source: Source;
  className?: string;
};

/** Where an estimate came from. Shown next to every confidence badge. */
export function SourceBadge({ source, className }: SourceBadgeProps) {
  return (
    <span
      className={cn(
        "ui-badge inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs text-muted",
        className,
      )}
    >
      {SOURCE_LABELS[source]}
    </span>
  );
}
