import type { ReactNode } from "react";
import { VerifyEmailBanner } from "@/components/auth/VerifyEmailBanner";
import { AppHeader } from "@/components/layout/AppHeader";
import { AppSidebar } from "@/components/layout/AppSidebar";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { BottomNav } from "@/components/layout/BottomNav";
import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";

/**
 * Shell for the signed-in screens (/today, /body, /trends, /history, /sessions/[id], /you,
 * /guardian, /shared, /plans, /coach, /recovery, /insights, /ask). Below 1024px: header, the
 * email confirmation reminder, content with 16px gutters and safe-area padding, the floating
 * bottom navigation. From 1024px: a left sidebar (wordmark, "Log a session", destinations,
 * account menu) and content up to 1100px wide. Screens that use the width (Today, Body, Trends,
 * You) mark their root with `data-wide`; every other screen keeps a readable 42rem column.
 * Auth screens use (auth)/layout.tsx.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AthleteProvider>
      <SharingSummaryProvider>
        <div className="flex min-h-dvh">
          <AppSidebar />
          <div className="flex min-w-0 flex-1 flex-col">
            <AppHeader />
            <VerifyEmailBanner />
            <main
              id="main"
              className="mx-auto w-full max-w-lg flex-1 px-4 pt-4 pb-[calc(var(--bottom-nav-height)+var(--safe-bottom)+1.5rem)] pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))] [&>*]:animate-rise lg:max-w-[1100px] lg:px-8 lg:pt-8 lg:pb-16 lg:[&>*:not([data-wide])]:mx-auto lg:[&>*:not([data-wide])]:max-w-2xl"
            >
              {children}
            </main>
          </div>
          <BottomNav />
        </div>
      </SharingSummaryProvider>
    </AthleteProvider>
  );
}
