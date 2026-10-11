"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { BACK_LINK_CLASS } from "@/components/account/DataScreen";
import { Button, EmptyState, ErrorMessage, PageTitle, SegmentedControl, Spinner } from "@/components/ui";
import type { SegmentOption } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { addWorkoutAsSession, deleteWorkout, ignoreWorkout, linkWorkout, restoreWorkout, unlinkWorkout, WORKOUTS_PAGE_SIZE } from "@/lib/api/endpoints";
import type { WorkoutOut, WorkoutStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import {
  ACTION_ERROR,
  BACK_TO_CONNECT,
  DONE_ADDED,
  DONE_DELETED,
  DONE_IGNORED,
  DONE_LINKED,
  DONE_RESTORED,
  DONE_UNLINKED,
  EMPTY_TITLES,
  EMPTY_UNREVIEWED_DESCRIPTION,
  IMPORT_LINK,
  NOT_COUNTED_LINE,
  OPEN_SESSION,
  REVIEW_INTRO,
  REVIEW_TITLE,
  SHOW_MORE,
  STATUS_TABS_LABEL,
  STATUS_TAB_LABELS,
} from "@/lib/integrations/copy";
import { useWorkouts } from "@/lib/integrations/hooks";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { WorkoutCard, type WorkoutAction } from "./WorkoutCard";

const STATUSES: readonly WorkoutStatus[] = ["unreviewed", "linked", "added", "ignored"];
const TAB_OPTIONS: ReadonlyArray<SegmentOption<WorkoutStatus>> = STATUSES.map((value) => ({ value, label: STATUS_TAB_LABELS[value] }));
const PANEL_ID = "workouts-panel";

type Done = { message: string; sessionId: string | null };

function run(id: string, action: WorkoutAction): Promise<WorkoutOut | void> {
  switch (action.kind) {
    case "link":
      return linkWorkout(id, { session_id: action.sessionId, use_wearable_duration: action.useWearableDuration });
    case "add":
      return addWorkoutAsSession(id, { session_rpe: action.sessionRpe });
    case "ignore":
      return ignoreWorkout(id);
    case "unlink":
      return unlinkWorkout(id);
    case "restore":
      return restoreWorkout(id);
    case "delete":
      return deleteWorkout(id);
  }
}

const DONE_MESSAGES: Record<WorkoutAction["kind"], string> = {
  link: DONE_LINKED,
  add: DONE_ADDED,
  ignore: DONE_IGNORED,
  unlink: DONE_UNLINKED,
  restore: DONE_RESTORED,
  delete: DONE_DELETED,
};

/**
 * "Review workouts" (`/you/connections/workouts`, Phase 6, AC6.2): imported workouts by status.
 * To review: the engine's suggested session, then Link (optionally using the watch's duration),
 * Add as session (a session RPE is required) or Ignore. Linked / Added / Ignored offer the undo
 * the API allows (Unlink, Move back to review, Delete). Nothing counts until the athlete confirms.
 */
export function WorkoutsReviewScreen() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [status, setStatus] = useState<WorkoutStatus>("unreviewed");
  const [pages, setPages] = useState(1);
  const workouts = useWorkouts(status, WORKOUTS_PAGE_SIZE * pages);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const [error, setError] = useState<string | null>(null);
  const statusRef = useRef<HTMLParagraphElement>(null);

  function changeStatus(next: WorkoutStatus) {
    setStatus(next);
    setPages(1);
    setDone(null);
    setError(null);
  }

  async function handleAction(workout: WorkoutOut, action: WorkoutAction) {
    setBusyId(workout.id);
    setError(null);
    setDone(null);
    try {
      const result = await run(workout.id, action);
      const sessionId = result ? (result.created_session_id ?? result.linked_session_id) : null;
      setDone({ message: DONE_MESSAGES[action.kind], sessionId: action.kind === "add" || action.kind === "link" ? sessionId : null });
      workouts.reload();
      // The card leaves this tab: keep focus on the outcome instead of losing it.
      requestAnimationFrame(() => statusRef.current?.focus());
    } catch (cause) {
      if (redirectIfUnauthorized(cause)) return;
      setError(isApiError(cause) && cause.code !== "http_error" ? cause.message : ACTION_ERROR);
    } finally {
      setBusyId(null);
    }
  }

  const items = workouts.data?.items ?? [];
  const total = workouts.data?.total ?? 0;

  return (
    <div className="flex flex-col gap-5">
      <Link href="/you/connections" className={BACK_LINK_CLASS}>
        <span aria-hidden="true">‹&nbsp;</span>
        {BACK_TO_CONNECT}
      </Link>
      <PageTitle>{REVIEW_TITLE}</PageTitle>
      <p className="rounded-card bg-accent-soft px-4 py-3 text-sm font-semibold" data-testid="not-counted-line">
        {NOT_COUNTED_LINE}
      </p>
      <p className="text-sm text-muted">{REVIEW_INTRO}</p>

      <SegmentedControl options={TAB_OPTIONS} value={status} onChange={changeStatus} label={STATUS_TABS_LABEL} panelId={PANEL_ID} />

      <p
        ref={statusRef}
        tabIndex={-1}
        role="status"
        aria-live="polite"
        data-testid="workout-status"
        className={cn("text-sm font-medium", done ? "" : "sr-only")}
      >
        {done ? done.message : ""}
        {done?.sessionId ? (
          <>
            {" "}
            <Link href={`/sessions/${done.sessionId}`} className="font-semibold text-primary underline underline-offset-2">
              {OPEN_SESSION}
            </Link>
          </>
        ) : null}
      </p>
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}

      <div id={PANEL_ID} role="tabpanel" aria-label={STATUS_TAB_LABELS[status]} className="flex flex-col gap-3">
        {workouts.loading && !workouts.data ? (
          <div className="flex justify-center py-6">
            <Spinner label="Fetching your imported workouts" />
          </div>
        ) : null}
        {workouts.error ? (
          <div className="flex flex-col gap-2">
            <ErrorMessage>{workouts.error}</ErrorMessage>
            <div>
              <Button variant="secondary" onClick={workouts.reload}>
                Try again
              </Button>
            </div>
          </div>
        ) : null}
        {workouts.data && items.length === 0 ? (
          <EmptyState
            title={EMPTY_TITLES[status]}
            description={status === "unreviewed" ? EMPTY_UNREVIEWED_DESCRIPTION : undefined}
            action={
              status === "unreviewed" ? (
                <Link href="/you/connections" className="inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline">
                  {IMPORT_LINK}
                </Link>
              ) : undefined
            }
          />
        ) : null}
        {items.length > 0 ? (
          <ul aria-label={STATUS_TAB_LABELS[status]} className="flex flex-col gap-3">
            {items.map((item) => (
              <WorkoutCard
                key={`${item.workout.id}:${item.workout.status}`}
                item={item}
                busy={busyId !== null}
                onAction={(action) => void handleAction(item.workout, action)}
              />
            ))}
          </ul>
        ) : null}
        {items.length < total ? (
          <Button variant="secondary" fullWidth loading={workouts.loading} onClick={() => setPages((n) => n + 1)}>
            {SHOW_MORE}
          </Button>
        ) : null}
      </div>
    </div>
  );
}
