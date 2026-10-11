"use client";

import { useId } from "react";
import { WATCH_DURATION_HINT, watchDurationLabel, watchDurationNoSessionLabel } from "@/lib/integrations/copy";
import { minutesText } from "@/lib/integrations/format";

type WatchDurationChoiceProps = {
  workoutMinutes: number;
  sessionMinutes: number | null;
  checked: boolean;
  onChange: (checked: boolean) => void;
};

/** "Use the watch's duration" when linking (off by default: the session's load stays as it is). */
export function WatchDurationChoice({ workoutMinutes, sessionMinutes, checked, onChange }: WatchDurationChoiceProps) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        aria-describedby={`${id}-hint`}
        className="mt-0.5 h-6 w-6 shrink-0 accent-primary"
      />
      <div className="flex flex-col gap-0.5">
        <label htmlFor={id} className="text-sm font-medium">
          {sessionMinutes === null
            ? watchDurationNoSessionLabel(minutesText(workoutMinutes))
            : watchDurationLabel(minutesText(workoutMinutes), minutesText(sessionMinutes))}
        </label>
        <p id={`${id}-hint`} className="text-xs text-muted">
          {WATCH_DURATION_HINT}
        </p>
      </div>
    </div>
  );
}
