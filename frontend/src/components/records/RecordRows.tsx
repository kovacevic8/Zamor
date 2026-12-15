import Link from "next/link";
import type { RecordOut } from "@/lib/api/types";
import { formatInstantDate } from "@/lib/format";
import { DRAFT_NOTE, byLine, recordStatusLabel, recordTypeLabel } from "@/lib/records/copy";
import { recordPreview as preview } from "@/lib/records/forms";

/** One row per lineage, newest event first; each opens `/records/[id]`. No counts anywhere. */
export function RecordRows({ items, label, hydrated }: { items: readonly RecordOut[]; label: string; hydrated: boolean }) {
  return (
    <ul className="flex flex-col gap-2" aria-label={label}>
      {items.map((record) => (
        <li key={record.id}>
          <Link
            href={`/records/${record.id}`}
            className="flex min-h-11 flex-col gap-1 rounded-card bg-surface px-4 py-3 shadow-card hover:bg-surface-muted"
            data-testid="record-row"
            data-record-type={record.record_type}
          >
            <span className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="text-sm font-semibold">{recordTypeLabel(record.record_type)}</span>
              <span className="text-xs text-muted">
                {recordStatusLabel(record.status)}
                {hydrated ? ` · ${formatInstantDate(record.event_at)}` : ""}
              </span>
            </span>
            <span className="text-sm">{preview(record)}</span>
            <span className="text-xs text-muted">{byLine(record.author_display_name, record.team_name)}</span>
            {record.status === "draft" ? <span className="text-xs text-muted">{DRAFT_NOTE}</span> : null}
          </Link>
        </li>
      ))}
    </ul>
  );
}
