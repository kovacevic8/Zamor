import Link from "next/link";
import { Card } from "@/components/ui";
import { VS_LAST_WEEK, formatSignedPct } from "@/lib/load/format";
import type { RegionValue } from "@/lib/load/regionValues";
import { CompactLoadValue } from "./LoadStat";

type BiggestChangesProps = {
  /** Up to three regions, largest absolute change first (`biggestChanges`: meaningful changes only). */
  rows: RegionValue[];
  /** True when the previous week loaded, so an empty list means "nothing moved". */
  hadPrevious: boolean;
  hrefFor: (regionId: string) => string;
};

export const BIGGEST_CHANGES_HEADING = `Biggest changes ${VS_LAST_WEEK}`;
export const NO_PREVIOUS_WEEK_CHANGES = "No previous week to compare with yet.";
export const NO_CHANGES_TITLE = "No notable changes";
export const NO_CHANGES_MESSAGE = "No region with an estimate in both weeks changed by 5% or more.";

/**
 * The "Biggest changes vs last week" card (docs/DESIGN.md section 6), deltas in neutral text.
 * Lists only regions with an estimate this week whose change rounds to 5% or more; a region
 * that dropped to 0 is described in the full region list on Body instead.
 */
export function BiggestChanges({ rows, hadPrevious, hrefFor }: BiggestChangesProps) {
  return (
    <Card as="section" aria-labelledby="biggest-changes-heading" className="flex flex-col gap-2">
      <h2 id="biggest-changes-heading" className="text-lg leading-snug font-bold tracking-tight">
        {BIGGEST_CHANGES_HEADING}
      </h2>
      {!hadPrevious || rows.length === 0 ? (
        <div className="flex flex-col gap-0.5 rounded-chip bg-surface-muted/60 px-4 py-4 text-sm" data-testid="biggest-changes-empty">
          {hadPrevious ? <p className="font-semibold">{NO_CHANGES_TITLE}</p> : null}
          <p className="text-muted">{hadPrevious ? NO_CHANGES_MESSAGE : NO_PREVIOUS_WEEK_CHANGES}</p>
        </div>
      ) : (
        <ol className="flex flex-col" aria-label={BIGGEST_CHANGES_HEADING}>
          {rows.map((row) => (
            <li key={row.id} className="border-t border-border first:border-t-0">
              <Link
                href={hrefFor(row.id)}
                className="-mx-2 flex min-h-14 items-center justify-between gap-3 rounded-chip px-2 py-2 transition-colors hover:bg-surface-muted"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="truncate text-sm font-semibold">{row.name}</span>
                  <span className="text-xl font-black tabular-nums" data-testid="change-pct">
                    {formatSignedPct(row.deltaPct)}{" "}
                    <span className="text-xs font-medium text-muted">{VS_LAST_WEEK}</span>
                  </span>
                </span>
                <CompactLoadValue value={row.value} confidence={row.region.confidence} className="shrink-0" />
              </Link>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
