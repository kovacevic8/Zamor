"use client";

import Link from "next/link";
import { Button, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { useRecovery } from "@/lib/integrations/hooks";
import { CONNECT_LINK, EMPTY_HEADING, EMPTY_TEXT, HRV_TWO_CARDS_NOTE, RECOVERY_INTRO, RECOVERY_TITLE, TRY_AGAIN, engineLine } from "@/lib/recovery/copy";
import { toIsoDate } from "@/lib/load/week";
import { useIllnessNotes } from "@/lib/recovery/illnessHooks";
import { IllnessNotes } from "./IllnessNotes";
import { RecoveryCard } from "./RecoveryCard";

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

/**
 * Recovery (`/recovery`, Phase 6, AC6.3): resting heart rate, heart rate variability and sleep,
 * each as a 7-day average against the athlete's own 28 days. Descriptive only, owner-only (never shared). Under
 * the cards, the athlete's illness notes (shown with or without imported values); the days with
 * a note are marked on each 28-day line.
 */
export function RecoveryScreen() {
  const recovery = useRecovery();
  // The API's `today` (athlete's timezone); if the recovery values could not be fetched, the
  // device's date, so illness notes can still be read and added.
  const today = recovery.data?.today ?? (recovery.error ? toIsoDate(new Date()) : null);
  const illness = useIllnessNotes(today);
  const illnessDates = illness.data?.dates ?? [];
  const metrics = recovery.data?.metrics ?? [];
  const hasValues = (metric: (typeof metrics)[number]) => metric.summary.latest_value !== null || metric.series.length > 0;
  const nothingYet = recovery.data !== null && !metrics.some(hasValues);
  // Apple's SDNN and the providers' RMSSD are different measures, each on its own card.
  const bothHrv = metrics.some((metric) => metric.metric === "hrv_sdnn" && hasValues(metric)) && metrics.some((metric) => metric.metric === "hrv_rmssd" && hasValues(metric));

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{RECOVERY_TITLE}</PageTitle>
      <p className="text-sm text-muted">{RECOVERY_INTRO}</p>

      {recovery.loading ? (
        <div className="flex justify-center py-6">
          <Spinner label="Fetching your recovery values" />
        </div>
      ) : null}
      {recovery.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{recovery.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={recovery.reload}>
              {TRY_AGAIN}
            </Button>
          </div>
        </div>
      ) : null}

      {recovery.data && nothingYet ? (
        <EmptyState
          title={EMPTY_HEADING}
          description={EMPTY_TEXT}
          action={
            <Link href="/you/connections" className={LINK_CLASS}>
              {CONNECT_LINK}
            </Link>
          }
        />
      ) : null}

      {recovery.data && !nothingYet ? (
        <>
          {bothHrv ? (
            <p className="rounded-card bg-primary-soft p-3 text-sm" data-testid="hrv-two-cards-note">
              {HRV_TWO_CARDS_NOTE}
            </p>
          ) : null}
          {metrics.map((metric) => (
            <RecoveryCard key={metric.metric} metric={metric} today={recovery.data?.today ?? ""} illnessDates={illnessDates} />
          ))}
          <Link href="/you/connections" className={LINK_CLASS}>
            {CONNECT_LINK}
          </Link>
        </>
      ) : null}

      {today ? <IllnessNotes notes={illness} today={today} /> : null}

      {recovery.data ? <p className="text-xs text-muted">{engineLine(recovery.data.engine_version)}</p> : null}
    </div>
  );
}
