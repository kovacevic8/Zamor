import Link from "next/link";
import type { ReactNode } from "react";
import { APP_NAME } from "@/lib/brand";

/** Public shell for /privacy and /terms: wordmark (home link) on top, no app navigation. */
export default function LegalLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col pt-[var(--safe-top)] pb-[var(--safe-bottom)]">
      <header className="mx-auto flex h-14 w-full max-w-2xl items-center px-4">
        <Link href="/" className="inline-flex min-h-11 items-center text-lg font-black italic tracking-tight">
          {APP_NAME}
        </Link>
      </header>
      <main
        id="main"
        className="mx-auto w-full max-w-2xl flex-1 px-4 pt-2 pb-8 pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))]"
      >
        {children}
      </main>
    </div>
  );
}
