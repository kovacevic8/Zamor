import type { ReactNode } from "react";
import { VerifyEmailBanner } from "@/components/auth/VerifyEmailBanner";
import { AppHeader } from "@/components/layout/AppHeader";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { BottomNav } from "@/components/layout/BottomNav";
import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";

/**
 * Shell for the signed-in screens (/today, /body, /trends, /history, /sessions/[id], /you,
 * /guardian, /shared, /plans, /coach, /recovery, /insights, /ask): header, the email confirmation
 * reminder (launch final), content with 16px gutters and safe-area padding, the floating bottom navigation. Auth
 * screens use (auth)/layout.tsx.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AthleteProvider>
      <SharingSummaryProvider>
        <div className="flex min-h-dvh flex-col">
          <AppHeader />
          <VerifyEmailBanner />
          <main
            id="main"
            className="mx-auto w-full max-w-lg flex-1 px-4 pt-3 pb-[calc(var(--bottom-nav-height)+var(--safe-bottom)+1.5rem)] pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))]"
          >
            {children}
          </main>
          <BottomNav />
        </div>
      </SharingSummaryProvider>
    </AthleteProvider>
  );
}
