"use client";

import { useCallback, useState } from "react";
import { markRestDay, unmarkRestDay } from "@/lib/api/endpoints";
import type { WeeklySummary } from "@/lib/api/types";
import {
  DAYS_WITHOUT_SESSION_HEADING,
  DAY_STATE_LABEL,
  MARK_REST_DAY,
  REMOVE_REST_DAY,
  REST_DAY_ERROR,
  daysWithoutSession,
} from "@/lib/load/coverage";
import { dayShort } from "@/lib/load/week";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

type RestDayControlsProps = {
  week: Pick<WeeklySummary, "days">;
  /** Called after a mark was saved or removed, so the screen fetches the week again. */
  onChanged: () => void;
};

/**
 * The elapsed days of the shown week that have no session, each with its state in words and one
 * control: "Mark as rest day" on a day not logged, "Remove rest day" on a rest day
 * (docs/DESIGN.md section 16.11). A rest day and a day not logged both add 0 AU: the mark only
 * records which it was (said on the Science page, not here). Neutral by design: no streak, no reminder, no count of days missed.
 * Renders nothing when every elapsed day has a session, and in views where the API sends no day
 * states (a shared view).
 */
export function RestDayControls({ week, onChanged }: RestDayControlsProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const days = daysWithoutSession(week);

  const change = useCallback(
    (date: string, rest: boolean) => {
      setPending(date);
      setError(null);
      (rest ? markRestDay(date) : unmarkRestDay(date))
        .then(() => {
          setPending(null);
          onChanged();
        })
        .catch((cause: unknown) => {
          if (redirectIfUnauthorized(cause)) return;
          setPending(null);
          setError(REST_DAY_ERROR);
        });
    },
    [onChanged, redirectIfUnauthorized],
  );

  if (days.length === 0) return null;
  return (
    <section aria-labelledby="rest-days-heading" className="flex flex-col gap-1.5" data-testid="rest-day-controls">
      <h3 id="rest-days-heading" className="font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">
        {DAYS_WITHOUT_SESSION_HEADING}
      </h3>
      <ul className="flex flex-col">
        {days.map((day) => {
          const rest = day.state === "rest";
          const action = rest ? REMOVE_REST_DAY : MARK_REST_DAY;
          return (
            <li key={day.date} className="flex flex-wrap items-center justify-between gap-x-3 text-[13px] leading-[18px] lg:text-sm lg:leading-5">
              <span>
                <span className="font-medium">{dayShort(day.date)}</span>
                <span className="text-muted"> · {DAY_STATE_LABEL[rest ? "rest" : "not_logged"]}</span>
              </span>
              <button
                type="button"
                disabled={pending !== null}
                aria-label={`${action}: ${dayShort(day.date)}`}
                onClick={() => change(day.date, !rest)}
                className="inline-flex min-h-11 items-center font-medium text-[var(--app-link)] underline-offset-2 hover:underline disabled:opacity-60"
              >
                {action}
              </button>
            </li>
          );
        })}
      </ul>
      {error ? (
        <p role="alert" className="text-[13px] leading-[18px] text-error">
          {error}
        </p>
      ) : null}
    </section>
  );
}
