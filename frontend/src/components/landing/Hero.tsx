import Image from "next/image";
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { HeroDemo } from "./HeroDemo";
import { CtaLink } from "./LandingNav";

function delay(seconds: number): CSSProperties {
  return { "--site-delay": `${String(seconds)}s` } as CSSProperties;
}

/**
 * The full-bleed photo hero (the reference's first screen). The photo is mood imagery
 * (`alt=""`) and the page's LCP element, so it is preloaded. Text sits on a dark gradient that
 * keeps white text at AA contrast even over the sun. The H1 is the page's only level-one
 * heading; `notice` (the account-deleted line) renders above the text. The glass nav
 * (`LandingNav`) is laid over the top of the photo by `LandingPage`.
 */
export function Hero({ notice }: { notice?: ReactNode }) {
  const { hero } = LANDING_COPY;
  return (
    <div className="site-dark relative isolate overflow-hidden bg-[#1A1410] text-white">
      <Image
        src="/img/vital/hero-balance-sunset.jpg"
        alt=""
        fill
        preload
        fetchPriority="high"
        sizes="100vw"
        className="site-settle -z-20 object-cover object-[60%_40%]"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 -z-10 bg-[linear-gradient(180deg,rgba(10,17,14,0.55)_0%,rgba(10,17,14,0.45)_32%,rgba(10,17,14,0.72)_60%,rgba(10,17,14,0.92)_100%)]"
      />
      <section
        aria-labelledby="hero-heading"
        className="mx-auto flex min-h-[720px] w-full max-w-[1320px] flex-col justify-end gap-10 px-4 pt-28 pb-12 sm:px-8 lg:min-h-[880px] lg:flex-row lg:items-end lg:justify-between lg:px-14 lg:pb-[72px]"
      >
        <div className="flex max-w-[780px] flex-col gap-6 lg:gap-7">
          {notice}
          <p className="site-label site-in text-white/85" style={delay(0.15)}>
            {hero.eyebrow}
          </p>
          <h1 id="hero-heading" className="site-display site-in text-[46px] sm:text-7xl lg:text-[88px]" style={delay(0.3)}>
            <span>{hero.titleStart} </span>
            <em className="site-em">{hero.titleAccent}</em>
          </h1>
          <div className="site-in flex flex-col gap-5" style={delay(0.45)}>
            <p className="max-w-[540px] text-[15px] leading-[1.6] text-white/90 sm:text-base">{hero.body}</p>
            <p className="max-w-[540px] text-sm font-medium text-white" data-testid="hero-sports">
              {hero.sports}
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <CtaLink href={`#${LANDING_ANCHORS.earlyAccess}`} className="min-h-[52px] px-6 text-[15px]" arrow>
                {hero.cta}
              </CtaLink>
              <a
                href={`#${LANDING_ANCHORS.howItWorks}`}
                className="site-btn inline-flex min-h-[52px] items-center rounded-full border border-white/40 px-6 text-[15px] font-medium text-white hover:bg-white/10"
              >
                {hero.secondary}
              </a>
            </div>
            <p className="max-w-[540px] text-sm text-white/90" data-testid="hero-support">
              {hero.supportLead}{" "}
              <Link
                href="/signup"
                className="inline-flex min-h-11 items-center font-medium text-white underline underline-offset-4 hover:no-underline"
              >
                {hero.supportLink}
              </Link>
            </p>
          </div>
        </div>
        <HeroDemo />
      </section>
    </div>
  );
}
