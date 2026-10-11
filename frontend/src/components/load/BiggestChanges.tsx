import Link from "next/link";
import { Card } from "@/components/ui";
import { VS_LAST_WEEK, formatSignedPct } from "@/lib/load/format";
import type { RegionValue } from "@/lib/load/regionValues";
import { CompactLoadValue } from "./LoadStat";
import { DROPPED_TO_ZERO, droppedToZero } from "./RegionList";

type BiggestChangesProps = {
  /** Up to three regions, largest absolute change first (`biggestChanges`). */
  rows: RegionValue[];
  /** True when the previous week loaded, so an empty list means "nothing moved". */
  hadPrevious: boolean;
  hrefFor: (regionId: string) => string;
};

export const BIGGEST_CHANGES_HEADING = `Biggest changes ${VS_LAST_WEEK}`;
export const NO_PREVIOUS_WEEK_CHANGES = "No previous week to compare with yet.";
export const NO_CHANGES_MESSAGE = "No region had an estimate in both weeks.";

/** The "Biggest changes vs last week" card (docs/DESIGN.md section 6), deltas in neutral text. */
export function BiggestChanges({ rows, hadPrevious, hrefFor }: BiggestChangesProps) {
  return (
    <Card as="section" aria-labelledby="biggest-changes-heading" className="flex flex-col gap-2">
      <h2 id="biggest-changes-heading" className="text-lg font-bold">
        {BIGGEST_CHANGES_HEADING}
      </h2>
      {!hadPrevious ? (
        <p className="text-sm text-muted">{NO_PREVIOUS_WEEK_CHANGES}</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted">{NO_CHANGES_MESSAGE}</p>
      ) : (
        <ol className="flex flex-col" aria-label={BIGGEST_CHANGES_HEADING}>
          {rows.map((row) => (
            <li key={row.id}>
              <Link
                href={hrefFor(row.id)}
                className="flex min-h-14 items-center justify-between gap-3 border-t border-border py-2 first:border-t-0"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="truncate text-sm font-semibold">{row.name}</span>
                  {droppedToZero(row) ? (
                    <span className="text-sm font-semibold" data-testid="change-pct">
                      {DROPPED_TO_ZERO.charAt(0).toUpperCase()}
                      {DROPPED_TO_ZERO.slice(1)}
                    </span>
                  ) : (
                    <span className="text-xl font-black tabular-nums" data-testid="change-pct">
                      {formatSignedPct(row.deltaPct)}{" "}
                      <span className="text-xs font-medium text-muted">{VS_LAST_WEEK}</span>
                    </span>
                  )}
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
