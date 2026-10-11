"use client";

import Link from "next/link";
import { Button, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { useRecovery } from "@/lib/integrations/hooks";
import { CONNECT_LINK, EMPTY_HEADING, EMPTY_TEXT, RECOVERY_INTRO, RECOVERY_TITLE, TRY_AGAIN, engineLine } from "@/lib/recovery/copy";
import { RecoveryCard } from "./RecoveryCard";

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

/**
 * Recovery (`/recovery`, Phase 6, AC6.3): resting heart rate, heart rate variability and sleep,
 * each against the athlete's own 28 days. Descriptive only, owner-only (never shared).
 */
export function RecoveryScreen() {
  const recovery = useRecovery();
  const metrics = recovery.data?.metrics ?? [];
  const nothingYet = recovery.data !== null && metrics.every((metric) => metric.summary.latest_value === null && metric.series.length === 0);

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
          {metrics.map((metric) => (
            <RecoveryCard key={metric.metric} metric={metric} today={recovery.data?.today ?? ""} />
          ))}
          <Link href="/you/connections" className={LINK_CLASS}>
            {CONNECT_LINK}
          </Link>
        </>
      ) : null}

      {recovery.data ? <p className="text-xs text-muted">{engineLine(recovery.data.engine_version)}</p> : null}
    </div>
  );
}
