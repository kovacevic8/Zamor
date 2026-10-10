"use client";

import { useEffect, useRef, useState } from "react";
import { Button, ConfidenceBadge, ErrorMessage, PAGE_TITLE_CLASS, SourceBadge } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import type { ParsedSession, SessionCreateRequest } from "@/lib/api/types";
import { INTENSITY_LABELS, labelFor } from "@/lib/labels";
import { useKbActivities } from "@/lib/load/hooks";
import {
  activityToForm,
  buildParsedSession,
  fieldForAssumption,
  formToActivity,
  hasErrors,
  sessionToForm,
  summarizeActivityForm,
  validateActivityForm,
  validateSessionForm,
  type ActivityForm,
  type ActivityFormErrors,
  type SessionForm,
  type SessionFormErrors,
} from "@/lib/session/activityForm";
import { ActivityCard } from "./ActivityCard";
import { ActivityFields, MORE_FIELD_SET, activityFieldId } from "./ActivityFields";
import { ClarificationCard } from "./ClarificationCard";
import { KbChips } from "./KbChips";
import { SessionFields } from "./SessionFields";

export const REVIEW_FIX_MESSAGE = "Some fields need a second look before saving.";
export const SAVE_FAILED_MESSAGE = "Couldn't save the session. Please try again.";
export const DECODE_TITLE = "Decode session";
export const ADD_TO_BODY_LOAD = "Add to my body load";
export const EDIT_DETAILS_LABEL = "Edit details";
/** Activities the parser was sure about start with their fields folded away. */
export const SURE_CONFIDENCE = 0.8;

/**
 * Whether an activity's fields start open: anything the parser flagged (an assumption, a low
 * confidence, no knowledge-base match) is shown for checking; confident matches start folded.
 */
export function startsExpanded(form: ActivityForm): boolean {
  return form.assumptions.length > 0 || form.confidence < SURE_CONFIDENCE || form.canonical_id === null;
}

/**
 * One activity of the draft with a client-side key that survives removals, so React keeps each
 * card's internal state (e.g. the "More" disclosure) with the activity it belongs to.
 */
type DraftActivity = { key: string; form: ActivityForm; expanded: boolean };

let draftKeyCounter = 0;

function nextDraftKey(): string {
  draftKeyCounter += 1;
  return `draft-activity-${String(draftKeyCounter)}`;
}

function toDraftActivities(draft: ParsedSession): DraftActivity[] {
  return draft.activities.map((activity) => {
    const form = activityToForm(activity);
    return { key: nextDraftKey(), form, expanded: startsExpanded(form) };
  });
}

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
 * "Decode session" (docs/DESIGN.md section 7): the athlete's text, one card per activity with
 * its quantities, the knowledge base's movement and body-part chips (or "Not recognised yet"
 * with the picker), the parser's assumptions as "Tap to change" buttons, its one clarification
 * question, and every field editable. Nothing is saved until "Add to my body load".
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
  const [activities, setActivities] = useState<DraftActivity[]>(() => toDraftActivities(draft));
  const [activityErrors, setActivityErrors] = useState<ActivityFormErrors[]>([]);
  const [clarificationSkipped, setClarificationSkipped] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [focusRequest, setFocusRequest] = useState(0);
  const [focusField, setFocusField] = useState<{ id: string; more: boolean } | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  // One `GET /kb/activities` for the whole screen: every card's chips read from it.
  const kb = useKbActivities();

  // After a failed validation, move focus to the first invalid field so it is announced.
  useEffect(() => {
    if (focusRequest === 0) return;
    containerRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [focusRequest]);

  // After "Tap to change", focus the field the assumption is about (opening "More" if it lives there).
  useEffect(() => {
    if (!focusField) return;
    const element = document.getElementById(focusField.id);
    if (!element) return;
    if (focusField.more) element.closest("details")?.setAttribute("open", "");
    // The intensity chips are a group: focus its first option.
    const target = element.getAttribute("role") === "group" ? element.querySelector<HTMLElement>("button") : element;
    target?.focus();
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setFocusField(null);
  }, [focusField]);

  function updateActivity(index: number, patch: Partial<ActivityForm>) {
    setActivities((current) =>
      current.map((activity, i) =>
        i === index ? { ...activity, form: { ...activity.form, ...patch } } : activity,
      ),
    );
  }

  function setExpanded(index: number, expanded: boolean) {
    setActivities((current) =>
      current.map((activity, i) => (i === index ? { ...activity, expanded } : activity)),
    );
  }

  /** "Tap to change": opens the card's fields and moves focus to the field the assumption is about. */
  function handleAssumptionTap(index: number, assumption: string) {
    setExpanded(index, true);
    const field = fieldForAssumption(assumption);
    const idPrefix = `review-activity-${String(index)}`;
    setFocusField({ id: activityFieldId(idPrefix, field), more: MORE_FIELD_SET.has(field) });
  }

  function removeActivity(index: number) {
    setActivities((current) => current.filter((_, i) => i !== index));
    setActivityErrors((current) => current.filter((_, i) => i !== index));
  }

  async function handleSave() {
    const nextSessionErrors = validateSessionForm(sessionForm);
    const nextActivityErrors = activities.map((activity) => validateActivityForm(activity.form));
    setSessionErrors(nextSessionErrors);
    setActivityErrors(nextActivityErrors);
    if (hasErrors(nextSessionErrors) || nextActivityErrors.some(hasErrors)) {
      setSaveError(REVIEW_FIX_MESSAGE);
      setFocusRequest((n) => n + 1);
      return;
    }

    const session = buildParsedSession(
      sessionForm,
      activities.map((activity) => formToActivity(activity.form)),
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
        <h1 className={`mt-1 ${PAGE_TITLE_CLASS}`}>{DECODE_TITLE}</h1>
        <figure className="mt-3">
          <figcaption className="sr-only">What you wrote</figcaption>
          <blockquote
            className="rounded-card rounded-bl-md bg-primary px-4 py-3 text-sm leading-relaxed break-words whitespace-pre-wrap text-primary-foreground"
            data-testid="decode-bubble"
          >
            {text}
          </blockquote>
        </figure>
        <p aria-hidden="true" className="mt-3 text-xs font-semibold tracking-wide text-muted uppercase">
          Activity &rarr; Movements &rarr; Body parts &rarr; Load
        </p>
        <p className="mt-2 text-sm text-muted">
          Here is what we understood. Everything is editable; nothing is saved until you tap
          &ldquo;{ADD_TO_BODY_LOAD}&rdquo;.
        </p>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <span>Overall parse:</span>
          <ConfidenceBadge value={draft.overall_confidence} />
          {/* Every Phase 1 session is what the athlete reported (docs/API.md, POST /sessions). */}
          <SourceBadge source="reported" />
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
        <h2 id="review-session-heading" className="text-lg font-bold">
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
        <h2 id="review-activities-heading" className="text-lg font-bold">
          Activities
        </h2>
        <ol className="flex flex-col gap-3">
          {activities.map(({ key, form, expanded }, index) => {
            const hasFieldErrors = hasErrors(activityErrors[index] ?? {});
            const intensity = form.intensity === "" ? undefined : labelFor(INTENSITY_LABELS, form.intensity);
            return (
              <ActivityCard
                key={key}
                index={index}
                title={form.name_raw.trim().length > 0 ? form.name_raw : `Activity ${String(index + 1)}`}
                summary={summarizeActivityForm(form, intensity)}
                confidence={form.confidence}
                source={form.source}
                assumptions={form.assumptions}
                onAssumptionTap={(assumption) => handleAssumptionTap(index, assumption)}
                chips={
                  <KbChips
                    canonicalId={form.canonical_id}
                    nameRaw={form.name_raw}
                    kb={kb}
                    onPick={(choice) => updateActivity(index, { canonical_id: choice.id })}
                  />
                }
                actions={
                  activities.length > 1 ? (
                    <Button variant="ghost" className="px-2 text-sm" onClick={() => removeActivity(index)}>
                      Remove activity
                    </Button>
                  ) : null
                }
              >
                <details
                  open={expanded || hasFieldErrors}
                  onToggle={(event) => setExpanded(index, event.currentTarget.open)}
                  className="group rounded-chip border border-border"
                  data-testid="activity-details"
                >
                  <summary className="flex min-h-11 cursor-pointer items-center px-3 text-sm font-semibold text-primary">
                    {EDIT_DETAILS_LABEL}
                  </summary>
                  <div className="px-3 pb-3">
                    <ActivityFields
                      idPrefix={`review-activity-${String(index)}`}
                      form={form}
                      errors={activityErrors[index] ?? {}}
                      onChange={(patch) => updateActivity(index, patch)}
                    />
                  </div>
                </details>
              </ActivityCard>
            );
          })}
        </ol>
      </section>

      {saveError ? <ErrorMessage>{saveError}</ErrorMessage> : null}

      <Button fullWidth loading={saving} onClick={handleSave}>
        {ADD_TO_BODY_LOAD}
      </Button>
    </div>
  );
}
