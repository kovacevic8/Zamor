"use client";

import { useEffect, useRef, useState } from "react";
import { Button, ConfidenceBadge, ErrorMessage } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import type { ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import {
  activityToForm,
  buildParsedSession,
  formToActivity,
  hasErrors,
  sessionToForm,
  validateActivityForm,
  validateSessionForm,
  type ActivityForm,
  type ActivityFormErrors,
  type SessionForm,
  type SessionFormErrors,
} from "@/lib/session/activityForm";
import { ActivityCard } from "./ActivityCard";
import { ActivityFields } from "./ActivityFields";
import { ClarificationCard } from "./ClarificationCard";
import { SessionFields } from "./SessionFields";

export const REVIEW_FIX_MESSAGE = "Some fields need a second look before saving.";
export const SAVE_FAILED_MESSAGE = "Couldn't save the session. Please try again.";

type SessionReviewProps = {
  /** The parser's draft. Mount with `key={parseRunId}` so a new draft resets the edits. */
  draft: ParsedSession;
  /** The text that produced the draft; sent as `original_text`. */
  text: string;
  parseRunId: string;
  /** Clarification state lives in the parent so it survives the re-parse. */
  clarificationAnswer?: string | null;
  reparsing?: boolean;
  clarificationError?: string | null;
  onClarify: (answer: string) => void;
  onBack: () => void;
  /** Performs `POST /sessions`; throw an `ApiError` to show its message. */
  onSave: (request: SessionCreateRequest) => Promise<void>;
};

/**
 * "Session Review": everything the parser understood, all of it editable, plus its one
 * clarification question. Nothing is saved until "Save session".
 */
export function SessionReview({
  draft,
  text,
  parseRunId,
  clarificationAnswer = null,
  reparsing = false,
  clarificationError = null,
  onClarify,
  onBack,
  onSave,
}: SessionReviewProps) {
  const [sessionForm, setSessionForm] = useState<SessionForm>(() => sessionToForm(draft));
  const [sessionErrors, setSessionErrors] = useState<SessionFormErrors>({});
  const [activities, setActivities] = useState<ActivityForm[]>(() =>
    draft.activities.map(activityToForm),
  );
  const [activityErrors, setActivityErrors] = useState<ActivityFormErrors[]>([]);
  const [clarificationSkipped, setClarificationSkipped] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [focusRequest, setFocusRequest] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);

  // After a failed validation, move focus to the first invalid field so it is announced.
  useEffect(() => {
    if (focusRequest === 0) return;
    containerRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [focusRequest]);

  function updateActivity(index: number, patch: Partial<ActivityForm>) {
    setActivities((current) =>
      current.map((activity, i) => (i === index ? { ...activity, ...patch } : activity)),
    );
  }

  function removeActivity(index: number) {
    setActivities((current) => current.filter((_, i) => i !== index));
    setActivityErrors((current) => current.filter((_, i) => i !== index));
  }

  async function handleSave() {
    const nextSessionErrors = validateSessionForm(sessionForm);
    const nextActivityErrors = activities.map(validateActivityForm);
    setSessionErrors(nextSessionErrors);
    setActivityErrors(nextActivityErrors);
    if (hasErrors(nextSessionErrors) || nextActivityErrors.some(hasErrors)) {
      setSaveError(REVIEW_FIX_MESSAGE);
      setFocusRequest((n) => n + 1);
      return;
    }

    const session = buildParsedSession(
      sessionForm,
      activities.map(formToActivity),
      draft.overall_confidence,
    );
    setSaving(true);
    setSaveError(null);
    try {
      await onSave({ session, original_text: text, parse_run_id: parseRunId });
    } catch (error) {
      setSaveError(isApiError(error) ? error.message : SAVE_FAILED_MESSAGE);
      setSaving(false);
    }
  }

  const clarification = draft.clarification ?? null;

  return (
    <div ref={containerRef} className="flex flex-col gap-5">
      <div>
        <Button variant="ghost" className="-ml-2 px-2" onClick={onBack}>
          <span aria-hidden="true">&larr;</span> Back to text
        </Button>
        <h1 className="mt-1 text-2xl font-bold tracking-tight">Review your session</h1>
        <p className="mt-1 text-sm text-muted">
          Here is what we understood. Everything is editable; nothing is saved until you tap
          &ldquo;Save session&rdquo;.
        </p>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span>Overall parse:</span>
          <ConfidenceBadge value={draft.overall_confidence} />
        </p>
      </div>

      {clarification && !clarificationSkipped ? (
        <ClarificationCard
          clarification={clarification}
          selected={clarificationAnswer}
          reparsing={reparsing}
          error={clarificationError}
          onAnswer={onClarify}
          onSkip={() => setClarificationSkipped(true)}
        />
      ) : null}

      <section aria-labelledby="review-session-heading" className="flex flex-col gap-3">
        <h2 id="review-session-heading" className="text-lg font-semibold">
          Session
        </h2>
        <SessionFields
          idPrefix="review-session"
          form={sessionForm}
          errors={sessionErrors}
          onChange={(patch) => setSessionForm((current) => ({ ...current, ...patch }))}
        />
      </section>

      <section aria-labelledby="review-activities-heading" className="flex flex-col gap-3">
        <h2 id="review-activities-heading" className="text-lg font-semibold">
          Activities
        </h2>
        <ol className="flex flex-col gap-3">
          {activities.map((activity, index) => (
            <ActivityCard
              key={index}
              index={index}
              confidence={activity.confidence}
              source={activity.source}
              assumptions={activity.assumptions}
              actions={
                activities.length > 1 ? (
                  <Button variant="ghost" className="px-2 text-sm" onClick={() => removeActivity(index)}>
                    Remove activity
                  </Button>
                ) : null
              }
            >
              <ActivityFields
                idPrefix={`review-activity-${String(index)}`}
                form={activity}
                errors={activityErrors[index] ?? {}}
                onChange={(patch) => updateActivity(index, patch)}
              />
            </ActivityCard>
          ))}
        </ol>
      </section>

      {saveError ? <ErrorMessage>{saveError}</ErrorMessage> : null}

      <Button fullWidth loading={saving} onClick={handleSave}>
        Save session
      </Button>
    </div>
  );
}
