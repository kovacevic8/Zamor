import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { BodyMapDemo } from "./BodyMapDemo";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { DecodeVisual } from "./DecodeVisual";
import { HeatmapVisual } from "./HeatmapVisual";
import { RegionDetailVisual } from "./RegionDetailVisual";
import { RegionListVisual } from "./RegionListVisual";
import { DisplayHeading, SectionLabel, Wrap } from "./Sections";

type FeatureCardProps = {
  eyebrow: string;
  title: string;
  body?: string;
  children?: ReactNode;
  className?: string;
};

function FeatureCard({ eyebrow, title, body, children, className }: FeatureCardProps) {
  return (
    <article className={cn("site-card site-reveal flex flex-col gap-6 p-5 sm:p-7", className)}>
      <div className="flex flex-col gap-3">
        <p className="site-label text-[11px] text-muted">{eyebrow}</p>
        <h3 className="site-display text-[28px] sm:text-[32px]">{title}</h3>
        {body ? <p className="text-[15px] leading-[1.55] text-muted">{body}</p> : null}
      </div>
      {children}
    </article>
  );
}

/**
 * "03 / What it does": the bento of real app pieces with the example week. The body map card is
 * interactive; the others are static markup of the app's screens, each captioned "Example week".
 */
export function Features() {
  const { features } = LANDING_COPY;
  return (
    <section id={LANDING_ANCHORS.features} aria-labelledby="features-heading" className="pb-24 lg:pb-36">
      <Wrap className="flex flex-col gap-10 lg:gap-14">
        <div className="site-reveal flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div className="flex max-w-[640px] flex-col gap-5">
            <SectionLabel>{features.label}</SectionLabel>
            <DisplayHeading id="features-heading" start={features.title} />
          </div>
          <p className="max-w-[400px] text-base leading-[1.6] text-muted">{features.body}</p>
        </div>

        <div className="grid items-start gap-4 lg:grid-cols-3">
          <FeatureCard eyebrow={features.bodyMap.eyebrow} title={features.bodyMap.title} className="lg:col-span-2">
            <BodyMapDemo />
          </FeatureCard>

          <div className="flex flex-col gap-4">
            <article
              className="site-dark site-reveal flex flex-col gap-8 rounded-[28px] bg-[#0A110E] p-6 sm:p-7"
              aria-labelledby="tracked-heading"
            >
              <h3 id="tracked-heading" className="site-label text-[11px] text-white/80">
                {features.tracked.eyebrow}
              </h3>
              <dl className="grid grid-cols-2 gap-6">
                <div className="flex flex-col gap-2">
                  <dt className="order-2 text-sm text-white/80">{features.tracked.regionsLabel}</dt>
                  <dd className="order-1 text-[72px] leading-[0.9] font-light tracking-[-0.05em] tabular-nums">
                    {features.tracked.regions}
                  </dd>
                </div>
                <div className="flex flex-col gap-2">
                  <dt className="order-2 text-sm text-white/80">{features.tracked.typesLabel}</dt>
                  <dd className="order-1 text-[72px] leading-[0.9] font-light tracking-[-0.05em] tabular-nums">
                    {features.tracked.types}
                  </dd>
                </div>
              </dl>
              <div className="flex gap-1.5" aria-hidden="true">
                <span className="site-draw h-1.5 flex-[5] rounded-full bg-[#FF9F6E]" />
                <span className="site-draw h-1.5 flex-[3] rounded-full bg-[#8FE3B9]" />
                <span className="site-draw h-1.5 flex-[2] rounded-full bg-white/25" />
              </div>
            </article>
            <FeatureCard eyebrow={features.drillIn.eyebrow} title={features.drillIn.title}>
              <RegionDetailVisual />
            </FeatureCard>
          </div>

          <FeatureCard eyebrow={features.decode.eyebrow} title={features.decode.title} body={features.decode.body}>
            <DecodeVisual />
          </FeatureCard>

          <FeatureCard eyebrow={features.heatmap.eyebrow} title={features.heatmap.title}>
            <HeatmapVisual />
          </FeatureCard>

          <FeatureCard eyebrow={features.regions.eyebrow} title={features.regions.title}>
            <RegionListVisual />
          </FeatureCard>
        </div>
      </Wrap>
    </section>
  );
}
