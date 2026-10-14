"use client";

import { useId, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";

type RatingGroupProps = {
  /** Visible row label ("Sleep quality", "Severity"). */
  label: string;
  /** Plain anchors for the scale, read with the group ("1 = very low · 7 = very high"). */
  hint?: string;
  min: number;
  max: number;
  value: number | null;
  onChange: (value: number) => void;
  disabled?: boolean;
  /** Prefix for the element ids, so several groups can live on one screen. */
  idPrefix: string;
  className?: string;
  /**
   * "chips" (default): separate chips that wrap. "segmented": one joined row that never wraps
   * (the 1-7 check-in fits 375px: seven 44px segments in 311px).
   */
  variant?: "chips" | "segmented";
  /** Keeps the hint for assistive tech only, when the screen prints the scale once for several rows. */
  hintVisuallyHidden?: boolean;
};

/**
 * A row of numbered 44px chips acting as one radio group (`role="radiogroup"` with
 * `role="radio"` options, roving tabindex, arrow keys). The number is printed on every chip
 * and the selected one is conveyed by `aria-checked`, weight and a filled background, never by
 * colour alone.
 */
export function RatingGroup({
  label,
  hint,
  min,
  max,
  value,
  onChange,
  disabled = false,
  idPrefix,
  className,
  variant = "chips",
  hintVisuallyHidden = false,
}: RatingGroupProps) {
  const segmented = variant === "segmented";
  const labelId = useId();
  const hintId = useId();
  const values = Array.from({ length: max - min + 1 }, (_, index) => min + index);
  const focusable = value ?? min;

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, current: number) {
    let next: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") next = Math.min(max, current + 1);
    if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = Math.max(min, current - 1);
    if (event.key === "Home") next = min;
    if (event.key === "End") next = max;
    if (next === null) return;
    event.preventDefault();
    onChange(next);
    document.getElementById(`${idPrefix}-${String(next)}`)?.focus();
  }

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span id={labelId} className="text-sm font-medium">
          {label}
        </span>
        {hint ? (
          <span id={hintId} className={hintVisuallyHidden ? "sr-only" : "text-xs text-muted"}>
            {hint}
          </span>
        ) : null}
      </div>
      <div
        role="radiogroup"
        aria-labelledby={labelId}
        aria-describedby={hint ? hintId : undefined}
        className={
          segmented
            ? "flex divide-x divide-border overflow-hidden rounded-chip border border-border bg-surface"
            : "flex flex-wrap gap-1"
        }
        data-testid={`${idPrefix}-group`}
      >
        {values.map((option) => {
          const selected = option === value;
          return (
            <button
              key={option}
              id={`${idPrefix}-${String(option)}`}
              type="button"
              role="radio"
              aria-checked={selected}
              tabIndex={option === focusable ? 0 : -1}
              disabled={disabled}
              onClick={() => onChange(option)}
              onKeyDown={(event) => handleKeyDown(event, option)}
              className={cn(
                "inline-flex min-h-11 flex-1 items-center justify-center text-sm tabular-nums",
                "transition-colors disabled:cursor-not-allowed disabled:opacity-60",
                segmented
                  ? "min-w-0 basis-0 focus-visible:relative focus-visible:z-[1] focus-visible:-outline-offset-3"
                  : "min-w-11 rounded-chip border px-2",
                selected
                  ? "border-primary bg-primary font-bold text-primary-foreground"
                  : cn(segmented ? "" : "border-border", "bg-surface text-foreground hover:bg-surface-muted"),
              )}
            >
              {option}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/**
 * Moves focus into the rating or choice group rendered with `idPrefix` (its one tabbable
 * option), e.g. to the first group still missing an answer when a form is submitted incomplete.
 */
export function focusChoiceGroup(idPrefix: string): void {
  const group = document.querySelector(`[data-testid="${idPrefix}-group"]`);
  const target = group?.querySelector<HTMLElement>('[tabindex="0"]') ?? group?.querySelector<HTMLElement>("button");
  target?.focus();
}

type ChoiceGroupProps<T extends string> = {
  label: string;
  /** A short line under the options, read with the group. */
  hint?: string;
  options: ReadonlyArray<{ value: T; label: string }>;
  value: T | null;
  onChange: (value: T) => void;
  disabled?: boolean;
  idPrefix: string;
  className?: string;
  /** Keeps the label for assistive tech only, when a visible heading already says the same. */
  labelVisuallyHidden?: boolean;
};

/** The same radio-group pattern for a few words instead of numbers ("Soreness" / "Pain"). */
export function ChoiceGroup<T extends string>({
  label,
  hint,
  options,
  value,
  onChange,
  disabled = false,
  idPrefix,
  className,
  labelVisuallyHidden = false,
}: ChoiceGroupProps<T>) {
  const labelId = useId();
  const hintId = useId();
  const focusable = value ?? options[0]?.value;

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") next = (index + 1) % options.length;
    if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = (index - 1 + options.length) % options.length;
    if (next === null) return;
    const option = options[next];
    if (!option) return;
    event.preventDefault();
    onChange(option.value);
    document.getElementById(`${idPrefix}-${option.value}`)?.focus();
  }

  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <span id={labelId} className={labelVisuallyHidden ? "sr-only" : "text-sm font-medium"}>
        {label}
      </span>
      <div
        role="radiogroup"
        aria-labelledby={labelId}
        aria-describedby={hint ? hintId : undefined}
        className="flex flex-wrap gap-2"
        data-testid={`${idPrefix}-group`}
      >
        {options.map((option, index) => {
          const selected = option.value === value;
          return (
            <button
              key={option.value}
              id={`${idPrefix}-${option.value}`}
              type="button"
              role="radio"
              aria-checked={selected}
              tabIndex={option.value === focusable ? 0 : -1}
              disabled={disabled}
              onClick={() => onChange(option.value)}
              onKeyDown={(event) => handleKeyDown(event, index)}
              className={cn(
                "inline-flex min-h-11 items-center justify-center rounded-chip border px-4 text-sm",
                "transition-colors disabled:cursor-not-allowed disabled:opacity-60",
                selected
                  ? "border-primary bg-primary-soft font-semibold text-foreground"
                  : "border-border bg-surface text-foreground hover:bg-surface-muted",
              )}
            >
              {option.label}
            </button>
          );
        })}
      </div>
      {hint ? (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
