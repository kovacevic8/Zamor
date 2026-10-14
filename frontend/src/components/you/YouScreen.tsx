"use client";

import Link from "next/link";
import { todayIso } from "@/components/auth/validation";
import { initialOf } from "@/components/layout/AccountMenu";
import { useOptionalAthlete, useOptionalUser } from "@/components/layout/AthleteProvider";
import { useLogout } from "@/components/layout/useLogout";
import { GuidanceList, regionNamesOf } from "@/components/soreness/GuidanceList";
import { SorenessList } from "@/components/soreness/SorenessList";
import { Button, Card, ErrorMessage, PageTitle, Skeleton, SkeletonGroup } from "@/components/ui";
import { APP_NAME } from "@/lib/brand";
import { cn } from "@/lib/cn";
import { lastDaysRange, useDeleteSoreness, useForgetPhrase, useMutation, useSoreness, useVocabulary, useWellness } from "@/lib/phase3/hooks";
import { deleteWellness } from "@/lib/api/endpoints";
import type { SorenessEntry, VocabularyItem, WellnessCheckin } from "@/lib/phase3/types";
import { useHydrated } from "@/lib/useHydrated";
import { EquipmentSection } from "@/components/tennis/EquipmentSection";
import { SharedWithIndicator } from "@/components/sharing/SharingSummaryProvider";
import { ACCESS_HISTORY_LINK, GUARDIAN_SCREEN_LINK, SHARED_WITH_ME_LINK } from "@/lib/sharing/copy";
import { isMinorOn } from "@/lib/sharing/age";
import { YOUR_DATA_HEADING, YOUR_DATA_LINK } from "@/lib/account/copy";
import { CONNECTIONS_HEADING, CONNECTIONS_LINK } from "@/lib/integrations/copy";
import { ASK_LINK, ASK_LINK_HINT } from "@/lib/ask/copy";
import { HandednessSetting } from "@/components/tennis/HandednessSetting";
import { SAVED_PHRASES_HEADING, VocabularyList } from "./VocabularyList";
import { WELLNESS_HEADING, WellnessTable } from "./WellnessTable";
import { AccountSettings } from "./AccountSettings";

export const YOU_TITLE = "You";
export const SORENESS_HEADING = "Soreness and pain";
export const SORENESS_LIST_LABEL = "Soreness and pain, last 14 days";
/** Phase 5: accurate now that sharing exists (was "private to you and not shared with anyone"). */
export const PRIVACY_NOTE =
  "Your check-ins and soreness or pain entries are private unless you share them. You control who sees what on Sharing. Your weekly check-in averages (never your notes) help write “Your week in words”.";
export const SHARING_HEADING = "Sharing";
export const SHARING_LINK_LABEL = "Sharing and who can see what";
export const PROFILE_HEADING = "Profile";
export const ABOUT_HEADING = "About";
/** The landing page's approved "It's not a doctor" line, with what Zamor does in front of it (no load wording: /you is load-free). */
export const ABOUT_TEXT = `${APP_NAME} turns what you log into training estimates. They help you plan training and are not medical advice. If something hurts, talk to a physio or doctor.`;
export const CHECKIN_DELETE_ERROR = "Couldn't delete that check-in. Please try again.";

const CARD_CLASS = "flex flex-col gap-3";
const CARD_HEADING_CLASS = "text-lg leading-snug font-bold tracking-tight";
/** A 44px row link inside a section card (rows are separated by hairlines). */
const ROW_LINK_CLASS =
  "flex min-h-11 items-center justify-between gap-3 rounded-chip px-2 py-2.5 text-sm font-semibold transition-colors hover:bg-surface-muted";

function SectionSkeleton({ label }: { label: string }) {
  return (
    <SkeletonGroup label={label} className="gap-2">
      <Skeleton className="h-4 w-full" />
      <Skeleton className="h-4 w-2/3" />
    </SkeletonGroup>
  );
}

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
 * (Phase 5) "Shared with N people" and the links to Sharing, the access history, athletes who
 * share with the caller and (adults) Guardian, (Phase 6) "Your data" (export and account
 * deletion, `/you/data`), Connected data (Apple Health import, `/you/connections`) and Ask
 * Zamor, (launch final) account settings (email, its confirmation, email change and the display
 * name), and "Log out". No weight or body-composition fields.
 */
export function YouScreen() {
  const athlete = useOptionalAthlete();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const range = today ? lastDaysRange(today) : null;
  const isMinor = athlete ? isMinorOn(athlete, today) : false;

  const vocabulary = useVocabulary();
  const wellness = useWellness(range);
  const soreness = useSoreness(range);
  const { forgetPhrase, deleting: deletingPhrase, error: phraseError } = useForgetPhrase();
  const { deleteSoreness, deleting: deletingSoreness, error: sorenessDeleteError } = useDeleteSoreness();
  const checkinDelete = useMutation(deleteWellness, CHECKIN_DELETE_ERROR);
  const { loggingOut, logOut } = useLogout();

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

  const user = useOptionalUser();

  return (
    <div data-wide className="flex flex-col gap-6">
      <PageTitle eyebrow={athlete?.display_name}>{YOU_TITLE}</PageTitle>
      <SharedWithIndicator className="-mt-3 self-start" />

      {/*
        Section cards. One column below 1024px in reading order; from 1024px two columns
        (profile, sharing, your entries | equipment, connected data, account, your data, about).
        The column wrappers are `display: contents` on small screens so `order` can interleave.
      */}
      <div className="flex flex-col gap-4 lg:grid lg:grid-cols-2 lg:items-start lg:gap-6">
        <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
          <Card as="section" aria-labelledby="you-profile-heading" className={cn(CARD_CLASS, "order-1 lg:order-none")}>
            <h2 id="you-profile-heading" className={CARD_HEADING_CLASS}>
              {PROFILE_HEADING}
            </h2>
            <div className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className="inline-flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-primary text-lg font-bold text-primary-foreground"
              >
                {initialOf(athlete?.display_name)}
              </span>
              <span className="flex min-w-0 flex-col">
                <span className="truncate font-semibold">{athlete?.display_name ?? "\u00a0"}</span>
                {user?.email ? <span className="truncate text-sm text-muted">{user.email}</span> : null}
              </span>
            </div>
            <div className="border-t border-border pt-3">
              <HandednessSetting headingLevel={3} />
            </div>
          </Card>

          <Card as="section" aria-labelledby="you-sharing-heading" className={cn(CARD_CLASS, "order-2 lg:order-none")}>
            <h2 id="you-sharing-heading" className={CARD_HEADING_CLASS}>
              {SHARING_HEADING}
            </h2>
            <p className="text-sm text-muted">{PRIVACY_NOTE}</p>
            <nav aria-label={SHARING_HEADING} className="-mx-2 flex flex-col divide-y divide-border">
              <Link href="/you/sharing" className={ROW_LINK_CLASS}>
                <span>{SHARING_LINK_LABEL}</span>
                <span aria-hidden="true">›</span>
              </Link>
              <Link href="/you/sharing/history" className={ROW_LINK_CLASS}>
                <span>{ACCESS_HISTORY_LINK}</span>
                <span aria-hidden="true">›</span>
              </Link>
              <Link href="/shared" className={ROW_LINK_CLASS}>
                <span>{SHARED_WITH_ME_LINK}</span>
                <span aria-hidden="true">›</span>
              </Link>
              {!isMinor ? (
                <Link href="/guardian" className={ROW_LINK_CLASS}>
                  <span>{GUARDIAN_SCREEN_LINK}</span>
                  <span aria-hidden="true">›</span>
                </Link>
              ) : null}
            </nav>
          </Card>

          <Card as="section" aria-labelledby="phrases-heading" className={cn(CARD_CLASS, "order-3 lg:order-none")}>
            <h2 id="phrases-heading" className={CARD_HEADING_CLASS}>
              {SAVED_PHRASES_HEADING}
            </h2>
            {vocabulary.loading ? <SectionSkeleton label="Fetching your saved phrases" /> : null}
            {vocabulary.error ? <SectionError message={vocabulary.error} onRetry={vocabulary.reload} /> : null}
            {phraseError ? <ErrorMessage>{phraseError}</ErrorMessage> : null}
            {vocabulary.data ? (
              <VocabularyList items={vocabulary.data.items} deleting={deletingPhrase} onDelete={(item) => void handleForget(item)} />
            ) : null}
          </Card>

          <Card as="section" aria-labelledby="wellness-heading" className={cn(CARD_CLASS, "order-4 lg:order-none")}>
            <h2 id="wellness-heading" className={CARD_HEADING_CLASS}>
              {WELLNESS_HEADING}
            </h2>
            {range === null || wellness.loading ? <SectionSkeleton label="Fetching your check-ins" /> : null}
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
          </Card>

          <Card as="section" aria-labelledby="you-soreness-heading" className={cn(CARD_CLASS, "order-5 lg:order-none")}>
            <h2 id="you-soreness-heading" className={CARD_HEADING_CLASS}>
              {SORENESS_HEADING}
            </h2>
            {range === null || soreness.loading ? <SectionSkeleton label="Fetching your entries" /> : null}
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
          </Card>
        </div>

        <div className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
          <Card className="order-6 lg:order-none">
            <EquipmentSection today={today} />
          </Card>

          <Card as="section" aria-labelledby="you-connections-heading" className={cn(CARD_CLASS, "order-7 lg:order-none")}>
            <h2 id="you-connections-heading" className={CARD_HEADING_CLASS}>
              {CONNECTIONS_HEADING}
            </h2>
            <div className="-mx-2 flex flex-col divide-y divide-border">
              <Link href="/you/connections" className={ROW_LINK_CLASS}>
                <span>{CONNECTIONS_LINK}</span>
                <span aria-hidden="true">›</span>
              </Link>
              <Link href="/ask" className={ROW_LINK_CLASS} data-testid="ask-zamor-link">
                <span className="flex flex-col">
                  <span>{ASK_LINK}</span>
                  <span className="font-normal text-muted">{ASK_LINK_HINT}</span>
                </span>
                <span aria-hidden="true">›</span>
              </Link>
            </div>
          </Card>

          <Card className={cn(CARD_CLASS, "order-8 lg:order-none")}>
            <AccountSettings />
            <section aria-labelledby="logout-heading" className="border-t border-border pt-4">
              <h2 id="logout-heading" className="sr-only">
                Log out
              </h2>
              <Button variant="secondary" fullWidth loading={loggingOut} onClick={() => void logOut()}>
                Log out
              </Button>
            </section>
          </Card>

          <Card as="section" aria-labelledby="you-data-heading" className={cn(CARD_CLASS, "order-9 lg:order-none")}>
            <h2 id="you-data-heading" className={CARD_HEADING_CLASS}>
              {YOUR_DATA_HEADING}
            </h2>
            <div className="-mx-2">
              <Link href="/you/data" className={ROW_LINK_CLASS}>
                <span>{YOUR_DATA_LINK}</span>
                <span aria-hidden="true">›</span>
              </Link>
            </div>
          </Card>

          <Card as="section" aria-labelledby="you-about-heading" className={cn(CARD_CLASS, "order-10 lg:order-none")}>
            <h2 id="you-about-heading" className={CARD_HEADING_CLASS}>
              {ABOUT_HEADING}
            </h2>
            <p className="text-sm text-muted">{ABOUT_TEXT}</p>
            <div className="-mx-2 flex flex-col divide-y divide-border">
              <Link href="/terms" className={ROW_LINK_CLASS}>
                <span>Terms</span>
                <span aria-hidden="true">›</span>
              </Link>
              <Link href="/privacy" className={ROW_LINK_CLASS}>
                <span>Privacy notice</span>
                <span aria-hidden="true">›</span>
              </Link>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
