"use client";

import { Button } from "@/components/ui";
import { SEVERITY_MAX, SORENESS_KIND_LABELS, describeRating } from "@/lib/phase3/copy";
import type { SorenessCreateResponse, SorenessEntry, SorenessGuidance } from "@/lib/phase3/types";
import { GuidanceBox } from "./GuidanceBox";

type SorenessLogControlProps = {
  logMode: boolean;
  onToggleLogMode: () => void;
  /**
   * The entry just logged, for the confirmation line and the guidance box. The box shows
   * `guidance_today` (the region as of today) so a back-filled entry that makes the guidance
   * apply now shows it at once; `guidance` (as of the entry's date) is the fallback.
   */
  lastLogged: SorenessEntry | SorenessCreateResponse | null;
  disabled?: boolean;
};

export const LOG_SORENESS_LABEL = "Log soreness or pain";
export const LOG_MODE_HINT = "Tap a region on the map to log soreness or pain there.";
export const CANCEL_LOG_MODE_LABEL = "Cancel";

/** "Logged pain 8 of 10 for Shoulder on Fri 9 Oct." */
export function describeLogged(entry: SorenessEntry): string {
  return `Logged ${SORENESS_KIND_LABELS[entry.kind].toLowerCase()} ${describeRating(entry.severity, SEVERITY_MAX)} for ${entry.region_name}.`;
}

/** The guidance to show after a save: as of today when the API sent it, else as of the entry's date. */
export function guidanceNow(entry: SorenessEntry | SorenessCreateResponse): SorenessGuidance {
  return "guidance_today" in entry && entry.guidance_today ? entry.guidance_today : entry.guidance;
}

/**
 * The control under the body map: the "Log soreness or pain" button that switches the map into
 * log mode (a tap on a region opens the sheet instead of the region detail), the hint while it
 * is on, and after a save the confirmation plus the API's guidance when it applies.
 */
export function SorenessLogControl({ logMode, onToggleLogMode, lastLogged, disabled = false }: SorenessLogControlProps) {
  return (
    <div className="flex flex-col gap-2" data-testid="soreness-log-control">
      {logMode ? (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-card bg-accent-soft px-4 py-2 text-sm">
          <span className="font-medium">{LOG_MODE_HINT}</span>
          <Button variant="ghost" className="px-2 text-sm" onClick={onToggleLogMode}>
            {CANCEL_LOG_MODE_LABEL}
          </Button>
        </div>
      ) : (
        <div>
          <Button variant="secondary" onClick={onToggleLogMode} disabled={disabled} aria-pressed={false}>
            {LOG_SORENESS_LABEL}
          </Button>
        </div>
      )}
      {lastLogged ? (
        <p role="status" className="text-sm" data-testid="soreness-logged">
          {describeLogged(lastLogged)}
        </p>
      ) : null}
      {lastLogged ? <GuidanceBox guidance={guidanceNow(lastLogged)} regionName={lastLogged.region_name} /> : null}
    </div>
  );
}
