import Link from "next/link";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";
import { formatAiEstimatedCount } from "@/lib/load/format";
import { LOAD_LEVEL_CLASSES, LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import type { RegionValue } from "@/lib/load/regionValues";
import { regionShortName } from "@/lib/load/regions";

export const CARRYING_MOST_LABEL = "Carrying the most";
export const CARRYING_MOST_EMPTY = "No region estimates yet";

/**
 * How much of the week the body picture rests on, as a short label beside it only when something
 * is missing: "1 of 6 activities matched". Null when every activity was matched or the counts
 * are not known.
 */
export function matchedNote(matched: number | null | undefined, total: number | null | undefined, aiEstimated: number | null | undefined = 0): string | null {
  if (matched === null || matched === undefined || total === null || total === undefined) return null;
  if (total <= 0 || total - matched <= 0) return null;
  // An AI-estimated activity is in the total but is neither matched nor missing: it is named.
  if (aiEstimated && aiEstimated > 0) return `${String(matched)} of ${String(total)} activities matched, ${formatAiEstimatedCount(aiEstimated)}`;
  return `${String(matched)} of ${String(total)} activities matched`;
}
export const OPEN_BODY_LABEL = "Open body";
/** How many regions the list names. */
export const CARRYING_MOST_COUNT = 4;

type CarryingMostListProps = {
  /** The week's regions, largest first (`rankRegions`). */
  ranked: readonly RegionValue[];
  /** Makes the list's label unique when two lists are on one page. */
  id?: string;
  className?: string;
  /** The week's matched and total activities (`weekActivityCounts`), for `matchedNote`. */
  matched?: number | null;
  activities?: number | null;
  /** How many of those were estimated by AI (`weekAiEstimated`). */
  aiEstimated?: number | null;
  /** Makes the note a link to where the activities that were not included are listed (Body). */
  noteHref?: string;
};

/**
 * The label and the four regions with the most estimated load this week (short name, a dot in
 * the level's colour, the level word). `rankRegions` is the same ranking and levels as the body
 * map and the region list; nothing is computed here, and no numbers are shown: those are one tap
 * away on Body and under "All regions". What a level is compared with is on the Science page
 * (the body's info control links to it) and in the body map's accessible description.
 */
export function CarryingMostList({ ranked, id = "carrying-most-label", className, matched, activities, aiEstimated, noteHref }: CarryingMostListProps) {
  const top = ranked.filter((row) => row.value > 0).slice(0, CARRYING_MOST_COUNT);
  const note = matchedNote(matched, activities, aiEstimated);
  const label = "font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase";
  return (
    <div className={cn("flex min-w-0 flex-col gap-3.5", className)}>
      <p id={id} className={label}>
        {CARRYING_MOST_LABEL}
      </p>
      {top.length > 0 ? (
        <ol aria-labelledby={id} className="flex flex-col gap-3.5">
          {top.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center justify-between gap-x-2" data-carrying={row.id}>
              <span className="flex items-center gap-2" title={row.name}>
                <span aria-hidden="true" className={cn("h-2 w-2 shrink-0 rounded-full", LOAD_LEVEL_CLASSES[row.level])} />
                <span className="whitespace-nowrap">{regionShortName(row.id)}</span>
              </span>
              {/* On its own line (right) when the name leaves no room. */}
              <span className="ml-auto text-[13px] leading-[18px] whitespace-nowrap text-muted lg:text-sm lg:leading-5">{LOAD_LEVEL_LABELS[row.level]}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className={label} data-testid="carrying-empty">
          {CARRYING_MOST_EMPTY}
        </p>
      )}
      {note ? (
        <p className={label} data-testid="carrying-matched-note">
          {noteHref ? (
            <a href={noteHref} className="underline underline-offset-4 hover:text-foreground">
              {note}
            </a>
          ) : (
            note
          )}
        </p>
      ) : null}
    </div>
  );
}

type CarryingMostProps = {
  /** The week's regions, largest first (`rankRegions`). */
  ranked: readonly RegionValue[];
  /** Where "Open body" goes (`/body` for the shown week). */
  bodyHref: string;
  /** The body map's info control (`LoadInfo`), beside "Open body". */
  info?: ReactNode;
  /** The week's matched and total activities, for the note under the list. */
  matched?: number | null;
  activities?: number | null;
  /** How many of those were estimated by AI (`weekAiEstimated`). */
  aiEstimated?: number | null;
};

/**
 * "Carrying the most" beside the body on Today (design/zamor-handoff-v3 app-today, web-today):
 * the list (`CarryingMostList`), and under it the Low to High scale that explains the colours and
 * "Open body". Two blocks: on phones a column to the left of the figure (list on top, scale at
 * the bottom); from `lg` the list sits top left of the figure and the scale bottom right
 * (`.app-figure-aside` in app.css).
 */
export function CarryingMost({ ranked, bodyHref, info, matched, activities, aiEstimated }: CarryingMostProps) {
  return (
    <>
      <CarryingMostList ranked={ranked} className="app-figure-top" matched={matched} activities={activities} aiEstimated={aiEstimated} />
      <div className="app-figure-bottom flex flex-col gap-1.5">
        <div aria-hidden="true" className="app-heat-scale" />
        <div aria-hidden="true" className="flex items-center justify-between font-mono text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">
          <span>Low</span>
          <span>High</span>
        </div>
        <div className="flex items-center justify-between">
          <Link href={bodyHref} className="inline-flex min-h-11 items-center text-[13px] leading-[18px] text-[var(--app-link)] lg:text-sm lg:leading-5">
            {OPEN_BODY_LABEL}&nbsp;<span aria-hidden="true">&rsaquo;</span>
          </Link>
          {info}
        </div>
      </div>
    </>
  );
}
