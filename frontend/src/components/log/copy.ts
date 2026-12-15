/**
 * Copy of the log dock (docs/DESIGN.md section 16.17): the launcher in the corner of every
 * signed-in screen and the panel it opens. Plain words; nothing here describes load.
 */
import { LOG_LABEL } from "@/components/today/LogComposer";

/** The accessible name of the launcher, the tab bar's "+" and the top bar's button. */
export const LOG_SESSION_LABEL = "Log a session";
/** Old links (`/today#log`) still open the dock: the anchor they point at. */
export const LOG_ANCHOR_ID = "log";
export const LOG_SESSION_HREF = `/today#${LOG_ANCHOR_ID}`;
/** Read out with the launcher while typed text or a draft is waiting (the dot alone is never the signal). */
export const DRAFT_WAITING_LABEL = "Draft waiting";
/** The small label at the top of the panel. */
export const LOG_PANEL_EYEBROW = "Log";
export const CLOSE_LOG_LABEL = "Close";
/** The accessible name of the close button. */
export const CLOSE_LOG_NAME = "Close the log";

/** The first word of a display name; null when there is none. */
export function firstName(displayName: string | null | undefined): string | null {
  const first = displayName?.trim().split(/\s+/)[0] ?? "";
  return first.length > 0 ? first : null;
}

/** "What did you do today, Ema?"; the composer's own label when the name is not known. */
export function logGreeting(displayName: string | null | undefined): string {
  const name = firstName(displayName);
  return name ? `${LOG_LABEL.replace(/\?$/, "")}, ${name}?` : LOG_LABEL;
}
