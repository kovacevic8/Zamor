import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

type ChipProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "type"> & {
  selected?: boolean;
  children: ReactNode;
};

/**
 * A tappable option (intensity, clarification answers). Selection is conveyed by
 * aria-pressed, a check mark and weight, not by colour alone.
 */
export function Chip({ selected = false, className, children, ...rest }: ChipProps) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={cn(
        "ui-chip inline-flex min-h-11 items-center gap-1.5 rounded-chip border px-4 py-2 text-sm",
        "transition-colors",
        selected
          ? "border-primary bg-primary-soft font-semibold text-foreground"
          : "border-border bg-surface text-foreground hover:bg-surface-muted",
        className,
      )}
      {...rest}
    >
      {selected ? (
        <svg viewBox="0 0 20 20" className="h-4 w-4" aria-hidden="true" focusable="false">
          <path
            d="M4 10.5l4 4 8-9"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      ) : null}
      <span>{children}</span>
    </button>
  );
}
