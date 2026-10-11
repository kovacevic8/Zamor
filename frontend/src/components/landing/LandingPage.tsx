import { AccountDeletedNotice } from "@/components/account/AccountDeletedNotice";
import { EarlyAccess } from "./EarlyAccess";
import { Features } from "./Features";
import { Hero } from "./Hero";
import { LandingFooter } from "./LandingFooter";
import { LandingNav } from "./LandingNav";
import { MarqueeStrip } from "./MarqueeStrip";
import { SimpleDetailed } from "./SimpleDetailed";
import { TrustCards } from "./TrustCards";

/**
 * The public landing page (docs/DESIGN.md section 8), dark, mobile first. Server-rendered
 * except the hero visual and the form; `[data-theme="landing"]` scopes the dark tokens of
 * `src/app/landing.css`. `main#main` is the skip link's target. After an account deletion
 * (`/?account=deleted`) a neutral notice sits above the hero.
 */
export function LandingPage() {
  return (
    <div data-theme="landing" className="flex min-h-dvh flex-col bg-background text-foreground">
      <LandingNav />
      <main id="main" className="flex flex-1 flex-col">
        <AccountDeletedNotice />
        <Hero />
        <MarqueeStrip />
        <Features />
        <SimpleDetailed />
        <TrustCards />
        <EarlyAccess />
      </main>
      <LandingFooter />
    </div>
  );
}
