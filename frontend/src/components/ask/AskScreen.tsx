"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button, Card, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { askCoach, setCoachQAOptIn } from "@/lib/api/endpoints";
import type { CoachAskResponse, CoachQAStatus } from "@/lib/api/types";
import {
  ASKING_STATUS,
  ASK_BUTTON,
  ASK_ERROR,
  ASK_TITLE,
  INVALID_QUESTION_ERROR,
  NOT_ENABLED_ERROR,
  OPT_IN_ERROR,
  OPT_IN_HEADING,
  OPT_IN_MINOR_LINE,
  OPT_IN_TEXT,
  QUESTION_EMPTY,
  QUESTION_HINT,
  QUESTION_LABEL,
  QUESTION_MAX,
  QUESTION_PLACEHOLDER,
  SETTINGS_HEADING,
  TURNED_OFF_STATUS,
  UNAVAILABLE_ERROR,
  counterText,
  limitError,
  remainingText,
} from "@/lib/ask/copy";
import { cn } from "@/lib/cn";
import { useCoachQAStatus } from "@/lib/integrations/hooks";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { AnswerView } from "./AnswerView";
import { OptInSwitch } from "./OptInSwitch";

type Asked = { question: string; response: CoachAskResponse };

/** Athlete-facing text for an ask failure (docs/API.md "Ask Zamor": 409, 429, 503, 422). */
export function askErrorMessage(error: unknown, dailyLimit: number | null): string {
  if (!isApiError(error)) return ASK_ERROR;
  if (error.code === "coach_qa_not_enabled") return NOT_ENABLED_ERROR;
  if (error.code === "coach_qa_limit" || error.status === 429) return limitError(dailyLimit, error.retryAfter);
  if (error.code === "coach_qa_unavailable" || error.status === 503) return UNAVAILABLE_ERROR;
  if (error.status === 422) return INVALID_QUESTION_ERROR;
  if (error.code === "network_error") return error.message;
  return ASK_ERROR;
}

/**
 * Ask Zamor (`/ask`, Phase 6, AC6.4). Opt-in first (what is sent to the AI provider, the line
 * for under-18s, an on/off switch); then a question box (300 characters), the answer with its
 * sources, and how many questions are left today. The question and answer live only in this
 * screen's state: nothing is written to the browser's storage, and the box has autocomplete off.
 */
export function AskScreen() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const initial = useCoachQAStatus();
  const [override, setOverride] = useState<CoachQAStatus | null>(null);
  const status = override ?? initial.data;
  const [toggling, setToggling] = useState(false);
  const [toggleError, setToggleError] = useState<string | null>(null);
  const [turnedOff, setTurnedOff] = useState(false);
  const [question, setQuestion] = useState("");
  const [questionError, setQuestionError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [remaining, setRemaining] = useState<number | null>(null);
  const answerHeading = useRef<HTMLHeadingElement>(null);
  const questionId = useId();
  const hintId = useId();
  const counterId = useId();
  const errorId = useId();
  const optInTextId = useId();

  useEffect(() => {
    if (asked) answerHeading.current?.focus();
  }, [asked]);

  async function toggle(next: boolean) {
    setToggling(true);
    setToggleError(null);
    try {
      const updated = await setCoachQAOptIn(next);
      setOverride(updated);
      setTurnedOff(!updated.enabled);
      setRemaining(null);
      if (!updated.enabled) {
        setAsked(null);
        setQuestion("");
        setAskError(null);
      }
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setToggleError(OPT_IN_ERROR);
    } finally {
      setToggling(false);
    }
  }

  async function handleAsk(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (asking || !status) return;
    const text = question.trim();
    if (text.length === 0) {
      setQuestionError(QUESTION_EMPTY);
      return;
    }
    setQuestionError(null);
    setAskError(null);
    setAsking(true);
    try {
      const response = await askCoach(text);
      setAsked({ question: text, response });
      setRemaining(response.remaining_today);
      setQuestion("");
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      if (isApiError(error) && error.code === "coach_qa_not_enabled") {
        setOverride({ ...status, enabled: false });
      }
      if (isApiError(error) && error.code === "coach_qa_limit") setRemaining(0);
      setAskError(askErrorMessage(error, status.daily_limit));
    } finally {
      setAsking(false);
    }
  }

  const remainingToday = remaining ?? status?.remaining_today ?? null;
  const describedBy = [hintId, counterId, questionError ? errorId : null].filter(Boolean).join(" ");

  return (
    <div className="flex flex-col gap-5">
      <PageTitle>{ASK_TITLE}</PageTitle>

      {initial.loading && !status ? (
        <div className="flex justify-center py-6">
          <Spinner label="Checking Ask Zamor" />
        </div>
      ) : null}
      {initial.error && !status ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{initial.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={initial.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}

      {status && !status.enabled ? (
        <Card as="section" aria-labelledby="opt-in-heading" className="flex flex-col gap-3" data-testid="ask-opt-in">
          <h2 id="opt-in-heading" className="text-lg font-bold">
            {OPT_IN_HEADING}
          </h2>
          <p id={optInTextId} className="text-sm">
            {OPT_IN_TEXT}
          </p>
          <p className="rounded-card bg-primary-soft px-3 py-2 text-sm font-medium" data-testid="ask-minor-line">
            {OPT_IN_MINOR_LINE}
          </p>
          <OptInSwitch checked={false} busy={toggling} onChange={(next) => void toggle(next)} describedBy={optInTextId} />
          {toggleError ? <ErrorMessage>{toggleError}</ErrorMessage> : null}
          {askError ? <ErrorMessage>{askError}</ErrorMessage> : null}
          <p role="status" aria-live="polite" className={cn("text-sm", turnedOff ? "" : "sr-only")}>
            {turnedOff ? TURNED_OFF_STATUS : ""}
          </p>
        </Card>
      ) : null}

      {status && status.enabled ? (
        <>
          <form onSubmit={(event) => void handleAsk(event)} noValidate className="flex flex-col gap-2" aria-label={ASK_TITLE}>
            <label htmlFor={questionId} className="text-sm font-medium">
              {QUESTION_LABEL}
            </label>
            <p id={hintId} className="text-sm text-muted">
              {QUESTION_HINT}
            </p>
            <textarea
              id={questionId}
              rows={3}
              maxLength={QUESTION_MAX}
              autoComplete="off"
              spellCheck
              placeholder={QUESTION_PLACEHOLDER}
              value={question}
              onChange={(event) => {
                setQuestion(event.target.value);
                if (questionError) setQuestionError(null);
              }}
              aria-describedby={describedBy}
              aria-invalid={questionError ? true : undefined}
              disabled={asking}
              className={cn(
                "w-full rounded-button border bg-surface px-3 py-3 text-base leading-relaxed text-foreground placeholder:text-muted",
                questionError ? "border-error" : "border-border",
              )}
            />
            <div className="flex items-start justify-between gap-3">
              {questionError ? (
                <p id={errorId} className="text-sm font-medium text-error">
                  {questionError}
                </p>
              ) : (
                <span />
              )}
              <p id={counterId} className="shrink-0 text-xs text-muted tabular-nums" data-testid="question-counter">
                {counterText(question.length)}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              {/* Never disabled at 0 left: redirects (crisis, health) are answered past the limit. */}
              <Button type="submit" loading={asking}>
                {ASK_BUTTON}
              </Button>
              {remainingToday !== null ? (
                <p className="text-sm text-muted" data-testid="remaining-today">
                  {remainingText(remainingToday)}
                </p>
              ) : null}
            </div>
            <p role="status" aria-live="polite" className={cn("text-sm", asking ? "" : "sr-only")}>
              {asking ? ASKING_STATUS : ""}
            </p>
            {askError ? <ErrorMessage>{askError}</ErrorMessage> : null}
          </form>

          {asked ? <AnswerView ref={answerHeading} question={asked.question} response={asked.response} /> : null}

          <section aria-labelledby="ask-settings-heading" className="flex flex-col gap-2 border-t border-border pt-4">
            <h2 id="ask-settings-heading" className="text-base font-bold">
              {SETTINGS_HEADING}
            </h2>
            <OptInSwitch checked busy={toggling} onChange={(next) => void toggle(next)} />
            {toggleError ? <ErrorMessage>{toggleError}</ErrorMessage> : null}
          </section>
        </>
      ) : null}
    </div>
  );
}
