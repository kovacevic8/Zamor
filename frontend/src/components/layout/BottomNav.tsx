"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { LOG_TEXT_ID } from "@/components/today/LogComposer";
import { cn } from "@/lib/cn";
import { isIsoDate } from "@/lib/load/week";

export type NavHref = "/today" | "/body" | "/trends" | "/history";

export type NavItem = {
  href: string;
  label: string;
  icon: ReactNode;
};

/** The "+" slot: a raised primary circle that opens the composer (docs/DESIGN.md section 3). */
export const LOG_SESSION_LABEL = "Log a session";
export const LOG_SESSION_HREF = "/today#log";

export const ICON_PROPS = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  focusable: false,
  className: "h-6 w-6",
} as const;

export const TODAY: NavItem = {
  href: "/today",
  label: "Today",
  icon: (
    <svg {...ICON_PROPS}>
      <path d="M3 11.5 12 4l9 7.5" />
      <path d="M5 10v10h5v-6h4v6h5V10" />
    </svg>
  ),
};

export const BODY: NavItem = {
  href: "/body",
  label: "Body",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="12" cy="5" r="2.5" />
      <path d="M8 10h8" />
      <path d="M12 10v6" />
      <path d="M12 16l-3 5" />
      <path d="M12 16l3 5" />
      <path d="M8 10l-2 4" />
      <path d="M16 10l2 4" />
    </svg>
  ),
};

export const TRENDS: NavItem = {
  href: "/trends",
  label: "Trends",
  icon: (
    <svg {...ICON_PROPS}>
      <path d="M3 20h18" />
      <path d="M4 15l5-5 4 4 7-8" />
      <path d="M16 6h4v4" />
    </svg>
  ),
};

export const HISTORY: NavItem = {
  href: "/history",
  label: "History",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  ),
};

/** Left of the "+" and right of it. */
const LEFT_ITEMS: NavItem[] = [TODAY, BODY];
const RIGHT_ITEMS: NavItem[] = [TRENDS, HISTORY];

/** The two screens that share the shown week in `?start=` (docs/PROGRESS.md decisions). */
const WEEK_SCREENS: ReadonlySet<string> = new Set<NavHref>(["/trends", "/body"]);

export function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * Trends and Body keep the same `?start=` when the athlete switches between them, so looking at
 * a past week on the map does not jump back to the current week. Other screens link plainly.
 */
export function navHref(href: string, pathname: string, start: string | null): string {
  if (WEEK_SCREENS.has(href) && WEEK_SCREENS.has(pathname) && isIsoDate(start)) {
    return `${href}?start=${start}`;
  }
  return href;
}

function NavLink({ item, pathname, start }: { item: NavItem; pathname: string; start: string | null }) {
  const active = isActive(pathname, item.href);
  return (
    <li className="flex min-w-0">
      <Link
        href={navHref(item.href, pathname, start)}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 rounded-full text-[11px]",
          active ? "font-bold text-primary" : "font-medium text-muted",
        )}
      >
        {item.icon}
        <span>{item.label}</span>
      </Link>
    </li>
  );
}

/**
 * The "+" link goes to `/today#log`. Arriving from another screen, the Today screen focuses the
 * composer itself; already on Today the hash change is a `pushState` (no `hashchange` event), so
 * the focus is moved here once the navigation has settled.
 */
export function focusComposerIfOnToday(pathname: string) {
  if (!isActive(pathname, "/today")) return;
  window.setTimeout(() => document.getElementById(LOG_TEXT_ID)?.focus(), 0);
}

function NavList({ start }: { start: string | null }) {
  const pathname = usePathname();
  return (
    <ul className="grid h-16 w-full grid-cols-5 items-stretch rounded-full bg-surface px-2 shadow-float">
      {LEFT_ITEMS.map((item) => (
        <NavLink key={item.href} item={item} pathname={pathname} start={start} />
      ))}
      <li className="flex items-center justify-center">
        <Link
          href={LOG_SESSION_HREF}
          aria-label={LOG_SESSION_LABEL}
          onClick={() => focusComposerIfOnToday(pathname)}
          className="relative -top-4 inline-flex h-14 w-14 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-float hover:bg-primary-strong"
        >
          <svg {...ICON_PROPS} className="h-7 w-7" strokeWidth={2.5}>
            <path d="M12 5v14" />
            <path d="M5 12h14" />
          </svg>
        </Link>
      </li>
      {RIGHT_ITEMS.map((item) => (
        <NavLink key={item.href} item={item} pathname={pathname} start={start} />
      ))}
    </ul>
  );
}

/** Reads `?start=` on the client; `useSearchParams` needs the Suspense boundary below. */
function NavListWithWeek() {
  const searchParams = useSearchParams();
  return <NavList start={searchParams.get("start")} />;
}

/**
 * The floating pill: 16px from the sides, 16px above the safe area (docs/DESIGN.md section 3).
 * Below 1024px only; from there the sidebar (`AppSidebar`) is the navigation.
 */
export function BottomNav() {
  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-4 bottom-[calc(var(--safe-bottom)+1rem)] z-10 mx-auto max-w-lg lg:hidden"
    >
      <Suspense fallback={<NavList start={null} />}>
        <NavListWithWeek />
      </Suspense>
    </nav>
  );
}
