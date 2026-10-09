import type { ParsedActivity } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";
import {
  ACTIVITY_KIND_LABELS,
  INTENSITY_LABELS,
  SIDE_LABELS,
  humanize,
  labelFor,
} from "@/lib/labels";

type Row = { label: string; value: string };

export function activitySummaryRows(activity: ParsedActivity): Row[] {
  const rows: Row[] = [
    { label: "Matched", value: activity.canonical_id ? humanize(activity.canonical_id) : "Not recognized" },
    { label: "Type", value: labelFor(ACTIVITY_KIND_LABELS, activity.kind) },
  ];
  if (activity.duration_min !== null && activity.duration_min !== undefined) {
    rows.push({ label: "Duration", value: formatDuration(activity.duration_min) });
  }
  if (activity.rpe !== null && activity.rpe !== undefined) {
    rows.push({ label: "RPE", value: String(activity.rpe) });
  }
  if (activity.intensity) {
    rows.push({ label: "Intensity", value: labelFor(INTENSITY_LABELS, activity.intensity) });
  }
  if (activity.sets !== null && activity.sets !== undefined) {
    rows.push({ label: "Sets x reps", value: `${String(activity.sets)} x ${String(activity.reps ?? "?")}` });
  }
  if (activity.load_kg !== null && activity.load_kg !== undefined) {
    rows.push({ label: "Weight lifted", value: `${String(activity.load_kg)} kg` });
  }
  if (activity.count !== null && activity.count !== undefined) {
    rows.push({ label: "Count", value: `${String(activity.count)} ${activity.count_unit ?? ""}`.trim() });
  }
  if (activity.side) {
    rows.push({ label: "Side", value: labelFor(SIDE_LABELS, activity.side) });
  }
  return rows;
}

/** Read-only view of an activity's fields (session detail before "Edit"). */
export function ActivitySummary({ activity }: { activity: ParsedActivity }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      {activitySummaryRows(activity).map((row) => (
        <div key={row.label} className="contents">
          <dt className="text-muted">{row.label}</dt>
          <dd className="font-medium">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
