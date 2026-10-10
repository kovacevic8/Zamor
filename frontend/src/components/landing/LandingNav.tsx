import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";

const LINK_CLASS = "inline-flex min-h-11 items-center rounded-button px-2 text-sm font-semibold text-foreground hover:text-accent";

/** A lime, button-shaped anchor (the design's CTA). */
export function CtaLink({ href, children, className }: { href: string; children: string; className?: string }) {
  return (
    <a
      href={href}
      className={cn(
        "inline-flex min-h-11 items-center justify-center rounded-button bg-accent px-5 py-2 text-base font-bold text-accent-foreground hover:bg-[#c3ee2e]",
        className,
      )}
    >
      {children}
    </a>
  );
}

/** Top bar (docs/DESIGN.md section 8.1): wordmark, section links (from `md`), the early-access button. */
export function LandingNav() {
  const { nav, wordmark } = LANDING_COPY;
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-4 py-4">
      <p className="landing-display text-xl">{wordmark}</p>
      <nav aria-label={nav.label} className="flex items-center gap-1 sm:gap-3">
        <ul className="hidden items-center gap-1 md:flex">
          <li>
            <a href={`#${LANDING_ANCHORS.features}`} className={LINK_CLASS}>
              {nav.features}
            </a>
          </li>
          <li>
            <a href={`#${LANDING_ANCHORS.simpleDetailed}`} className={LINK_CLASS}>
              {nav.simpleDetailed}
            </a>
          </li>
          <li>
            <a href={`#${LANDING_ANCHORS.privacy}`} className={LINK_CLASS}>
              {nav.privacy}
            </a>
          </li>
        </ul>
        <CtaLink href={`#${LANDING_ANCHORS.earlyAccess}`} className="px-4 text-sm">
          {nav.cta}
        </CtaLink>
      </nav>
    </header>
  );
}
