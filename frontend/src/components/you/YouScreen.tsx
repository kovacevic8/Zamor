"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { useAthleteCapabilities, useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { GuidanceList } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { Button, ErrorMessage, PageTitle, SCIENCE_LINK_LABEL, Spinner, scienceHref } from "@/components/ui";
import { logout } from "@/lib/api/endpoints";
import { lastDaysRange, useBodyAreas, useDeleteSoreness, useForgetPhrase, useMutation, useSoreness, useVocabulary, useWellness } from "@/lib/phase3/hooks";
import { deleteWellness } from "@/lib/api/endpoints";
import type { SorenessEntry, VocabularyItem, WellnessCheckin } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { EquipmentSection } from "@/components/tennis/EquipmentSection";
import { SharedWithIndicator } from "@/components/sharing/SharingSummaryProvider";
import { SHARING_LINK_CLASS } from "@/components/sharing/SharingScreen";
import { ACCESS_HISTORY_LINK, GUARDIAN_SCREEN_LINK, SHARED_WITH_ME_LINK } from "@/lib/sharing/copy";
import { isMinorOn } from "@/lib/sharing/age";
import { YOUR_DATA_HEADING, YOUR_DATA_LINK } from "@/lib/account/copy";
import { CONNECTIONS_HEADING, CONNECTIONS_LINK } from "@/lib/integrations/copy";
import { AskZamorLink } from "@/components/ask/AskZamorLink";
import { HandednessSetting } from "@/components/tennis/HandednessSetting";
import { BackhandSetting } from "@/components/tennis/BackhandSetting";
import { MaxHeartRateSetting } from "./MaxHeartRateSetting";
import { SportsSetting } from "./SportsSetting";
import { SAVED_PHRASES_HEADING, VocabularyList } from "./VocabularyList";
import { WELLNESS_HEADING, WellnessTable } from "./WellnessTable";
import { AccountSettings } from "./AccountSettings";
import { PrimaryUseSetting } from "./PrimaryUseSetting";
import { MY_RECORD_LINK } from "@/lib/records/copy";
import { TEAMS_TITLE } from "@/lib/teams/copy";

export const YOU_TITLE = "You";
export const SORENESS_HEADING = "Soreness and pain";
export const SORENESS_LIST_LABEL = "Soreness and pain, last 14 days";
export const ABOUT_HEADING = "About";
export const SHARING_HEADING = "Sharing";
export const SHARING_LINK_LABEL = "Sharing and who can see what";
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
 * entries, each with per-entry delete, (Phase 4) the dominant hand and the tennis equipment
 * (Phase 7: only with the `asymmetry` / `equipment` capability, under "Your sports"), (Phase 5) "Shared with N people" and the links to Sharing, the access history, athletes who
 * share with the caller and (adults) Guardian, (Phase 6) "Your data" (export and account
 * deletion, `/you/data`), Connected data (Apple Health import, `/you/connections`) and Ask
 * Zamor, (launch final) account settings (email, its confirmation, email change and the display
 * name), and "Log out". No weight or body-composition fields.
 */
export function YouScreen() {
  const router = useRouter();
  const athlete = useOptionalAthlete();
  const capabilities = useAthleteCapabilities();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const range = today ? lastDaysRange(today) : null;
  const isMinor = athlete ? isMinorOn(athlete, today) : false;

  const vocabulary = useVocabulary();
  const wellness = useWellness(range);
  const soreness = useSoreness(range);
  const bodyAreas = useBodyAreas();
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
      <SharedWithIndicator className="self-start" />

      {/* From `lg` the sections flow into two columns, read down the left one first; a section never splits. */}
      <div className="flex flex-col gap-6 lg:block lg:columns-2 lg:gap-x-[72px] lg:[&>*]:mb-8 lg:[&>*]:break-inside-avoid">
      <section aria-labelledby="you-sharing-heading" className="flex flex-col gap-2">
        <h2 id="you-sharing-heading" className="text-lg font-bold">
          {SHARING_HEADING}
        </h2>
        <nav aria-label={SHARING_HEADING} className="flex flex-col gap-2">
          <Link href="/you/sharing" className={SHARING_LINK_CLASS}>
            <span>{SHARING_LINK_LABEL}</span>
            <span aria-hidden="true">›</span>
          </Link>
          <Link href="/you/sharing/history" className={SHARING_LINK_CLASS}>
            <span>{ACCESS_HISTORY_LINK}</span>
            <span aria-hidden="true">›</span>
          </Link>
          <Link href="/shared" className={SHARING_LINK_CLASS}>
            <span>{SHARED_WITH_ME_LINK}</span>
            <span aria-hidden="true">›</span>
          </Link>
          {!isMinor ? (
            <Link href="/guardian" className={SHARING_LINK_CLASS}>
              <span>{GUARDIAN_SCREEN_LINK}</span>
              <span aria-hidden="true">›</span>
            </Link>
          ) : null}
          {/* Phase 7b: teams and the shared record are adults-only. */}
          {athlete && !isMinor ? (
            <Link href="/teams" className={SHARING_LINK_CLASS}>
              <span>{TEAMS_TITLE}</span>
              <span aria-hidden="true">›</span>
            </Link>
          ) : null}
          {/* Health problems and measurements on /records are every athlete's own log, minors included. */}
          {athlete ? (
            <Link href="/records" className={SHARING_LINK_CLASS}>
              <span>{MY_RECORD_LINK}</span>
              <span aria-hidden="true">›</span>
            </Link>
          ) : null}
        </nav>
      </section>
      <PrimaryUseSetting />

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
            sleep={wellness.data.sleep}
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
        {soreness.data ? <GuidanceList guidanceByArea={soreness.data.guidance_by_area} /> : null}
        {soreness.data ? (
          <SorenessList
            items={soreness.data.items}
            options={bodyAreas.data}
            label={SORENESS_LIST_LABEL}
            deleting={deletingSoreness}
            onDelete={(entry) => void handleDeleteSoreness(entry)}
          />
        ) : null}
      </section>

      <SportsSetting />

      {capabilities.asymmetry ? <HandednessSetting /> : null}
        {/* Backhand: with the playing hand it words which arm a stroke is on (docs/DESIGN.md 16.20). */}
        {capabilities.asymmetry ? <BackhandSetting /> : null}

        <MaxHeartRateSetting />

      {capabilities.equipment ? <EquipmentSection today={today} /> : null}

      <section aria-labelledby="you-connections-heading" className="flex flex-col gap-2">
        <h2 id="you-connections-heading" className="text-lg font-bold">
          {CONNECTIONS_HEADING}
        </h2>
        <Link href="/you/connections" className={SHARING_LINK_CLASS}>
          <span>{CONNECTIONS_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
        <AskZamorLink />
      </section>

      <AccountSettings />

      <section aria-labelledby="you-data-heading" className="flex flex-col gap-2">
        <h2 id="you-data-heading" className="text-lg font-bold">
          {YOUR_DATA_HEADING}
        </h2>
        <Link href="/you/data" className={SHARING_LINK_CLASS}>
          <span>{YOUR_DATA_LINK}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </section>

      <section aria-labelledby="you-about-heading" className="flex flex-col gap-2">
        <h2 id="you-about-heading" className="text-lg font-bold">
          {ABOUT_HEADING}
        </h2>
        <Link href={scienceHref()} className={SHARING_LINK_CLASS} data-testid="you-science-link">
          <span>{SCIENCE_LINK_LABEL}</span>
          <span aria-hidden="true">›</span>
        </Link>
      </section>

      <section aria-labelledby="logout-heading" className="flex flex-col gap-2">
        <h2 id="logout-heading" className="sr-only">
          Log out
        </h2>
        <Button variant="secondary" fullWidth loading={loggingOut} onClick={() => void handleLogout()}>
          Log out
        </Button>
      </section>
      </div>
    </div>
  );
}
