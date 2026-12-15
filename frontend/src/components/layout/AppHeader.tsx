"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { SharedWithIndicator } from "@/components/sharing/SharingSummaryProvider";
import { ZetaMark } from "@/components/site/ZetaMark";
import { logout } from "@/lib/api/endpoints";
import { ASK_TITLE } from "@/lib/ask/copy";
import { APP_NAME } from "@/lib/brand";
import { SITE_HREF } from "@/lib/siteLink";
import { useAthlete } from "./AthleteProvider";
import { LOG_SESSION_LABEL } from "@/components/log/copy";
import { useLogDock } from "@/components/log/LogDockProvider";
import { ProfileMenu } from "./ProfileMenu";
import { TeamSwitcher } from "./TeamSwitcher";

/**
 * The top bar (design/zamor-handoff-v3 `.abar` on phones, `.wnav` from `lg`): the wordmark (not a
 * heading: page titles live in each page's <h1>) and, on the right, the team switcher (adults in
 * a team) and the profile button, which opens the link to the profile (`/you`) and "Log out"
 * (`ProfileMenu`). Below `lg` the Ask Zamor icon button sits beside them. From `lg` the primary
 * navigation (`BottomNav`: Today, Body, Trends, History, Ask Zamor as text links) is laid over
 * the middle of the bar and the peach "Log a session" button takes the place of the tab bar's +
 * (same target: the log dock, opened on the screen the athlete is on). While anything is shared (Phase 5), a second line says
 * "Shared with N people" and links to Sharing. The bar scrolls with the page at every width.
 */
/** The accessible name of the logo link: where it goes, not just the brand. */
export const WEBSITE_LINK_LABEL = `${APP_NAME} website`;

export function AppHeader() {
  const router = useRouter();
  const pathname = usePathname();
  const { status, athlete } = useAthlete();
  const [loggingOut, setLoggingOut] = useState(false);
  const dock = useLogDock();

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // The cookie may already be gone; either way the athlete asked to leave.
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <header className="relative z-20 pt-[var(--safe-top)]">
      <div className="mx-auto flex h-[60px] w-full max-w-lg items-center justify-between gap-2 pl-[max(1.5rem,var(--safe-left))] pr-[max(0.875rem,var(--safe-right))] lg:h-auto lg:min-h-[76px] lg:max-w-none lg:px-12 lg:py-2">
        {/* The logo opens the public website (owner request 2026-12-01); the Today tab is home.
            A plain link: the website is another layout, so this is a full page load. */}
        <a
          href={SITE_HREF}
          aria-label={WEBSITE_LINK_LABEL}
          className="inline-flex min-h-11 items-center gap-2 rounded-md text-[18px] font-medium tracking-[-.02em] text-foreground lg:text-[22px]"
        >
          {/* The zeta mark in peach. */}
          <ZetaMark className="text-accent lg:h-6 lg:w-6" />
          {APP_NAME}
        </a>
        <div className="flex min-w-0 items-center gap-2 lg:gap-1.5">
          {status === "ready" ? <TeamSwitcher /> : null}
          {/* Phones: Ask Zamor is this icon button. From `lg` it is a link in the navigation. */}
          <Link href="/ask" aria-label={ASK_TITLE} aria-current={pathname === "/ask" ? "page" : undefined} className="app-icon-button app-phone-only" data-testid="header-ask">
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d="M12 4l1.8 4.7 4.7 1.8-4.7 1.8L12 17l-1.8-4.7-4.7-1.8 4.7-1.8z" />
              <path d="M19 16v4M17 18h4" />
            </svg>
          </Link>
          {/* From `lg` (handoff `.wbtn`): the way to log from any screen, where phones have the + button. */}
          <button
            type="button"
            aria-haspopup="dialog"
            aria-expanded={dock.available ? dock.open : undefined}
            aria-controls={dock.open ? dock.panelId : undefined}
            onClick={dock.openLog}
            className="hidden h-11 items-center gap-2 rounded-full bg-accent pr-5 pl-3.5 text-[15px] font-medium text-accent-foreground transition-[filter] hover:brightness-110 lg:inline-flex"
            data-testid="header-log"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
            {LOG_SESSION_LABEL}
          </button>
          <ProfileMenu name={status === "ready" ? athlete.display_name : null} onLogout={() => void handleLogout()} loggingOut={loggingOut} />
        </div>
      </div>
      <SharedWithIndicator className="mx-auto flex w-full max-w-lg px-6 lg:max-w-none lg:justify-end lg:px-12" />
    </header>
  );
}
