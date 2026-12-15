"use client";

import { useId, type KeyboardEvent } from "react";
import { cn } from "@/lib/cn";

export type TabOption<T extends string> = { value: T; label: string };

type TabsProps<T extends string> = {
  options: ReadonlyArray<TabOption<T>>;
  value: T;
  onChange: (value: T) => void;
  label: string;
  panelId: string;
  className?: string;
};

/** The id of a tab button, for the panel's `aria-labelledby`. */
export function tabId(baseId: string, value: string): string {
  return `${baseId}-tab-${value}`;
}

/**
 * A scrollable row of 44px pill tabs (`role="tablist"`, arrow keys, Home / End) for screens
 * with more sections than fit a segmented track at 375px (the athlete page, Phase 7b). Only
 * the tabs passed in exist: a hidden section is absent, never shown with a count.
 */
export function Tabs<T extends string>({ options, value, onChange, label, panelId, className }: TabsProps<T>) {
  const baseId = useId();
  const index = Math.max(0, options.findIndex((option) => option.value === value));

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const count = options.length;
    let next: number | null = null;
    if (event.key === "ArrowRight") next = (index + 1) % count;
    if (event.key === "ArrowLeft") next = (index - 1 + count) % count;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = count - 1;
    const option = next === null ? undefined : options[next];
    if (!option) return;
    event.preventDefault();
    onChange(option.value);
    document.getElementById(tabId(baseId, option.value))?.focus();
  }

  return (
    <div role="tablist" aria-label={label} className={cn("scrollbar-none -mx-4 flex gap-2 overflow-x-auto px-4 pb-1", className)} data-tabs-base={baseId}>
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            id={tabId(baseId, option.value)}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={panelId}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(option.value)}
            onKeyDown={handleKeyDown}
            className={cn(
              "inline-flex min-h-11 shrink-0 items-center rounded-full border px-4 text-sm whitespace-nowrap",
              selected ? "border-primary bg-primary text-primary-foreground font-semibold" : "border-border bg-surface text-foreground hover:bg-surface-muted",
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
