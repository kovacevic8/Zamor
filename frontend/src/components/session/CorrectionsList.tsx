import type { CorrectionOut } from "@/lib/api/types";
import { formatCorrectionValue, formatDateTime } from "@/lib/format";
import { activityFieldLabel, sessionFieldLabel } from "@/lib/labels";

/** "Activity 2" for an activity-level row, "Session" for a session-level one (`activity_position` null). */
export function correctionScope(correction: Pick<CorrectionOut, "activity_position">): string {
  return correction.activity_position === null
    ? "Session"
    : `Activity ${String(correction.activity_position + 1)}`;
}

/**
 * Append-only list of the athlete's corrections: scope (activity or session), field, before ->
 * after, when. The field is shown by its human label; the API field name is kept only in
 * `data-field` (never rendered or shown as a tooltip) so tests and tooling can find it.
 */
export function CorrectionsList({ corrections }: { corrections: readonly CorrectionOut[] }) {
  if (corrections.length === 0) {
    return <p className="text-sm text-muted">No corrections yet.</p>;
  }
  return (
    <ol className="flex flex-col gap-2" aria-label="Corrections">
      {corrections.map((correction) => {
        const sessionLevel = correction.activity_position === null;
        return (
          <li
            key={correction.id}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
            data-scope={sessionLevel ? "session" : "activity"}
          >
            <span className="text-muted">{correctionScope(correction)}</span>{" "}
            <span className="font-medium" data-field={correction.field}>
              {sessionLevel ? sessionFieldLabel(correction.field) : activityFieldLabel(correction.field)}
            </span>{" "}
            <span>
              {formatCorrectionValue(correction.before)} -&gt; {formatCorrectionValue(correction.after)}
            </span>
            <time dateTime={correction.created_at} className="block text-xs text-muted">
              {formatDateTime(correction.created_at)}
            </time>
          </li>
        );
      })}
    </ol>
  );
}
