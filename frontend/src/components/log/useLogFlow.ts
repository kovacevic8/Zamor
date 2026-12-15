"use client";

import { useCallback, useEffect, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useAthleteSports } from "@/components/layout/AthleteProvider";
import { SAME_AS_LAST_TIME_TEXT } from "@/components/today/ComposerChips";
import { LOG_MAX_CHARS } from "@/components/today/LogComposer";
import { isApiError } from "@/lib/api/client";
import { createSession, parseSession } from "@/lib/api/endpoints";
import type { ParsedSession, SessionCreateRequest, SessionExtras } from "@/lib/api/types";
import type { ParsePath } from "@/lib/phase3/types";
import { findSavedSession } from "@/lib/session/alreadySaved";
import { FALLBACK_SPORTS, parseFailureMessage } from "@/lib/sport/examples";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export const PARSE_RETRY_MESSAGE =
  "We couldn't parse that right now. Your text is still here; please try again.";
/**
 * A parse that produced no draft. The parser's own validation messages are never shown (they are
 * model/Pydantic wording, launch final L5): one plain line with an example instead. Phase 7: the
 * example comes from the athlete's main sport (`parseFailureMessage`); this is the one shown
 * without a profile.
 */
export const PARSE_FAILURE_MESSAGE = parseFailureMessage(FALLBACK_SPORTS);
export const CLARIFICATION_TOO_LONG_MESSAGE =
  "Your log is at the length limit, so the answer could not be added. You can still save this draft.";

/**
 * Shown under the disabled Parse button while the parse limit is reached (429 `rate_limited`).
 * The server's message says how long; this says nothing is lost and nothing needs doing.
 */
export const PARSE_PAUSED_NOTE = "Your text stays here. Parse turns back on by itself.";

/** API error codes whose `message` is written for the athlete and may be shown verbatim. */
const SHOWABLE_API_ERROR_CODES = new Set(["parser_unavailable", "validation_error", "rate_limited"]);

export type LogStage =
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

export type LogFlow = {
  text: string;
  setText: (text: string) => void;
  sessionDate: string;
  setSessionDate: (date: string) => void;
  stage: LogStage;
  parsing: boolean;
  /** The parse limit is reached: Parse waits, the text stays editable. */
  paused: boolean;
  problem: ParseProblem | null;
  clarificationAnswer: string | null;
  reparsing: boolean;
  reparseError: string | null;
  /** True while typed text or a draft under review is waiting. */
  waiting: boolean;
  parse: (textToParse?: string) => Promise<void>;
  clarify: (answer: string) => Promise<void>;
  /** "Same as last time": the backend replays the last saved session as the draft, without the model. */
  sameAsLastTime: () => void;
  backToText: () => void;
  /** `POST /sessions`; void after a 401 redirect (nothing was saved). */
  save: (request: SessionCreateRequest) => Promise<{ id: string } | void>;
  /** A repeated save (409 parse_run_already_used): the stored session's id, or null when it can't be found. */
  findAlreadySaved: (request: SessionCreateRequest) => Promise<string | null>;
  /** Clears the text, the draft and every message, and sets the date back to today (after a save). */
  reset: () => void;
  /** Sets the date to today when nothing is waiting (the dock can stay mounted across midnight). */
  refreshDate: () => void;
};

/**
 * The whole logging flow as state: compose (text, date), parse, the parse pause, "Same as last
 * time", the one clarification question with its re-parse, the draft under review and the save.
 * It lives in `LogDockProvider` (mounted once in the signed-in layout), so what was typed and a
 * draft under review survive moving between screens and closing the panel. Nothing here touches
 * a load number: the draft is the parser's, the save goes to `POST /sessions`.
 */
export function useLogFlow(): LogFlow {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  // Phase 7: the failure example matches the athlete's sports (main sport first).
  const sports = useAthleteSports();
  const [text, setText] = useState("");
  const [sessionDate, setSessionDate] = useState(() => todayIso());
  const [stage, setStage] = useState<LogStage>({ kind: "compose" });
  const [parsing, setParsing] = useState(false);
  const [storedProblem, setProblem] = useState<ParseProblem | null>(null);
  const [clarificationAnswer, setClarificationAnswer] = useState<string | null>(null);
  const [reparsing, setReparsing] = useState(false);
  const [reparseError, setReparseError] = useState<string | null>(null);
  const parsePause = useParsePause();

  /** Shows a parse problem; the parse limit also pauses Parse until `Retry-After` has passed. */
  function reportProblem(error: unknown): ParseProblem {
    const next = problemFrom(error);
    if (next.retryAfter !== undefined) parsePause.pause(next.retryAfter);
    return next;
  }

  // When the wait is over, the "limit reached" note goes with it; other messages stay.
  const { paused } = parsePause;
  const problem = storedProblem?.rateLimited && !paused ? null : storedProblem;

  async function runParse(textToParse: string): Promise<LogStage> {
    const response = await parseSession({
      text: textToParse,
      session_date: sessionDate.length > 0 ? sessionDate : null,
    });
    if (response.status !== "success" || !response.draft) {
      throw new ParseProblem(parseFailureMessage(sports));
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

  async function parse(textToParse: string = text) {
    setParsing(true);
    setProblem(null);
    try {
      const next = await runParse(textToParse.trim());
      setClarificationAnswer(null);
      setReparseError(null);
      setStage(next);
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setProblem(reportProblem(error));
    } finally {
      setParsing(false);
    }
  }

  async function clarify(answer: string) {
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
      setStage(await runParse(nextText));
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setReparseError(reportProblem(error).message);
    } finally {
      setReparsing(false);
    }
  }

  function sameAsLastTime() {
    setText(SAME_AS_LAST_TIME_TEXT);
    void parse(SAME_AS_LAST_TIME_TEXT);
  }

  async function save(request: SessionCreateRequest): Promise<{ id: string } | void> {
    try {
      return await createSession(request);
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      throw error;
    }
  }

  async function findAlreadySaved(request: SessionCreateRequest): Promise<string | null> {
    return (await findSavedSession(request, todayIso())) ?? null;
  }

  const reset = useCallback(() => {
    setText("");
    setSessionDate(todayIso());
    setStage({ kind: "compose" });
    setParsing(false);
    setProblem(null);
    setClarificationAnswer(null);
    setReparsing(false);
    setReparseError(null);
  }, []);

  const waiting = stage.kind === "review" || text.trim().length > 0;
  const refreshDate = useCallback(() => {
    if (!waiting) setSessionDate(todayIso());
  }, [waiting]);

  return {
    text,
    setText,
    sessionDate,
    setSessionDate,
    stage,
    parsing,
    paused,
    problem,
    clarificationAnswer,
    reparsing,
    reparseError,
    waiting,
    parse,
    clarify,
    sameAsLastTime,
    backToText: () => setStage({ kind: "compose" }),
    save,
    findAlreadySaved,
    reset,
    refreshDate,
  };
}
