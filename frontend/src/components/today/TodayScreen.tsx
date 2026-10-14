"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { SessionReview } from "@/components/session/SessionReview";
import { Card, ErrorMessage, PageTitle, ViewToggle } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { createSession, parseSession } from "@/lib/api/endpoints";
import { findSavedSession } from "@/lib/session/alreadySaved";
import type { ParsedSession, SessionCreateRequest, SessionExtras } from "@/lib/api/types";
import { todayIso } from "@/components/auth/validation";
import { useViewMode } from "@/lib/load/useViewMode";
import { mondayOf } from "@/lib/load/week";
import { formatTodayLabel } from "@/lib/format";
import { useVocabulary } from "@/lib/phase3/hooks";
import type { ParsePath } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { BodyThisWeek } from "./BodyThisWeek";
import { CheckinCard } from "./CheckinCard";
import { SAME_AS_LAST_TIME_TEXT } from "./ComposerChips";
import { LOG_MAX_CHARS, LOG_TEXT_ID, LogComposer } from "./LogComposer";
import { RecentSessions } from "./RecentSessions";
import { PlansLink } from "@/components/planning/PlansLink";
import { WorkoutsToReviewLink } from "@/components/integrations/WorkoutsToReviewLink";
import { AskZamorLink } from "@/components/ask/AskZamorLink";

export const TODAY_TITLE = "Today";
/** The week section's heading (the screen's title before the 2026-10-14 polish pass). */
export const WEEK_HEADING = "Your body this week";
const WEEK_HEADING_ID = "today-week-heading";
/** The composer's anchor: the nav's "+" links to `/today#log` and the box gets focus. */
export const LOG_ANCHOR_ID = "log";
const BODY_PANEL_ID = "today-body-panel";

export const PARSE_RETRY_MESSAGE =
  "We couldn't parse that right now. Your text is still here; please try again.";
/**
 * A parse that produced no draft. The parser's own validation messages are never shown (they are
 * model/Pydantic wording, launch final L5): one plain line with an example instead.
 */
export const PARSE_FAILURE_MESSAGE =
  "We couldn't read that. Try describing it differently, for example: “60 min tennis, felt hard”. Your text is still here.";
export const CLARIFICATION_TOO_LONG_MESSAGE =
  "Your log is at the length limit, so the answer could not be added. You can still save this draft.";

/**
 * Shown under the disabled Parse button while the parse limit is reached (429 `rate_limited`).
 * The server's message says how long; this says nothing is lost and nothing needs doing.
 */
export const PARSE_PAUSED_NOTE =
  "Your text stays in this box while this page is open. Parse turns back on by itself once the wait is over.";

/** API error codes whose `message` is written for the athlete and may be shown verbatim. */
const SHOWABLE_API_ERROR_CODES = new Set(["parser_unavailable", "validation_error", "rate_limited"]);

type Stage =
  | { kind: "compose" }
  | {
      kind: "review";
      draft: ParsedSession;
      parseRunId: string;
      text: string;
      path: ParsePath | null;
      /** Phase 4: the parser's proposed matches and weather (`ParseResponse.extras`), confirmed on review. */
      extras: SessionExtras | null;
    };

/** How many saved phrases the composer offers as chips. */
export const COMPOSER_PHRASE_CHIPS = 3;

/**
 * A parse that completed without a draft (`status: "failure"`). Our own type, so it is the only
 * thrown `Error` whose message reaches the screen; neither `failure.raw_text` nor
 * `failure.errors` (parser validation wording) is ever carried here.
 */
export class ParseProblem extends Error {
  /** Seconds until parsing is allowed again (429 `rate_limited` with `Retry-After`). */
  readonly retryAfter: number | undefined;

  constructor(message: string, retryAfter?: number) {
    super(message);
    this.name = "ParseProblem";
    this.retryAfter = retryAfter;
  }

  /** True for the parse limit: shown as a calm note rather than an error. */
  get rateLimited(): boolean {
    return this.retryAfter !== undefined;
  }
}

/** Builds the line appended to the athlete's text when a clarification option is tapped. */
export function clarificationLine(question: string, answer: string): string {
  return `Clarification - ${question} ${answer}`;
}

/**
 * What to show for anything thrown while parsing. Only our own `ParseProblem` and athlete-facing
 * API messages are displayed; any other error (a runtime bug, an unexpected HTTP body) becomes
 * the generic retry copy so no internal text reaches the screen.
 */
export function problemFrom(error: unknown): ParseProblem {
  if (error instanceof ParseProblem) return error;
  if (isApiError(error) && SHOWABLE_API_ERROR_CODES.has(error.code)) {
    const retryAfter = error.code === "rate_limited" && error.retryAfter !== undefined && error.retryAfter > 0
      ? error.retryAfter
      : undefined;
    return new ParseProblem(error.message, retryAfter);
  }
  return new ParseProblem(PARSE_RETRY_MESSAGE);
}

/**
 * While the parse limit is reached: the time (ms since epoch) Parse comes back, cleared by a
 * timer when it passes. `pause(seconds)` starts or extends the wait.
 */
function useParsePause(): { paused: boolean; pause: (seconds: number) => void } {
  const [resumeAt, setResumeAt] = useState<number | null>(null);
  useEffect(() => {
    if (resumeAt === null) return;
    const timer = window.setTimeout(() => setResumeAt(null), Math.max(0, resumeAt - Date.now()));
    return () => window.clearTimeout(timer);
  }, [resumeAt]);
  return {
    paused: resumeAt !== null,
    pause: (seconds) => setResumeAt(Date.now() + seconds * 1000),
  };
}

/**
 * Focuses the composer when the page is opened at `#log` (the nav's "+" button), on arrival and
 * whenever the hash changes while the screen is already open.
 */
function useFocusComposerOnHash(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const focusIfRequested = () => {
      if (window.location.hash !== `#${LOG_ANCHOR_ID}`) return;
      document.getElementById(LOG_TEXT_ID)?.focus();
    };
    focusIfRequested();
    window.addEventListener("hashchange", focusIfRequested);
    return () => window.removeEventListener("hashchange", focusIfRequested);
  }, [active]);
}

/**
 * The primary screen: "Your body this week" (docs/DESIGN.md section 4), then compose (text +
 * mic + Parse) and, on the same route, the "Decode session" review of the draft.
 */
export function TodayScreen() {
  const router = useRouter();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const hydrated = useHydrated();
  const [mode, setMode] = useViewMode("today");
  const [text, setText] = useState("");
  const [sessionDate, setSessionDate] = useState(() => todayIso());
  const [stage, setStage] = useState<Stage>({ kind: "compose" });
  const [parsing, setParsing] = useState(false);
  const [storedProblem, setProblem] = useState<ParseProblem | null>(null);
  const [clarificationAnswer, setClarificationAnswer] = useState<string | null>(null);
  const [reparsing, setReparsing] = useState(false);
  const [reparseError, setReparseError] = useState<string | null>(null);
  const parsePause = useParsePause();
  // The saved phrases behind the composer chips; a failure here only hides the chips.
  const vocabulary = useVocabulary();
  const phrases = [...(vocabulary.data?.items ?? [])]
    .sort((a, b) => b.confirmed_at.localeCompare(a.confirmed_at))
    .slice(0, COMPOSER_PHRASE_CHIPS)
    .map((item) => item.phrase_normalized);
  useFocusComposerOnHash(stage.kind === "compose");

  /** Shows a parse problem; the parse limit also pauses Parse until `Retry-After` has passed. */
  function reportProblem(error: unknown): ParseProblem {
    const next = problemFrom(error);
    if (next.retryAfter !== undefined) parsePause.pause(next.retryAfter);
    return next;
  }

  // When the wait is over, the "limit reached" note goes with it; other messages stay.
  const { paused } = parsePause;
  const problem = storedProblem?.rateLimited && !paused ? null : storedProblem;

  async function runParse(textToParse: string): Promise<Stage | null> {
    const response = await parseSession({
      text: textToParse,
      session_date: sessionDate.length > 0 ? sessionDate : null,
    });
    if (response.status !== "success" || !response.draft) {
      throw new ParseProblem(PARSE_FAILURE_MESSAGE);
    }
    return {
      kind: "review",
      draft: response.draft,
      parseRunId: response.parse_run_id,
      text: textToParse,
      path: response.path,
      extras: response.extras ?? null,
    };
  }

  async function handleParse(textToParse: string = text) {
    setParsing(true);
    setProblem(null);
    try {
      const next = await runParse(textToParse.trim());
      if (next) {
        setClarificationAnswer(null);
        setReparseError(null);
        setStage(next);
      }
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setProblem(reportProblem(error));
    } finally {
      setParsing(false);
    }
  }

  async function handleClarify(answer: string) {
    if (stage.kind !== "review" || !stage.draft.clarification) return;
    const nextText = `${stage.text}\n${clarificationLine(stage.draft.clarification.question, answer)}`;
    if (nextText.length > LOG_MAX_CHARS) {
      // The textarea caps at LOG_MAX_CHARS and the API rejects longer text: keep the draft as is.
      setReparseError(CLARIFICATION_TOO_LONG_MESSAGE);
      return;
    }
    setClarificationAnswer(answer);
    setReparseError(null);
    setReparsing(true);
    setText(nextText);
    try {
      const next = await runParse(nextText);
      if (next) setStage(next);
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setReparseError(reportProblem(error).message);
    } finally {
      setReparsing(false);
    }
  }

  /** "Same as last time": the backend replays the last saved session as the draft, without the model. */
  function handleSameAsLastTime() {
    setText(SAME_AS_LAST_TIME_TEXT);
    void handleParse(SAME_AS_LAST_TIME_TEXT);
  }

  async function handleSave(request: SessionCreateRequest): Promise<{ id: string } | void> {
    try {
      return await createSession(request);
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      throw error;
    }
  }

  /** A repeated save (409 parse_run_already_used): open the stored session, else the history. */
  async function handleAlreadySaved(request: SessionCreateRequest): Promise<{ id: string } | void> {
    const id = await findSavedSession(request, todayIso());
    if (id) return { id };
    router.push("/history");
  }

  if (stage.kind === "review") {
    return (
      <SessionReview
        key={stage.parseRunId}
        draft={stage.draft}
        text={stage.text}
        parseRunId={stage.parseRunId}
        clarificationAnswer={clarificationAnswer}
        reparsing={reparsing}
        clarificationError={reparseError}
        onClarify={(answer) => void handleClarify(answer)}
        onBack={() => setStage({ kind: "compose" })}
        onSave={handleSave}
        onSaved={(sessionId) => router.push(`/sessions/${sessionId}`)}
        onAlreadySaved={handleAlreadySaved}
        path={stage.path}
        extras={stage.extras}
      />
    );
  }

  // Monday of the current week in the device timezone, known only on the client.
  const weekStart = hydrated ? mondayOf(new Date()) : null;

  return (
    <div data-wide className="flex flex-col gap-6">
      <PageTitle eyebrow={hydrated ? formatTodayLabel(new Date()) : "\u00a0"}>{TODAY_TITLE}</PageTitle>

      {/*
        One column below 1024px, in this order: log, check-in, the week, shortcuts, recent
        sessions. From 1024px two columns: logging and the week on the left, the check-in,
        shortcuts and recent sessions on the right. The column wrappers are `display: contents`
        on small screens so `order` can interleave their children.
      */}
      <div className="flex flex-col gap-6 lg:grid lg:grid-cols-[minmax(0,1fr)_22rem] lg:items-start lg:gap-8">
        <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
          {/* No aria-labelledby here: the textarea's own label is "What did you do today?" too. */}
          <Card as="section" id={LOG_ANCHOR_ID} className="order-1 flex scroll-mt-20 flex-col gap-3 lg:order-none">
            <div className="flex flex-col gap-0.5">
              <h2 id="log-heading" className="text-lg leading-snug font-bold tracking-tight">
                What did you do today?
              </h2>
              <p className="text-sm text-muted">
                Describe your training in your own words. You&rsquo;ll review what we understood
                before anything is saved.
              </p>
            </div>
            <LogComposer
              text={text}
              onTextChange={setText}
              sessionDate={sessionDate}
              onSessionDateChange={setSessionDate}
              parsing={parsing}
              parsePaused={paused}
              pausedNote={PARSE_PAUSED_NOTE}
              error={
                problem?.rateLimited ? (
                  <p
                    role="status"
                    className="rounded-lg border border-border bg-surface-muted px-4 py-3 text-sm text-foreground"
                  >
                    {problem.message}
                  </p>
                ) : problem ? (
                  <ErrorMessage>{problem.message}</ErrorMessage>
                ) : undefined
              }
              onParse={() => void handleParse()}
              phrases={phrases}
              onSameAsLastTime={handleSameAsLastTime}
            />
          </Card>

          <section aria-labelledby={WEEK_HEADING_ID} className="order-3 flex flex-col gap-3 lg:order-none">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <h2 id={WEEK_HEADING_ID} className="text-lg leading-snug font-bold tracking-tight">
                {WEEK_HEADING}
              </h2>
              <ViewToggle mode={mode} onChange={setMode} panelId={BODY_PANEL_ID} className="w-full sm:w-56" />
            </div>
            <BodyThisWeek start={weekStart} mode={mode} panelId={BODY_PANEL_ID} />
          </section>
        </div>

        <div className="contents lg:flex lg:flex-col lg:gap-6">
          <div className="order-2 lg:order-none">
            <CheckinCard date={hydrated ? todayIso() : null} />
          </div>
          <nav aria-label="Shortcuts" className="order-4 flex flex-col gap-2 lg:order-none">
            <WorkoutsToReviewLink />
            <PlansLink />
            <AskZamorLink />
          </nav>
          <div className="order-5 lg:order-none">
            <RecentSessions />
          </div>
        </div>
      </div>
    </div>
  );
}
