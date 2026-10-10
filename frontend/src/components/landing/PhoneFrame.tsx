import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { EXAMPLE_LABEL } from "@/lib/demo";

type PhoneFrameProps = {
  /** What the screen shows, for the caption and the accessible name: "body map", "decode session". */
  label: string;
  children: ReactNode;
  className?: string;
};

/**
 * A phone-shaped frame around a piece of real or static app UI. Every frame is captioned
 * "Example week" (docs/DESIGN.md section 8): the visuals are a deterministic dataset, never a
 * real athlete's data.
 */
export function PhoneFrame({ label, children, className }: PhoneFrameProps) {
  return (
    <figure className={cn("mx-auto w-full max-w-[320px]", className)} aria-label={`${EXAMPLE_LABEL}: ${label}`}>
      <div className="rounded-[36px] border border-border bg-surface-muted p-2 shadow-float">
        <div className="rounded-[28px] bg-background px-3 pt-3 pb-5">
          <div className="mx-auto mb-3 h-1.5 w-16 rounded-full bg-border" aria-hidden="true" />
          {children}
        </div>
      </div>
      <figcaption className="mt-3 text-center text-xs font-semibold tracking-wider text-muted uppercase">
        {EXAMPLE_LABEL} · {label}
      </figcaption>
    </figure>
  );
}

/** A small "screen" header inside a frame: the screen title and an optional right-hand note. */
export function ScreenHeader({ title, aside }: { title: string; aside?: string }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-2">
      <p className="text-lg leading-tight font-black italic tracking-tight">{title}</p>
      {aside ? <p className="shrink-0 text-xs font-medium text-muted">{aside}</p> : null}
    </div>
  );
}
