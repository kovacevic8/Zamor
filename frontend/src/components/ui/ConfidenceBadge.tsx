import { cn } from "@/lib/cn";

export type ConfidenceLevel = "High" | "Medium" | "Low";

/** Thresholds from frontend/README.md: High >= 0.8, Medium >= 0.5, otherwise Low. */
export function confidenceLabel(value: number): ConfidenceLevel {
  if (value >= 0.8) return "High";
  if (value >= 0.5) return "Medium";
  return "Low";
}

const LEVEL_CLASSES: Record<ConfidenceLevel, string> = {
  High: "border-primary bg-primary-soft",
  Medium: "border-border bg-surface-muted",
  Low: "border-dashed border-border bg-surface",
};

type ConfidenceBadgeProps = {
  /** 0..1 as returned by the parser. */
  value: number;
  className?: string;
};

/**
 * Always shows the level as a word; the numeric value is available in the title and to
 * screen readers. Never relies on colour alone.
 */
export function ConfidenceBadge({ value, className }: ConfidenceBadgeProps) {
  const clamped = Math.min(1, Math.max(0, value));
  const level = confidenceLabel(clamped);
  const percent = Math.round(clamped * 100);
  const description = `Confidence ${percent}% (${level})`;
  return (
    <span
      title={description}
      className={cn(
        "ui-badge inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium text-foreground",
        LEVEL_CLASSES[level],
        className,
      )}
    >
      <span aria-hidden="true">{level} confidence</span>
      <span className="sr-only">{description}</span>
    </span>
  );
}
