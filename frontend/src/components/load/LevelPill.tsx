import { cn } from "@/lib/cn";
import {
  LEVEL_LEGEND_TEXT,
  LOAD_LEVELS,
  LOAD_LEVEL_CLASSES,
  LOAD_LEVEL_LABELS,
  type LoadLevel,
} from "@/lib/load/levels";

type LevelPillProps = {
  level: LoadLevel;
  /** Adds the "relative to your other regions this week" sentence next to the pill. */
  withLegend?: boolean;
  className?: string;
};

/** The level word on its swatch (docs/DESIGN.md section 1.4). The word is always printed. */
export function LevelPill({ level, withLegend = false, className }: LevelPillProps) {
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-2", className)}>
      <span
        className={cn("inline-flex items-center rounded-full px-3 py-1 text-sm font-bold", LOAD_LEVEL_CLASSES[level])}
        data-level={level}
      >
        {LOAD_LEVEL_LABELS[level]}
      </span>
      {withLegend ? <span className="text-xs text-muted">{LEVEL_LEGEND_TEXT}</span> : null}
    </span>
  );
}

type LevelLegendProps = {
  /** Leaves out "Rest" (the body map's 0 reads as a number already). */
  includeRest?: boolean;
  className?: string;
};

/** Swatches with their words plus the sentence that makes the scale honest. */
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
      <p>Levels are {LEVEL_LEGEND_TEXT}.</p>
    </div>
  );
}
