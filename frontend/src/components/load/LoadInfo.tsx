"use client";

import { useId, useRef, useState, type KeyboardEvent } from "react";
import { SourceBadge } from "@/components/ui";
import type { Source } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { ESTIMATE_NOTE, loadInfoLabel, type ScienceAnchor } from "@/lib/load/method";
import { ScienceLink } from "./ScienceLink";

export type LoadInfoProps = {
  /** What the number is ("Weekly total", "Quadriceps"); part of the button's accessible name. */
  name: string;
  /** How it is worked out, in plain words (`METHODS`). */
  method: string;
  /**
   * Which kind of number this is. `"logged"`: built only from what the athlete logged
   * (session-RPE load). Anything else (a number, null, `"per-value"`): a regional estimate. The
   * confidence value itself is no longer shown here (2026-12-02); it is in "How was this
   * calculated?".
   */
  confidence: number | null | undefined | "per-value" | "logged";
  /** What the number rests on, as a short label of facts (`lib/load/basis.ts`); left out when not given. */
  basis?: string;
  /** The section of the Science page the panel links to; by default the one for the kind above. */
  anchor?: ScienceAnchor;
  source?: Source | null;
  /** Shows "How was this calculated?" inside the panel. */
  onExplain?: () => void;
  explainLabel?: string;
  className?: string;
  panelClassName?: string;
};

/**
 * The small "i" next to a load number (AC7b.13): a real `<button>` (44px target, visible
 * focus) with `aria-expanded` that opens a panel right after it: one sentence on how the number
 * is worked out, that it is an estimate, what it rests on and its source as short labels, and a
 * link to the Science page for everything else. Enter / Space
 * open it, Escape closes it and returns focus. Rendered with `display: contents` so the parent
 * decides where the button and the panel sit (the panel takes a full row).
 */
export function LoadInfo({ name, method, confidence, basis, anchor, source, onExplain, explainLabel, className, panelClassName }: LoadInfoProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const buttonRef = useRef<HTMLButtonElement>(null);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape" && open) {
      event.stopPropagation();
      setOpen(false);
      buttonRef.current?.focus();
    }
  }

  return (
    <span className="contents" onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label={loadInfoLabel(name)}
        onClick={() => setOpen((value) => !value)}
        className={cn("inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-muted hover:text-foreground", className)}
        data-load-info=""
      >
        <svg viewBox="0 0 20 20" aria-hidden="true" focusable="false" className={cn("h-5 w-5", open && "text-foreground")}>
          <circle cx="10" cy="10" r="8.5" fill={open ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.5" />
          <circle cx="10" cy="6.2" r="1.1" className={open ? "fill-background" : "fill-current"} />
          <path d="M10 9v5.2" strokeWidth="1.8" strokeLinecap="round" className={open ? "stroke-background" : "stroke-current"} />
        </svg>
      </button>
      <span
        id={panelId}
        hidden={!open}
        className={cn("basis-full rounded-card border border-border bg-surface-muted p-3 text-left text-sm text-foreground", open && "flex flex-col gap-2", panelClassName)}
        data-testid="load-info-panel"
      >
        {/* Content only while open, so a closed panel adds nothing to the page's text. */}
        {open ? <>
        <span>
          {method} <span className="text-muted">{ESTIMATE_NOTE}</span>
        </span>
        {basis || source ? (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-[18px] text-muted">
            {basis ? <span data-testid="load-info-basis">{basis}</span> : null}
            {source ? <SourceBadge source={source} /> : null}
          </span>
        ) : null}
        {onExplain ? (
          <button type="button" onClick={onExplain} className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
            {explainLabel ?? "How was this calculated?"}
          </button>
        ) : null}
        <ScienceLink anchor={anchor ?? (confidence === "logged" ? "session-load" : "body-regions")} />
        </> : null}
      </span>
    </span>
  );
}
