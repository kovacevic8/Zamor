import type { ReactNode } from "react";

/** Minimal shell for log in / sign up: brand on top, no bottom navigation. */
export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col pt-[var(--safe-top)] pb-[var(--safe-bottom)]">
      <header className="mx-auto flex h-14 w-full max-w-lg items-center px-4">
        <p className="text-base font-bold tracking-tight">AthleteOS</p>
      </header>
      <main
        id="main"
        className="mx-auto w-full max-w-lg flex-1 px-4 pt-2 pb-8 pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))]"
      >
        {children}
      </main>
    </div>
  );
}
