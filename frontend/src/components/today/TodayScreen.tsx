"use client";

import { ScreenHead } from "@/components/ui";
import { todayIso } from "@/components/auth/validation";
import { useViewMode } from "@/lib/load/useViewMode";
import { mondayOf } from "@/lib/load/week";
import { formatTodayLabel } from "@/lib/format";
import { useHydrated } from "@/lib/useHydrated";
import { BodyThisWeek } from "./BodyThisWeek";
import { CheckinCard } from "./CheckinCard";
import { RecentSessions } from "./RecentSessions";
import { PlansLink } from "@/components/planning/PlansLink";
import { WorkoutsToReviewLink } from "@/components/integrations/WorkoutsToReviewLink";
import { AskZamorLink } from "@/components/ask/AskZamorLink";

export const CHECKIN_SUMMARY = "Check in";

/** The accessible name of the Today heading; the JSX below sets "this week" in the quieter `.dim` style. */
export const TODAY_TITLE = "Your body this week";
const BODY_PANEL_ID = "today-body-panel";

/**
 * The primary screen: "Your body this week" (docs/DESIGN.md section 4), then the check-in, the
 * shortcuts and the recent sessions. Logging is no longer a section of this screen
 * (2026-12-04, docs/DESIGN.md section 16.17): the log dock in the corner of every signed-in
 * screen holds the composer and the review of the draft, and `/today#log` opens it.
 */
export function TodayScreen() {
  const hydrated = useHydrated();
  const [mode, setMode] = useViewMode("today");

  // Monday of the current week in the device timezone, known only on the client.
  const weekStart = hydrated ? mondayOf(new Date()) : null;

  return (
    <div className="app-wide app-today" data-view={mode}>
      {/* The title, then Simple / Detailed as the first control of the page (docs/DESIGN.md 16.18). */}
      <ScreenHead className="app-today-head" eyebrow={hydrated ? formatTodayLabel(new Date()) : " "} mode={mode} onModeChange={setMode} panelId={BODY_PANEL_ID}>
        Your body <span className="dim">this week</span>
      </ScreenHead>
      <BodyThisWeek start={weekStart} mode={mode} panelId={BODY_PANEL_ID} />

      {/* Below the handoff's content: the check-in, the shortcuts and the recent sessions. From `lg` in two columns; in Simple they sit in the left column under the total, beside the figure (`.app-today-more`). */}
      <div className="app-today-more flex flex-col gap-3.5 lg:mt-6 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-[72px] lg:gap-y-5">
        {/* The check-in opens on tap: one row on the page instead of four rows of ratings. */}
        <details className="app-disclosure lg:col-start-1" data-testid="checkin-disclosure">
          <summary>{CHECKIN_SUMMARY}</summary>
          <div className="pt-1">
            <CheckinCard date={hydrated ? todayIso() : null} />
          </div>
        </details>
        <div className="flex flex-col empty:hidden lg:col-start-2 lg:row-start-1">
          <WorkoutsToReviewLink />
          <PlansLink />
          <AskZamorLink />
        </div>
        <div className="app-detail-only empty:hidden lg:col-start-2">
          <RecentSessions />
        </div>
      </div>
    </div>
  );
}
