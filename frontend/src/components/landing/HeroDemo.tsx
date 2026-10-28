import type { CSSProperties, ReactNode } from "react";
import { SOURCE_LABELS } from "@/lib/labels";
import { confidenceWord } from "@/lib/load/format";
import { LANDING_COPY } from "./copy";
import { ComingTag } from "./Coming";

/** The example's confidence (still "High"): a clear sentence with duration and RPE both stated, as in the parser gold set. */
export const DEMO_CONFIDENCE = 0.8;

const ENTITY_KINDS = ["sport", null, "time", null, "effort", null] as const;

function delay(seconds: number): CSSProperties {
  return { "--site-delay": `${String(seconds)}s` } as CSSProperties;
}

function capitalise(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

/** One entry of the example record: who, what, and the entry's own content. */
function Entry({
  role,
  action,
  children,
  start,
  coming = false,
}: {
  role: string;
  action: string;
  children: ReactNode;
  start: number;
  coming?: boolean;
}) {
  return (
    <li
      className="site-in relative border-l border-white/20 pb-4 pl-4 last:pb-0"
      style={delay(start)}
      data-coming={coming ? "true" : undefined}
    >
      <span
        aria-hidden="true"
        className={
          coming
            ? "absolute top-1.5 -left-[5px] h-2.5 w-2.5 rounded-full border border-dashed border-white bg-[#1A1410]"
            : "absolute top-1.5 -left-[5px] h-2.5 w-2.5 rounded-full bg-white"
        }
      />
      <p className="text-[13px] text-white/80">
        <span className="site-mono text-[11px] tracking-[0.06em] text-white uppercase">{role}</span> · {action}
      </p>
      <div className="mt-1.5">{children}</div>
      {coming ? (
        <div className="mt-2">
          <ComingTag tone="dark" />
        </div>
      ) : null}
    </li>
  );
}

/**
 * The hero's animated example card: a short example of the shared record. The athlete's typed
 * sentence (recognised parts highlighted in turn) with its session load ("Estimated", the unit,
 * the formula, confidence and source), the coach's proposal the athlete accepted, and the
 * physio's restriction summary, labelled "Coming in early access" (Phase 7b). Labelled
 * "Example"; the motion is CSS only (`src/app/site.css`) and stops under prefers-reduced-motion,
 * where the card simply shows its final state.
 */
export function HeroDemo() {
  const { demo } = LANDING_COPY;
  return (
    <div
      role="group"
      aria-label={`${demo.label}: ${demo.title.toLowerCase()}`}
      data-testid="hero-demo"
      className="site-glass-dark site-in w-full max-w-[380px] shrink-0 rounded-[22px] p-5 text-white shadow-[0_30px_60px_rgba(0,0,0,0.25)] lg:w-[360px]"
      style={delay(0.8)}
    >
      <div className="mb-4 flex items-center justify-between gap-3">
        <span className="site-label text-[11px] text-white/80">
          {demo.label} · {demo.title}
        </span>
        <span className="inline-flex items-center gap-1.5 text-xs text-white/80">
          <span className="site-live h-1.5 w-1.5 rounded-full bg-[#FF9F6E]" aria-hidden="true" />
          {demo.mode}
        </span>
      </div>
      <ol className="ml-1.5">
        <Entry role={demo.athlete.role} action={demo.athlete.action} start={1}>
          <blockquote className="m-0">
            <p className="text-[15px] leading-[1.6] text-white">
              &ldquo;
              {demo.athlete.transcript.map((part, index) => {
                const kind = ENTITY_KINDS[index];
                return kind ? (
                  <span key={index} className={`site-entity site-entity--${kind}`} style={delay(1.1 + index * 0.15)}>
                    {part}
                  </span>
                ) : (
                  <span key={index}>{part}</span>
                );
              })}
              &rdquo;
            </p>
          </blockquote>
          <div className="mt-2.5 flex items-end justify-between gap-3 rounded-xl border border-white/15 bg-white/5 px-3 py-2.5">
            <div className="flex flex-col gap-1">
              <span className="site-label text-[10.5px] text-white/80">{demo.loadLabel}</span>
              <span className="site-mono text-xs text-white/75">{demo.formula}</span>
            </div>
            <p className="text-[26px] leading-none font-light tracking-[-0.03em] tabular-nums" data-testid="hero-demo-load">
              {demo.load}
              <span className="site-mono ml-1.5 text-xs font-normal tracking-[0.04em] text-white/75">{demo.unit}</span>
            </p>
          </div>
          <p className="mt-2 text-xs text-white/80">
            {SOURCE_LABELS.reported} · {capitalise(confidenceWord(DEMO_CONFIDENCE))}
          </p>
        </Entry>
        <Entry role={demo.coach.role} action={demo.coach.action} start={1.25}>
          <p className="text-[14px] leading-[1.5] text-white">{demo.coach.detail}</p>
        </Entry>
        <Entry role={demo.coming.role} action={demo.coming.action} start={1.5} coming>
          <p className="text-[14px] leading-[1.5] text-white">{demo.coming.detail}</p>
        </Entry>
      </ol>
    </div>
  );
}
