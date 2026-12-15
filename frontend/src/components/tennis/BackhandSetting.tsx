"use client";

import { useState } from "react";
import { useOptionalAthlete, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { ChoiceGroup, ErrorMessage } from "@/components/ui";
import { updateProfile } from "@/lib/api/endpoints";
import type { Backhand } from "@/lib/api/types";
import { BACKHAND_OPTIONS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";
import { BACKHAND_HEADING, BACKHAND_NOTE, BACKHAND_SAVE_ERROR, NOT_SAID_LABEL } from "@/lib/tennis/copy";

const UNSET = "unset";
const OPTIONS: ReadonlyArray<{ value: Backhand | typeof UNSET; label: string }> = [
  ...BACKHAND_OPTIONS,
  { value: UNSET, label: NOT_SAID_LABEL },
];

/**
 * The backhand on /you (`PATCH /auth/profile {backhand}`, migration 0030): one-handed,
 * two-handed or not said. It only words which arm a stroke is on; it is in no load number and
 * no shared view. Renders nothing until the profile has loaded (and outside the provider).
 */
export function BackhandSetting() {
  const athlete = useOptionalAthlete();
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, BACKHAND_SAVE_ERROR);
  // The athlete's last saved (or saving) choice, so the chips answer at once.
  const [pending, setPending] = useState<Backhand | null | undefined>(undefined);
  if (!athlete) return null;
  const current = pending !== undefined ? pending : (athlete.backhand ?? null);

  async function choose(next: Backhand | typeof UNSET) {
    const backhand = next === UNSET ? null : next;
    setPending(backhand);
    const result = await save.run({ backhand });
    // On success the choice stays shown while `GET /auth/me` refreshes; on failure it is undone.
    if (result === null) setPending(undefined);
    else refresh();
  }

  return (
    <section aria-labelledby="backhand-heading" className="flex flex-col gap-2" data-testid="backhand-setting">
      <h2 id="backhand-heading" className="text-lg font-bold">
        {BACKHAND_HEADING}
      </h2>
      <ChoiceGroup
        idPrefix="backhand"
        label={BACKHAND_HEADING}
        hideLabel
        hint={BACKHAND_NOTE}
        options={OPTIONS}
        value={current ?? UNSET}
        disabled={save.busy}
        onChange={(next) => void choose(next)}
      />
      {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
    </section>
  );
}
