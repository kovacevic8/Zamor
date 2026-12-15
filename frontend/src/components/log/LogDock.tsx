"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useOptionalAthlete, useAthleteSports } from "@/components/layout/AthleteProvider";
import { SessionReview } from "@/components/session/SessionReview";
import { LOG_TEXT_ID, LogComposer } from "@/components/today/LogComposer";
import { ErrorMessage } from "@/components/ui";
import type { SessionCreateRequest } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { useVocabulary } from "@/lib/phase3/hooks";
import { CLOSE_LOG_LABEL, CLOSE_LOG_NAME, DRAFT_WAITING_LABEL, LOG_PANEL_EYEBROW, LOG_SESSION_LABEL, logGreeting } from "./copy";
import { useLogDockState } from "./LogDockProvider";
import { useIsDesktop } from "./useIsDesktop";
import { COMPOSER_PHRASE_CHIPS, PARSE_PAUSED_NOTE } from "./useLogFlow";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';

/** Not inside something hidden, and not inside a closed disclosure (its summary still counts). */
function canTakeFocus(element: HTMLElement): boolean {
  if (element.closest("[hidden]")) return false;
  const closed = element.closest("details:not([open])");
  return !closed || (element.tagName === "SUMMARY" && element.parentElement === closed);
}

/** Element ids the dock's review uses while a screen is itself a review, so no id is on the page twice. */
export const DOCK_REVIEW_ID_PREFIX = "log-review";
const GREETING_ID = "log-heading";
const WAITING_ID = "log-launcher-waiting";

/**
 * The log dock (docs/DESIGN.md section 16.17): the launcher in the bottom-right corner of every
 * signed-in screen and the panel it opens, with the whole logging flow inside (compose, the
 * review of the draft, save). On phones the panel is a bottom sheet, nearly full height, and
 * modal (scrim, focus stays inside, the page behind does not scroll). From `lg` it is a corner
 * panel above the launcher and not modal: the page stays usable. Escape and the close button
 * close it either way, and focus goes back to the launcher. Closing keeps everything: the panel
 * stays mounted, hidden, so typed text and edits to a draft are there on reopening. After a
 * save the state is cleared, the panel closes and the saved session opens.
 */
export function LogDock() {
  const { open, openLog, closeLog, flow, panelId, launcherRef, focusRequest, listening, setListening, pageReviewOpen } = useLogDockState();
  const desktop = useIsDesktop();
  const panelRef = useRef<HTMLElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  // The panel's content mounts on first opening (it fetches the saved phrases) and then stays.
  const [mounted, setMounted] = useState(false);
  if (open && !mounted) setMounted(true);
  const modal = open && !desktop;
  const reviewing = flow.stage.kind === "review";

  // Opening (and every later `openLog()`): the text box while composing, else the close button.
  useEffect(() => {
    if (!open || focusRequest === 0) return;
    const box = reviewing ? null : document.getElementById(LOG_TEXT_ID);
    (box ?? closeRef.current)?.focus();
    // Focus moves when the panel is asked for, not when the stage changes inside it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, focusRequest]);

  // Closing: focus goes back to the launcher when it was inside the panel (or nowhere).
  const wasOpen = useRef(false);
  useEffect(() => {
    if (wasOpen.current && !open) {
      const active = document.activeElement;
      if (!active || active === document.body || panelRef.current?.contains(active)) launcherRef.current?.focus();
    }
    wasOpen.current = open;
  }, [open, launcherRef]);

  // Phones: the page behind the sheet does not scroll.
  useEffect(() => {
    if (!modal) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [modal]);

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape") {
      event.stopPropagation();
      closeLog();
      return;
    }
    // Phones: Tab stays inside the sheet. From `lg` the panel is not modal and Tab moves on.
    if (!modal || event.key !== "Tab" || !panelRef.current) return;
    const list = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(canTakeFocus);
    if (list.length === 0) return;
    const first = list[0]!;
    const last = list[list.length - 1]!;
    const active = document.activeElement;
    if (event.shiftKey && (active === first || !panelRef.current.contains(active))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  // The launcher steps back while the listening screen covers the app and on a full-page review.
  const showLauncher = !listening && !pageReviewOpen;

  return (
    <>
      {showLauncher ? (
        <button
          ref={launcherRef}
          type="button"
          aria-label={LOG_SESSION_LABEL}
          aria-describedby={flow.waiting ? WAITING_ID : undefined}
          aria-expanded={open}
          aria-controls={mounted ? panelId : undefined}
          onClick={() => (open ? closeLog() : openLog())}
          className="app-dock-launcher"
          data-testid="log-launcher"
          data-waiting={flow.waiting ? "" : undefined}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round">
            {/* A pencil: writing, where the tab bar's "+" says adding. */}
            <path d="M4 20l1-4.5L16.5 4a2.1 2.1 0 0 1 3 3L8 18.5z" />
            <path d="M14.5 6l3 3" />
          </svg>
          {flow.waiting ? (
            <>
              <span aria-hidden="true" className="app-dock-dot" data-testid="log-launcher-dot" />
              {/* The button's name stays "Log a session"; this is read after it as its description. */}
              <span id={WAITING_ID} className="sr-only">
                {DRAFT_WAITING_LABEL}
              </span>
            </>
          ) : null}
        </button>
      ) : null}

      {mounted ? (
        <>
          {/* Phones only: the scrim behind the sheet; a tap on it closes the panel. */}
          <div hidden={!modal} className="app-dock-scrim" onClick={closeLog} data-testid="log-dock-scrim" />
          <section
            ref={panelRef}
            id={panelId}
            role="dialog"
            aria-modal={modal ? true : undefined}
            aria-label={LOG_SESSION_LABEL}
            hidden={!open}
            onKeyDown={handleKeyDown}
            className={cn("app-dock-panel", reviewing && "app-dock-panel-wide")}
            data-testid="log-dock"
            data-stage={flow.stage.kind}
          >
            <div className="app-dock-head">
              <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{LOG_PANEL_EYEBROW}</p>
              <button ref={closeRef} type="button" onClick={closeLog} aria-label={CLOSE_LOG_NAME} className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-md px-3 text-sm font-medium text-[var(--app-link)]">
                {CLOSE_LOG_LABEL}
              </button>
            </div>
            <div className="app-dock-body">
              <DockContent onListeningChange={setListening} idPrefix={pageReviewOpen ? DOCK_REVIEW_ID_PREFIX : undefined} />
            </div>
          </section>
        </>
      ) : null}
    </>
  );
}

/** What is inside the panel: the composer, or the review of the draft. */
function DockContent({ onListeningChange, idPrefix }: { onListeningChange: (listening: boolean) => void; idPrefix: string | undefined }) {
  const router = useRouter();
  const { flow, closeLog } = useLogDockState();
  const athlete = useOptionalAthlete();
  // Phase 7: the composer's examples match the athlete's sports (main sport first).
  const sports = useAthleteSports();
  // The saved phrases behind the composer chips; a failure here only hides the chips.
  const vocabulary = useVocabulary();
  const phrases = [...(vocabulary.data?.items ?? [])]
    .sort((a, b) => b.confirmed_at.localeCompare(a.confirmed_at))
    .slice(0, COMPOSER_PHRASE_CHIPS)
    .map((item) => item.phrase_normalized);
  const { stage, problem } = flow;

  /** Saved: nothing waits any more, the panel closes and the session opens. */
  function finish(href: string) {
    flow.reset();
    closeLog();
    router.push(href);
  }

  /** A repeated save (409 parse_run_already_used): open the stored session, else the history. */
  async function handleAlreadySaved(request: SessionCreateRequest): Promise<{ id: string } | void> {
    const id = await flow.findAlreadySaved(request);
    if (id) return { id };
    finish("/history");
  }

  if (stage.kind === "review") {
    return (
      <SessionReview
        key={stage.parseRunId}
        embedded
        idPrefix={idPrefix}
        draft={stage.draft}
        text={stage.text}
        parseRunId={stage.parseRunId}
        clarificationAnswer={flow.clarificationAnswer}
        reparsing={flow.reparsing}
        clarificationError={flow.reparseError}
        onClarify={(answer) => void flow.clarify(answer)}
        onBack={flow.backToText}
        onSave={flow.save}
        onSaved={(sessionId) => finish(`/sessions/${sessionId}`)}
        onAlreadySaved={handleAlreadySaved}
        path={stage.path}
        extras={stage.extras}
      />
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {/* The greeting is the panel's heading; the text box keeps its own label ("What did you do today?"). */}
      <h2 id={GREETING_ID} className="text-[24px] leading-[28px] font-medium tracking-[-.03em] lg:text-[28px] lg:leading-8" data-testid="log-greeting">
        {logGreeting(athlete?.display_name)}
      </h2>
      <LogComposer
        text={flow.text}
        onTextChange={flow.setText}
        sports={sports}
        sessionDate={flow.sessionDate}
        onSessionDateChange={flow.setSessionDate}
        parsing={flow.parsing}
        parsePaused={flow.paused}
        pausedNote={PARSE_PAUSED_NOTE}
        error={
          problem?.rateLimited ? (
            <p role="status" className="rounded-lg bg-surface-muted px-4 py-3 text-sm text-foreground">
              {problem.message}
            </p>
          ) : problem ? (
            <ErrorMessage>{problem.message}</ErrorMessage>
          ) : undefined
        }
        onParse={() => void flow.parse()}
        phrases={phrases}
        onSameAsLastTime={flow.sameAsLastTime}
        onListeningChange={onListeningChange}
      />
    </div>
  );
}
