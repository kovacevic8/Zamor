"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import {
  Button,
  Card,
  EmptyState,
  ErrorMessage,
  SourceBadge,
  Spinner,
  focusChoiceGroup,
} from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { deleteSession, getSession, patchActivity, patchSession } from "@/lib/api/endpoints";
import type { SessionDetail } from "@/lib/api/types";
import { formatActivityCount, formatDate, formatDuration } from "@/lib/format";
import { SPORT_LABELS, SURFACE_LABELS, humanize, labelFor } from "@/lib/labels";
import { useKbActivities, useSessionLoad } from "@/lib/load/hooks";
import { describePhrasesNotSaved, rememberPhrases, useRememberPhrase, type PhraseNotSaved } from "@/lib/phase3/hooks";
import {
  activityDiff,
  activityToForm,
  formDistanceM,
  formToActivity,
  hasErrors,
  sessionDiff,
  sessionToForm,
  validateActivityForm,
  validateSessionForm,
  type ActivityForm,
  type ActivityFormErrors,
  type SessionForm,
  type SessionFormErrors,
} from "@/lib/session/activityForm";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { ActivityCard } from "./ActivityCard";
import { ADD_EFFORT_LABEL, ActivityEffort } from "./ActivityEffort";
import { ActivityFields } from "./ActivityFields";
import { ActivitySummary } from "./ActivitySummary";
import { CorrectionsList } from "./CorrectionsList";
import { DifferentialEffort } from "./DifferentialEffort";
import { KbChips, kbEntry } from "./KbChips";
import { RememberPhraseToggle } from "./RememberPhraseToggle";
import { SessionFields } from "./SessionFields";
import { SessionBasisNote } from "./SessionBasisNote";
import { SessionContext } from "./SessionContext";
import { SessionLoadCard } from "./SessionLoadCard";
import { SessionPlanComparison } from "@/components/planning/PlannedVsActualCard";
import { MatchesCard } from "@/components/tennis/MatchesCard";
import { WeatherCard } from "@/components/tennis/WeatherCard";
import { weatherOf } from "@/lib/tennis/weather";
import { formatMatchCount } from "@/lib/tennis/brief";
import { START_TIME_LABEL, describeRatingDelay, startTimeToInput } from "@/lib/session/context";

type LoadState =
  | { status: "loading" }
  | { status: "not_found" }
  | { status: "error"; message: string }
  | { status: "ready"; session: SessionDetail };

export const NO_CHANGES_MESSAGE = "Nothing changed, so nothing was saved.";
export const FIELDS_NEED_A_LOOK_MESSAGE = "Some fields need a second look before saving.";

export const EFFORT_SAVE_FAILED_MESSAGE = "Couldn't save the effort rating. Please try again.";

function effortIdPrefix(position: number): string {
  return `detail-activity-${String(position)}-effort`;
}

function savedNotice(subject: "Changes" | "Session", added: number): string {
  return added === 1
    ? `${subject} saved. 1 correction recorded.`
    : `${subject} saved. ${String(added)} corrections recorded.`;
}

function genericPhrasesNotSaved(phrases: readonly string[]): string {
  const quoted = phrases.map((phrase) => `“${phrase}”`).join(", ");
  return phrases.length === 1
    ? `The phrase ${quoted} couldn't be saved for next time.`
    : `The phrases ${quoted} couldn't be saved for next time.`;
}

/**
 * Appended to the saved notice when a "Remember this" phrase could not be saved (non-blocking):
 * the generic sentence, or the API's own message for a reserved phrase (`reserved_phrase`).
 */
export function phrasesNotSavedSuffix(failures: readonly PhraseNotSaved[]): string {
  if (failures.length === 0) return "";
  return ` ${describePhrasesNotSaved(failures, genericPhrasesNotSaved)}`;
}

/**
 * A saved session: header, the estimated load card, the session fields with "Edit session"
 * (`PATCH /sessions/{id}`), original text, activities with per-card edit, corrections, delete.
 */
export function SessionDetailScreen({ id }: { id: string }) {
  const router = useRouter();
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const capabilities = useAthleteCapabilities();
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const estimate = useSessionLoad(id);
  const reloadEstimate = estimate.reload;
  // The estimate's view of each activity (AI policy): an unmatched activity that was estimated
  // by AI is not "not recognised". Empty until the estimate has loaded, and with the policy off.
  const estimateStateByPosition = new Map((estimate.data?.activities ?? []).map((row) => [row.position, row.estimate_state] as const));
  const aiEstimatedCount = [...estimateStateByPosition.values()].filter((value) => value === "ai_estimated").length;
  const [editing, setEditing] = useState<Record<number, ActivityForm>>({});
  /** "Remember this" per edited activity (on unless switched off); applies when the match changed. */
  const [remember, setRemember] = useState<Record<number, boolean>>({});
  const [errors, setErrors] = useState<Record<number, ActivityFormErrors>>({});
  // One `GET /kb/activities` for the screen: the chips of every card and the picker read from it.
  const kb = useKbActivities();
  const { rememberPhrase } = useRememberPhrase();
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sessionForm, setSessionForm] = useState<SessionForm | null>(null);
  const [sessionErrors, setSessionErrors] = useState<SessionFormErrors>({});
  const [savingSession, setSavingSession] = useState(false);
  const [sessionSaveError, setSessionSaveError] = useState<string | null>(null);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  /** "Add effort": the position of the activity whose rating group is open, if any. */
  const [effortFor, setEffortFor] = useState<number | null>(null);
  useEffect(() => {
    if (effortFor !== null) focusChoiceGroup(effortIdPrefix(effortFor));
  }, [effortFor]);

  const load = useCallback(
    (): Promise<SessionDetail | null> =>
      getSession(id)
        .then((session) => {
          setState({ status: "ready", session });
          return session;
        })
        .catch((error: unknown) => {
          if (redirectIfUnauthorized(error)) return null;
          if (isApiError(error) && error.status === 404) {
            setState({ status: "not_found" });
          } else {
            setState({
              status: "error",
              message: isApiError(error) ? error.message : "Couldn't fetch this session.",
            });
          }
          return null;
        }),
    [id, redirectIfUnauthorized],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function retry() {
    setState({ status: "loading" });
    void load();
    reloadEstimate();
  }

  if (state.status === "loading") {
    return (
      <div className="flex justify-center py-10">
        <Spinner label="Fetching session" />
      </div>
    );
  }

  if (state.status === "not_found") {
    return (
      <>
        <h1 className="mb-4 text-2xl font-bold tracking-tight">Session</h1>
        <EmptyState
          title="We couldn't find that session"
          description="It may have been deleted."
          action={
            <Link
              href="/history"
              className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline"
            >
              Back to History
            </Link>
          }
        />
      </>
    );
  }

  if (state.status === "error") {
    return (
      <>
        <h1 className="mb-4 text-2xl font-bold tracking-tight">Session</h1>
        <ErrorMessage>{state.message}</ErrorMessage>
        <Button variant="secondary" className="mt-4" onClick={retry}>
          Try again
        </Button>
      </>
    );
  }

  const { session } = state;
  const ratingDelay = session.session_rpe == null ? null : describeRatingDelay(session);
  const editingPositions = Object.keys(editing).map(Number);
  const anyEditing = editingPositions.length > 0;

  function toggleEdit(position: number) {
    setNotice(null);
    setSaveError(null);
    setEditing((current) => {
      const next = { ...current };
      if (position in next) {
        delete next[position];
      } else {
        const activity = session.activities[position];
        if (activity) next[position] = activityToForm(activity);
      }
      return next;
    });
    setRemember((current) => {
      const next = { ...current };
      delete next[position];
      return next;
    });
    setErrors((current) => {
      const next = { ...current };
      delete next[position];
      return next;
    });
  }

  /** "Help us understand this drill" on a card: opens the edit form (if needed) with the pick applied. */
  function pickMatch(position: number, canonicalId: string) {
    setNotice(null);
    setSaveError(null);
    setEditing((current) => {
      const stored = session.activities[position];
      const form = current[position] ?? (stored ? activityToForm(stored) : null);
      if (!form) return current;
      return { ...current, [position]: { ...form, canonical_id: canonicalId } };
    });
  }

  /** Whether the edited match differs from the stored one, so "Remember this" applies. */
  function matchChanged(position: number, form: ActivityForm): boolean {
    const stored = session.activities[position];
    return form.canonical_id !== null && form.canonical_id !== (stored?.canonical_id ?? null) && form.name_raw.trim().length > 0;
  }

  function activityName(canonicalId: string): string {
    return kbEntry(kb.data, canonicalId)?.name ?? humanize(canonicalId);
  }

  async function handleSaveChanges() {
    const nextErrors: Record<number, ActivityFormErrors> = {};
    for (const position of editingPositions) {
      const form = editing[position];
      if (!form) continue;
      const formErrors = validateActivityForm(form);
      if (hasErrors(formErrors)) nextErrors[position] = formErrors;
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      setSaveError(FIELDS_NEED_A_LOOK_MESSAGE);
      return;
    }

    const patches = editingPositions.flatMap((position) => {
      const form = editing[position];
      const stored = session.activities[position];
      if (!form || !stored) return [];
      const patch = activityDiff(stored, formToActivity(form), formDistanceM(form));
      return Object.keys(patch).length === 0 ? [] : [{ position, patch }];
    });

    if (patches.length === 0) {
      setEditing({});
      setNotice(NO_CHANGES_MESSAGE);
      return;
    }

    setSaving(true);
    setSaveError(null);
    setNotice(null);
    try {
      for (const { position, patch } of patches) {
        await patchActivity(session.id, position, patch);
      }
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setSaveError(isApiError(error) ? error.message : "Couldn't save your changes. Please try again.");
      setSaving(false);
      return;
    }
    // "Remember this": after the corrections are saved; a failure never undoes them.
    const toRemember = editingPositions.flatMap((position) => {
      const form = editing[position];
      if (!form || remember[position] === false || !matchChanged(position, form)) return [];
      return [{ phrase: form.name_raw.trim(), canonicalId: form.canonical_id ?? "" }];
    });
    const failed = toRemember.length > 0 ? await rememberPhrases(rememberPhrase, toRemember) : [];
    const before = session.corrections.length;
    const refreshed = await load();
    reloadEstimate();
    setSaving(false);
    setEditing({});
    setRemember({});
    if (refreshed) setNotice(savedNotice("Changes", refreshed.corrections.length - before) + phrasesNotSavedSuffix(failed));
  }

  /** "Add effort": one tap on a rating saves it through the same activity PATCH as an edit. */
  async function handleAddEffort(position: number, rpe: number) {
    const stored = session.activities[position];
    if (!stored) return;
    setSaving(true);
    setSaveError(null);
    setNotice(null);
    try {
      // A stated intensity word would outrank the rating in the estimate, so the rating replaces it.
      await patchActivity(session.id, position, stored.intensity ? { rpe, intensity: null } : { rpe });
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setSaveError(isApiError(error) ? error.message : EFFORT_SAVE_FAILED_MESSAGE);
      setSaving(false);
      return;
    }
    const before = session.corrections.length;
    const refreshed = await load();
    reloadEstimate();
    setSaving(false);
    setEffortFor(null);
    if (refreshed) setNotice(savedNotice("Changes", refreshed.corrections.length - before));
  }

  function toggleSessionEdit() {
    setSessionNotice(null);
    setSessionSaveError(null);
    setSessionErrors({});
    setSessionForm((current) => (current ? null : sessionToForm(session)));
  }

  async function handleSaveSession() {
    if (!sessionForm) return;
    const formErrors = validateSessionForm(sessionForm);
    setSessionErrors(formErrors);
    if (hasErrors(formErrors)) {
      setSessionSaveError(FIELDS_NEED_A_LOOK_MESSAGE);
      return;
    }
    const patch = sessionDiff(session, sessionForm);
    if (Object.keys(patch).length === 0) {
      setSessionForm(null);
      setSessionNotice(NO_CHANGES_MESSAGE);
      return;
    }

    setSavingSession(true);
    setSessionSaveError(null);
    setSessionNotice(null);
    try {
      await patchSession(session.id, patch);
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setSessionSaveError(isApiError(error) ? error.message : "Couldn't save the session. Please try again.");
      setSavingSession(false);
      return;
    }
    const before = session.corrections.length;
    const refreshed = await load();
    reloadEstimate();
    setSavingSession(false);
    setSessionForm(null);
    if (refreshed) setSessionNotice(savedNotice("Session", refreshed.corrections.length - before));
  }

  async function handleDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteSession(session.id);
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      setDeleteError(isApiError(error) ? error.message : "Couldn't delete the session. Please try again.");
      setDeleting(false);
      return;
    }
    router.replace("/history");
  }

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{formatDate(session.session_date)}</h1>
        <p className="mt-1 text-sm text-muted">
          {labelFor(SPORT_LABELS, session.sport)} · {formatDuration(session.duration_min)} ·{" "}
          {formatActivityCount(session.activity_count)}
          {session.match_count > 0 ? ` · ${formatMatchCount(session.match_count)}` : ""}
        </p>
      </div>

      <SessionLoadCard state={estimate} />

      {/* Beside effort and load: conditions, a late rating, the gap since the last session, heart rate. */}
      <SessionContext session={session} />

      <SessionPlanComparison sessionId={session.id} sessionDate={session.session_date} />

      <Card as="section" aria-labelledby="session-summary-heading" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="session-summary-heading" className="text-lg font-semibold">
            Session
          </h2>
          <Button
            variant={sessionForm ? "ghost" : "secondary"}
            className="px-3 text-sm"
            aria-pressed={Boolean(sessionForm)}
            onClick={toggleSessionEdit}
          >
            {sessionForm ? "Cancel edit" : "Edit session"}
          </Button>
        </div>
        {sessionForm ? (
          <>
            <SessionFields
              idPrefix="detail-session"
              fields="patchable"
              form={sessionForm}
              errors={sessionErrors}
              onChange={(patch) => setSessionForm((current) => (current ? { ...current, ...patch } : current))}
            />
            {sessionSaveError ? <ErrorMessage>{sessionSaveError}</ErrorMessage> : null}
            <Button fullWidth loading={savingSession} onClick={handleSaveSession}>
              Save session
            </Button>
          </>
        ) : (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-muted">Sport</dt>
            <dd className="font-medium">{labelFor(SPORT_LABELS, session.sport)}</dd>
            <dt className="text-muted">Date</dt>
            <dd className="font-medium">{formatDate(session.session_date)}</dd>
            <dt className="text-muted">Duration</dt>
            <dd className="font-medium">{formatDuration(session.duration_min)}</dd>
            {session.start_time ? (
              <>
                <dt className="text-muted">{START_TIME_LABEL}</dt>
                <dd className="font-medium" data-testid="session-start-time">
                  {startTimeToInput(session.start_time)}
                </dd>
              </>
            ) : null}
            <dt className="text-muted">Session RPE</dt>
            <dd className="font-medium" data-testid="session-rpe">
              {session.session_rpe ?? "Not set"}
              {ratingDelay ? <span className="font-normal text-muted"> · {ratingDelay}</span> : null}
            </dd>
            {capabilities.surface || session.surface ? (
              <>
                <dt className="text-muted">Surface</dt>
                <dd className="font-medium">{labelFor(SURFACE_LABELS, session.surface)}</dd>
              </>
            ) : null}
            {session.notes ? (
              <>
                <dt className="text-muted">Notes</dt>
                <dd className="font-medium whitespace-pre-wrap">{session.notes}</dd>
              </>
            ) : null}
          </dl>
        )}
        {sessionNotice ? (
          <p role="status" className="rounded-lg border border-primary bg-primary-soft px-4 py-3 text-sm">
            {sessionNotice}
          </p>
        ) : null}
        {/* What the session rests on, in facts (2026-12-02), instead of a confidence word. */}
        <div className="flex flex-wrap items-center gap-1.5">
          <SessionBasisNote session={{ ...session, aiEstimated: aiEstimatedCount }} />
          <SourceBadge source={session.source} />
        </div>
        <details className="rounded-lg border border-border">
          <summary className="flex min-h-11 cursor-pointer items-center px-3 text-sm font-medium">
            What you wrote
          </summary>
          <blockquote className="px-3 pb-3 text-sm whitespace-pre-wrap text-muted">
            {session.original_text}
          </blockquote>
        </details>
      </Card>

      {/* The athlete's own three ratings: private, in no number. */}
      <DifferentialEffort sessionId={session.id} session={session} onChanged={load} />

      {/* Phase 7: match logging needs the `matches` capability; saved matches always show. */}
      {(capabilities.matches && session.sport === "tennis") || session.matches.length > 0 ? (
        <MatchesCard
          sessionId={session.id}
          matches={session.matches}
          sessionSurface={session.surface}
          onChanged={load}
        />
      ) : null}

      <WeatherCard sessionId={session.id} weather={weatherOf(session)} onChanged={load} />

      <section aria-labelledby="detail-activities-heading" className="flex flex-col gap-3">
        <h2 id="detail-activities-heading" className="text-lg font-semibold">
          Activities
        </h2>
        <ol className="flex flex-col gap-3">
          {session.activities.map((activity) => {
            const form = editing[activity.position];
            return (
              <ActivityCard
                key={activity.id}
                index={activity.position}
                title={activity.name_raw}
                confidence={activity.confidence}
                source={activity.source}
                assumptions={activity.assumptions ?? []}
                chips={
                  <div className="flex flex-col gap-2">
                    <KbChips
                      canonicalId={form ? form.canonical_id : (activity.canonical_id ?? null)}
                      nameRaw={form ? form.name_raw : activity.name_raw}
                      kb={kb}
                      estimateState={estimateStateByPosition.get(activity.position) ?? null}
                      onPick={(choice) => pickMatch(activity.position, choice.id)}
                    />
                    {form && form.canonical_id && matchChanged(activity.position, form) ? (
                      <RememberPhraseToggle
                        id={`detail-activity-${String(activity.position)}-remember`}
                        phrase={form.name_raw.trim()}
                        activityName={activityName(form.canonical_id)}
                        checked={remember[activity.position] ?? true}
                        disabled={saving}
                        onChange={(checked) => setRemember((current) => ({ ...current, [activity.position]: checked }))}
                      />
                    ) : null}
                  </div>
                }
                actions={
                  <>
                    {/* No rating yet: a quiet way to add one without opening the whole form. */}
                    {!form && activity.rpe == null ? (
                      <Button
                        variant="ghost"
                        className="px-3 text-sm"
                        aria-expanded={effortFor === activity.position}
                        onClick={() => setEffortFor((current) => (current === activity.position ? null : activity.position))}
                        data-testid="add-effort"
                      >
                        {ADD_EFFORT_LABEL}
                      </Button>
                    ) : null}
                    <Button
                      variant={form ? "ghost" : "secondary"}
                      className="px-3 text-sm"
                      aria-pressed={Boolean(form)}
                      onClick={() => {
                        setEffortFor(null);
                        toggleEdit(activity.position);
                      }}
                    >
                      {form ? "Cancel edit" : "Edit"}
                    </Button>
                  </>
                }
              >
                {form ? (
                  <ActivityFields
                    idPrefix={`detail-activity-${String(activity.position)}`}
                    form={form}
                    errors={errors[activity.position] ?? {}}
                    onChange={(patch) =>
                      setEditing((current) => ({
                        ...current,
                        [activity.position]: { ...form, ...patch },
                      }))
                    }
                  />
                ) : (
                  <>
                    <ActivitySummary activity={activity} />
                    {effortFor === activity.position && activity.rpe == null ? (
                      <ActivityEffort
                        idPrefix={effortIdPrefix(activity.position)}
                        rpe=""
                        onChange={(value) => void handleAddEffort(activity.position, value)}
                        disabled={saving}
                        className="mt-3"
                      />
                    ) : null}
                  </>
                )}
              </ActivityCard>
            );
          })}
        </ol>
        {saveError ? <ErrorMessage>{saveError}</ErrorMessage> : null}
        {notice ? (
          <p role="status" className="rounded-lg border border-primary bg-primary-soft px-4 py-3 text-sm">
            {notice}
          </p>
        ) : null}
        {anyEditing ? (
          <Button fullWidth loading={saving} onClick={handleSaveChanges}>
            Save changes
          </Button>
        ) : null}
      </section>

      <section aria-labelledby="corrections-heading" className="flex flex-col gap-3">
        <h2 id="corrections-heading" className="text-lg font-semibold">
          Corrections
        </h2>
        <CorrectionsList corrections={session.corrections} />
      </section>

      <section aria-labelledby="delete-heading" className="flex flex-col gap-3">
        <h2 id="delete-heading" className="sr-only">
          Delete session
        </h2>
        {confirmingDelete ? (
          <Card>
            <p className="text-sm">Delete this session? Its activities, matches, corrections and load estimate are deleted too. This can&rsquo;t be undone.</p>
            {deleteError ? <ErrorMessage className="mt-3">{deleteError}</ErrorMessage> : null}
            <div className="mt-3 flex gap-2">
              <Button variant="secondary" onClick={() => setConfirmingDelete(false)} disabled={deleting}>
                Keep it
              </Button>
              <Button variant="secondary" className="text-error" loading={deleting} onClick={handleDelete}>
                Yes, delete
              </Button>
            </div>
          </Card>
        ) : (
          <Button variant="secondary" fullWidth onClick={() => setConfirmingDelete(true)}>
            Delete session
          </Button>
        )}
      </section>
    </div>
  );
}
