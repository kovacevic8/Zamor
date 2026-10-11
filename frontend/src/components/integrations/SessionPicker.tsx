"use client";

import { useId, useState } from "react";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import type { SessionSummary, WorkoutOut } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import {
  CANCEL_ACTION,
  CANDIDATES_LOADING,
  CONFIRM_LINK,
  LINK_EXPLAIN,
  PICK_HEADING,
  PICK_REQUIRED,
  candidateDetails,
  pickEmpty,
  pickIntro,
} from "@/lib/integrations/copy";
import { minutesText, sportLabel } from "@/lib/integrations/format";
import { useLinkCandidates } from "@/lib/integrations/hooks";
import { WatchDurationChoice } from "./WatchDurationChoice";

type SessionPickerProps = {
  workout: WorkoutOut;
  busy: boolean;
  onConfirm: (sessionId: string, useWearableDuration: boolean) => void;
  onCancel: () => void;
};

/**
 * Link an imported workout to a logged session of the athlete's choosing: their sessions from
 * the day before to the day after the workout's local date, minus ones already linked
 * (`loadLinkCandidates`). Native radio buttons (one tab stop, arrow keys), each a 44px+ row with
 * the date, sport, duration and RPE in text.
 */
export function SessionPicker({ workout, busy, onConfirm, onCancel }: SessionPickerProps) {
  const candidates = useLinkCandidates(workout.local_date);
  const name = useId();
  const errorId = useId();
  const [selected, setSelected] = useState<string | null>(null);
  const [useWatch, setUseWatch] = useState(false);
  const [missing, setMissing] = useState(false);
  const dayText = formatDate(workout.local_date);
  const items = candidates.data ?? [];
  const chosen: SessionSummary | undefined = items.find((session) => session.id === selected);

  function confirm() {
    if (!chosen) {
      setMissing(true);
      return;
    }
    onConfirm(chosen.id, useWatch);
  }

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-3" data-testid="session-picker">
      {candidates.loading && !candidates.data ? (
        <div className="flex justify-center py-3">
          <Spinner label={CANDIDATES_LOADING} />
        </div>
      ) : null}
      {candidates.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{candidates.error}</ErrorMessage>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={candidates.reload}>
              Try again
            </Button>
            <Button variant="secondary" onClick={onCancel}>
              {CANCEL_ACTION}
            </Button>
          </div>
        </div>
      ) : null}
      {candidates.data && items.length === 0 ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm" data-testid="session-picker-empty">
            {pickEmpty(dayText)}
          </p>
          <div>
            <Button variant="secondary" onClick={onCancel}>
              {CANCEL_ACTION}
            </Button>
          </div>
        </div>
      ) : null}
      {items.length > 0 ? (
        <>
          <fieldset className="flex flex-col gap-2" aria-describedby={missing ? errorId : undefined}>
            <legend className="mb-1 text-sm font-semibold">{PICK_HEADING}</legend>
            <p className="text-xs text-muted">{pickIntro(dayText)}</p>
            <ul className="flex flex-col gap-2">
              {items.map((session) => {
                const checked = session.id === selected;
                const id = `${name}-${session.id}`;
                const duration = session.duration_min === null ? null : minutesText(session.duration_min);
                return (
                  <li key={session.id}>
                    <label
                      htmlFor={id}
                      className={cn(
                        "flex min-h-11 cursor-pointer items-center gap-3 rounded-card border px-3 py-2",
                        checked ? "border-primary bg-primary-soft" : "border-border bg-surface",
                      )}
                    >
                      <input
                        id={id}
                        type="radio"
                        name={name}
                        value={session.id}
                        checked={checked}
                        onChange={() => {
                          setSelected(session.id);
                          setUseWatch(false);
                          setMissing(false);
                        }}
                        className="h-5 w-5 shrink-0 accent-[var(--primary)]"
                      />
                      <span className="flex flex-col text-sm">
                        <span className={cn(checked && "font-semibold")}>{formatDate(session.session_date)}</span>
                        <span className="text-muted">{candidateDetails(sportLabel(session.sport), duration, session.session_rpe)}</span>
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          </fieldset>
          {missing ? (
            <p id={errorId} className="text-sm font-medium text-error" role="alert">
              {PICK_REQUIRED}
            </p>
          ) : null}
          <p className="text-sm">{LINK_EXPLAIN}</p>
          {chosen ? (
            <WatchDurationChoice workoutMinutes={workout.duration_min} sessionMinutes={chosen.duration_min} checked={useWatch} onChange={setUseWatch} />
          ) : null}
          <div className="flex flex-wrap gap-2">
            <Button loading={busy} onClick={confirm}>
              {CONFIRM_LINK}
            </Button>
            <Button variant="secondary" disabled={busy} onClick={onCancel}>
              {CANCEL_ACTION}
            </Button>
          </div>
        </>
      ) : null}
    </div>
  );
}
