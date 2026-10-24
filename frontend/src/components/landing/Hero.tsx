import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { HeroVisual } from "./HeroVisual";
import { CtaLink } from "./LandingNav";

/** docs/DESIGN.md section 8.2. The H1 is the page's only level-one heading. */
export function Hero() {
  const { hero } = LANDING_COPY;
  return (
    <section
      aria-labelledby="hero-heading"
      className="mx-auto grid w-full max-w-6xl gap-10 px-4 pt-6 pb-12 lg:grid-cols-2 lg:items-center lg:gap-8 lg:pt-12"
    >
      <div className="flex flex-col gap-5">
        <p className="text-sm font-semibold tracking-wider text-accent uppercase">{hero.eyebrow}</p>
        <h1 id="hero-heading" className="landing-display text-[44px] sm:text-6xl lg:text-7xl">
          <span>{hero.titleStart} </span>
          <span className="text-accent">{hero.titleAccent}</span>
        </h1>
        <p className="max-w-prose text-base text-muted sm:text-lg">{hero.body}</p>
        <p className="max-w-prose text-sm font-semibold text-foreground sm:text-base" data-testid="hero-sports">
          {hero.sports}
        </p>
        <div className="flex flex-wrap gap-3">
          <CtaLink href={`#${LANDING_ANCHORS.earlyAccess}`}>{hero.cta}</CtaLink>
          <a
            href={`#${LANDING_ANCHORS.features}`}
            className="inline-flex min-h-11 items-center justify-center rounded-button border border-border px-5 py-2 text-base font-bold hover:bg-surface"
          >
            {hero.secondary}
          </a>
        </div>
      </div>
      <HeroVisual />
    </section>
  );
}
