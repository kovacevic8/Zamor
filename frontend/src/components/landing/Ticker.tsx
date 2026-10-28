"use client";

import { useState } from "react";
import { useReducedMotion } from "@/lib/useReducedMotion";
import { LANDING_COPY } from "./copy";

/** The visible "Example entries" label names the list (no duplicate aria-label). */
const TICKER_LABEL_ID = "ticker-label";

function Entries({ hidden }: { hidden?: boolean }) {
  const { ticker } = LANDING_COPY;
  return (
    <ul
      className="site-ticker-copy flex shrink-0 items-center"
      aria-labelledby={hidden ? undefined : TICKER_LABEL_ID}
      aria-hidden={hidden || undefined}
    >
      {ticker.items.map((item) => (
        <li key={item} className="flex items-center gap-10 py-1 pr-10 whitespace-nowrap uppercase sm:gap-14 sm:pr-14">
          <span>{item}</span>
          <span className="text-[#FF9F6E]" aria-hidden="true">
            ●
          </span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The ink band of parsed example entries under the hero (the reference's marquee). Every load
 * reads "est. … AU" and the band is labelled "Example entries". The list is real content once;
 * the second copy only makes the loop seamless and is hidden from assistive tech. The motion
 * pauses on hover, on focus and with the Pause button (WCAG 2.2.2); under
 * prefers-reduced-motion it never starts, the entries wrap instead and the button is not shown.
 */
export function Ticker() {
  const { ticker } = LANDING_COPY;
  const reducedMotion = useReducedMotion();
  const [paused, setPaused] = useState(false);

  return (
    <div
      className="site-ticker site-dark flex min-h-[58px] items-stretch bg-[#0F1F1A] text-[13px] tracking-[0.04em]"
      data-paused={paused ? "true" : "false"}
      data-testid="ticker"
    >
      <p
        id={TICKER_LABEL_ID}
        className="site-label z-10 flex shrink-0 items-center border-r border-white/15 bg-[#0F1F1A] px-4 text-[11px] text-white/80 sm:px-6"
      >
        {ticker.label}
      </p>
      <div className="site-mono relative min-w-0 flex-1 overflow-hidden text-white/85">
        <div className="site-ticker-track h-full items-center pl-6">
          <Entries />
          <Entries hidden />
        </div>
      </div>
      {reducedMotion ? null : (
        <button
          type="button"
          onClick={() => setPaused((value) => !value)}
          aria-label={paused ? ticker.play : ticker.pause}
          data-testid="ticker-toggle"
          className="z-10 flex w-[52px] shrink-0 items-center justify-center border-l border-white/15 bg-[#0F1F1A] text-white/85 hover:text-white"
        >
          {paused ? (
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" focusable="false">
              <path d="M3 1.5 L12 7 L3 12.5 Z" fill="currentColor" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" focusable="false">
              <rect x="2.5" y="1.5" width="3" height="11" rx="1" fill="currentColor" />
              <rect x="8.5" y="1.5" width="3" height="11" rx="1" fill="currentColor" />
            </svg>
          )}
        </button>
      )}
    </div>
  );
}
