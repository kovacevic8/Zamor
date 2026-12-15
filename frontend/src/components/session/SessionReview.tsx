"use client";

import { useEffect, useRef, useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, PAGE_TITLE_CLASS, SourceBadge, focusChoiceGroup } from "@/components/ui";
import { usePageReview } from "@/components/log/LogDockProvider";
import { SessionBasisNote } from "./SessionBasisNote";
import { isApiError } from "@/lib/api/client";
import type { ParsedSession, SessionCreateRequest, SessionExtras } from "@/lib/api/types";
import { INTENSITY_LABELS, humanize, labelFor } from "@/lib/labels";
import { useKbActivities } from "@/lib/load/hooks";
import { ALREADY_SAVED_MESSAGE, isAlreadySaved } from "@/lib/session/alreadySaved";
import { describePhrasesNotSaved, rememberPhrases, useRememberPhrase, type PhraseNotSaved } from "@/lib/phase3/hooks";
import type { ParsePath } from "@/lib/phase3/types";
import {
  activityToForm,
  buildActivityDistances,
  buildParsedSession,
  fieldForAssumption,
  formStartTime,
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
import { ActivityEffort, effortMissingMessage, effortNumber, needsEffort, rateMissingLabel, sessionEffortForAllLabel } from "./ActivityEffort";
import { ActivityFields, MORE_FIELD_SET, activityFieldId } from "./ActivityFields";
import { ClarificationCard } from "./ClarificationCard";
import { KbChips, kbEntry } from "./KbChips";
import { RememberPhraseToggle } from "./RememberPhraseToggle";
import { SessionFields } from "./SessionFields";
import {
  MatchesEditor,
  draftsToMatchDetails,
  draftsToMatches,
  toMatchDrafts,
  validateMatchDrafts,
  type MatchDraft,
} from "@/components/tennis/MatchesEditor";
import { WeatherFields } from "@/components/tennis/WeatherFields";
import { CONDITIONS_HEADING } from "@/lib/tennis/copy";
import { buildExtras, weatherChips, weatherOf, type Weather } from "@/lib/tennis/weather";

export const REVIEW_FIX_MESSAGE = "Some fields need a second look before saving.";
export const SAVE_FAILED_MESSAGE = "Couldn't save the session. Please try again.";
export const EDIT_CONDITIONS_LABEL = "Edit conditions";
export const DECODE_TITLE = "Decode session";
/** The label over the athlete's own text (it was the figure's screen-reader caption before the open layout). */
export const WHAT_YOU_WROTE_LABEL = "What you wrote";
/** The lead of the draft and the promise beside the save button: the two halves of the line the review always carried. */
export const UNDERSTOOD_LABEL = "What Zamor understood";
export const NOTHING_SAVED_YET = "Nothing is saved until you confirm";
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
  /**
   * Inside the log dock's panel (docs/DESIGN.md section 16.17): one column that scrolls in the
   * panel, the title as an `h2` (the screen behind keeps its own `h1`), the save button at the
   * bottom of the panel, and the tab bar stays.
   */
  embedded?: boolean;
  /**
   * Prefix of every element id in the review. The dock passes its own while a screen is itself
   * a review (building or accepting a plan), so no id is on the page twice.
   */
  idPrefix?: string;
};

/** The default prefix of the review's element ids (`review-session-sport`, `review-activity-0-rpe`, ...). */
export const REVIEW_ID_PREFIX = "review";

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
  embedded = false,
  idPrefix = REVIEW_ID_PREFIX,
}: SessionReviewProps) {
  const isLog = variant === undefined;
  // A plan is what is intended, so it is not asked how hard it was; a log and an accepted plan are.
  const asksEffort = variant?.kind !== "plan";
  // Building or accepting a plan is a full-page review: the log dock's launcher steps back.
  usePageReview(!isLog);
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

  // What the draft rests on, from the fields as they stand now (it changes as they are filled in).
  const basisInput = {
    duration_min: sessionForm.duration_min.trim() === "" ? null : Number(sessionForm.duration_min),
    session_rpe: sessionForm.session_rpe.trim() === "" ? null : Number(sessionForm.session_rpe),
    source: "reported" as const,
    activities: activities.map((activity) => ({ canonical_id: activity.form.canonical_id, assumptions: activity.form.assumptions })),
  };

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
    setFocusField({ id: activityFieldId(activityIdPrefix(index), field), more: MORE_FIELD_SET.has(field) });
  }

  /** Element ids of one activity's fields, and of its effort rating group. */
  function activityIdPrefix(index: number): string {
    return `${idPrefix}-activity-${String(index)}`;
  }
  function effortIdPrefix(index: number): string {
    return `${activityIdPrefix(index)}-effort`;
  }

  // Effort is asked for, never forced: what is missing is said once above Save.
  const withoutEffort = asksEffort ? activities.flatMap((activity, index) => (needsEffort(activity.form) ? [index] : [])) : [];
  const sessionEffort = effortNumber(sessionForm.session_rpe);
  const withoutRating = asksEffort ? activities.filter((activity) => activity.form.rpe.trim() === "").length : 0;

  /** "Use N for all": the session's effort rating goes into the activities that have none; the others stay. */
  function fillMissingEffort(value: number) {
    setActivities((current) =>
      current.map((activity) => (activity.form.rpe.trim() === "" ? { ...activity, form: { ...activity.form, rpe: String(value) } } : activity)),
    );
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
    // Entered by hand, beside `session` and never inside it (docs/API.md `POST /sessions`). Only
    // a logged session carries them: a plan and an accepted plan are saved through other bodies.
    if (isLog) {
      const startTime = formStartTime(sessionForm);
      if (startTime) request.start_time = startTime;
      const distances = buildActivityDistances(activities.map((activity) => activity.form));
      if (distances) request.activity_distances = distances;
      const matchDetails = draftsToMatchDetails(checkedMatches.drafts);
      if (matchDetails) request.match_details = matchDetails;
    }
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
    <div ref={containerRef} className={isLog && !embedded ? "app-wide app-wgrid app-decode" : "flex flex-col gap-5"} data-decode={isLog && !embedded ? "" : undefined} data-review-embedded={embedded ? "" : undefined}>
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
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <SessionBasisNote session={basisInput} />
            <SourceBadge source="reported" />
          </div>
        </div>
      ) : (
      <div className="flex flex-col gap-3.5 lg:gap-5">
        {/* One way back, in mint (handoff app-log / web-log). */}
        <button type="button" onClick={onBack} className="-mt-1 -ml-1.5 inline-flex min-h-11 items-center gap-1 self-start rounded-full pr-3 text-[var(--app-link)]">
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M15 6l-6 6 6 6" />
          </svg>
          <span>Back to text</span>
        </button>
        {/* In the dock the screen behind keeps its own h1. */}
        {embedded ? (
          <h2 className="text-[28px] leading-8 font-medium tracking-[-.03em]">{DECODE_TITLE}</h2>
        ) : (
          <h1 className={PAGE_TITLE_CLASS}>{DECODE_TITLE}</h1>
        )}
        {/* What was written, as large quoted text under its label (the handoff's "You said"; the app's own words for it are "What you wrote"). */}
        <figure className="flex flex-col gap-1.5 lg:mt-3 lg:gap-2.5">
          <figcaption className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{WHAT_YOU_WROTE_LABEL}</figcaption>
          <blockquote className="app-said break-words whitespace-pre-wrap" data-testid="decode-bubble">
            {text}
          </blockquote>
        </figure>
        {path && PARSE_PATH_MESSAGES[path] ? (
          <p className="app-pill app-pill-mint self-start" data-testid="parse-path">
            {PARSE_PATH_MESSAGES[path]}
          </p>
        ) : null}
        {/* What the draft rests on, in facts (2026-12-02), instead of an "Overall parse" confidence word. */}
        <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
          <SessionBasisNote session={basisInput} />
          {/* Every Phase 1 session is what the athlete reported (docs/API.md, POST /sessions). */}
          <SourceBadge source="reported" />
        </div>
      </div>
      )}

      <div className={isLog && !embedded ? "app-decode-main" : "flex flex-col gap-5"}>
      {isLog ? <hr aria-hidden="true" className={embedded ? "app-sep" : "app-sep lg:hidden"} /> : null}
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

      <section aria-labelledby={`${idPrefix}-session-heading`} className="flex flex-col gap-3 lg:gap-5">
        {/* The lead of the draft ("Here is what we understood"); the heading names the section for assistive technology. */}
        {isLog ? <p className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">{UNDERSTOOD_LABEL}</p> : null}
        <h2 id={`${idPrefix}-session-heading`} className={isLog ? "sr-only" : "text-lg font-bold"}>
          Session
        </h2>
        <SessionFields
          idPrefix={`${idPrefix}-session`}
          fields={variant?.kind === "plan" ? "plan" : "all"}
          startTime={isLog}
          form={sessionForm}
          errors={sessionErrors}
          onChange={(patch) => setSessionForm((current) => ({ ...current, ...patch }))}
        />
      </section>

      <section aria-labelledby={`${idPrefix}-activities-heading`} className="flex flex-col gap-3">
        <h2 id={`${idPrefix}-activities-heading`} className="text-lg font-bold">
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
                idPrefix={idPrefix === REVIEW_ID_PREFIX ? undefined : idPrefix}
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
                        id={`${activityIdPrefix(index)}-remember`}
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
                {asksEffort ? (
                  <ActivityEffort
                    idPrefix={effortIdPrefix(index)}
                    rpe={form.rpe}
                    // The rating is what counts from here on: a stated intensity word would outrank it in the estimate.
                    onChange={(value) => updateActivity(index, { rpe: String(value), intensity: "" })}
                    disabled={saving || savedWithFailures !== null}
                    className="mb-3"
                  />
                ) : null}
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
                      idPrefix={activityIdPrefix(index)}
                      distance={isLog}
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
          idPrefix={`${idPrefix}-match`}
          drafts={matchDrafts}
          onChange={setMatchDrafts}
          sessionSurface={sessionForm.surface === "" ? null : sessionForm.surface}
          disabled={saving || savedWithFailures !== null}
        />
      ) : null}

      {/* Optional context, folded away unless the parser heard some, so logging stays quick. */}
      {isLog ? (
      <section aria-labelledby={`${idPrefix}-conditions-heading`} className="rounded-card bg-surface shadow-card">
        {/* The heading sits outside <summary>, whose button role would hide its heading semantics. */}
        <h2 id={`${idPrefix}-conditions-heading`} className="px-4 pt-3 text-lg font-bold">
          {CONDITIONS_HEADING}
        </h2>
        <details open={weatherInitiallyOpen} className="group" data-testid="review-conditions">
          <summary className="flex min-h-11 cursor-pointer items-center justify-between gap-2 px-4 py-2">
            <span className="text-sm font-semibold text-primary">{EDIT_CONDITIONS_LABEL}</span>
            <span className="text-sm text-muted">{weatherSummary.length > 0 ? weatherSummary.join(" · ") : "Optional"}</span>
          </summary>
          <div className="flex flex-col gap-3 px-4 pb-4">
            <WeatherFields
              idPrefix={`${idPrefix}-weather`}
              value={weather}
              onChange={setWeather}
              disabled={saving || savedWithFailures !== null}
            />
          </div>
        </details>
      </section>
      ) : null}

      {savedWithFailures === null && (withoutEffort.length > 0 || (sessionEffort !== null && withoutRating > 0)) ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm" data-testid="effort-missing">
          {withoutEffort.length > 0 ? (
            <>
              <p className="text-muted">{effortMissingMessage(withoutEffort.length, sessionEffort !== null)}</p>
              <Button variant="ghost" className="px-2 text-sm" disabled={saving} onClick={() => focusChoiceGroup(effortIdPrefix(withoutEffort[0] ?? 0))}>
                {rateMissingLabel(withoutEffort.length)}
              </Button>
            </>
          ) : null}
          {sessionEffort !== null && withoutRating > 0 ? (
            <Button variant="secondary" className="px-3 text-sm" disabled={saving} onClick={() => fillMissingEffort(sessionEffort)}>
              {sessionEffortForAllLabel(sessionEffort)}
            </Button>
          ) : null}
        </div>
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
      ) : isLog ? (
        /* The save button stays in reach under the long draft (handoff app-log), with the promise beside it. */
        /* Phones: the button stays in reach under the long draft. From `lg`: the button and the promise side by side (handoff web-log). */
        <>
          <hr aria-hidden="true" className={embedded ? "hidden" : "app-sep hidden lg:block"} />
          <div className={embedded ? "app-dock-savebar" : "app-savebar"}>
            <p className="order-first text-center text-[13px] leading-[18px] text-muted lg:order-last lg:text-sm lg:leading-5">
              {NOTHING_SAVED_YET}
            </p>
            <Button fullWidth loading={saving} onClick={handleSave}>
              {ADD_TO_BODY_LOAD}
            </Button>
          </div>
        </>
      ) : (
        <Button fullWidth loading={saving} onClick={handleSave}>
          {variant.submitLabel}
        </Button>
      )}
      </div>
    </div>
  );
}
