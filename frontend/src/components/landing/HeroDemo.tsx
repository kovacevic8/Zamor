import type { CSSProperties } from "react";
import { SOURCE_LABELS } from "@/lib/labels";
import { confidenceWord } from "@/lib/load/format";
import { LANDING_COPY } from "./copy";

/** The example's confidence: a clear sentence with duration and RPE both stated. */
export const DEMO_CONFIDENCE = 0.9;

const ENTITY_KINDS = ["sport", null, "time", null, "effort", null] as const;

function delay(seconds: number): CSSProperties {
  return { "--site-delay": `${String(seconds)}s` } as CSSProperties;
}

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

/**
 * The hero's animated example card (the reference's "Autolog" card): a typed sentence whose
 * recognised parts are highlighted in turn, the fields that were understood, and the session
 * load with "Estimated", the unit, the formula, confidence and source. Labelled "Example"; the
 * motion is CSS only (`src/app/site.css`) and stops under prefers-reduced-motion, where the card
 * simply shows its final state.
 */
export function HeroDemo() {
  const { demo } = LANDING_COPY;
  return (
    <div
      role="group"
      aria-label={`${demo.label}: ${demo.loadLabel.toLowerCase()}`}
      data-testid="hero-demo"
      className="site-glass-dark site-in w-full max-w-[380px] shrink-0 rounded-[22px] p-5 text-white shadow-[0_30px_60px_rgba(0,0,0,0.25)] lg:w-[340px]"
      style={delay(0.8)}
    >
      <div className="mb-3.5 flex items-center justify-between gap-3">
        <span className="site-label text-[11px] text-white/80">{demo.label}</span>
        <span className="inline-flex items-center gap-1.5 text-xs text-white/80">
          <span className="site-live h-1.5 w-1.5 rounded-full bg-[#FF9F6E]" aria-hidden="true" />
          {demo.mode}
        </span>
      </div>
      <blockquote className="m-0">
        <p className="text-base leading-[1.6] text-white">
          &ldquo;
          {demo.transcript.map((part, index) => {
            const kind = ENTITY_KINDS[index];
            return kind ? (
              <span key={index} className={`site-entity site-entity--${kind}`} style={delay(1.1 + index * 0.2)}>
                {part}
              </span>
            ) : (
              <span key={index}>{part}</span>
            );
          })}
          &rdquo;
        </p>
      </blockquote>
      <p className="site-label mt-4 mb-2 text-[11px] text-white/75">{demo.fieldsLabel}</p>
      <dl className="grid grid-cols-3 gap-2">
        {demo.fields.map((field, index) => (
          <div
            key={field.name}
            className="site-in rounded-xl border border-white/15 bg-white/5 px-2.5 py-2"
            style={delay(1.6 + index * 0.15)}
          >
            <dt className="site-mono text-[10.5px] tracking-[0.06em] text-white/75 uppercase">{field.name}</dt>
            <dd className="mt-1 text-[15px] font-medium">{field.value}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-4 flex items-end justify-between gap-3 border-t border-white/20 pt-3.5">
        <div className="flex flex-col gap-1">
          <span className="site-label text-[11px] text-white/80">{demo.loadLabel}</span>
          <span className="site-mono text-xs text-white/75">{demo.formula}</span>
        </div>
        <p className="text-[30px] leading-none font-light tracking-[-0.03em] tabular-nums" data-testid="hero-demo-load">
          {demo.load}
          <span className="site-mono ml-1.5 text-xs font-normal tracking-[0.04em] text-white/75">{demo.unit}</span>
        </p>
      </div>
      <div className="mt-3 h-1 overflow-hidden rounded-full bg-white/15" aria-hidden="true">
        <div className="site-draw h-full w-[64%] rounded-full bg-[#FF9F6E]" style={delay(2.2)} />
      </div>
      <p className="mt-3 text-xs text-white/80">
        {SOURCE_LABELS.reported} · {capitalise(confidenceWord(DEMO_CONFIDENCE))}
      </p>
    </div>
  );
}
