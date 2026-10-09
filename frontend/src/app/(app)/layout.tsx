import type { ReactNode } from "react";
import { AppHeader } from "@/components/layout/AppHeader";
import { AthleteProvider } from "@/components/layout/AthleteProvider";
import { BottomNav } from "@/components/layout/BottomNav";

/**
 * Shell for the signed-in screens (/today, /week, /body, /history, /sessions/[id]): header, content with
 * 16px gutters and safe-area padding, bottom navigation. Auth screens use (auth)/layout.tsx.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  return (
    <AthleteProvider>
      <div className="flex min-h-dvh flex-col">
        <AppHeader />
        <main
          id="main"
          className="mx-auto w-full max-w-lg flex-1 px-4 pt-4 pb-[calc(var(--bottom-nav-height)+var(--safe-bottom)+1rem)] pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))]"
        >
          {children}
        </main>
        <BottomNav />
      </div>
    </AthleteProvider>
  );
}
