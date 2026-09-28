import { cn } from "@/lib/cn";

/** Values of `Source` in backend/app/schemas/common.py. Shown next to every estimate. */
export type EstimateSource = "reported" | "wearable" | "video" | "ai_estimated";

const SOURCE_LABELS: Record<EstimateSource, string> = {
  reported: "Reported by you",
  wearable: "From a wearable",
  video: "From video",
  ai_estimated: "Estimated by AI",
};

type SourceBadgeProps = {
  source: EstimateSource;
  className?: string;
};

export function SourceBadge({ source, className }: SourceBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs text-muted",
        className,
      )}
    >
      {SOURCE_LABELS[source]}
    </span>
  );
}
