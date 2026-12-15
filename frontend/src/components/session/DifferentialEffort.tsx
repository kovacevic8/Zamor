"use client";

import { useRef, useState } from "react";
import { Button, ErrorMessage, RatingGroup } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { patchSession } from "@/lib/api/endpoints";
import type { SessionDetail } from "@/lib/api/types";
import {
  DIFFERENTIAL_HEADING,
  DIFFERENTIAL_NOTE,
  DIFFERENTIAL_PARTS,
  DIFFERENTIAL_SAVE_ERROR,
  clearDifferentialLabel,
  describeDifferentialValue,
  type DifferentialField,
} from "@/lib/session/context";
import { EFFORT_ANCHOR_LEGEND, EFFORT_SCALE_MAX, EFFORT_SCALE_MIN, EFFORT_UNSELECTED_FOCUS } from "@/lib/session/effort";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

type DifferentialEffortProps = {
  sessionId: string;
  session: Pick<SessionDetail, DifferentialField>;
  /** Re-fetches the session (and its corrections) after a change. */
  onChanged: () => Promise<unknown> | void;
};

/**
 * Three optional 0 to 10 ratings on a saved session: how hard it was on the legs, the upper
 * body and the breathing (the medical-biomechanics review, section 4.3). The athlete's own
 * record: private, in no load number, never shared. One tap saves a row through
 * `PATCH /sessions/{id}`; "Clear" sends an explicit null. The scale is the app's one effort
 * scale; its anchors are printed once for the three rows. The chips stay enabled while a save
 * is on its way (so arrow keys keep their focus); saves are sent one after another and the
 * last choice is shown at once.
 */
export function DifferentialEffort({ sessionId, session, onChanged }: DifferentialEffortProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  /** The choices not yet confirmed by a re-fetch, shown at once. */
  const [pending, setPending] = useState<Partial<Record<DifferentialField, number | null>>>({});
  const [error, setError] = useState<string | null>(null);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const waiting = useRef(0);

  function shown(field: DifferentialField): number | null {
    return field in pending ? (pending[field] ?? null) : (session[field] ?? null);
  }

  function save(field: DifferentialField, value: number | null) {
    if (shown(field) === value) return;
    setPending((current) => ({ ...current, [field]: value }));
    setError(null);
    waiting.current += 1;
    queue.current = queue.current.then(async () => {
      let failure: string | null = null;
      try {
        await patchSession(sessionId, { [field]: value });
        await onChanged();
      } catch (cause) {
        if (!redirectIfUnauthorized(cause)) failure = isApiError(cause) ? cause.message : DIFFERENTIAL_SAVE_ERROR;
      }
      waiting.current -= 1;
      if (failure !== null) setError(failure);
      // Once nothing is on its way the stored values are the truth again (a failed save is undone).
      if (waiting.current === 0) setPending({});
    });
  }

  return (
    <section aria-labelledby="differential-effort-heading" className="flex flex-col gap-3" data-testid="differential-effort">
      <div className="flex flex-col gap-1">
        <h2 id="differential-effort-heading" className="text-lg font-semibold">
          {DIFFERENTIAL_HEADING}
        </h2>
        <p className="text-sm text-muted" data-testid="differential-note">
          {DIFFERENTIAL_NOTE}
        </p>
      </div>
      {DIFFERENTIAL_PARTS.map(({ field, label }) => {
        const value = shown(field);
        return (
          <div key={field} className="flex flex-col gap-1" data-testid={`differential-${field}`}>
            <RatingGroup
              idPrefix={`differential-${field}`}
              label={label}
              hint={value === null ? undefined : describeDifferentialValue(value)}
              min={EFFORT_SCALE_MIN}
              max={EFFORT_SCALE_MAX}
              unselectedFocus={EFFORT_UNSELECTED_FOCUS}
              value={value}
              onChange={(next) => save(field, next)}
            />
            {value !== null ? (
              <Button
                variant="ghost"
                className="self-start px-2 text-sm"
                aria-label={clearDifferentialLabel(label)}
                onClick={() => save(field, null)}
              >
                Clear
              </Button>
            ) : null}
          </div>
        );
      })}
      <p className="text-xs text-muted" data-testid="differential-anchors">
        {EFFORT_ANCHOR_LEGEND}
      </p>
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
    </section>
  );
}
