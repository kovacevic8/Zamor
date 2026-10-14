import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type InfoDisclosureProps = {
  /** The always-visible line, e.g. "About these numbers". Keep it short. */
  summary: string;
  /** The explanation; stays in the document (and in accessible descriptions) while closed. */
  children: ReactNode;
  className?: string;
  "data-testid"?: string;
};

/**
 * A small "i" disclosure for explanatory small print (a native `<details>`, so it works without
 * script and from the keyboard). Required disclosures move in here instead of being deleted: the
 * text stays in the page, one tap away, and an `id` inside it can still back `aria-describedby`.
 */
export function InfoDisclosure({ summary, children, className, "data-testid": testId }: InfoDisclosureProps) {
  return (
    <details className={cn("group text-xs text-muted", className)} data-testid={testId}>
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1.5 rounded-button font-semibold text-muted select-none hover:text-foreground [&::-webkit-details-marker]:hidden">
        <svg viewBox="0 0 16 16" className="h-4 w-4 shrink-0" fill="none" aria-hidden="true" focusable="false">
          <circle cx="8" cy="8" r="6.5" stroke="currentColor" strokeWidth="1.5" />
          <path d="M8 7.25v3.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          <circle cx="8" cy="5" r="0.9" fill="currentColor" />
        </svg>
        <span>{summary}</span>
        <svg
          viewBox="0 0 16 16"
          className="h-3.5 w-3.5 shrink-0 transition-transform duration-200 group-open:rotate-180"
          fill="none"
          aria-hidden="true"
          focusable="false"
        >
          <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </summary>
      <div className="flex flex-col gap-1.5 pb-1 leading-relaxed">{children}</div>
    </details>
  );
}
