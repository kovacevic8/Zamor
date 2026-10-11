/**
 * Plain-words summaries of a plan's structure (a stored `ParsedSession`): the session line
 * ("Tennis · 90 min · Session RPE 6 · Clay") and one line per activity. A stored plan carries
 * knowledge-base names (or "Activity") instead of anyone's own words, so these are safe to show
 * to every reader of a proposal.
 */
import type { ParsedActivity, ParsedSession } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";
import { INTENSITY_LABELS, SPORT_LABELS, SURFACE_LABELS, labelFor } from "@/lib/labels";
import { activityToForm, summarizeActivityForm } from "@/lib/session/activityForm";

export function planSessionLine(plan: Pick<ParsedSession, "sport" | "duration_min" | "session_rpe" | "surface">): string {
  const parts = [labelFor(SPORT_LABELS, plan.sport)];
  if (plan.duration_min !== null && plan.duration_min !== undefined) parts.push(formatDuration(plan.duration_min));
  if (plan.session_rpe !== null && plan.session_rpe !== undefined) parts.push(`Session RPE ${String(plan.session_rpe)}`);
  if (plan.surface) parts.push(labelFor(SURFACE_LABELS, plan.surface));
  return parts.join(" · ");
}

export type PlanActivityLine = { name: string; detail: string };

export function planActivityLines(activities: readonly ParsedActivity[]): PlanActivityLine[] {
  return activities.map((activity, index) => {
    const form = activityToForm(activity);
    const intensity = form.intensity === "" ? undefined : labelFor(INTENSITY_LABELS, form.intensity);
    const name = activity.name_raw.trim().length > 0 ? activity.name_raw : `Activity ${String(index + 1)}`;
    return { name, detail: summarizeActivityForm(form, intensity) };
  });
}
