"use client";

import { useState } from "react";
import { ActivityPicker, PICKER_TITLE } from "@/components/load/ActivityPicker";
import { Button } from "@/components/ui";
import type { KBActivitiesResponse, KBActivityOut } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import type { AsyncState } from "@/lib/load/hooks";
import { KB_CHIPS_NOTE, KB_TIER_CLASSES, KB_TIER_LABELS, weightTier } from "@/lib/load/kb";
import { WHOLE_BODY_ID } from "@/lib/load/regions";

type KbChipsProps = {
  /** The activity's knowledge-base id, or null when the parser found no match. */
  canonicalId: string | null;
  /** What the athlete wrote; names the picker. */
  nameRaw: string;
  /** `useKbActivities()`, shared by every card on the screen. */
  kb: AsyncState<KBActivitiesResponse>;
  /** Called with the athlete's pick for an unmatched activity; omit to hide the picker. */
  onPick?: (choice: KBActivityOut) => void;
};

export const NOT_RECOGNISED_YET = "Not recognised yet";

/** The knowledge-base entry behind a canonical id, if the loaded list has it. */
export function kbEntry(kb: KBActivitiesResponse | null, canonicalId: string | null): KBActivityOut | null {
  if (!kb || !canonicalId) return null;
  return kb.items.find((item) => item.id === canonicalId) ?? null;
}

/**
 * Movement chips (grey) and body-part chips in two tiers by the knowledge-base weight (primary
 * from 0.7, secondary below) for the matched activity (docs/DESIGN.md section 7); the tier sits
 * in the title and for assistive tech, and a note says the chips are the entry, not this
 * session's estimate. An unmatched activity says "Not recognised yet" and offers the picker.
 * While the list loads one empty row keeps the card from jumping.
 */
export function KbChips({ canonicalId, nameRaw, kb, onPick }: KbChipsProps) {
  const [picking, setPicking] = useState(false);

  if (canonicalId === null) {
    return (
      <div className="flex min-h-7 flex-wrap items-center gap-2 text-sm text-muted" data-testid="kb-chips">
        <span>{NOT_RECOGNISED_YET}</span>
        {onPick ? (
          <>
            <Button variant="ghost" className="px-2 text-sm" onClick={() => setPicking(true)}>
              {PICKER_TITLE}
            </Button>
            {picking ? (
              <ActivityPicker
                open
                nameRaw={nameRaw}
                onClose={() => setPicking(false)}
                onPick={(choice) => {
                  setPicking(false);
                  onPick(choice);
                }}
              />
            ) : null}
          </>
        ) : null}
      </div>
    );
  }

  if (kb.loading || (!kb.data && !kb.error)) {
    return <div className="min-h-7" aria-busy="true" data-testid="kb-chips" />;
  }

  const entry = kbEntry(kb.data, canonicalId);
  if (!entry) return <div className="min-h-7" data-testid="kb-chips" />;

  const bodyParts = entry.regions.filter((region) => region.region_id !== WHOLE_BODY_ID);
  return (
    <div className="flex min-h-7 flex-col gap-1.5" data-testid="kb-chips">
      {entry.movement_patterns.length > 0 ? (
        <ul className="flex flex-wrap gap-1" aria-label={`${entry.name}: movements`}>
          {entry.movement_patterns.map((movement) => (
            <li key={movement.id} className="rounded-chip bg-surface-muted px-2 py-0.5 text-xs">
              {movement.name}
            </li>
          ))}
        </ul>
      ) : null}
      {bodyParts.length > 0 ? (
        <ul className="flex flex-wrap gap-1" aria-label={`${entry.name}: body parts`}>
          {bodyParts.map((region) => {
            const tier = weightTier(region.weight);
            const word = KB_TIER_LABELS[tier];
            return (
              <li
                key={region.region_id}
                className={cn("rounded-chip px-2 py-0.5 text-xs font-semibold", KB_TIER_CLASSES[tier])}
                title={`${region.name}: ${word.toLowerCase()} body part`}
                data-tier={tier}
              >
                {region.name}
                <span className="sr-only"> ({word.toLowerCase()})</span>
              </li>
            );
          })}
        </ul>
      ) : null}
      {bodyParts.length > 0 ? <p className="text-xs text-muted">{KB_CHIPS_NOTE}</p> : null}
    </div>
  );
}
