"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { cn } from "@/lib/cn";
import { isIsoDate } from "@/lib/load/week";

type NavHref = "/today" | "/week" | "/body" | "/history";

type NavItem = {
  href: NavHref;
  label: string;
  icon: ReactNode;
};

const ICON_PROPS = {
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

const NAV_ITEMS: NavItem[] = [
  {
    href: "/today",
    label: "Today",
    icon: (
      <svg {...ICON_PROPS}>
        <path d="M12 20h9" />
        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
      </svg>
    ),
  },
  {
    href: "/week",
    label: "Week",
    icon: (
      <svg {...ICON_PROPS}>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M3 10h18" />
        <path d="M8 3v4" />
        <path d="M16 3v4" />
      </svg>
    ),
  },
  {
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
  },
  {
    href: "/history",
    label: "History",
    icon: (
      <svg {...ICON_PROPS}>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7v5l3 2" />
      </svg>
    ),
  },
];

/** The two screens that share the shown week in `?start=` (docs/PROGRESS.md decisions). */
const WEEK_SCREENS: ReadonlySet<string> = new Set<NavHref>(["/week", "/body"]);

function isActive(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}

/**
 * Week and Body keep the same `?start=` when the athlete switches between them, so looking at
 * a past week on the map does not jump back to the current week. Other screens link plainly.
 */
export function navHref(href: NavHref, pathname: string, start: string | null): string {
  if (WEEK_SCREENS.has(href) && WEEK_SCREENS.has(pathname) && isIsoDate(start)) {
    return `${href}?start=${start}`;
  }
  return href;
}

function NavList({ start }: { start: string | null }) {
  const pathname = usePathname();
  return (
    <ul className="mx-auto flex h-[var(--bottom-nav-height)] w-full max-w-lg items-stretch">
      {NAV_ITEMS.map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <li key={item.href} className="flex flex-1">
            <Link
              href={navHref(item.href, pathname, start)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 text-xs",
                active ? "font-bold text-primary" : "font-medium text-muted",
              )}
            >
              {active ? (
                <span
                  aria-hidden="true"
                  className="absolute top-0 h-0.5 w-10 rounded-b bg-primary"
                />
              ) : null}
              {item.icon}
              <span>{item.label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** Reads `?start=` on the client; `useSearchParams` needs the Suspense boundary below. */
function NavListWithWeek() {
  const searchParams = useSearchParams();
  return <NavList start={searchParams.get("start")} />;
}

export function BottomNav() {
  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-0 bottom-0 z-10 border-t border-border bg-surface pb-[var(--safe-bottom)]"
    >
      <Suspense fallback={<NavList start={null} />}>
        <NavListWithWeek />
      </Suspense>
    </nav>
  );
}
