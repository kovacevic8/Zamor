"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { GuidanceList, regionNamesOf } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { Button, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { logout } from "@/lib/api/endpoints";
import { lastDaysRange, useDeleteSoreness, useForgetPhrase, useMutation, useSoreness, useVocabulary, useWellness } from "@/lib/phase3/hooks";
import { deleteWellness } from "@/lib/api/endpoints";
import type { SorenessEntry, VocabularyItem, WellnessCheckin } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { EquipmentSection } from "@/components/tennis/EquipmentSection";
import { HandednessSetting } from "@/components/tennis/HandednessSetting";
import { SAVED_PHRASES_HEADING, VocabularyList } from "./VocabularyList";
import { WELLNESS_HEADING, WellnessTable } from "./WellnessTable";

export const YOU_TITLE = "You";
export const SORENESS_HEADING = "Soreness and pain";
export const SORENESS_LIST_LABEL = "Soreness and pain, last 14 days";
export const PRIVACY_NOTE =
  "Your check-ins and soreness or pain entries are private to you and not shared with anyone. Your weekly check-in averages (never your notes) help write “Your week in words”.";
export const CHECKIN_DELETE_ERROR = "Couldn't delete that check-in. Please try again.";

function SectionError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="flex flex-col gap-2">
      <ErrorMessage>{message}</ErrorMessage>
      <div>
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      </div>
    </div>
  );
}

/**
 * The profile screen (`/you`, docs/PROGRESS.md Phase 3 T5a): the athlete's saved phrases, the
 * last 14 days of check-ins with the 28-day means, the last 14 days of soreness and pain
 * entries, each with per-entry delete, (Phase 4) the dominant hand and the tennis equipment,
 * and "Log out". No weight or body-composition fields.
 */
export function YouScreen() {
  const router = useRouter();
  const athlete = useOptionalAthlete();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const range = today ? lastDaysRange(today) : null;

  const vocabulary = useVocabulary();
  const wellness = useWellness(range);
  const soreness = useSoreness(range);
  const { forgetPhrase, deleting: deletingPhrase, error: phraseError } = useForgetPhrase();
  const { deleteSoreness, deleting: deletingSoreness, error: sorenessDeleteError } = useDeleteSoreness();
  const checkinDelete = useMutation(deleteWellness, CHECKIN_DELETE_ERROR);
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleForget(item: VocabularyItem) {
    if ((await forgetPhrase(item.id)) === null) return;
    vocabulary.reload();
  }

  async function handleDeleteCheckin(item: WellnessCheckin) {
    if ((await checkinDelete.run(item.date)) === null) return;
    wellness.reload();
  }

  async function handleDeleteSoreness(entry: SorenessEntry) {
    if ((await deleteSoreness(entry.id)) === null) return;
    soreness.reload();
  }

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // The cookie may already be gone; either way the athlete asked to leave.
    }
    router.replace("/login");
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-6">
      <PageTitle eyebrow={athlete?.display_name}>{YOU_TITLE}</PageTitle>
      <p className="text-sm text-muted">{PRIVACY_NOTE}</p>

      <section aria-labelledby="phrases-heading" className="flex flex-col gap-2">
        <h2 id="phrases-heading" className="text-lg font-bold">
          {SAVED_PHRASES_HEADING}
        </h2>
        {vocabulary.loading ? (
          <div className="flex justify-center py-2">
            <Spinner label="Fetching your saved phrases" />
          </div>
        ) : null}
        {vocabulary.error ? <SectionError message={vocabulary.error} onRetry={vocabulary.reload} /> : null}
        {phraseError ? <ErrorMessage>{phraseError}</ErrorMessage> : null}
        {vocabulary.data ? (
          <VocabularyList items={vocabulary.data.items} deleting={deletingPhrase} onDelete={(item) => void handleForget(item)} />
        ) : null}
      </section>

      <section aria-labelledby="wellness-heading" className="flex flex-col gap-2">
        <h2 id="wellness-heading" className="text-lg font-bold">
          {WELLNESS_HEADING}
        </h2>
        {range === null || wellness.loading ? (
          <div className="flex justify-center py-2">
            <Spinner label="Fetching your check-ins" />
          </div>
        ) : null}
        {wellness.error ? <SectionError message={wellness.error} onRetry={wellness.reload} /> : null}
        {checkinDelete.error ? <ErrorMessage>{checkinDelete.error}</ErrorMessage> : null}
        {wellness.data ? (
          <WellnessTable
            items={wellness.data.items}
            baselines={wellness.data.baselines}
            deleting={checkinDelete.busy}
            onDelete={(item) => void handleDeleteCheckin(item)}
          />
        ) : null}
      </section>

      <section aria-labelledby="you-soreness-heading" className="flex flex-col gap-2">
        <h2 id="you-soreness-heading" className="text-lg font-bold">
          {SORENESS_HEADING}
        </h2>
        {range === null || soreness.loading ? (
          <div className="flex justify-center py-2">
            <Spinner label="Fetching your entries" />
          </div>
        ) : null}
        {soreness.error ? <SectionError message={soreness.error} onRetry={soreness.reload} /> : null}
        {sorenessDeleteError ? <ErrorMessage>{sorenessDeleteError}</ErrorMessage> : null}
        {soreness.data ? <GuidanceList guidanceByRegion={soreness.data.guidance_by_region} names={regionNamesOf(soreness.data.items)} /> : null}
        {soreness.data ? (
          <SorenessList
            items={soreness.data.items}
            label={SORENESS_LIST_LABEL}
            deleting={deletingSoreness}
            onDelete={(entry) => void handleDeleteSoreness(entry)}
          />
        ) : null}
      </section>

      <HandednessSetting />

      <EquipmentSection today={today} />

      <section aria-labelledby="logout-heading" className="flex flex-col gap-2">
        <h2 id="logout-heading" className="sr-only">
          Log out
        </h2>
        <Button variant="secondary" fullWidth loading={loggingOut} onClick={() => void handleLogout()}>
          Log out
        </Button>
      </section>
    </div>
  );
}
