import { cn } from "@/lib/cn";
import { CONFIDENCE_NOT_AVAILABLE } from "@/lib/load/format";
import { confidenceLabel, type ConfidenceLevel } from "./ConfidenceBadge";

const FILLED: Record<ConfidenceLevel, number> = { High: 3, Medium: 2, Low: 1 };

type ConfidenceDotsProps = {
  /** 0..1, or null when the engine had nothing to base a confidence on. */
  value: number | null | undefined;
  className?: string;
};

/**
 * The compact confidence indicator for list rows and stat cards: one to three filled dots
 * (count, not colour, carries the level) with the level word for assistive tech and in the
 * title. Null confidence shows three hollow dots and reads "Confidence not available".
 */
export function ConfidenceDots({ value, className }: ConfidenceDotsProps) {
  const missing = value === null || value === undefined || !Number.isFinite(value);
  const clamped = missing ? 0 : Math.min(1, Math.max(0, value));
  const level = missing ? null : confidenceLabel(clamped);
  const filled = level ? FILLED[level] : 0;
  const description = level
    ? `Confidence ${String(Math.round(clamped * 100))}% (${level})`
    : CONFIDENCE_NOT_AVAILABLE;
  const word = level ? `${level} confidence` : CONFIDENCE_NOT_AVAILABLE;
  return (
    <span
      title={description}
      data-testid="confidence-dots"
      className={cn("inline-flex items-center gap-0.5", className)}
    >
      {[1, 2, 3].map((dot) => (
        <span
          key={dot}
          aria-hidden="true"
          className={cn(
            "block h-1.5 w-1.5 rounded-full border border-muted",
            dot <= filled ? "bg-muted" : "bg-transparent",
          )}
        />
      ))}
      <span className="sr-only">{word}</span>
    </span>
  );
}
