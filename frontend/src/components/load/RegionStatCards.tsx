import Link from "next/link";
import { cn } from "@/lib/cn";
import { LOAD_LEVEL_LABELS } from "@/lib/load/levels";
import type { RegionHighlights, RegionValue } from "@/lib/load/regionValues";
import { CompactLoadValue } from "./LoadStat";

type RegionStatCardsProps = {
  highlights: RegionHighlights;
  /** Builds the link to a region's detail (`/body?start=...&region=...`). */
  hrefFor: (regionId: string) => string;
};

export const REST_LABEL = "Rest";
export const NOTHING_YET_LABEL = "Nothing yet";

type CardSpec = {
  key: keyof RegionHighlights;
  label: string;
  row: RegionValue | null;
  /** What to say when there is no region for the slot. */
  empty: string;
  className: string;
  valueClassName: string;
};

/**
 * The three stat cards of Today (docs/DESIGN.md section 4): the most loaded region, the next
 * highest and the least loaded (lowest non-zero). Each card links to the region's detail and
 * shows the estimate with its unit and confidence plus the region's own level word (relative
 * to the other regions this week), never a bare number or a label standing in for a level.
 */
export function RegionStatCards({ highlights, hrefFor }: RegionStatCardsProps) {
  const cards: CardSpec[] = [
    {
      key: "mostLoaded",
      label: "Most loaded",
      row: highlights.mostLoaded,
      empty: NOTHING_YET_LABEL,
      className: "bg-primary-strong text-primary-foreground",
      valueClassName: "[&_*]:text-primary-foreground [&_[aria-hidden]]:border-primary-foreground [&_.bg-muted]:bg-primary-foreground",
    },
    {
      key: "nextHighest",
      label: "Next highest",
      row: highlights.nextHighest,
      empty: NOTHING_YET_LABEL,
      className: "bg-primary-soft text-foreground",
      valueClassName: "",
    },
    {
      key: "leastLoaded",
      label: "Least loaded",
      row: highlights.leastLoaded,
      empty: REST_LABEL,
      className: "bg-surface text-foreground shadow-card",
      valueClassName: "",
    },
  ];

  return (
    <ul className="grid grid-cols-3 gap-2" aria-label="Regions at a glance">
      {cards.map((card) => (
        <li key={card.key} className="min-w-0">
          {card.row ? (
            <Link
              href={hrefFor(card.row.id)}
              className={cn("flex min-h-11 h-full flex-col gap-1 rounded-card p-3", card.className)}
              data-stat-card={card.key}
            >
              <span className="text-[10px] font-semibold tracking-wide uppercase opacity-80">{card.label}</span>
              <span className="line-clamp-2 text-sm leading-tight font-bold">{card.row.name}</span>
              <span className="text-xs font-medium opacity-90" data-testid="stat-card-level">
                <span className="sr-only">Level: </span>
                {LOAD_LEVEL_LABELS[card.row.level]}
              </span>
              <CompactLoadValue
                value={card.row.value}
                confidence={card.row.region.confidence}
                align="start"
                className={cn("mt-auto", card.valueClassName)}
              />
            </Link>
          ) : (
            <div
              className={cn("flex min-h-11 h-full flex-col gap-1 rounded-card p-3", card.className)}
              data-stat-card={card.key}
            >
              <span className="text-[10px] font-semibold tracking-wide uppercase opacity-80">{card.label}</span>
              <span className="text-sm leading-tight font-bold">{card.empty}</span>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
