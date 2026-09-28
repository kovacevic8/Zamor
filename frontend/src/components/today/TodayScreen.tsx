"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { SessionReview } from "@/components/session/SessionReview";
import { ErrorMessage } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { createSession, parseSession } from "@/lib/api/endpoints";
import type { ParseFailure, ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import { todayIso } from "@/components/auth/validation";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { LogComposer } from "./LogComposer";
import { RecentSessions } from "./RecentSessions";

export const PARSE_RETRY_MESSAGE =
  "We couldn't parse that right now. Your text is still here; please try again.";
export const PARSE_FAILURE_MESSAGE =
  "We couldn't structure that. Your text is still here; try adding a little more detail (what you did, for how long) and parse again.";

type Stage =
  | { kind: "compose" }
  | { kind: "review"; draft: ParsedSession; parseRunId: string; text: string };

type ParseProblem = { message: string; details?: string[] };

/** Builds the line appended to the athlete's text when a clarification option is tapped. */
export function clarificationLine(question: string, answer: string): string {
  return `Clarification - ${question} ${answer}`;
}

/** The primary screen: compose (text + mic + Parse) and, on the same route, the review of the draft. */
export function TodayScreen() {
  const router = useRouter();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [text, setText] = useState("");
  const [sessionDate, setSessionDate] = useState(() => todayIso());
  const [stage, setStage] = useState<Stage>({ kind: "compose" });
  const [parsing, setParsing] = useState(false);
  const [problem, setProblem] = useState<ParseProblem | null>(null);
  const [clarificationAnswer, setClarificationAnswer] = useState<string | null>(null);
  const [reparsing, setReparsing] = useState(false);
  const [reparseError, setReparseError] = useState<string | null>(null);

  function describeFailure(failure: ParseFailure | null | undefined): ParseProblem {
    return { message: PARSE_FAILURE_MESSAGE, details: failure?.errors };
  }

  async function runParse(textToParse: string): Promise<Stage | null> {
    const response = await parseSession({
      text: textToParse,
      session_date: sessionDate.length > 0 ? sessionDate : null,
    });
    if (response.status !== "success" || !response.draft) {
      throw describeFailure(response.failure);
    }
    return {
      kind: "review",
      draft: response.draft,
      parseRunId: response.parse_run_id,
      text: textToParse,
    };
  }

  function problemFrom(error: unknown): ParseProblem {
    if (isApiError(error)) {
      if (error.code === "parser_unavailable") return { message: error.message };
      return { message: PARSE_RETRY_MESSAGE };
    }
    if (error && typeof error === "object" && "message" in error && typeof error.message === "string") {
      return error as ParseProblem;
    }
    return { message: PARSE_RETRY_MESSAGE };
  }

  async function handleParse() {
    setParsing(true);
    setProblem(null);
    try {
      const next = await runParse(text.trim());
      if (next) {
        setClarificationAnswer(null);
        setReparseError(null);
        setStage(next);
      }
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setProblem(problemFrom(error));
    } finally {
      setParsing(false);
    }
  }

  async function handleClarify(answer: string) {
    if (stage.kind !== "review" || !stage.draft.clarification) return;
    const nextText = `${stage.text}\n${clarificationLine(stage.draft.clarification.question, answer)}`;
    setClarificationAnswer(answer);
    setReparseError(null);
    setReparsing(true);
    setText(nextText);
    try {
      const next = await runParse(nextText);
      if (next) setStage(next);
    } catch (error) {
      if (!redirectIfUnauthorized(error)) setReparseError(problemFrom(error).message);
    } finally {
      setReparsing(false);
    }
  }

  async function handleSave(request: SessionCreateRequest) {
    try {
      const saved = await createSession(request);
      router.push(`/sessions/${saved.id}`);
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      throw error;
    }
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
      />
    );
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="mb-1 text-2xl font-bold tracking-tight">What did you do today?</h1>
        <p className="mb-4 text-sm text-muted">
          Describe your training in your own words. You&rsquo;ll review what we understood
          before anything is saved.
        </p>
        <LogComposer
          text={text}
          onTextChange={setText}
          sessionDate={sessionDate}
          onSessionDateChange={setSessionDate}
          parsing={parsing}
          error={
            problem ? (
              <ErrorMessage>
                <p>{problem.message}</p>
                {problem.details && problem.details.length > 0 ? (
                  <details className="mt-2">
                    <summary className="cursor-pointer text-xs font-semibold">Details</summary>
                    <ul className="mt-1 list-disc pl-4 text-xs">
                      {problem.details.map((detail) => (
                        <li key={detail}>{detail}</li>
                      ))}
                    </ul>
                  </details>
                ) : null}
              </ErrorMessage>
            ) : undefined
          }
          onParse={() => void handleParse()}
        />
      </div>
      <RecentSessions />
    </div>
  );
}
