"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { LOG_SESSION_HREF, LOG_SESSION_LABEL } from "@/components/log/copy";
import { useLogDock } from "@/components/log/LogDockProvider";
import { ASK_TITLE } from "@/lib/ask/copy";
import { cn } from "@/lib/cn";
import { isSupporter } from "@/lib/home/landing";
import { isIsoDate } from "@/lib/load/week";
import { useOptionalUser } from "./AthleteProvider";

export type NavHref = "/today" | "/body" | "/trends" | "/history" | "/home" | "/teams" | "/ask";

type NavItem = {
  href: NavHref;
  label: string;
  icon: ReactNode;
};

/** The "+" slot: a pulsing peach circle in the middle of the tab bar that opens the log dock. */
export { LOG_SESSION_HREF, LOG_SESSION_LABEL };

const ICON_PROPS = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.7,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  focusable: false,
  className: "h-5 w-5",
} as const;

const TODAY: NavItem = {
  href: "/today",
  label: "Today",
  icon: (
    <svg {...ICON_PROPS}>
      <path d="M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z" />
    </svg>
  ),
};

const BODY: NavItem = {
  href: "/body",
  label: "Body",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="12" cy="5" r="2" />
      <path d="M6 9.5h12M12 9.5V15M9 21l3-6 3 6" />
    </svg>
  ),
};

const TRENDS: NavItem = {
  href: "/trends",
  label: "Trends",
  icon: (
    <svg {...ICON_PROPS}>
      <path d="M4 17l5-5 4 3 7-8M15 7h5v5" />
    </svg>
  ),
};

const HISTORY: NavItem = {
  href: "/history",
  label: "History",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 8v4l3 2" />
    </svg>
  ),
};

const HOME: NavItem = {
  href: "/home",
  label: "Home",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="9" cy="8" r="3" />
      <path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6" />
      <path d="M16 11a3 3 0 1 0 0-6" />
      <path d="M21 20c0-2.6-1.6-4.8-4-5.6" />
    </svg>
  ),
};

const TEAMS: NavItem = {
  href: "/teams",
  label: "Teams",
  icon: (
    <svg {...ICON_PROPS}>
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M3 10h18" />
      <path d="M9 4v16" />
    </svg>
  ),
};

/** The fifth text link of the desktop top bar; no icon: phones reach Ask Zamor from the top bar's icon button. */
const ASK: NavItem = { href: "/ask", label: ASK_TITLE, icon: null };

/** Left of the "+" and right of it. Athletes: Today, Body | Trends, History. */
const LEFT_ITEMS: NavItem[] = [TODAY, BODY];
const RIGHT_ITEMS: NavItem[] = [TRENDS, HISTORY];
/**
 * Phase 7b (AC7b.12): coach / staff and parent / guardian accounts get Home (the supporter home)
 * first and keep Today (their own log) and the + button; Teams replaces Trends.
 */
const SUPPORTER_LEFT: NavItem[] = [HOME, TODAY];
const SUPPORTER_RIGHT: NavItem[] = [TEAMS, HISTORY];

/** The two screens that share the shown week in `?start=` (docs/PROGRESS.md decisions). */
const WEEK_SCREENS: ReadonlySet<string> = new Set<NavHref>(["/trends", "/body"]);

function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * Trends and Body keep the same `?start=` when the athlete switches between them, so looking at
 * a past week on the map does not jump back to the current week. Other screens link plainly.
 */
export function navHref(href: NavHref, pathname: string, start: string | null): string {
  if (WEEK_SCREENS.has(href) && WEEK_SCREENS.has(pathname) && isIsoDate(start)) {
    return `${href}?start=${start}`;
  }
  return href;
}

function NavLink({ item, pathname, start, desktopOnly = false }: { item: NavItem; pathname: string; start: string | null; desktopOnly?: boolean }) {
  const active = isActive(pathname, item.href);
  return (
    <li className={desktopOnly ? "hidden min-w-0 lg:flex" : "flex min-w-0"}>
      <Link
        href={navHref(item.href, pathname, start)}
        aria-current={active ? "page" : undefined}
        className={cn(
          "app-tab flex h-[52px] flex-1 flex-col items-center justify-center gap-[3px] rounded-full text-[11px] leading-[13px] transition-colors",
          // From `lg` the same links are the text links of the top bar (handoff `.wlinks`).
          "lg:h-11 lg:flex-none lg:flex-row lg:rounded-md lg:text-[15px] lg:leading-[22px]",
          active ? "text-foreground" : "text-muted hover:text-foreground",
        )}
      >
        <span className="lg:hidden">{item.icon}</span>
        <span>{item.label}</span>
      </Link>
    </li>
  );
}

function NavList({ start }: { start: string | null }) {
  const pathname = usePathname();
  const supporter = isSupporter(useOptionalUser()?.primary_use);
  const dock = useLogDock();
  const left = supporter ? SUPPORTER_LEFT : LEFT_ITEMS;
  const right = supporter ? SUPPORTER_RIGHT : RIGHT_ITEMS;
  return (
    <ul className="app-tabbar grid h-[68px] w-full grid-cols-[1fr_1fr_68px_1fr_1fr] items-center rounded-full px-2 lg:flex lg:h-11 lg:w-auto lg:gap-6 lg:px-0 xl:gap-[34px]">
      {left.map((item) => (
        <NavLink key={item.href} item={item} pathname={pathname} start={start} />
      ))}
      {/* From `lg` the "Log a session" button of the top bar (AppHeader) takes this button's place. */}
      <li className="flex items-center justify-center lg:hidden">
        {/* A button, not a link (2026-12-04): it opens the log dock on the screen the athlete is on. */}
        <button
          type="button"
          aria-label={LOG_SESSION_LABEL}
          aria-haspopup="dialog"
          aria-expanded={dock.available ? dock.open : undefined}
          aria-controls={dock.open ? dock.panelId : undefined}
          onClick={dock.openLog}
          className="app-breathe inline-flex h-14 w-14 items-center justify-center rounded-full bg-accent text-accent-foreground"
          data-testid="nav-log"
        >
          <svg {...ICON_PROPS} className="h-[22px] w-[22px]" strokeWidth={2.2}>
            <path d="M12 5v14M5 12h14" />
          </svg>
        </button>
      </li>
      {right.map((item) => (
        <NavLink key={item.href} item={item} pathname={pathname} start={start} />
      ))}
      {/* From `lg` Ask Zamor is a link of the navigation (phones have its icon button in the top bar). */}
      <NavLink item={ASK} pathname={pathname} start={start} desktopOnly />
    </ul>
  );
}

/** Reads `?start=` on the client; `useSearchParams` needs the Suspense boundary below. */
function NavListWithWeek() {
  const searchParams = useSearchParams();
  return <NavList start={searchParams.get("start")} />;
}

/**
 * The primary navigation. Below `lg` it is the floating tab bar (handoff `.tabbar`): 16px from
 * the sides, 16px above the safe area. From `lg` the same list is the row of text links in the
 * top bar (handoff `.wlinks`): laid over the bar, scrolling with the page, with Ask Zamor as its
 * fifth link and no + (the top bar's "Log a session" button replaces it).
 */
export function BottomNav() {
  return (
    <nav
      aria-label="Primary"
      className="app-tabbar-nav fixed inset-x-4 bottom-[calc(var(--safe-bottom)+1rem)] z-10 mx-auto max-w-lg lg:absolute lg:inset-x-auto lg:top-4 lg:bottom-auto lg:left-[190px] lg:z-30 lg:mx-0 lg:max-w-none xl:left-1/2 xl:-translate-x-1/2"
    >
      <Suspense fallback={<NavList start={null} />}>
        <NavListWithWeek />
      </Suspense>
    </nav>
  );
}
