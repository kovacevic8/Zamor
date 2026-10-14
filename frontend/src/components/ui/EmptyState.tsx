import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type EmptyStateProps = {
  title: ReactNode;
  description?: ReactNode;
  /** Usually a Button or Link that gets the athlete to the next useful thing. */
  action?: ReactNode;
  className?: string;
};

export function EmptyState({ title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-2 rounded-card border border-dashed border-border bg-surface/60 px-5 py-8 text-center",
        className,
      )}
    >
      <span aria-hidden="true" className="mb-1 inline-flex h-10 w-10 items-center justify-center rounded-full bg-primary-soft text-primary">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" focusable="false">
          <path d="M4 13h4l1.5 2.5h5L16 13h4" />
          <path d="M4 13l2.5-7h11L20 13v6H4z" />
        </svg>
      </span>
      <p className="text-base font-semibold text-foreground">{title}</p>
      {description ? <p className="max-w-xs text-sm text-muted">{description}</p> : null}
      {action ? <div className="mt-1">{action}</div> : null}
    </div>
  );
}
