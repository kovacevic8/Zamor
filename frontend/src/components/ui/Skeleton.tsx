import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** One grey placeholder block; decorative (the surrounding `SkeletonGroup` carries the status). */
export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden="true" className={cn("block animate-pulse rounded-chip bg-surface-muted", className)} />;
}

type SkeletonGroupProps = {
  /** Announced to screen readers ("Fetching this week"), as the spinner did. */
  label: string;
  children: ReactNode;
  className?: string;
};

/**
 * A loading placeholder shaped like the content that is coming, instead of a lone spinner on an
 * empty screen. `role="status"` with the label, so assistive tech hears the same as before; the
 * pulse stops under prefers-reduced-motion (globals.css).
 */
export function SkeletonGroup({ label, children, className }: SkeletonGroupProps) {
  return (
    <div role="status" aria-label={label} className={cn("flex flex-col gap-3", className)}>
      {children}
    </div>
  );
}

/** A card-shaped skeleton: a header line and a few text lines. */
export function SkeletonCard({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <span aria-hidden="true" className={cn("flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card", className)}>
      <Skeleton className="h-3 w-24" />
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} className={cn("h-4", index === lines - 1 ? "w-2/3" : "w-full")} />
      ))}
    </span>
  );
}

/** A list of row-shaped placeholders in one card (History, Plans, entries). */
export function SkeletonList({ label, rows = 4, className }: { label: string; rows?: number; className?: string }) {
  return (
    <SkeletonGroup label={label} className={cn("gap-0 rounded-card bg-surface p-1.5 shadow-card", className)}>
      {Array.from({ length: rows }, (_, row) => (
        <span key={row} aria-hidden="true" className="flex min-h-14 flex-col justify-center gap-1.5 px-4">
          <Skeleton className="h-3.5 w-36" />
          <Skeleton className="h-3 w-24" />
        </span>
      ))}
    </SkeletonGroup>
  );
}

/** A few card-shaped placeholders stacked (a detail screen, a set of result cards). */
export function SkeletonCards({ label, cards = 2, className }: { label: string; cards?: number; className?: string }) {
  return (
    <SkeletonGroup label={label} className={cn("gap-4", className)}>
      {Array.from({ length: cards }, (_, card) => (
        <SkeletonCard key={card} lines={card === 0 ? 3 : 2} />
      ))}
    </SkeletonGroup>
  );
}
