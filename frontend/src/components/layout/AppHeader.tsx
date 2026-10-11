"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { SharedWithIndicator } from "@/components/sharing/SharingSummaryProvider";
import { Button } from "@/components/ui";
import { logout } from "@/lib/api/endpoints";
import { APP_NAME } from "@/lib/brand";
import { useAthlete } from "./AthleteProvider";

/**
 * Slim top bar. Page titles live in each page's <h1>, so the wordmark is not a heading. The
 * athlete's name links to the profile (`/you`, Phase 3). While anything is shared (Phase 5), a
 * second line says "Shared with N people" and links to Sharing.
 */
export function AppHeader() {
  const router = useRouter();
  const { status, athlete } = useAthlete();
  const [loggingOut, setLoggingOut] = useState(false);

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
    <header className="sticky top-0 z-10 bg-background/95 pt-[var(--safe-top)] backdrop-blur">
      <div className="mx-auto flex h-12 w-full max-w-lg items-center justify-between gap-2 px-4">
        <Link
          href="/today"
          className="inline-flex min-h-11 items-center rounded-md text-lg font-black italic tracking-tight text-foreground"
        >
          {APP_NAME}
        </Link>
        <div className="flex min-w-0 items-center gap-2">
          {status === "ready" ? (
            <Link
              href="/you"
              className="inline-flex min-h-11 max-w-32 items-center truncate rounded-md text-sm text-muted underline-offset-2 hover:underline"
              data-testid="athlete-name"
            >
              {athlete.display_name}
            </Link>
          ) : null}
          <Button variant="ghost" onClick={handleLogout} loading={loggingOut} className="px-3">
            Log out
          </Button>
        </div>
      </div>
      <SharedWithIndicator className="mx-auto -mt-1 flex w-full max-w-lg px-4" />
    </header>
  );
}
