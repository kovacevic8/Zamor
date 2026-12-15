import { AccountDeletedNotice } from "@/components/account/AccountDeletedNotice";
import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { EarlyAccess } from "./EarlyAccess";
import { LandingFooter } from "./LandingFooter";
import { LandingMotion } from "./LandingMotion";
import {
  FeatureCards,
  Formula,
  GoodFit,
  Hero,
  HeroMedia,
  HowItWorks,
  NumbersStatement,
  PrivateByDefault,
  Questions,
  SimpleOrDetailed,
  SportsWall,
  Statement,
  Tracked,
  WhatItDoes,
} from "./sections";
import { Top } from "./Top";

/**
 * The public landing page, built from the design handoff (design/zamor-handoff/landing.html,
 * docs/DESIGN.md section 8): the handoff's sections, reordered 2026-12-03 so the definition, the
 * formula, the limits and the privacy rules come before the screens, then trimmed the same day
 * to a headline and one short line per block (the method is on `/science`; the big list, the
 * principle quote and the views statement were dropped). Styled by src/app/landing.css
 * under the `.z` wrapper. Server-rendered except the header, the enter motion, the two tabs
 * and the form. `[data-theme="site"]` keeps the shared components'
 * tokens (src/app/site.css); `className` carries the Geist font variables from the route.
 * `main#main` is the skip link's target. After an account deletion (`/?account=deleted`) a
 * neutral notice sits above the hero text.
 */
export function LandingPage({ className }: { className?: string }) {
  return (
    <div data-theme="site" id={LANDING_ANCHORS.top} className={cn("z", className)}>
      <div className="zi">
        <Top />
        <main id="main">
          <Hero
            notice={
              <AccountDeletedNotice className="w-full" cardClassName="rounded-lg border border-[#e5e5e5] bg-white px-4 py-3 text-base font-medium text-[#080808]" />
            }
          />
          <HeroMedia />
          {/* First black band: what Zamor is, the formula, what it covers, what it does not
              do, and who can see an athlete's data. */}
          <Statement />
          <HowItWorks />
          <Formula />
          <Tracked />
          <NumbersStatement />
          <PrivateByDefault />
          <SportsWall />
          <WhatItDoes />
          <SimpleOrDetailed />
          <GoodFit />
          <FeatureCards />
          <Questions />
        </main>
        <EarlyAccess />
        <LandingFooter />
        <a className="fab" href={`#${LANDING_ANCHORS.earlyAccess}`}>
          {LANDING_COPY.nav.cta}
        </a>
      </div>
      <LandingMotion />
    </div>
  );
}
