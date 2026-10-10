import { isIsoDate } from "./week";

/** Where an old `/week` link goes: `/trends`, keeping a valid `?start=`. */
export function trendsPathFor(start: string | string[] | undefined): string {
  const value = Array.isArray(start) ? start[0] : start;
  return isIsoDate(value) ? `/trends?start=${value}` : "/trends";
}
