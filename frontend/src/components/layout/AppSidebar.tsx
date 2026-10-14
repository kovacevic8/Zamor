"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { APP_NAME } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { useIsDesktop } from "@/lib/useMediaQuery";
import { AccountMenu } from "./AccountMenu";
import {
  BODY,
  HISTORY,
  ICON_PROPS,
  LOG_SESSION_HREF,
  LOG_SESSION_LABEL,
  TODAY,
  TRENDS,
  focusComposerIfOnToday,
  isActive,
  navHref,
  type NavItem,
} from "./BottomNav";

const PLANS: NavItem = {
  href: "/plans",
  label: "Plans",
  icon: (
    <svg {...ICON_PROPS}>
      <rect x="4" y="5" width="16" height="15" rx="2" />
      <path d="M8 3v4M16 3v4M4 10h16" />
    </svg>
  ),
};

const ASK: NavItem = {
  href: "/ask",
  label: "Ask Zamor",
  icon: (
    <svg {...ICON_PROPS}>
      <path d="M5 18l-1 3 4-2h9a3 3 0 0 0 3-3V7a3 3 0 0 0-3-3H7a3 3 0 0 0-3 3v9" />
      <path d="M9 10h6M9 13h4" />
    </svg>
  ),
};

const YOU: NavItem = {
  href: "/you",
  label: "You",
  icon: (
    <svg {...ICON_PROPS}>
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20c0-3.5 3-6 7-6s7 2.5 7 6" />
    </svg>
  ),
};

/** The sidebar's destinations, in order (Today first; You last, next to the account menu). */
export const SIDEBAR_ITEMS: readonly NavItem[] = [TODAY, BODY, TRENDS, HISTORY, PLANS, ASK, YOU];

function SidebarNav({ start }: { start: string | null }) {
  const pathname = usePathname();
  return (
    <ul className="flex flex-col gap-0.5">
      {SIDEBAR_ITEMS.map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <li key={item.href}>
            <Link
              href={navHref(item.href, pathname, start)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-11 items-center gap-3 rounded-button px-3 text-[15px] transition-colors",
                active
                  ? "bg-primary-soft font-bold text-primary-strong"
                  : "font-medium text-muted hover:bg-surface-muted hover:text-foreground",
              )}
            >
              {item.icon}
              <span>{item.label}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function SidebarNavWithWeek() {
  const searchParams = useSearchParams();
  return <SidebarNav start={searchParams.get("start")} />;
}

/**
 * The desktop navigation (from 1024px; hidden below, where the bottom pill takes over): the
 * wordmark, the primary "Log a session" button, the destinations and, at the bottom, the
 * account menu. The account menu renders here only at the desktop breakpoint, so the page never
 * holds two of them (the mobile header has the other).
 */
export function AppSidebar() {
  const pathname = usePathname();
  const desktop = useIsDesktop();
  return (
    <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r border-border bg-surface px-4 pt-6 pb-4 lg:flex">
      <Link
        href="/today"
        className="inline-flex min-h-11 items-center self-start rounded-md px-3 text-2xl font-black tracking-tight italic"
      >
        {APP_NAME}
      </Link>
      <Link
        href={LOG_SESSION_HREF}
        onClick={() => focusComposerIfOnToday(pathname)}
        className="mt-5 inline-flex min-h-11 items-center justify-center gap-2 rounded-button bg-primary px-4 text-[15px] font-semibold text-primary-foreground shadow-card transition-colors hover:bg-primary-strong"
      >
        <svg {...ICON_PROPS} className="h-5 w-5" strokeWidth={2.5}>
          <path d="M12 5v14" />
          <path d="M5 12h14" />
        </svg>
        {LOG_SESSION_LABEL}
      </Link>
      <nav aria-label="Primary" className="mt-6">
        <Suspense fallback={<SidebarNav start={null} />}>
          <SidebarNavWithWeek />
        </Suspense>
      </nav>
      <div className="mt-auto border-t border-border pt-3">{desktop ? <AccountMenu placement="up" showName /> : null}</div>
    </aside>
  );
}
