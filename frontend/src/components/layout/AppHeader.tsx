import Link from "next/link";

/** Slim top bar. Page titles live in each page's <h1>, so the brand is not a heading. */
export function AppHeader() {
  return (
    <header className="sticky top-0 z-10 border-b border-border bg-background/95 pt-[var(--safe-top)] backdrop-blur">
      <div className="mx-auto flex h-12 w-full max-w-lg items-center justify-between px-4">
        <Link
          href="/today"
          className="inline-flex min-h-11 items-center rounded-md text-base font-bold tracking-tight text-foreground"
        >
          AthleteOS
        </Link>
      </div>
    </header>
  );
}
