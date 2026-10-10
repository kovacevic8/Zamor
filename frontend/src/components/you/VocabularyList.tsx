import { Button } from "@/components/ui";
import type { VocabularyItem } from "@/lib/phase3/types";

type VocabularyListProps = {
  items: VocabularyItem[];
  onDelete: (item: VocabularyItem) => void;
  deleting?: boolean;
};

export const SAVED_PHRASES_HEADING = "Saved phrases";
export const NO_PHRASES_MESSAGE = "When you correct how a drill is matched, you can save the phrase here.";
export const SAVED_PHRASES_LABEL = "Saved phrases";

/** The accessible name of a row's delete button. */
export function deletePhraseLabel(item: VocabularyItem): string {
  return `Delete phrase “${item.phrase_normalized}”`;
}

/** Each saved phrase with the activity it maps to ("s2s -> Side-to-side groundstroke drill") and a delete button. */
export function VocabularyList({ items, onDelete, deleting = false }: VocabularyListProps) {
  if (items.length === 0) return <p className="text-sm text-muted">{NO_PHRASES_MESSAGE}</p>;
  return (
    <ul className="flex flex-col gap-1" aria-label={SAVED_PHRASES_LABEL}>
      {items.map((item) => (
        <li
          key={item.id}
          className="flex min-h-14 items-center justify-between gap-3 rounded-card bg-surface px-3 py-2 shadow-card"
          data-testid="vocabulary-item"
        >
          <span className="flex min-w-0 flex-col gap-0.5 text-sm">
            <span className="font-semibold">&ldquo;{item.phrase_normalized}&rdquo;</span>
            <span className="text-muted">
              <span aria-hidden="true">&rarr; </span>
              <span className="sr-only">means </span>
              {item.activity_name}
            </span>
          </span>
          <Button
            variant="ghost"
            className="shrink-0 px-2 text-sm"
            aria-label={deletePhraseLabel(item)}
            disabled={deleting}
            onClick={() => onDelete(item)}
          >
            Delete
          </Button>
        </li>
      ))}
    </ul>
  );
}
