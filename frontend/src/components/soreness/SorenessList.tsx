import { Button } from "@/components/ui";
import { dayShort } from "@/lib/load/week";
import { SEVERITY_MAX, SORENESS_KIND_LABELS, describeRating } from "@/lib/phase3/copy";
import type { SorenessEntry } from "@/lib/phase3/types";

type SorenessListProps = {
  items: SorenessEntry[];
  /** Omitted for a read-only list (entries shared with a coach or physio): no delete buttons. */
  onDelete?: (entry: SorenessEntry) => void;
  deleting?: boolean;
  /** Accessible name of the list. */
  label: string;
};

export const NO_SORENESS_ENTRIES = "Nothing logged in the last 14 days.";
export const DELETE_ENTRY_LABEL = "Delete";

/** The accessible name of a row's delete button. */
export function deleteEntryLabel(entry: SorenessEntry): string {
  return `Delete ${SORENESS_KIND_LABELS[entry.kind].toLowerCase()} for ${entry.region_name} on ${dayShort(entry.date)}`;
}

/** Recent soreness and pain entries, newest first: date · region · kind · severity · note, with delete. */
export function SorenessList({ items, onDelete, deleting = false, label }: SorenessListProps) {
  const sorted = [...items].sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
  if (sorted.length === 0) return <p className="text-sm text-muted">{NO_SORENESS_ENTRIES}</p>;
  return (
    <ul className="flex flex-col gap-1" aria-label={label}>
      {sorted.map((entry) => (
        <li
          key={entry.id}
          className="flex min-h-14 items-center justify-between gap-3 rounded-card bg-surface px-3 py-2 shadow-card"
          data-testid="soreness-entry"
          data-region-id={entry.region_id}
        >
          <span className="flex min-w-0 flex-col gap-0.5 text-sm">
            <span>
              <span className="font-semibold">{dayShort(entry.date)}</span> · {entry.region_name}
            </span>
            <span className="text-muted">
              {SORENESS_KIND_LABELS[entry.kind]} · <span className="tabular-nums">{describeRating(entry.severity, SEVERITY_MAX)}</span>
              {entry.note ? <> · {entry.note}</> : null}
            </span>
          </span>
          {onDelete ? (
            <Button
              variant="ghost"
              className="shrink-0 px-2 text-sm"
              aria-label={deleteEntryLabel(entry)}
              disabled={deleting}
              onClick={() => onDelete(entry)}
            >
              {DELETE_ENTRY_LABEL}
            </Button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
