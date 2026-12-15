import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type PageTitleProps = {
  children: ReactNode;
  /** Text shown on the right of the title row, e.g. the week range. */
  aside?: ReactNode;
  /** A short line above the title (the date on Today). */
  eyebrow?: ReactNode;
  className?: string;
};

/** The display heading of every screen (docs/DESIGN.md section 2; in the app the light VITAL display style, section 16.4). */
export const PAGE_TITLE_CLASS = "text-[28px] leading-tight font-black italic tracking-tight";

export function PageTitle({ children, aside, eyebrow, className }: PageTitleProps) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-0.5 lg:gap-2", className)}>
      {eyebrow ? <p className="mb-1 text-sm text-muted uppercase">{eyebrow}</p> : null}
      <div className="flex items-baseline justify-between gap-3">
        <h1 className={PAGE_TITLE_CLASS}>{children}</h1>
        {aside ? <p className="shrink-0 text-sm font-medium text-muted">{aside}</p> : null}
      </div>
    </div>
  );
}
