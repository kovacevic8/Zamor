import { cn } from "@/lib/cn";

/** The Zamor mark on a 24-unit grid: a lower-case Greek zeta drawn as one continuous stroke. */
export const ZETA_PATH = "M7.25 4.5H16.75C13 7.2 8 10.2 8 13.4C8 15.6 9.8 16.3 12 16.3H13.6C15.4 16.3 16.6 17.3 16.6 18.7C16.6 19.8 15.9 20.6 14.7 21";

/**
 * The Zamor mark: the Greek letter zeta (the Z of Zamor) as a single rounded stroke, a bar, a
 * sweep and a tail. Drawn in the current text colour unless a colour class is given; in the
 * app it is peach. Decorative: the name beside it is the accessible text.
 */
export function ZetaMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" className={cn("h-5 w-5 shrink-0", className)}>
      <path d={ZETA_PATH} fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
