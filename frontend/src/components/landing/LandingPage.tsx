import { AccountDeletedNotice } from "@/components/account/AccountDeletedNotice";
import { RevealOnScroll } from "@/components/site/RevealOnScroll";
import { cn } from "@/lib/cn";
import { EarlyAccess } from "./EarlyAccess";
import { Features } from "./Features";
import { Hero } from "./Hero";
import { LandingFooter } from "./LandingFooter";
import { LandingNav } from "./LandingNav";
import { ProductCarousel } from "./ProductCarousel";
import { HowItWorks, IdeaSection, MemorySection, SportsBand, TeamSection } from "./Sections";
import { Ticker } from "./Ticker";
import { TrustCards } from "./TrustCards";

/**
 * The public landing page (docs/DESIGN.md section 8): the VITAL marketing layout with Zamor's
 * content (team coordination around the athlete; training load as one feature), light cream with dark evergreen bands, mobile first. Server-rendered except the body
 * map, the ticker, the product rail and the form; `[data-theme="site"]` scopes the tokens of
 * `src/app/site.css`, and `className` carries the Geist font variables from the route (the
 * fonts are self-hosted by `next/font/local`, which only runs in the Next build). `main#main` is
 * the skip link's target. After an account deletion (`/?account=deleted`) a neutral notice sits
 * above the hero text.
 */
export function LandingPage({ className }: { className?: string }) {
  return (
    <div data-theme="site" className={cn("relative flex min-h-dvh flex-col bg-background text-foreground", className)}>
      <LandingNav />
      <main id="main" className="flex flex-1 flex-col">
        <Hero
          notice={
            <AccountDeletedNotice
              className="w-full max-w-[540px]"
              cardClassName="rounded-[18px] bg-[#F4F1EC] px-4 py-3 text-base font-medium text-[#0F1F1A] shadow-[0_18px_40px_rgba(0,0,0,0.25)]"
            />
          }
        />
        <Ticker />
        <IdeaSection />
        <TeamSection />
        <HowItWorks />
        <TrustCards />
        <MemorySection />
        <Features />
        <ProductCarousel />
        <SportsBand />
        <EarlyAccess />
      </main>
      <LandingFooter />
      <RevealOnScroll />
    </div>
  );
}
