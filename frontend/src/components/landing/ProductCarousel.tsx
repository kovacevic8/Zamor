"use client";

import Image from "next/image";
import { useCallback, useEffect, useRef, useState } from "react";
import { useReducedMotion } from "@/lib/useReducedMotion";
import { LANDING_ANCHORS, LANDING_COPY } from "./copy";
import { DisplayHeading, SectionLabel, Wrap } from "./Sections";

/** The rail's position: whether there is anything to scroll back to, or on to. */
type Edges = { atStart: boolean; atEnd: boolean };

/** Within this many pixels of an edge counts as at the edge (sub-pixel scroll positions). */
const EDGE_SLACK = 4;

function edgesOf(rail: HTMLElement): Edges {
  const max = rail.scrollWidth - rail.clientWidth;
  return { atStart: rail.scrollLeft <= EDGE_SLACK, atEnd: rail.scrollLeft >= max - EDGE_SLACK };
}

/** One card's width plus the gap: how far a button press moves the rail. */
function stepOf(rail: HTMLElement): number {
  const first = rail.querySelector("li");
  const list = rail.querySelector("ul");
  const gap = list ? Number.parseFloat(getComputedStyle(list).columnGap) || 0 : 0;
  return first ? first.getBoundingClientRect().width + gap : rail.clientWidth;
}

/** The mood photo behind each card, in the order of `LANDING_COPY.product.cards` (decorative). */
const PHOTOS: readonly { src: string; position: string }[] = [
  { src: "/img/vital/sprinter-bw.jpg", position: "50% 50%" },
  { src: "/img/vital/forest-light.jpg", position: "60% 50%" },
  { src: "/img/vital/walk-outdoors.jpg", position: "80% 50%" },
  { src: "/img/vital/yoga-outdoor.jpg", position: "65% 50%" },
  { src: "/img/vital/tennis-clay-court.jpg", position: "75% 60%" },
  { src: "/img/vital/window-calm.jpg", position: "50% 50%" },
  { src: "/img/vital/beach-runners.jpg", position: "35% 50%" },
];

const BUTTON_CLASS =
  "site-btn flex h-[52px] w-[52px] items-center justify-center rounded-full text-lg aria-disabled:cursor-not-allowed aria-disabled:opacity-40";

/**
 * "08 / Available today": the dark band with the horizontal rail of the features that exist today (the reference's
 * product carousel). The rail scrolls with touch, trackpad and the keyboard (it is a focusable,
 * named region; arrow keys scroll it natively), and the Previous / Next buttons move it one card
 * at a time. At either end the button is `aria-disabled` (not `disabled`, so keyboard focus stays
 * on it) and does nothing. Smooth scrolling is dropped under
 * prefers-reduced-motion. Photos are mood imagery (`alt=""`) and load lazily.
 */
export function ProductCarousel() {
  const { product } = LANDING_COPY;
  const railRef = useRef<HTMLDivElement>(null);
  const reducedMotion = useReducedMotion();
  const [edges, setEdges] = useState<Edges>({ atStart: true, atEnd: false });

  const update = useCallback(() => {
    if (railRef.current) setEdges(edgesOf(railRef.current));
  }, []);

  useEffect(() => {
    const rail = railRef.current;
    if (!rail) return;
    update();
    rail.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      rail.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [update]);

  function move(direction: -1 | 1) {
    const rail = railRef.current;
    if (!rail) return;
    if (direction === -1 ? edges.atStart : edges.atEnd) return;
    rail.scrollBy({ left: direction * stepOf(rail), behavior: reducedMotion ? "auto" : "smooth" });
  }

  return (
    <section
      id={LANDING_ANCHORS.product}
      aria-labelledby="product-heading"
      className="site-dark bg-[#0A110E] py-24 lg:pt-32 lg:pb-28"
    >
      <Wrap className="mb-10 flex flex-wrap items-end justify-between gap-8 lg:mb-14">
        <div className="site-reveal flex max-w-[680px] flex-col gap-5">
          <SectionLabel>{product.label}</SectionLabel>
          <DisplayHeading id="product-heading" start={product.titleStart} accent={product.titleAccent} />
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            className={`${BUTTON_CLASS} border border-white/30 text-white hover:bg-white/10`}
            aria-label={product.previous}
            aria-controls="product-rail"
            aria-disabled={edges.atStart ? "true" : undefined}
            onClick={() => move(-1)}
          >
            <span aria-hidden="true">←</span>
          </button>
          <button
            type="button"
            className={`${BUTTON_CLASS} bg-[#F4F1EC] text-[#0F1F1A] hover:bg-white`}
            aria-label={product.next}
            aria-controls="product-rail"
            aria-disabled={edges.atEnd ? "true" : undefined}
            onClick={() => move(1)}
          >
            <span aria-hidden="true">→</span>
          </button>
        </div>
      </Wrap>

      <div className="mx-auto max-w-[1440px]">
        {/* A named, focusable scroll region: keyboard users scroll it with the arrow keys. */}
        <div
          id="product-rail"
          ref={railRef}
          role="region"
          aria-label={product.railLabel}
          tabIndex={0}
          data-testid="product-rail"
          className="site-rail scroll-px-4 px-4 pb-2 sm:scroll-px-8 sm:px-8 lg:scroll-px-14 lg:px-14"
        >
          <ul className="flex w-max gap-4">
            {product.cards.map((card, index) => {
              const photo = PHOTOS[index % PHOTOS.length]!;
              return (
                <li key={card.title} className="w-[78vw] max-w-[340px] shrink-0 sm:w-[340px] lg:w-[360px]">
                  <article className="group">
                    <div className="site-zoom relative h-[380px] overflow-hidden rounded-[24px] bg-[#1F2B26] sm:h-[440px] lg:h-[480px]">
                      <Image
                        src={photo.src}
                        alt=""
                        fill
                        sizes="(min-width: 1024px) 360px, (min-width: 640px) 340px, 78vw"
                        className="object-cover"
                        style={{ objectPosition: photo.position }}
                      />
                      <span className="site-mono absolute top-4 left-4 rounded-lg bg-[#0A110E]/70 px-2.5 py-1.5 text-xs text-white">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                    </div>
                    <h3 className="mt-5 mb-1.5 text-[22px] leading-tight font-medium tracking-[-0.02em]">
                      {card.title}
                    </h3>
                    <p className="text-[15px] leading-[1.5] text-white/75">{card.body}</p>
                  </article>
                </li>
              );
            })}
          </ul>
        </div>
      </div>
    </section>
  );
}
