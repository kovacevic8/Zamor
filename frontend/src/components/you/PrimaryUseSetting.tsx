"use client";

import { useState } from "react";
import { useOptionalAthlete, useOptionalUser, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { ChoiceGroup, ErrorMessage } from "@/components/ui";
import { PRIMARY_USE_VALUES } from "@/components/auth/validation";
import { updateProfile } from "@/lib/api/endpoints";
import type { PrimaryUse } from "@/lib/api/types";
import { PRIMARY_USE_ADULTS_ONLY, PRIMARY_USE_LEGEND } from "@/lib/auth/copy";
import { PRIMARY_USE_LABELS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";

export const PRIMARY_USE_SAVE_ERROR = "Couldn't save that. Please try again.";

/**
 * "How will you use Zamor?" on /you (`PATCH /auth/profile {primary_use}`, Phase 7b): picks the
 * home screen only. Under 18 only "As an athlete" is offered (the API answers `403 adults_only`
 * to anything else), so the setting is shown to adults only.
 */
export function PrimaryUseSetting() {
  const athlete = useOptionalAthlete();
  const user = useOptionalUser();
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, PRIMARY_USE_SAVE_ERROR, (_status, code) => (code === "adults_only" ? PRIMARY_USE_ADULTS_ONLY : null));
  const [pending, setPending] = useState<PrimaryUse | undefined>(undefined);
  if (!athlete || athlete.is_minor || !user) return null;
  const current = pending ?? user.primary_use;

  async function choose(next: PrimaryUse) {
    setPending(next);
    const result = await save.run({ primary_use: next });
    if (result === null) setPending(undefined);
    else refresh();
  }

  return (
    <section aria-labelledby="primary-use-heading" className="flex flex-col gap-2" data-testid="primary-use-setting">
      <h2 id="primary-use-heading" className="text-lg font-bold">
        {PRIMARY_USE_LEGEND}
      </h2>
      <ChoiceGroup
        idPrefix="primary-use"
        label={PRIMARY_USE_LEGEND}
        hideLabel
        options={PRIMARY_USE_VALUES.map((value) => ({ value, label: PRIMARY_USE_LABELS[value] }))}
        value={current}
        disabled={save.busy}
        onChange={(next) => void choose(next)}
      />
      {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
    </section>
  );
}
