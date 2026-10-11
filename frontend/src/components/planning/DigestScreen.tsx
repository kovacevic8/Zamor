"use client";

import Link from "next/link";
import { WeekSelector } from "@/components/load/WeekSelector";
import { ConfidenceOrUnknown } from "@/components/load/LoadStat";
import { Button, Card, EmptyState, ErrorMessage, PageTitle, SourceBadge, Spinner } from "@/components/ui";
import type { CoachDigestItem } from "@/lib/api/types";
import { ESTIMATED_LABEL } from "@/lib/load/format";
import { useWeekStart } from "@/lib/load/useWeekStart";
import {
  BACK_TO_COACH,
  DIGEST_EMPTY_DESCRIPTION,
  DIGEST_EMPTY_TITLE,
  DIGEST_INTRO,
  DIGEST_NOT_WARNINGS,
  DIGEST_ORDER_NOTE,
  DIGEST_TITLE,
  digestThresholdNote,
} from "@/lib/planning/copy";
import { useCoachDigest } from "@/lib/planning/hooks";

function DigestEntryCard({ item }: { item: CoachDigestItem }) {
  const { entry } = item;
  const headingId = `digest-${item.athlete_id}`;
  return (
    <Card as="li" className="flex flex-col gap-2" aria-labelledby={headingId} data-testid="digest-entry">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 id={headingId} className="font-semibold">
          {item.display_name}
        </h2>
        <span className="text-xs font-semibold text-muted">
          {entry.label || ESTIMATED_LABEL} · {entry.unit}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <ConfidenceOrUnknown value={entry.confidence} />
        {entry.source ? <SourceBadge source={entry.source} /> : null}
      </div>
      <ul className="flex list-disc flex-col gap-1 pl-5 text-sm" aria-label={`Observations for ${item.display_name}`}>
        {entry.observations.map((observation, index) => (
          <li key={`${observation.code}-${observation.region_id ?? ""}-${String(index)}`} data-code={observation.code}>
            {observation.text}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">
        Knowledge base version {entry.kb_version} · Engine version {entry.engine_version}
      </p>
    </Card>
  );
}

/**
 * Weekly overview (`/coach/digest?start=`, docs/LOAD_MODEL.md section 10.3): for each athlete who
 * shares Load with the caller and turned the overview option on (adults and minors alike; for a
 * minor a guardian approved it), the
 * engine's fixed-template observations, "Estimated" with confidence and source. Listed in the
 * API's fixed order, never ranked; descriptions to review, never warnings.
 */
export function DigestScreen() {
  const start = useWeekStart();
  const digest = useCoachDigest(start);
  const items = digest.data?.items ?? [];
  return (
    <div className="flex flex-col gap-4">
      <Link href="/coach" className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
        <span aria-hidden="true">&larr;&nbsp;</span>
        {BACK_TO_COACH}
      </Link>
      <PageTitle>{DIGEST_TITLE}</PageTitle>
      <p className="text-sm text-muted">{DIGEST_INTRO}</p>
      <p className="rounded-card bg-surface-muted px-3 py-2 text-sm font-semibold" data-testid="digest-not-warnings">
        {DIGEST_NOT_WARNINGS}
      </p>
      {start ? <WeekSelector start={start} basePath="/coach/digest" /> : null}
      {digest.loading ? <Spinner label="Fetching the weekly overview" /> : null}
      {digest.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{digest.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={digest.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}
      {digest.data ? (
        <p className="text-xs text-muted">
          {digestThresholdNote(digest.data.threshold_pct)} {DIGEST_ORDER_NOTE}
        </p>
      ) : null}
      {digest.data && items.length === 0 ? <EmptyState title={DIGEST_EMPTY_TITLE} description={DIGEST_EMPTY_DESCRIPTION} /> : null}
      {items.length > 0 ? (
        <ul className="flex flex-col gap-3" aria-label={DIGEST_TITLE}>
          {items.map((item) => (
            <DigestEntryCard key={item.athlete_id} item={item} />
          ))}
        </ul>
      ) : null}
    </div>
  );
}
