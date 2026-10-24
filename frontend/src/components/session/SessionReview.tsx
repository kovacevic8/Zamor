"use client";

import { useEffect, useRef, useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Button, ConfidenceBadge, ErrorMessage, PAGE_TITLE_CLASS, SourceBadge } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import type { ParsedSession, SessionCreateRequest, SessionExtras } from "@/lib/api/types";
import { INTENSITY_LABELS, humanize, labelFor } from "@/lib/labels";
import { useKbActivities } from "@/lib/load/hooks";
import { ALREADY_SAVED_MESSAGE, isAlreadySaved } from "@/lib/session/alreadySaved";
import { describePhrasesNotSaved, rememberPhrases, useRememberPhrase, type PhraseNotSaved } from "@/lib/phase3/hooks";
import type { ParsePath } from "@/lib/phase3/types";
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
import { KbChips, kbEntry } from "./KbChips";
import { RememberPhraseToggle } from "./RememberPhraseToggle";
import { SessionFields } from "./SessionFields";
import {
  MatchesEditor,
  draftsToMatches,
  toMatchDrafts,
  validateMatchDrafts,
  type MatchDraft,
} from "@/components/tennis/MatchesEditor";
import { WeatherFields } from "@/components/tennis/WeatherFields";
import { CONDITIONS_HEADING, CONDITIONS_NOTE } from "@/lib/tennis/copy";
import { buildExtras, weatherChips, weatherOf, type Weather } from "@/lib/tennis/weather";

export const REVIEW_FIX_MESSAGE = "Some fields need a second look before saving.";
export const SAVE_FAILED_MESSAGE = "Couldn't save the session. Please try again.";
export const EDIT_CONDITIONS_LABEL = "Edit conditions";
export const DECODE_TITLE = "Decode session";
export const ADD_TO_BODY_LOAD = "Add to my body load";
export const EDIT_DETAILS_LABEL = "Edit details";
/** Activities the parser was sure about start with their fields folded away. */
export const SURE_CONFIDENCE = 0.8;
export const OPEN_SESSION_LABEL = "Open session";

/** What to say about how the draft was produced (`ParseResponse.path`); nothing for the model. */
export const PARSE_PATH_MESSAGES: Record<ParsePath, string | null> = {
  llm: null,
  vocabulary: "Matched from your saved phrases, no AI needed",
  repeat: "Copied from your last session",
};

/** The notice when the session saved but a "Remember this" phrase did not (non-blocking). */
export function phrasesFailedMessage(phrases: readonly string[]): string {
  const quoted = phrases.map((phrase) => `“${phrase}”`).join(", ");
  return phrases.length === 1
    ? `Session saved, but the phrase ${quoted} couldn't be saved for next time.`
    : `Session saved, but the phrases ${quoted} couldn't be saved for next time.`;
}

/**
 * The whole notice for phrases that were not saved: the generic sentence for ordinary failures,
 * and for a reserved phrase (`reserved_phrase`) the API's own message after "Session saved."
 */
export function phrasesNotSavedNotice(failures: readonly PhraseNotSaved[]): string {
  const text = describePhrasesNotSaved(failures, phrasesFailedMessage);
  return failures.some((failure) => !failure.message) ? text : `Session saved. ${text}`;
}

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
 * `originalCanonicalId` is the parser's match; when the athlete maps the activity to something
 * else, "Remember this" (`remember`, on by default) saves the phrase after the session.
 */
type DraftActivity = {
  key: string;
  form: ActivityForm;
  expanded: boolean;
  originalCanonicalId: string | null;
  remember: boolean;
};

/** Whether the athlete changed the match, so the "Remember this" toggle applies. */
export function isRemappable(activity: Pick<DraftActivity, "form" | "originalCanonicalId">): boolean {
  return (
    activity.form.canonical_id !== null &&
    activity.form.canonical_id !== activity.originalCanonicalId &&
    activity.form.name_raw.trim().length > 0
  );
}

let draftKeyCounter = 0;

function nextDraftKey(): string {
  draftKeyCounter += 1;
  return `draft-activity-${String(draftKeyCounter)}`;
}

function toDraftActivities(draft: ParsedSession): DraftActivity[] {
  return draft.activities.map((activity) => {
    const form = activityToForm(activity);
    return {
      key: nextDraftKey(),
      form,
      expanded: startsExpanded(form),
      originalCanonicalId: form.canonical_id,
      remember: true,
    };
  });
}

/**
 * Phase 5: the same review for a plan instead of a log. `plan` builds a planned session (no
 * date field, no notes: the plan's date and title live outside, and notes are never kept with a
 * plan); `accept` adjusts a plan before it goes into the athlete's own log. Both leave out the
 * parse-only parts (clarification, "Remember this", matches and conditions, which a plan does
 * not carry) and replace the "What you wrote" header with their own title and intro.
 */
export type ReviewVariant = {
  kind: "plan" | "accept";
  title: string;
  intro: string;
  submitLabel: string;
  backLabel: string;
};

type SessionReviewProps = {
  /** The parser's draft. Mount with `key={parseRunId}` so a new draft resets the edits. */
  draft: ParsedSession;
  /** The text that produced the draft; sent as `original_text`. */
  text: string;
  parseRunId: string | null;
  /** Clarification state lives in the parent so it survives the re-parse. */
  clarificationAnswer?: string | null;
  reparsing?: boolean;
  clarificationError?: string | null;
  onClarify: (answer: string) => void;
  onBack: () => void;
  /**
   * Performs `POST /sessions` and resolves to the saved session (its id); throw an `ApiError`
   * to show its message. The "Remember this" phrases are saved afterwards, then `onSaved` runs.
   * Resolving to void means nothing was saved (a 401 redirect): no phrases are saved either.
   */
  onSave: (request: SessionCreateRequest) => Promise<{ id: string } | void>;
  /** Called with the saved session's id once everything is done (usually navigates to it). */
  onSaved?: (sessionId: string) => void;
  /**
   * Hardening H1: `onSave` threw `409 parse_run_already_used` (this draft was saved by an earlier
   * request). The screen says so calmly; resolve to the stored session to carry on exactly as a
   * successful save does (phrases, then `onSaved`), or to void once you have navigated elsewhere.
   * Without it the 409 shows as a save error.
   */
  onAlreadySaved?: (request: SessionCreateRequest) => Promise<{ id: string } | void>;
  /** How the draft was produced (`ParseResponse.path`); a line under the text says so. */
  path?: ParsePath | null;
  /**
   * Phase 4: the parser's proposed matches and weather (`ParseResponse.extras`). The athlete
   * confirms or edits them here; the result is sent as `SessionCreateRequest.extras`.
   */
  extras?: SessionExtras | null;
  /** Phase 5: review a plan (build one, or adjust one before accepting) instead of a parsed log. */
  variant?: ReviewVariant;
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
  onSaved,
  onAlreadySaved,
  path = null,
  extras = null,
  variant,
}: SessionReviewProps) {
  const isLog = variant === undefined;
  // Phase 7: match logging is a tennis feature (`matches` capability); a match the parser
  // proposed is always shown so nothing it heard is dropped silently.
  const capabilities = useAthleteCapabilities();
  const [sessionForm, setSessionForm] = useState<SessionForm>(() => sessionToForm(draft));
  const [sessionErrors, setSessionErrors] = useState<SessionFormErrors>({});
  const [activities, setActivities] = useState<DraftActivity[]>(() => toDraftActivities(draft));
  const [activityErrors, setActivityErrors] = useState<ActivityFormErrors[]>([]);
  const [matchDrafts, setMatchDrafts] = useState<MatchDraft[]>(() => toMatchDrafts(extras?.matches));
  const [weather, setWeather] = useState<Weather>(() => weatherOf(extras));
  const [weatherInitiallyOpen] = useState(() => weatherChips(weatherOf(extras)).length > 0);
  const weatherSummary = weatherChips(weather);
  const [clarificationSkipped, setClarificationSkipped] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  /** Set when the API says this draft was already saved (a repeated save); nothing new is stored. */
  const [alreadySaved, setAlreadySaved] = useState<string | null>(null);
  /** Set when the session saved but some phrases did not: the screen stays with a notice. */
  const [savedWithFailures, setSavedWithFailures] = useState<{ id: string; phrases: PhraseNotSaved[] } | null>(null);
  const { rememberPhrase } = useRememberPhrase();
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

  function setRemember(index: number, remember: boolean) {
    setActivities((current) => current.map((activity, i) => (i === index ? { ...activity, remember } : activity)));
  }

  /** The name of a knowledge-base activity as the athlete saw it in the picker. */
  function activityName(canonicalId: string): string {
    return kbEntry(kb.data, canonicalId)?.name ?? humanize(canonicalId);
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
    const checkedMatches = validateMatchDrafts(matchDrafts);
    setSessionErrors(nextSessionErrors);
    setActivityErrors(nextActivityErrors);
    setMatchDrafts(checkedMatches.drafts);
    if (hasErrors(nextSessionErrors) || nextActivityErrors.some(hasErrors) || !checkedMatches.ok) {
      setSaveError(REVIEW_FIX_MESSAGE);
      setFocusRequest((n) => n + 1);
      return;
    }

    const session = buildParsedSession(
      variant?.kind === "plan" ? { ...sessionForm, notes: "" } : sessionForm,
      activities.map((activity) => formToActivity(activity.form)),
      draft.overall_confidence,
    );
    setSaving(true);
    setSaveError(null);
    const request: SessionCreateRequest = { session, original_text: text, parse_run_id: parseRunId };
    const confirmedExtras = buildExtras(draftsToMatches(checkedMatches.drafts), weather);
    if (confirmedExtras) request.extras = confirmedExtras;
    let saved: { id: string } | void;
    try {
      saved = await onSave(request);
    } catch (error) {
      if (!onAlreadySaved || !isAlreadySaved(error)) {
        setSaveError(isApiError(error) ? error.message : SAVE_FAILED_MESSAGE);
        setSaving(false);
        return;
      }
      // Already saved by an earlier request: nothing new was stored; open what was.
      setAlreadySaved(isApiError(error) && error.message ? error.message : ALREADY_SAVED_MESSAGE);
      try {
        saved = await onAlreadySaved(request);
      } catch {
        setSaving(false);
        return;
      }
      // Void: the parent has navigated away; stay busy so the draft can't be sent again.
      if (!saved) return;
    }
    // A void result means nothing was saved (e.g. a 401 that redirected to /login): no phrases.
    if (!saved) {
      setSaving(false);
      return;
    }
    // "Remember this": after the session is saved, never before; failures do not block it.
    const toRemember = activities
      .filter((activity) => isLog && activity.remember && isRemappable(activity))
      .map((activity) => ({ phrase: activity.form.name_raw.trim(), canonicalId: activity.form.canonical_id ?? "" }));
    const failed = toRemember.length > 0 ? await rememberPhrases(rememberPhrase, toRemember) : [];
    if (failed.length > 0) {
      setSavedWithFailures({ id: saved.id, phrases: failed });
      setSaving(false);
      return;
    }
    if (onSaved) {
      onSaved(saved.id);
      return;
    }
    setSaving(false);
  }

  const clarification = isLog ? (draft.clarification ?? null) : null;

  return (
    <div ref={containerRef} className="flex flex-col gap-5">
      {variant ? (
        <div>
          <Button variant="ghost" className="-ml-2 px-2" onClick={onBack}>
            <span aria-hidden="true">&larr;</span> {variant.backLabel}
          </Button>
          {/* Building a plan happens inside a screen that has its own h1; accepting replaces the screen. */}
          {variant.kind === "plan" ? (
            <h2 className={`mt-1 ${PAGE_TITLE_CLASS}`}>{variant.title}</h2>
          ) : (
            <h1 className={`mt-1 ${PAGE_TITLE_CLASS}`}>{variant.title}</h1>
          )}
          <p className="mt-2 text-sm text-muted">{variant.intro}</p>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <span>{variant.kind === "plan" ? "Overall parse:" : "Plan confidence:"}</span>
            <ConfidenceBadge value={draft.overall_confidence} />
            <SourceBadge source="reported" />
          </p>
        </div>
      ) : (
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
        {path && PARSE_PATH_MESSAGES[path] ? (
          <p className="mt-2 inline-flex min-h-7 items-center rounded-chip bg-primary-soft px-2 text-xs font-semibold" data-testid="parse-path">
            {PARSE_PATH_MESSAGES[path]}
          </p>
        ) : null}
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
      )}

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
          fields={variant?.kind === "plan" ? "plan" : "all"}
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
          {activities.map((activity, index) => {
            const { key, form, expanded, remember } = activity;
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
                  <div className="flex flex-col gap-2">
                    <KbChips
                      canonicalId={form.canonical_id}
                      nameRaw={form.name_raw}
                      kb={kb}
                      onPick={(choice) => updateActivity(index, { canonical_id: choice.id })}
                    />
                    {isLog && isRemappable(activity) && form.canonical_id ? (
                      <RememberPhraseToggle
                        id={`review-activity-${String(index)}-remember`}
                        phrase={form.name_raw.trim()}
                        activityName={activityName(form.canonical_id)}
                        checked={remember}
                        disabled={saving || savedWithFailures !== null}
                        onChange={(checked) => setRemember(index, checked)}
                      />
                    ) : null}
                  </div>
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

      {isLog && ((capabilities.matches && sessionForm.sport === "tennis") || matchDrafts.length > 0) ? (
        <MatchesEditor
          idPrefix="review-match"
          drafts={matchDrafts}
          onChange={setMatchDrafts}
          sessionSurface={sessionForm.surface === "" ? null : sessionForm.surface}
          disabled={saving || savedWithFailures !== null}
        />
      ) : null}

      {/* Optional context, folded away unless the parser heard some, so logging stays quick. */}
      {isLog ? (
      <section aria-labelledby="review-conditions-heading" className="rounded-card bg-surface shadow-card">
        {/* The heading sits outside <summary>, whose button role would hide its heading semantics. */}
        <h2 id="review-conditions-heading" className="px-4 pt-3 text-lg font-bold">
          {CONDITIONS_HEADING}
        </h2>
        <details open={weatherInitiallyOpen} className="group" data-testid="review-conditions">
          <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 px-4 py-2">
            <span className="text-sm font-semibold text-primary">{EDIT_CONDITIONS_LABEL}</span>
            <span className="text-sm text-muted">{weatherSummary.length > 0 ? weatherSummary.join(" · ") : "Optional"}</span>
          </summary>
          <div className="flex flex-col gap-3 px-4 pb-4">
            <p className="text-sm text-muted">{CONDITIONS_NOTE}</p>
            <WeatherFields
              idPrefix="review-weather"
              value={weather}
              onChange={setWeather}
              disabled={saving || savedWithFailures !== null}
            />
          </div>
        </details>
      </section>
      ) : null}

      {saveError ? <ErrorMessage>{saveError}</ErrorMessage> : null}
      {alreadySaved ? (
        <p role="status" className="rounded-card bg-primary-soft px-4 py-3 text-sm" data-testid="already-saved">
          {alreadySaved}
        </p>
      ) : null}

      {savedWithFailures ? (
        <>
          <p role="status" className="rounded-card bg-primary-soft px-4 py-3 text-sm" data-testid="phrases-failed">
            {phrasesNotSavedNotice(savedWithFailures.phrases)}
          </p>
          <Button fullWidth onClick={() => onSaved?.(savedWithFailures.id)}>
            {OPEN_SESSION_LABEL}
          </Button>
        </>
      ) : (
        <Button fullWidth loading={saving} onClick={handleSave}>
          {variant ? variant.submitLabel : ADD_TO_BODY_LOAD}
        </Button>
      )}
    </div>
  );
}
