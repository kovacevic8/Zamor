"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import type { ViewMode } from "@/lib/load/useViewMode";
import { PageTitle } from "./PageTitle";
import { ViewToggle } from "./ViewToggle";

type ScreenHeadProps = {
  /** The page title (the `h1`). */
  children: ReactNode;
  /** Text on the right of the title, e.g. the week range. */
  aside?: ReactNode;
  /** A short line above the title (the date on Today). */
  eyebrow?: ReactNode;
  mode: ViewMode;
  onModeChange: (mode: ViewMode) => void;
  /** Id of the content the Simple / Detailed tabs control. */
  panelId?: string;
  className?: string;
};

/**
 * The head of every screen with a Simple / Detailed view (Today, Body, Trends; docs/DESIGN.md
 * section 16.18): the page title, then the view toggle as the first control of the page. On
 * phones the toggle sits directly under the title; from `lg` it is in the title row, on the
 * right. Nothing else belongs between the two: the week selector, the body figure and every
 * other control come after this component.
 */
export function ScreenHead({ children, aside, eyebrow, mode, onModeChange, panelId, className }: ScreenHeadProps) {
  return (
    <div className={cn("app-screen-head flex min-w-0 flex-col gap-2 lg:flex-row lg:items-end lg:justify-between lg:gap-10", className)} data-testid="screen-head">
      <PageTitle className="lg:min-w-0 lg:flex-1" aside={aside} eyebrow={eyebrow}>
        {children}
      </PageTitle>
      <ViewToggle mode={mode} onChange={onModeChange} panelId={panelId} className="app-view-toggle lg:shrink-0" />
    </div>
  );
}
