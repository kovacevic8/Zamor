import { cn } from "@/lib/cn";
import {
  LOAD_LEVELS,
  LOAD_LEVEL_CLASSES,
  LOAD_LEVEL_LABELS,
  type LoadLevel,
} from "@/lib/load/levels";

type LevelPillProps = {
  level: LoadLevel;
  className?: string;
};

/** The level word on its swatch (docs/DESIGN.md section 1.4). The word is always printed. */
export function LevelPill({ level, className }: LevelPillProps) {
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-2", className)}>
      <span
        className={cn("inline-flex items-center rounded-full px-3 py-1 text-sm font-bold", LOAD_LEVEL_CLASSES[level])}
        data-level={level}
      >
        {LOAD_LEVEL_LABELS[level]}
      </span>
    </span>
  );
}

type LevelLegendProps = {
  /** Leaves out "Rest" (the body map's 0 reads as a number already). */
  includeRest?: boolean;
  className?: string;
};

/** Swatches with their words. What a level is compared with is on the Science page (`/science#levels`). */
export function LevelLegend({ includeRest = false, className }: LevelLegendProps) {
  const levels = includeRest ? LOAD_LEVELS : LOAD_LEVELS.filter((level) => level !== "rest");
  return (
    <div className={cn("flex flex-col gap-1 text-xs text-muted", className)}>
      <ul className="flex flex-wrap gap-x-3 gap-y-1" aria-label="Load levels">
        {levels.map((level) => (
          <li key={level} className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={cn("inline-block h-3 w-3 rounded-sm border border-border", LOAD_LEVEL_CLASSES[level])}
            />
            <span>{LOAD_LEVEL_LABELS[level]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
