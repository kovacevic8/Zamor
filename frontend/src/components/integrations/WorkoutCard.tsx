"use client";

import Link from "next/link";
import { useId, useState } from "react";
import { Button, ConfidenceBadge, RatingGroup } from "@/components/ui";
import type { WorkoutReviewItem } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import {
  ADDED_AS,
  ADDED_CANNOT_UNDO,
  ADD_ACTION,
  ADD_HEADING,
  CANCEL_ACTION,
  CONFIRM_ADD,
  CONFIRM_DELETE,
  CONFIRM_LINK,
  DELETE_ACTION,
  DELETE_CONFIRM_TEXT,
  IGNORE_ACTION,
  LINKED_TO,
  LINK_ACTION,
  LINK_EXPLAIN,
  LINK_HEADING,
  PICK_ACTION,
  PICK_OTHER_ACTION,
  OPEN_SESSION,
  RESTORE_ACTION,
  RPE_LABEL,
  RPE_REQUIRED,
  SESSION_GONE,
  SUGGESTION_NONE,
  UNLINK_ACTION,
  USES_WATCH_DURATION,
  addExplain,
  distanceLine,
  heartRateLine,
  sourceDeletedNote,
  suggestionHeading,
} from "@/lib/integrations/copy";
import { SOURCE_APP_NAMES } from "@/lib/recovery/copy";
import { SessionPicker } from "./SessionPicker";
import { WatchDurationChoice } from "./WatchDurationChoice";
import { SOURCE_APP_LABELS, minutesText, sportLabel, timeRange, weekdayOf, workoutTypeLabel } from "@/lib/integrations/format";
import { EFFORT_ANCHORS, EFFORT_SCALE_MAX, EFFORT_SCALE_MIN, EFFORT_UNSELECTED_FOCUS } from "@/lib/session/effort";

export type WorkoutAction =
  | { kind: "link"; sessionId: string; useWearableDuration: boolean }
  | { kind: "add"; sessionRpe: number }
  | { kind: "ignore" }
  | { kind: "unlink" }
  | { kind: "restore" }
  | { kind: "delete" };

type WorkoutCardProps = {
  item: WorkoutReviewItem;
  busy: boolean;
  onAction: (action: WorkoutAction) => void;
};

type Panel = "link" | "pick" | "add" | "delete" | null;

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

/**
 * One imported workout (docs/API.md "Reconciliation"): what the device recorded, where it came
 * from and how sure that is, the engine's suggested session, and the actions its status allows.
 * Nothing about the workout counts toward load until the athlete links or adds it.
 */
export function WorkoutCard({ item, busy, onAction }: WorkoutCardProps) {
  const { workout, suggestion } = item;
  const headingId = useId();
  const [panel, setPanel] = useState<Panel>(null);
  const [useWatch, setUseWatch] = useState(false);
  const [rpe, setRpe] = useState<number | null>(null);
  const [rpeError, setRpeError] = useState(false);
  const title = `${workoutTypeLabel(workout.workout_type)} · ${minutesText(workout.duration_min)}`;
  const time = timeRange(workout.start_at, workout.end_at);
  const details = [heartRateLine(workout.avg_hr, workout.max_hr), distanceLine(workout.distance_m)].filter((line): line is string => line !== null);
  const sessionId = workout.status === "linked" ? workout.linked_session_id : workout.status === "added" ? workout.created_session_id : null;
  const sessionGone = (workout.status === "linked" || workout.status === "added") && sessionId === null;
  const canDelete = workout.status === "ignored" || workout.status === "unreviewed" || sessionGone;

  function open(next: Panel) {
    setPanel(next);
    setUseWatch(false);
    setRpe(null);
    setRpeError(false);
  }

  function confirmAdd() {
    if (rpe === null) {
      setRpeError(true);
      return;
    }
    onAction({ kind: "add", sessionRpe: rpe });
  }

  return (
    <li
      aria-labelledby={headingId}
      className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card"
      data-testid="workout-card"
      data-status={workout.status}
    >
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="text-base font-semibold">
          {title}
        </h2>
        <p className="text-sm text-muted">
          {formatDate(workout.local_date)}
          {time ? ` · ${time}` : ""}
        </p>
        {details.map((line) => (
          <p key={line} className="text-sm">
            {line}
          </p>
        ))}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="inline-flex items-center rounded-full border border-border bg-surface px-2 py-0.5 text-xs text-muted" data-testid="workout-source">
            {SOURCE_APP_LABELS[workout.source_app]}
          </span>
          <ConfidenceBadge value={workout.confidence} />
        </div>
      </div>

      {workout.status === "unreviewed" ? (
        <>
          {suggestion ? (
            <div className="flex flex-col gap-1 rounded-card bg-primary-soft p-3 text-sm" data-testid="workout-suggestion">
              <p className="font-semibold">{suggestionHeading(weekdayOf(suggestion.session.session_date), sportLabel(suggestion.session.sport))}</p>
              <p>
                {[formatDate(suggestion.session.session_date), suggestion.session.activity_names.join(", "), minutesText(suggestion.session.duration_min)]
                  .filter((part) => part.length > 0)
                  .join(" · ")}
              </p>
            </div>
          ) : (
            <p className="text-sm text-muted">{SUGGESTION_NONE}</p>
          )}

          {panel === null ? (
            <div className="flex flex-wrap gap-2">
              {suggestion ? (
                <Button disabled={busy} onClick={() => open("link")}>
                  {LINK_ACTION}
                </Button>
              ) : null}
              <Button variant={suggestion ? "secondary" : "primary"} disabled={busy} onClick={() => open("add")}>
                {ADD_ACTION}
              </Button>
              {suggestion ? null : (
                <Button variant="secondary" disabled={busy} onClick={() => open("pick")}>
                  {PICK_ACTION}
                </Button>
              )}
              <Button variant="ghost" disabled={busy} onClick={() => onAction({ kind: "ignore" })}>
                {IGNORE_ACTION}
              </Button>
              {suggestion ? (
                <Button variant="ghost" disabled={busy} onClick={() => open("pick")}>
                  {PICK_OTHER_ACTION}
                </Button>
              ) : null}
            </div>
          ) : null}

          {panel === "pick" ? (
            <SessionPicker
              workout={workout}
              busy={busy}
              onConfirm={(sessionId, useWearableDuration) => onAction({ kind: "link", sessionId, useWearableDuration })}
              onCancel={() => open(null)}
            />
          ) : null}

          {panel === "link" && suggestion ? (
            <div role="group" aria-label={LINK_HEADING} className="flex flex-col gap-3 border-t border-border pt-3">
              <p className="text-sm">{LINK_EXPLAIN}</p>
              <WatchDurationChoice
                workoutMinutes={workout.duration_min}
                sessionMinutes={suggestion.session.duration_min}
                checked={useWatch}
                onChange={setUseWatch}
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  loading={busy}
                  onClick={() => onAction({ kind: "link", sessionId: suggestion.session.id, useWearableDuration: useWatch })}
                >
                  {CONFIRM_LINK}
                </Button>
                <Button variant="secondary" disabled={busy} onClick={() => open(null)}>
                  {CANCEL_ACTION}
                </Button>
              </div>
            </div>
          ) : null}

          {panel === "add" ? (
            <div role="group" aria-label={ADD_HEADING} className="flex flex-col gap-3 border-t border-border pt-3">
              <p className="text-sm">{addExplain(minutesText(workout.duration_min))}</p>
              <RatingGroup
                label={RPE_LABEL}
                anchors={EFFORT_ANCHORS}
                min={EFFORT_SCALE_MIN}
                max={EFFORT_SCALE_MAX}
                value={rpe}
                unselectedFocus={EFFORT_UNSELECTED_FOCUS}
                onChange={(value) => {
                  setRpe(value);
                  setRpeError(false);
                }}
                idPrefix={`rpe-${workout.id}`}
              />
              {rpeError ? (
                <p className="text-sm font-medium text-error" role="alert">
                  {RPE_REQUIRED}
                </p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                <Button loading={busy} onClick={confirmAdd}>
                  {CONFIRM_ADD}
                </Button>
                <Button variant="secondary" disabled={busy} onClick={() => open(null)}>
                  {CANCEL_ACTION}
                </Button>
              </div>
            </div>
          ) : null}
        </>
      ) : null}

      {workout.status === "linked" || workout.status === "added" ? (
        <div className="flex flex-col gap-1 text-sm">
          {workout.source_deleted_at ? (
            <p className="rounded-card border border-dashed border-border p-3" data-testid="source-deleted-note">
              {sourceDeletedNote(SOURCE_APP_NAMES[workout.source_app])}
            </p>
          ) : null}
          {sessionId ? (
            <>
              <p className="font-semibold">{workout.status === "linked" ? LINKED_TO : ADDED_AS}</p>
              {workout.status === "linked" && workout.duration_replaced ? <p>{USES_WATCH_DURATION}</p> : null}
              {workout.status === "added" ? <p className="text-muted">{ADDED_CANNOT_UNDO}</p> : null}
              <Link href={`/sessions/${sessionId}`} className={LINK_CLASS}>
                {OPEN_SESSION}
              </Link>
            </>
          ) : (
            <p>{SESSION_GONE}</p>
          )}
        </div>
      ) : null}

      {workout.status !== "unreviewed" && panel !== "delete" ? (
        <div className="flex flex-wrap gap-2">
          {workout.status === "linked" && sessionId ? (
            <Button variant="secondary" disabled={busy} onClick={() => onAction({ kind: "unlink" })}>
              {UNLINK_ACTION}
            </Button>
          ) : null}
          {workout.status === "ignored" || sessionGone ? (
            <Button variant="secondary" disabled={busy} onClick={() => onAction({ kind: "restore" })}>
              {RESTORE_ACTION}
            </Button>
          ) : null}
          {canDelete ? (
            <Button variant="ghost" disabled={busy} onClick={() => open("delete")}>
              {DELETE_ACTION}
            </Button>
          ) : null}
        </div>
      ) : null}

      {panel === "delete" ? (
        <div role="group" aria-label={DELETE_ACTION} className={cn("flex flex-col gap-2 border-t border-border pt-3")}>
          <p className="text-sm">{DELETE_CONFIRM_TEXT}</p>
          <div className="flex flex-wrap gap-2">
            <Button loading={busy} onClick={() => onAction({ kind: "delete" })}>
              {CONFIRM_DELETE}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={() => open(null)}>
              {CANCEL_ACTION}
            </Button>
          </div>
        </div>
      ) : null}
    </li>
  );
}
