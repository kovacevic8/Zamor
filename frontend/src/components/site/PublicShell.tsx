import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";
import { LANDING_COPY } from "@/components/landing/copy";
import { cn } from "@/lib/cn";
import { AppAmbient } from "@/components/layout/AppAmbient";
import { Wordmark } from "./Wordmark";

/** The wordmark as a link back to the landing page (44px tall target). */
function HomeLink() {
  return (
    <Link href="/" className="inline-flex min-h-11 items-center rounded-full">
      <Wordmark />
    </Link>
  );
}

/**
 * The photo panel beside the auth forms from `lg` (the website's hero photo and line, so the
 * public pages read as one site). Decorative: the photo has `alt=""` and the line is the
 * landing page's own copy, not a heading.
 */
function PhotoPanel() {
  const { hero } = LANDING_COPY;
  return (
    <div className="site-dark relative isolate hidden overflow-hidden bg-[#080808] lg:block">
      <div className="sticky top-0 h-dvh">
        <div className="absolute inset-0 -z-20 overflow-hidden">
          <Image
            src="/img/vital/hero-balance-sunset.jpg"
            alt=""
            fill
            sizes="50vw"
            className="site-settle object-cover object-[60%_40%]"
          />
        </div>
        <div
          aria-hidden="true"
          className="absolute inset-0 -z-10 bg-[linear-gradient(180deg,rgba(8,8,8,0.35)_0%,rgba(8,8,8,0.45)_45%,rgba(8,8,8,0.88)_100%)]"
        />
        <div className="flex h-full flex-col justify-end gap-5 p-14 text-white">
          <p className="site-label text-white/85">{hero.eyebrow}</p>
          <p className="site-display max-w-[560px] text-[56px]">
            {hero.titleStart} <em className="site-em">{hero.titleAccent}</em>
          </p>
        </div>
      </div>
    </div>
  );
}

/**
 * The shell of the public pages that are not the landing page: log in, sign up and the email
 * link screens (`variant="auth"`, a form column beside the photo panel from `lg`) and the
 * privacy notice and terms (`variant="legal"`, one reading column). Cream background, Geist,
 * the wordmark linking home; `main#main` is the skip link's target.
 */
export function PublicShell({
  variant,
  fontClassName,
  theme = "site",
  children,
}: {
  variant: "auth" | "legal";
  fontClassName?: string;
  /** `"app"`: the auth screens in the app's dark look (inside the iPhone app). Default the website's. */
  theme?: "site" | "app";
  children: ReactNode;
}) {
  if (variant === "legal") {
    return (
      <div data-theme="site" className={cn("flex min-h-dvh flex-col bg-background text-foreground", fontClassName)}>
        <div className="pt-[var(--safe-top)]">
          <header className="mx-auto flex h-20 w-full max-w-3xl items-center px-4 sm:px-8">
            <HomeLink />
          </header>
        </div>
        <main
          id="main"
          className="site-shell-main mx-auto w-full max-w-3xl flex-1 px-4 pt-6 pb-16 pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))] text-[16px] leading-[1.65] sm:px-8"
        >
          {children}
        </main>
      </div>
    );
  }

  return (
    <div
      data-theme={theme}
      className={cn(
        "grid min-h-dvh text-foreground",
        theme === "app" ? "app-shell" : "bg-background lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]",
        fontClassName,
      )}
    >
      {theme === "app" ? <AppAmbient /> : <PhotoPanel />}
      <div className="flex min-h-dvh flex-col pt-[var(--safe-top)] pb-[var(--safe-bottom)]">
        <header className="mx-auto flex h-20 w-full max-w-lg items-center px-4 sm:px-6">
          <HomeLink />
        </header>
        <main
          id="main"
          className="site-shell-main mx-auto w-full max-w-lg flex-1 px-4 pt-4 pb-12 pl-[max(1rem,var(--safe-left))] pr-[max(1rem,var(--safe-right))] sm:px-6 lg:pt-10"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
