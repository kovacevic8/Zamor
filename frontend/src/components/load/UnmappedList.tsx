"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { canRequestAiEstimate, describeUnmappedState } from "@/lib/load/format";
import type { KBActivityOut, UnmappedActivityRef } from "@/lib/api/types";
import { dayShort } from "@/lib/load/week";
import { ActivityPicker, PICKER_TITLE } from "./ActivityPicker";
import { RECOMPUTE_LABEL } from "./StaleNotice";

/** The heading's id: the note beside the body figure links to it. */
export const UNMAPPED_HEADING_ID = "unmapped-heading";

type UnmappedListProps = {
  items: UnmappedActivityRef[];
  /**
   * Called with the athlete's choice (id and display name) and whether to remember the phrase;
   * the parent saves both and refreshes the week.
   */
  onPick: (item: UnmappedActivityRef, choice: KBActivityOut, remember: boolean) => void;
  /** Disables the actions while a choice is being saved. */
  busy?: boolean;
  /**
   * `POST /load/recompute`. Offered only when an item's AI estimate can be requested again
   * (`canRequestAiEstimate`), so the sentence that names Recompute has the action beside it.
   * Never shown with the AI policy off.
   */
  onRecompute?: () => void;
  recomputing?: boolean;
  recomputeError?: string | null;
};


/**
 * Activities the engine could not match (AC2.6). Each one says why (switched on the stable
 * `reason_code`) and offers "Help us understand this drill", which opens the knowledge-base
 * picker; the choice is saved as a `canonical_id` correction and the week is re-fetched. The
 * picker offers "Remember this" (on by default), so the same words match straight away next time.
 * Renders nothing when every activity was matched: there is then nothing to act on.
 */
export function UnmappedList({ items, onPick, busy = false, onRecompute, recomputing = false, recomputeError }: UnmappedListProps) {
  const [picking, setPicking] = useState<UnmappedActivityRef | null>(null);

  if (items.length === 0) return null;
  return (
    <section aria-labelledby={UNMAPPED_HEADING_ID} className="flex flex-col gap-2">
      <h2 id={UNMAPPED_HEADING_ID} className="scroll-mt-6 text-base font-semibold">
        Not included yet
      </h2>
      <ul className="flex flex-col gap-2">
        {items.map((item) => (
          <Card as="li" key={`${item.session_id}-${String(item.activity_position)}`} className="flex flex-col gap-2">
            <div>
              <p className="font-semibold">{item.name_raw}</p>
              <p className="text-sm text-muted">
                {dayShort(item.session_date)} ·{" "}
                <span title={item.reason}>{describeUnmappedState(item)}</span>
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" disabled={busy} onClick={() => setPicking(item)}>
                {PICKER_TITLE}
              </Button>
              <Link
                href={`/sessions/${encodeURIComponent(item.session_id)}`}
                className="inline-flex min-h-11 items-center px-2 text-sm font-semibold text-primary underline-offset-2 hover:underline"
              >
                Open session
              </Link>
            </div>
          </Card>
        ))}
      </ul>
      {onRecompute && items.some((item) => canRequestAiEstimate(item.ai_state, item.ai_reason_code)) ? (
        <div className="flex flex-col gap-1">
          <div>
            <Button variant="secondary" onClick={onRecompute} loading={recomputing} disabled={busy}>
              {RECOMPUTE_LABEL}
            </Button>
          </div>
          {recomputeError ? <ErrorMessage>{recomputeError}</ErrorMessage> : null}
        </div>
      ) : null}
      {picking ? (
        <ActivityPicker
          open
          nameRaw={picking.name_raw}
          offerRemember
          onClose={() => setPicking(null)}
          onPick={(choice, remember) => {
            const item = picking;
            setPicking(null);
            onPick(item, choice, remember);
          }}
        />
      ) : null}
    </section>
  );
}
