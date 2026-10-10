import { Chip } from "@/components/ui";
import { LOAD_TYPE_DESCRIPTIONS, LOAD_TYPE_LABELS } from "@/lib/load/regions";

type LoadTypeFilterProps = {
  /** A load-type id, or null for "All". */
  value: string | null;
  onChange: (loadType: string | null) => void;
};

export const LOAD_TYPE_FILTER_LABEL = "Type of load";

/** The horizontal chip row that filters the body map and the region list to one load type. */
export function LoadTypeFilter({ value, onChange }: LoadTypeFilterProps) {
  return (
    <div
      role="group"
      aria-label={LOAD_TYPE_FILTER_LABEL}
      className="scrollbar-none -mx-4 flex gap-2 overflow-x-auto px-4 py-1"
    >
      <Chip selected={value === null} onClick={() => onChange(null)} className="shrink-0">
        All
      </Chip>
      {Object.entries(LOAD_TYPE_LABELS).map(([id, label]) => (
        <Chip
          key={id}
          selected={value === id}
          onClick={() => onChange(value === id ? null : id)}
          title={LOAD_TYPE_DESCRIPTIONS[id]}
          className="shrink-0"
        >
          {label}
        </Chip>
      ))}
    </div>
  );
}
