/**
 * Phase 7b (ROADMAP 7b item 7, AC7b.12): where an account lands. Athletes land on the logging
 * screen; coach / staff and parent / guardian accounts land on the supporter home (`/home`: my
 * athletes, my teams, invitations, weekly overview) and can still open their own log from there
 * and from the + button. `primary_use` picks the home screen only; it never grants access.
 */
import type { PrimaryUse } from "@/lib/api/types";
import { explicitNextPath } from "@/lib/nextPath";

export const ATHLETE_HOME = "/today";
export const SUPPORTER_HOME = "/home";

export function isSupporter(primaryUse: PrimaryUse | null | undefined): boolean {
  return primaryUse === "staff" || primaryUse === "guardian";
}

export function homePathFor(primaryUse: PrimaryUse | null | undefined): string {
  return isSupporter(primaryUse) ? SUPPORTER_HOME : ATHLETE_HOME;
}

/** After signup or login: an explicit `?next=` wins, else the account's home. */
export function landingPath(primaryUse: PrimaryUse | null | undefined): string {
  return explicitNextPath() ?? homePathFor(primaryUse);
}
