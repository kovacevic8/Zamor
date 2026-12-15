"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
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
import { AssistantWave } from "./AssistantWave";
import { joinDictation } from "@/components/today/LogComposer";
import { MicButton } from "@/components/today/MicButton";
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
export const ASK_VOICE_PROMPT = "Ask your question.";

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
  const dictationBase = useRef("");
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
    <div className="flex flex-col gap-4 lg:gap-[22px]">
      {/* Zamor's presence (handoff app-ask): the wave listens while you type and ripples while it works. */}
      <div className="flex flex-col items-center gap-4 text-center lg:gap-[22px]">
        <AssistantWave state={asking || toggling ? "thinking" : question.trim().length > 0 ? "listening" : "idle"} height={asked ? 64 : 84} className={asked ? "w-full" : "w-full lg:!h-[110px]"} />
        <h1 className="!text-[34px] !leading-[38px] lg:!text-[56px] lg:!leading-[60px]">
          <span className="dim">Ask</span> Zamor
        </h1>
      </div>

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
        <Card as="section" aria-labelledby="opt-in-heading" className="app-plain flex flex-col gap-3" data-testid="ask-opt-in">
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
          <form onSubmit={(event) => void handleAsk(event)} noValidate className="mt-2 flex flex-col gap-2.5 lg:mt-5 lg:gap-3" aria-label={ASK_TITLE}>
            <label htmlFor={questionId} className="-mb-1 font-medium">
              {QUESTION_LABEL}
            </label>
            <p id={hintId} className="text-[13px] leading-[18px] text-muted lg:text-base lg:leading-[22px]">
              {QUESTION_HINT}
            </p>
            <textarea
              id={questionId}
              rows={2}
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
                "app-ask-input mt-1.5 w-full border-0 border-b bg-transparent px-0 pt-0 pb-2.5 text-[26px] leading-8 font-normal tracking-[-0.03em] text-foreground placeholder:text-muted lg:text-[44px] lg:leading-[52px] lg:tracking-[-0.04em]",
                questionError ? "border-error" : "border-focus",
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
              <p id={counterId} className="shrink-0 font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted tabular-nums" data-testid="question-counter">
                {counterText(question.length)}
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3">
              {/* Never disabled at 0 left: redirects (crisis, health) are answered past the limit. */}
              <div className="flex items-center gap-2.5">
                <Button type="submit" loading={asking} className="app-cta-white">
                  {ASK_BUTTON}
                </Button>
                {/* Ask by voice: the words land in the question box; Done leaves them there to send. */}
                <MicButton
                  onStart={() => {
                    dictationBase.current = question;
                  }}
                  onTranscript={(transcript) => setQuestion(joinDictation(dictationBase.current, transcript).slice(0, QUESTION_MAX))}
                  voice={{ text: question, onDone: () => {}, prompt: ASK_VOICE_PROMPT, hint: QUESTION_HINT }}
                />
              </div>
              {remainingToday !== null ? (
                <p className="text-[13px] leading-[18px] text-muted lg:text-base lg:leading-[22px]" data-testid="remaining-today">
                  {remainingText(remainingToday, status.daily_limit)}
                </p>
              ) : null}
            </div>
            <p role="status" aria-live="polite" className={cn("text-sm", asking ? "" : "sr-only")}>
              {asking ? ASKING_STATUS : ""}
            </p>
            {askError ? <ErrorMessage>{askError}</ErrorMessage> : null}
          </form>

          {asked ? <AnswerView ref={answerHeading} question={asked.question} response={asked.response} /> : null}

          <hr aria-hidden="true" className="app-sep lg:mt-4" />
          <section aria-labelledby="ask-settings-heading" className="flex flex-col gap-2">
            <h2 id="ask-settings-heading" className="sr-only">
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
