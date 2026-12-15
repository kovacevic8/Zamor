import type { CorrectionOut } from "@/lib/api/types";
import { formatCorrectionValue, formatDateTime } from "@/lib/format";
import { HUMIDITY_BAND_LABELS, TEMPERATURE_BAND_LABELS, activityFieldLabel, sessionFieldLabel } from "@/lib/labels";
import { formatDistanceKm, startTimeToInput } from "@/lib/session/context";
import { INDOOR_OPTION_LABEL, OUTDOOR_OPTION_LABEL } from "@/lib/tennis/copy";

/** A session-level value as the athlete saw it: weather bands and indoor/outdoor by their labels. */
export function formatSessionCorrectionValue(field: string, value: unknown): string {
  if (field === "indoor" && typeof value === "boolean") return value ? INDOOR_OPTION_LABEL : OUTDOOR_OPTION_LABEL;
  if (field === "temperature_band" && typeof value === "string") {
    return (TEMPERATURE_BAND_LABELS as Record<string, string | undefined>)[value] ?? value;
  }
  if (field === "humidity_band" && typeof value === "string") {
    return (HUMIDITY_BAND_LABELS as Record<string, string | undefined>)[value] ?? value;
  }
  // The API stores `HH:MM:SS`; the athlete entered hours and minutes.
  if (field === "start_time" && typeof value === "string") return startTimeToInput(value) || value;
  return formatCorrectionValue(value);
}

/** An activity-level value as the athlete saw it: a distance in km (stored in metres). */
export function formatActivityCorrectionValue(field: string, value: unknown): string {
  if (field === "reported_distance_m" && typeof value === "number") return formatDistanceKm(value);
  return formatCorrectionValue(value);
}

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
              {sessionLevel
                ? `${formatSessionCorrectionValue(correction.field, correction.before)} -> ${formatSessionCorrectionValue(correction.field, correction.after)}`
                : `${formatActivityCorrectionValue(correction.field, correction.before)} -> ${formatActivityCorrectionValue(correction.field, correction.after)}`}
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
