/**
 * Copy for Ask Zamor (`/ask`, docs/COACH_QA.md, AC6.4). Off by default; the opt-in says what is
 * sent to the AI provider. The answers, redirects and fallbacks are the API's text, rendered
 * verbatim; nothing here gives advice or medical content. Questions live only in the screen's
 * state (never stored in the browser).
 */
import type { CitationOut } from "@/lib/api/types";
import { waitText } from "@/lib/account/copy";

export const ASK_TITLE = "Ask Zamor";
export const ASK_LINK = "Ask Zamor about your training";

// --- Opt-in ------------------------------------------------------------------------------------

export const OPT_IN_HEADING = "Turn on Ask Zamor";
/**
 * The disclosure read before turning Ask Zamor on (Phase 6 plan, default 4; facts from the
 * Phase 6 safety review, tightened in the trim of 2026-12-03: every item that is sent, and what
 * never is, still named).
 */
export const OPT_IN_TEXT =
  "Zamor sends your question and summaries of your data to our AI provider: training numbers, dates, activity names, check-in and soreness ratings, and imported heart rate and sleep. Never your notes or your name. Questions and answers are not stored. Turn it off any time.";
export const OPT_IN_MINOR_LINE = "If you're under 18, check with a parent or guardian before turning this on.";
export const TOGGLE_LABEL = "Ask Zamor";
export const TOGGLE_ON = "On";
export const TOGGLE_OFF = "Off";
export const OPT_IN_ERROR = "Couldn't change that setting. Please try again.";
export const TURNED_OFF_STATUS = "Ask Zamor is off. Nothing is sent to our AI provider.";
export const SETTINGS_HEADING = "Setting";

// --- Question ----------------------------------------------------------------------------------

export const QUESTION_MAX = 300;
export const QUESTION_LABEL = "Your question";
export const QUESTION_HINT = "About your own log. No training or medical advice.";
export const QUESTION_PLACEHOLDER = "How did this week compare with last week?";
export const ASK_BUTTON = "Ask";
export const ASKING_STATUS = "Zamor is looking at your logged data…";
export const QUESTION_EMPTY = "Write a question first.";

export function counterText(length: number): string {
  return `${String(length)}/${String(QUESTION_MAX)}`;
}

/** "19 of 20 left today" when the API's daily limit is known; "19 left today" otherwise. */
export function remainingText(remaining: number, dailyLimit?: number | null): string {
  if (remaining <= 0) return "No questions left today. You can ask again tomorrow.";
  const of = dailyLimit === null || dailyLimit === undefined || dailyLimit < remaining ? "" : `of ${String(dailyLimit)} `;
  return `${String(remaining)} ${of}left today`;
}

// --- Answer ------------------------------------------------------------------------------------

export const YOU_ASKED = "You asked";
export const ANSWER_HEADING = "Zamor's answer";
export const AI_NOTE = "Written by AI from your log.";
export const SOURCES_LABEL = "Sources";

/** The chip text for a cited fact: its label, then the date or week. */
export function citationText(citation: CitationOut, formatDay: (iso: string) => string): string {
  if (citation.week_start) return `${citation.label} · week of ${formatDay(citation.week_start)}`;
  if (citation.date) return `${citation.label} · ${formatDay(citation.date)}`;
  return citation.label;
}

// --- Errors ------------------------------------------------------------------------------------

export const NOT_ENABLED_ERROR = "Ask Zamor is off. Turn it on to ask.";
export function limitError(dailyLimit: number | null, retryAfter: number | undefined): string {
  const count = dailyLimit === null ? "Zamor" : `Zamor ${String(dailyLimit)} questions`;
  const when = retryAfter === undefined ? "Please try again tomorrow." : `You can ask again in ${waitText(retryAfter)}.`;
  return dailyLimit === null ? `You've reached today's limit for Ask Zamor. ${when}` : `You can ask ${count} a day. ${when}`;
}
export const UNAVAILABLE_ERROR = "Ask Zamor is temporarily unavailable. Please try again shortly.";
export const INVALID_QUESTION_ERROR = `Write a question of up to ${String(QUESTION_MAX)} characters.`;
export const ASK_ERROR = "Couldn't get an answer. Please try again.";
export const STATUS_FETCH_ERROR = "Couldn't check whether Ask Zamor is on. Please try again.";
