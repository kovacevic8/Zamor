import type { CorrectionOut } from "@/lib/api/types";
import { formatCorrectionValue, formatDateTime } from "@/lib/format";

/** Append-only list of the athlete's corrections: field, before -> after, when. */
export function CorrectionsList({ corrections }: { corrections: readonly CorrectionOut[] }) {
  if (corrections.length === 0) {
    return <p className="text-sm text-muted">No corrections yet.</p>;
  }
  return (
    <ol className="flex flex-col gap-2" aria-label="Corrections">
      {corrections.map((correction) => (
        <li
          key={correction.id}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        >
          <span className="text-muted">Activity {String(correction.activity_position + 1)}</span>{" "}
          <code className="font-mono">{correction.field}</code>{" "}
          <span>
            {formatCorrectionValue(correction.before)} -&gt; {formatCorrectionValue(correction.after)}
          </span>
          <time dateTime={correction.created_at} className="block text-xs text-muted">
            {formatDateTime(correction.created_at)}
          </time>
        </li>
      ))}
    </ol>
  );
}
