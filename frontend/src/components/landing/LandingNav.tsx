import Link from "next/link";
import type { ReactNode } from "react";
import { Wordmark } from "@/components/site/Wordmark";
import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

const LINK_CLASS =
  "inline-flex min-h-11 items-center rounded-full px-3 text-sm text-white/90 transition-colors hover:text-white";

/** The cream pill CTA (an anchor shaped as a button), with the reference's sliding arrow. */
export function CtaLink({
  href,
  children,
  className,
  arrow = false,
}: {
  href: string;
  children: ReactNode;
  className?: string;
  arrow?: boolean;
}) {
  return (
    <a
      href={href}
      className={cn(
        "site-btn inline-flex min-h-11 items-center justify-center gap-3 rounded-full bg-[#F4F1EC] px-5 text-sm font-medium text-[#0F1F1A] hover:bg-white",
        className,
      )}
    >
      {children}
      {arrow ? (
        <span className="site-arrow" aria-hidden="true">
          →
        </span>
      ) : null}
    </a>
  );
}

/**
 * The glass pill nav over the hero photo (the reference's header): wordmark, the section links
 * (The team, How it works, Privacy, Training load; from `lg`), Log in and the early-access button. Dark glass, so the white text keeps its
 * contrast over the bright sunset.
 */
export function LandingNav() {
  const { nav } = LANDING_COPY;
  return (
    <header className="absolute inset-x-0 top-3 z-20 px-4 sm:top-5 sm:px-8 lg:px-14">
      <div className="site-glass-dark mx-auto flex h-[60px] max-w-[1320px] items-center justify-between gap-2 rounded-full pr-2 pl-4 text-white sm:pl-6">
        <Wordmark />
        <nav aria-label={nav.label} className="flex items-center gap-1">
          <ul className="mr-2 hidden items-center gap-1 lg:flex">
            <li>
              <a href={`#${LANDING_ANCHORS.team}`} className={LINK_CLASS}>
                {nav.team}
              </a>
            </li>
            <li>
              <a href={`#${LANDING_ANCHORS.howItWorks}`} className={LINK_CLASS}>
                {nav.howItWorks}
              </a>
            </li>
            <li>
              <a href={`#${LANDING_ANCHORS.privacy}`} className={LINK_CLASS}>
                {nav.privacy}
              </a>
            </li>
            <li>
              <a href={`#${LANDING_ANCHORS.features}`} className={LINK_CLASS}>
                {nav.features}
              </a>
            </li>
          </ul>
          <Link href="/login" className={cn(LINK_CLASS, "px-2.5 sm:px-3")}>
            {nav.login}
          </Link>
          <CtaLink href={`#${LANDING_ANCHORS.earlyAccess}`} className="px-4 sm:px-5">
            {nav.cta}
          </CtaLink>
        </nav>
      </div>
    </header>
  );
}
