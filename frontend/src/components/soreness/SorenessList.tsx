import { Button } from "@/components/ui";
import { dayShort } from "@/lib/load/week";
import { SEVERITY_MAX, SORENESS_KIND_LABELS, areaWithSide, describeRating } from "@/lib/phase3/copy";
import type { BodyAreasResponse, SorenessEntry } from "@/lib/phase3/types";

type SorenessListProps = {
  items: SorenessEntry[];
  /** `GET /soreness/areas`: the API's labels for the training answer and the ticks. Without it those two are left out. */
  options?: Pick<BodyAreasResponse, "participation" | "flags"> | null;
  /** Omitted for a read-only list (entries shared with a coach or physio): no delete buttons. */
  onDelete?: (entry: SorenessEntry) => void;
  deleting?: boolean;
  /** Accessible name of the list. */
  label: string;
};

export const NO_SORENESS_ENTRIES = "Nothing logged in the last 14 days.";
export const DELETE_ENTRY_LABEL = "Delete";
export const TRAINING_ANSWER_PREFIX = "Changed training";

function placeOf(entry: SorenessEntry): string {
  return areaWithSide(entry.area_name ?? entry.region_name, entry.side);
}

/** The accessible name of a row's delete button. */
export function deleteEntryLabel(entry: SorenessEntry): string {
  return `Delete ${SORENESS_KIND_LABELS[entry.kind].toLowerCase()} for ${placeOf(entry)} on ${dayShort(entry.date)}`;
}

/** The athlete's own answers on an entry, in the API's labels: "Changed training: Did less or changed it · Swollen". */
export function describeAnswers(entry: Pick<SorenessEntry, "participation" | "flags">, options: SorenessListProps["options"]): string[] {
  if (!options) return [];
  const answer = entry.participation ? options.participation.find((item) => item.id === entry.participation)?.label : undefined;
  const ticks = entry.flags.flatMap((flag) => {
    const label = options.flags.find((item) => item.id === flag)?.label;
    return label ? [label] : [];
  });
  return [...(answer ? [`${TRAINING_ANSWER_PREFIX}: ${answer}`] : []), ...ticks];
}

/**
 * Recent soreness and pain entries, newest first, as a plain list: date · body area and side,
 * then kind · rating, the training answer and the ticks, and the note. In two columns from `lg`.
 */
export function SorenessList({ items, options, onDelete, deleting = false, label }: SorenessListProps) {
  const sorted = [...items].sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));
  if (sorted.length === 0) return <p className="text-sm text-muted">{NO_SORENESS_ENTRIES}</p>;
  return (
    <ul className="grid grid-cols-1 gap-1 lg:grid-cols-2 lg:gap-x-10" aria-label={label}>
      {sorted.map((entry) => (
        <li
          key={entry.id}
          className="flex min-h-14 items-center justify-between gap-3 rounded-card bg-surface px-3 py-2 shadow-card"
          data-testid="soreness-entry"
          data-area-id={entry.area ?? undefined}
          data-region-id={entry.region_id ?? undefined}
        >
          <span className="flex min-w-0 flex-col gap-0.5 text-sm">
            <span>
              <span className="font-semibold">{dayShort(entry.date)}</span> · {placeOf(entry)}
            </span>
            <span className="text-muted">
              {SORENESS_KIND_LABELS[entry.kind]} · <span className="tabular-nums">{describeRating(entry.severity, SEVERITY_MAX)}</span>
              {describeAnswers(entry, options).map((text) => (
                <span key={text}> · {text}</span>
              ))}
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
