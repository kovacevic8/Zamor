"use client";

import { useState } from "react";
import { useAthleteHandedness, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { ChoiceGroup, ErrorMessage } from "@/components/ui";
import { updateProfile } from "@/lib/api/endpoints";
import type { Handedness } from "@/lib/api/types";
import { HANDEDNESS_OPTIONS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";
import { HANDEDNESS_HEADING, HANDEDNESS_NOTE, HANDEDNESS_SAVE_ERROR, NOT_SAID_LABEL } from "@/lib/tennis/copy";

const UNSET = "unset";
const OPTIONS: ReadonlyArray<{ value: Handedness | typeof UNSET; label: string }> = [
  ...HANDEDNESS_OPTIONS,
  { value: UNSET, label: NOT_SAID_LABEL },
];

/**
 * The dominant hand on /you (`PATCH /auth/profile {handedness}`), which switches on the
 * dominant/non-dominant split of the shoulder, elbow and forearm estimates. The split numbers
 * do not depend on it (it only names the side), so nothing is recomputed.
 */
export function HandednessSetting({ headingLevel = 2 }: { headingLevel?: 2 | 3 } = {}) {
  const Heading = headingLevel === 2 ? "h2" : "h3";
  const stored = useAthleteHandedness();
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, HANDEDNESS_SAVE_ERROR);
  // The athlete's last saved (or saving) choice, so the chips answer at once.
  const [pending, setPending] = useState<Handedness | null | undefined>(undefined);
  const current = pending !== undefined ? pending : (stored ?? null);

  async function choose(next: Handedness | typeof UNSET) {
    const handedness = next === UNSET ? null : next;
    setPending(handedness);
    const result = await save.run({ handedness });
    // On success the choice stays shown while `GET /auth/me` refreshes; on failure it is undone.
    if (result === null) setPending(undefined);
    else refresh();
  }

  return (
    <section aria-labelledby="handedness-heading" className="flex flex-col gap-2" data-testid="handedness-setting">
      <Heading id="handedness-heading" className={headingLevel === 2 ? "text-lg font-bold" : "text-sm font-semibold"}>
        {HANDEDNESS_HEADING}
      </Heading>
      <ChoiceGroup
        labelVisuallyHidden
        idPrefix="handedness"
        label={HANDEDNESS_HEADING}
        hint={HANDEDNESS_NOTE}
        options={OPTIONS}
        value={current ?? UNSET}
        disabled={save.busy}
        onChange={(next) => void choose(next)}
      />
      {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
    </section>
  );
}
