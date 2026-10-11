"use client";

import Link from "next/link";
import { useState } from "react";
import { Button, Card } from "@/components/ui";
import { describeUnmappedReason } from "@/lib/load/format";
import type { KBActivityOut, UnmappedActivityRef } from "@/lib/api/types";
import { dayShort } from "@/lib/load/week";
import { ActivityPicker, PICKER_TITLE } from "./ActivityPicker";

type UnmappedListProps = {
  items: UnmappedActivityRef[];
  /**
   * Called with the athlete's choice (id and display name) and whether to remember the phrase;
   * the parent saves both and refreshes the week.
   */
  onPick: (item: UnmappedActivityRef, choice: KBActivityOut, remember: boolean) => void;
  /** Disables the actions while a choice is being saved. */
  busy?: boolean;
};

export const ALL_MATCHED_MESSAGE = "Every activity this week was matched to the knowledge base.";

/**
 * Activities the engine could not match (AC2.6). Each one says why (switched on the stable
 * `reason_code`) and offers "Help us understand this drill", which opens the knowledge-base
 * picker; the choice is saved as a `canonical_id` correction and the week is re-fetched. The
 * picker offers "Remember this" (on by default), so the same words match straight away next time.
 */
export function UnmappedList({ items, onPick, busy = false }: UnmappedListProps) {
  const [picking, setPicking] = useState<UnmappedActivityRef | null>(null);

  return (
    <section aria-labelledby="unmapped-heading" className="flex flex-col gap-2">
      <h2 id="unmapped-heading" className="text-base font-semibold">
        Not included yet
      </h2>
      {items.length === 0 ? (
        <p className="text-sm text-muted">{ALL_MATCHED_MESSAGE}</p>
      ) : (
        <>
          <p className="text-sm text-muted">
            These activities are not part of the region estimates until we know what they are.
          </p>
          <ul className="flex flex-col gap-2">
            {items.map((item) => (
              <Card as="li" key={`${item.session_id}-${String(item.activity_position)}`} className="flex flex-col gap-2">
                <div>
                  <p className="font-semibold">{item.name_raw}</p>
                  <p className="text-sm text-muted">
                    {dayShort(item.session_date)} ·{" "}
                    <span title={item.reason}>{describeUnmappedReason(item.reason_code, item.reason)}</span>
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
        </>
      )}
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
