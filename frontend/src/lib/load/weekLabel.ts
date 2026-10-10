import { formatWeekRange, isCurrentWeek } from "./week";

export const THIS_WEEK_LABEL = "This week";

/** The right-aligned label of a title row: "This week", or the range of a past or future week. */
export function weekAsideLabel(start: string, now: Date = new Date()): string {
  return isCurrentWeek(start, now) ? THIS_WEEK_LABEL : formatWeekRange(start);
}

/** The link to a region's detail for the shown week. */
export function regionHref(start: string | null, regionId: string): string {
  const params = new URLSearchParams();
  if (start) params.set("start", start);
  params.set("region", regionId);
  return `/body?${params.toString()}`;
}
