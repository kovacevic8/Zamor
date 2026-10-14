"use client";

import Link from "next/link";
import { SharedWithIndicator } from "@/components/sharing/SharingSummaryProvider";
import { APP_NAME } from "@/lib/brand";
import { useIsDesktop } from "@/lib/useMediaQuery";
import { AccountMenu } from "./AccountMenu";

/**
 * Top bar. Below 1024px: the wordmark and the account menu (initial avatar -> name, You, Your
 * data, Log out). From 1024px the sidebar carries both, so only the sharing line remains. Page
 * titles live in each page's <h1>, so the wordmark is not a heading. While anything is shared
 * (Phase 5), a line says "Shared with N people" and links to Sharing.
 */
export function AppHeader() {
  const desktop = useIsDesktop();
  return (
    <header className="sticky top-0 z-20 border-b border-border/60 bg-background/90 pt-[var(--safe-top)] backdrop-blur lg:static lg:border-b-0 lg:bg-transparent lg:backdrop-blur-none">
      <div className="mx-auto flex h-14 w-full max-w-lg items-center justify-between gap-2 px-4 lg:hidden">
        <Link
          href="/today"
          className="inline-flex min-h-11 items-center rounded-md text-xl font-black tracking-tight italic text-foreground"
        >
          {APP_NAME}
        </Link>
        {desktop ? null : <AccountMenu placement="down" />}
      </div>
      <SharedWithIndicator className="mx-auto flex w-full max-w-lg px-4 lg:max-w-[1100px] lg:px-8 lg:pt-3" />
    </header>
  );
}
