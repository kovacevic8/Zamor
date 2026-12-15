"use client";

import { useId, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";

export type SegmentOption<T extends string> = { value: T; label: string };

type SegmentedControlProps<T extends string> = {
  options: ReadonlyArray<SegmentOption<T>>;
  value: T;
  onChange: (value: T) => void;
  /** Accessible name of the control ("View", "Period"). */
  label: string;
  /** Id of the content the tabs control, when there is one element. */
  panelId?: string;
  className?: string;
};

/**
 * A rounded track with a sliding thumb, 44px tall, `role="tablist"` with arrow-key navigation
 * (docs/DESIGN.md section 3). The selected tab is conveyed by `aria-selected` and weight, not by
 * the thumb alone.
 */
export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  label,
  panelId,
  className,
}: SegmentedControlProps<T>) {
  const baseId = useId();
  const tabId = (option: T) => `${baseId}-${option}`;
  const index = Math.max(0, options.findIndex((option) => option.value === value));
  const count = Math.max(1, options.length);

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    let nextIndex: number | null = null;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") nextIndex = (index + 1) % count;
    if (event.key === "ArrowLeft" || event.key === "ArrowUp") nextIndex = (index - 1 + count) % count;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = count - 1;
    if (nextIndex === null) return;
    const next = options[nextIndex];
    if (!next) return;
    event.preventDefault();
    onChange(next.value);
    document.getElementById(tabId(next.value))?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label={label}
      className={cn("ui-seg relative grid h-11 rounded-full bg-surface-muted p-1 text-sm", className)}
      style={{ gridTemplateColumns: `repeat(${String(count)}, minmax(0, 1fr))` }}
    >
      <span
        aria-hidden="true"
        className="ui-seg-thumb absolute top-1 bottom-1 left-1 rounded-full bg-surface shadow-card transition-transform duration-200"
        style={{
          width: `calc((100% - 0.5rem) / ${String(count)})`,
          transform: `translateX(${String(index * 100)}%)`,
        }}
      />
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            id={tabId(option.value)}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={panelId}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(option.value)}
            onKeyDown={handleKeyDown}
            className={cn(
              "relative z-[1] inline-flex min-h-9 items-center justify-center rounded-full px-3",
              selected ? "font-bold text-foreground" : "font-medium text-muted",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
