import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { DecodeVisual } from "./DecodeVisual";
import { HeatmapVisual } from "./HeatmapVisual";
import { RegionDetailVisual } from "./RegionDetailVisual";
import { RegionListVisual } from "./RegionListVisual";

type FeatureCardProps = {
  eyebrow: string;
  title: string;
  body?: string;
  children?: ReactNode;
  className?: string;
};

function FeatureCard({ eyebrow, title, body, children, className }: FeatureCardProps) {
  return (
    <article className={cn("flex flex-col gap-4 rounded-card bg-surface p-5 shadow-card", className)}>
      <div className="flex flex-col gap-2">
        <p className="text-xs font-bold tracking-wider text-accent uppercase">{eyebrow}</p>
        <h3 className="landing-display text-2xl sm:text-3xl">{title}</h3>
        {body ? <p className="text-base text-muted">{body}</p> : null}
      </div>
      {children}
    </article>
  );
}

/** docs/DESIGN.md section 8.4: "What it actually does." and its five cards. */
export function Features() {
  const { features } = LANDING_COPY;
  return (
    <section
      id={LANDING_ANCHORS.features}
      aria-labelledby="features-heading"
      className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-4 py-12"
    >
      <div className="flex max-w-prose flex-col gap-3">
        <h2 id="features-heading" className="landing-display text-3xl sm:text-5xl">
          {features.title}
        </h2>
        <p className="text-base text-muted sm:text-lg">{features.body}</p>
      </div>
      <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
        <FeatureCard
          eyebrow={features.decode.eyebrow}
          title={features.decode.title}
          body={features.decode.body}
          className="md:row-span-2"
        >
          <DecodeVisual />
        </FeatureCard>

        <article
          className="flex flex-col justify-center gap-6 rounded-card bg-primary p-5 text-primary-foreground shadow-card"
          aria-labelledby="tracked-heading"
        >
          <h3 id="tracked-heading" className="text-xs font-bold tracking-wider uppercase">
            {features.tracked.eyebrow}
          </h3>
          <dl className="grid grid-cols-2 gap-4">
            <div className="flex flex-col">
              <dt className="order-2 text-sm font-semibold">{features.tracked.regionsLabel}</dt>
              <dd className="order-1 text-6xl font-black italic tracking-tight tabular-nums">{features.tracked.regions}</dd>
            </div>
            <div className="flex flex-col">
              <dt className="order-2 text-sm font-semibold">{features.tracked.typesLabel}</dt>
              <dd className="order-1 text-6xl font-black italic tracking-tight tabular-nums">{features.tracked.types}</dd>
            </div>
          </dl>
        </article>

        <FeatureCard eyebrow={features.heatmap.eyebrow} title={features.heatmap.title}>
          <HeatmapVisual />
        </FeatureCard>

        <FeatureCard eyebrow={features.regions.eyebrow} title={features.regions.title}>
          <RegionListVisual />
        </FeatureCard>

        <FeatureCard eyebrow={features.drillIn.eyebrow} title={features.drillIn.title}>
          <RegionDetailVisual />
        </FeatureCard>
      </div>
    </section>
  );
}
