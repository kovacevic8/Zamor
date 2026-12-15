import type { ReactNode } from "react";
import { VerifyEmailBanner } from "@/components/auth/VerifyEmailBanner";
import { AppAmbient } from "@/components/layout/AppAmbient";
import { AppHeader } from "@/components/layout/AppHeader";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { BottomNav } from "@/components/layout/BottomNav";
import { LogDock } from "@/components/log/LogDock";
import { LogDockProvider } from "@/components/log/LogDockProvider";
import { SharingSummaryProvider } from "@/components/sharing/SharingSummaryProvider";
import { SITE_FONT_CLASS } from "@/lib/siteFonts";
import "../app.css";

/**
 * Shell for the signed-in screens (/today, /home, /body, /trends, /history, /sessions/[id], /you,
 * /guardian, /shared, /plans, /coach, /recovery, /insights, /ask, /teams, /records): the Zamor
 * app look of the revised design handoff (`[data-theme="app"]`, src/app/app.css, docs/DESIGN.md
 * sections 16.4 and 16.7): the open layout (no cards) over the drifting glow, with Geist, the
 * top bar, the email confirmation reminder (launch final) and content with 24px gutters and
 * safe-area padding. Below `lg` the floating tab bar sits over a fade; from `lg` the top bar
 * carries the navigation and "Log a session" instead (design/zamor-handoff-v3 web-*.html) and
 * content uses the whole width of the window with 48px gutters, on every screen (owner 2026-12-04:
 * "use the whole screen"; before that 1296px, and 944px for one-column screens). The log dock (`LogDock`, section 16.17) floats in the
 * bottom-right corner of every one of these screens; `main` leaves room under its last content
 * so nothing ends up behind the launcher. Auth screens use (auth)/layout.tsx and keep the public
 * website's light look.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AthleteProvider>
      <SharingSummaryProvider>
        <LogDockProvider>
        <div data-theme="app" className={`${SITE_FONT_CLASS} app-shell flex min-h-dvh flex-col`}>
          <AppAmbient />
          <AppHeader />
          <VerifyEmailBanner />
          <main
            id="main"
            className="mx-auto w-full max-w-lg flex-1 pt-1 pb-[calc(var(--bottom-nav-height)+var(--safe-bottom)+7.5rem)] pl-[max(1.5rem,var(--safe-left))] pr-[max(1.5rem,var(--safe-right))] lg:max-w-none lg:px-12 lg:pt-9 lg:pb-28"
          >
            {children}
          </main>
          <div aria-hidden="true" className="app-fade" />
          <BottomNav />
          {/* The log dock: the launcher in the corner and its panel, on every signed-in screen. */}
          <LogDock />
        </div>
        </LogDockProvider>
      </SharingSummaryProvider>
    </AthleteProvider>
  );
}
